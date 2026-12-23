"""The spend ledger as one object in Cloud Storage, so that it survives a restart.

The object is the SQLite file of ``SqliteLedger``. Each transaction downloads it, works on the
copy and writes it back only if nobody replaced it meanwhile (``ifGenerationMatch``). Everything
else is refused: no object, no access, a conflict or an unclear answer all raise
``GatewayUnavailableError``, and then no paid call happens. A reservation whose settlement
cannot be written stays at its full amount.

A missing object is an error, not an empty ledger: deleting it must not reset the limits. The
deployment creates it once, empty (a file of zero bytes is a valid empty SQLite database).

Meant for one service instance with few calls. No SDK: two requests of the JSON API and the
access token of the Cloud Run service account.
"""

from __future__ import annotations

import http.client
import json
import re
import sqlite3
import ssl
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit

from llm_gateway.errors import GatewayUnavailableError
from llm_gateway.ledger import _SCHEMA, SqliteLedger

STORAGE_URL = "https://storage.googleapis.com"
TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)
MAX_BYTES = 20_000_000
_LOCAL = {"127.0.0.1", "localhost", "::1"}
_NAME = re.compile(r"gs://([a-z0-9][a-z0-9._-]{1,220}[a-z0-9])/([^\s?#]{1,500})")


def _request(
    method: str, url: str, headers: dict[str, str], body: bytes | None, timeout_s: float
) -> tuple[int, dict[str, str], bytes]:
    u = urlsplit(url)
    conn: http.client.HTTPConnection
    if u.scheme == "https":
        conn = http.client.HTTPSConnection(
            u.netloc, timeout=timeout_s, context=ssl.create_default_context()
        )
    else:
        conn = http.client.HTTPConnection(u.netloc, timeout=timeout_s)
    try:
        conn.request(method, f"{u.path}?{u.query}" if u.query else u.path, body, headers)
        reply = conn.getresponse()
        raw = reply.read(MAX_BYTES + 1)
        return reply.status, {k.lower(): v for k, v in reply.getheaders()}, raw
    except (OSError, http.client.HTTPException) as err:
        raise GatewayUnavailableError(f"ledger storage: {type(err).__name__}") from err
    finally:
        conn.close()


class GcsLedger(SqliteLedger):
    def __init__(
        self,
        name: str,
        *,
        base_url: str = STORAGE_URL,
        token: Callable[[], str] | None = None,
        timeout_s: float = 10.0,
    ) -> None:
        """``name`` is ``gs://bucket/object``. Nothing is requested before the first use."""
        match = _NAME.fullmatch(name)
        if match is None:
            raise ValueError("the ledger must be named gs://bucket/object")
        if base_url != STORAGE_URL and urlsplit(base_url).hostname not in _LOCAL:
            raise ValueError("the ledger may only be kept in Cloud Storage or a local test server")
        self._bucket, self._object = match[1], quote(match[2], safe="")
        self._base, self._timeout = base_url, timeout_s
        self._token = token or self._service_token
        self._cached: tuple[str, float] = ("", 0.0)
        self._lock = threading.Lock()

    def _service_token(self) -> str:
        value, until = self._cached
        if time.monotonic() < until:
            return value
        status, _, raw = _request(
            "GET", TOKEN_URL, {"Metadata-Flavor": "Google"}, None, self._timeout
        )
        try:
            data = json.loads(raw)
            value, seconds = str(data["access_token"]), float(data["expires_in"])
        except (ValueError, KeyError, TypeError) as err:
            raise GatewayUnavailableError(f"ledger storage: no token, HTTP {status}") from err
        self._cached = (value, time.monotonic() + max(0.0, seconds - 120))
        return value

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token()}"}

    def _download(self) -> tuple[bytes, str]:
        url = f"{self._base}/storage/v1/b/{self._bucket}/o/{self._object}?alt=media"
        status, headers, raw = _request("GET", url, self._auth(), None, self._timeout)
        generation = headers.get("x-goog-generation", "")
        if status != 200 or not generation.isdigit() or len(raw) > MAX_BYTES:
            raise GatewayUnavailableError(f"ledger storage: cannot read, HTTP {status}")
        return raw, generation

    def _upload(self, raw: bytes, generation: str) -> None:
        url = (
            f"{self._base}/upload/storage/v1/b/{self._bucket}/o"
            f"?uploadType=media&name={self._object}&ifGenerationMatch={generation}"
        )
        headers = {**self._auth(), "Content-Type": "application/vnd.sqlite3"}
        status, _, _ = _request("POST", url, headers, raw, self._timeout)
        if status != 200:  # 412: someone else changed it; the caller may try again
            raise GatewayUnavailableError(f"ledger storage: not written, HTTP {status}")

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock, tempfile.TemporaryDirectory(prefix="ledger-") as folder:
            raw, generation = self._download()
            path = Path(folder) / "ledger.sqlite3"
            path.write_bytes(raw)
            try:
                conn = sqlite3.connect(path, isolation_level=None)
                try:
                    conn.executescript(_SCHEMA)
                    before = conn.total_changes
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                    changed = conn.total_changes != before
                finally:
                    conn.close()  # an open transaction is dropped with the copy
            except sqlite3.Error as exc:
                raise GatewayUnavailableError(f"ledger unavailable: {exc}") from exc
            if changed:
                self._upload(path.read_bytes(), generation)
