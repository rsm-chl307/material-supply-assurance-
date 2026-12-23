"""OpenAI Responses API over plain HTTPS (no SDK).

Field names follow the official pages read on 2026-12-23 (see the package README). They are
confirmed against the real service only by the Owner-authorized V7/V8 runs.

Which errors mean what for the ledger:

* the request was certainly refused or never sent -> ``ProviderError`` (reservation released);
* it may have been processed -> ``ProviderTimeoutError`` (full reservation kept).

Error texts of the provider are never passed on: a 401 message quotes part of the key.
"""

from __future__ import annotations

import http.client
import json
import re
import ssl
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

from llm_gateway.provider import (
    BILLING_ERROR_CODES,
    RETRYABLE_ERROR_CODES,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
    ResponseStatus,
    Usage,
)

OPENAI_URL = "https://api.openai.com/v1"
MAX_REPLY_BYTES = 5_000_000
MAX_WAIT_S = 60.0  # a longer Retry-After is a refusal, not something to wait for
_CODE = re.compile(r"^[a-z0-9_.-]{1,80}$")
_LOCAL = {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True, slots=True)
class OpenAIResponsesClient:
    api_key: str = field(repr=False)
    project: str | None = field(default=None, repr=False)
    timeout_s: float = 90.0
    base_url: str = OPENAI_URL

    def __post_init__(self) -> None:
        if not self.api_key.strip() or not self.api_key.isascii() or not self.api_key.isprintable():
            raise ValueError("the API key is missing or malformed")
        url = urlsplit(self.base_url)
        if self.base_url != OPENAI_URL and url.hostname not in _LOCAL:
            raise ValueError("the key may only be sent to OpenAI or to a local test server")

    def send(self, request: ProviderRequest) -> ProviderResponse:
        body = dict(request.payload)
        if body.get("model") != request.model:
            raise ProviderError("payload_model_mismatch", 0)
        if body.get("max_output_tokens") != request.max_output_tokens:
            raise ProviderError("payload_limit_mismatch", 0)
        if body.get("store") is not False:
            raise ProviderError("payload_must_not_be_stored", 0)
        status, headers, raw = self._post(
            "/responses", json.dumps(body, ensure_ascii=False).encode(), request.attempt_id
        )
        if status != 200:
            raise _error(status, headers, raw)
        return _response(raw, headers)

    def _post(
        self, path: str, body: bytes, attempt_id: str
    ) -> tuple[int, Mapping[str, str], bytes]:
        url = urlsplit(self.base_url)
        conn: http.client.HTTPConnection
        if url.scheme == "https":
            conn = http.client.HTTPSConnection(
                url.netloc, timeout=self.timeout_s, context=ssl.create_default_context()
            )
        else:
            conn = http.client.HTTPConnection(url.netloc, timeout=self.timeout_s)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Client-Request-Id": attempt_id,
        }
        if self.project:
            headers["OpenAI-Project"] = self.project
        try:
            try:
                conn.connect()
            except OSError as err:
                raise ProviderError("connection_failed", 0) from err
            try:
                conn.request("POST", url.path + path, body, headers)
                reply = conn.getresponse()
                raw = reply.read(MAX_REPLY_BYTES + 1)
            except (OSError, http.client.HTTPException) as err:
                raise ProviderTimeoutError(type(err).__name__) from err
        finally:
            conn.close()
        if len(raw) > MAX_REPLY_BYTES:
            raise ProviderTimeoutError("reply too large")
        return reply.status, {k.lower(): v for k, v in reply.getheaders()}, raw


def _wait(headers: Mapping[str, str]) -> float | None:
    """Seconds to wait: ``Retry-After-Ms`` first, then ``Retry-After`` (seconds or a date)."""
    try:
        if ms := headers.get("retry-after-ms"):
            return max(0.0, float(ms) / 1000)
        if (after := headers.get("retry-after")) is None:
            return None
        try:
            return max(0.0, float(after))
        except ValueError:
            return max(0.0, (parsedate_to_datetime(after) - datetime.now(UTC)).total_seconds())
    except (ValueError, TypeError):
        return None


def _error(status: int, headers: Mapping[str, str], raw: bytes) -> Exception:
    try:
        info = json.loads(raw)["error"]
        names = [str(info.get(k) or "") for k in ("code", "type")]
    except (ValueError, KeyError, TypeError, AttributeError):
        names = []
    names = [n for n in names if _CODE.fullmatch(n)]
    if billing := next((n for n in names if n in BILLING_ERROR_CODES), None):
        return ProviderError(billing, status)
    known = next((n for n in names if n in RETRYABLE_ERROR_CODES), None)
    if known is None and status == 429:
        known = "rate_limit_exceeded"
    if known is None and status >= 500:
        return ProviderTimeoutError(f"HTTP {status}")  # may have been processed
    wait = _wait(headers)
    if known is not None:
        if headers.get("x-should-retry") == "false" or (wait or 0) > MAX_WAIT_S:
            return ProviderError(f"{known}.no_retry", status)
        return ProviderError(known, status, wait)
    return ProviderError(names[0] if names else "unspecified", status)


def _count(usage: Mapping[str, Any], *path: str) -> int:
    value: Any = usage
    for key in path:
        value = value.get(key) if isinstance(value, Mapping) else None
    if value is None and len(path) > 1:
        return 0  # a missing detail
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProviderTimeoutError(f"no usable usage field {'.'.join(path)}")
    return value


def _response(raw: bytes, headers: Mapping[str, str]) -> ProviderResponse:
    try:
        data = json.loads(raw)
        usage = data["usage"]
        status = data["status"]
        items = data.get("output") or []
        parts = [p for i in items if i.get("type") == "message" for p in i.get("content") or []]
        texts = [p["text"] for p in parts if p.get("type") == "output_text"]
        refused = any(p.get("type") == "refusal" for p in parts)
        reason = (data.get("incomplete_details") or {}).get("reason")
        text = "".join(texts)
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        raise ProviderTimeoutError("the reply has an unexpected shape") from err
    return ProviderResponse(
        status=ResponseStatus.COMPLETED if status == "completed" else ResponseStatus.INCOMPLETE,
        usage=Usage(
            input_tokens=_count(usage, "input_tokens"),
            output_tokens=_count(usage, "output_tokens"),
            cached_input_tokens=_count(usage, "input_tokens_details", "cached_tokens"),
            cache_write_input_tokens=_count(usage, "input_tokens_details", "cache_write_tokens"),
        ),
        output=text,
        raw_meta={
            "status": status,
            "incomplete_reason": reason,
            "refusal": refused,
            "response_id": data.get("id"),
            "model": data.get("model"),
            "reasoning_tokens": _count(usage, "output_tokens_details", "reasoning_tokens"),
            "request_id": headers.get("x-request-id"),
        },
    )
