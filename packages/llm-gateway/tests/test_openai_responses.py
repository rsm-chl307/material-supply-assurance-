"""The OpenAI adapter against a local server. No external network, no key, no cost."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from conftest import NOW, budget
from llm_gateway import LLMGateway, LLMRequest
from llm_gateway.errors import (
    ProviderBillingError,
    ProviderOutcomeUnknownError,
    ProviderRequestError,
)
from llm_gateway.ledger import SqliteLedger
from llm_gateway.pricing import PriceTable
from llm_gateway.provider import (
    ProviderError,
    ProviderRequest,
    ProviderTimeoutError,
    ResponseStatus,
)
from llm_gateway.providers.openai_responses import OpenAIResponsesClient

KEY = "test-key-not-real"
PAYLOAD = {"model": "gpt-6-luna", "input": "x", "max_output_tokens": 50, "store": False}
USAGE = {
    "input_tokens": 1000,
    "input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 400},
    "output_tokens": 30,
    "output_tokens_details": {"reasoning_tokens": 10},
    "total_tokens": 1030,
}


def reply(*parts: dict[str, Any], **change: Any) -> dict[str, Any]:
    content = list(parts) or [{"type": "output_text", "text": "{}"}]
    output = [{"type": "reasoning", "summary": []}, {"type": "message", "content": content}]
    base = {"id": "resp_1", "model": "gpt-6-luna", "status": "completed", "output": output}
    return {**base, "usage": USAGE, **change}


class Server:
    def __init__(self) -> None:
        self.answer: tuple[int, dict[str, str], bytes] = (200, {}, b"")
        self.seen: list[tuple[str, dict[str, str], Any]] = []
        self.drop = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                headers = {k.lower(): v for k, v in self.headers.items()}
                outer.seen.append((self.path, headers, json.loads(body)))
                if outer.drop:
                    self.connection.close()
                    return
                status, extra, raw = outer.answer
                self.send_response(status)
                for k, v in {"Content-Length": str(len(raw)), **extra}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_: object) -> None: ...

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"
        self.client = OpenAIResponsesClient(KEY, "proj_x", timeout_s=5, base_url=self.url)

    def says(self, status: int, body: object, **headers: str) -> None:
        named = {k.replace("_", "-"): v for k, v in headers.items()}
        self.answer = (status, named, json.dumps(body).encode())


@pytest.fixture
def server() -> Iterator[Server]:
    s = Server()
    thread = threading.Thread(target=s.http.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    yield s
    s.http.shutdown()
    s.http.server_close()


def ask(server: Server, **change: Any) -> Any:
    return server.client.send(ProviderRequest("a#1", "gpt-6-luna", 50, {**PAYLOAD, **change}))


def test_success_is_read_completely(server: Server) -> None:
    server.says(200, reply({"type": "output_text", "text": "é1"}), x_request_id="req_9")
    r = ask(server)
    assert (r.status, r.output, r.raw_meta["refusal"]) == (ResponseStatus.COMPLETED, "é1", False)
    assert (r.usage.input_tokens, r.usage.output_tokens) == (1000, 30)
    assert (r.usage.cached_input_tokens, r.usage.cache_write_input_tokens) == (100, 400)
    assert (r.raw_meta["reasoning_tokens"], r.raw_meta["request_id"]) == (10, "req_9")
    path, headers, body = server.seen[0]
    assert (path, body) == ("/v1/responses", PAYLOAD)
    assert headers["authorization"] == f"Bearer {KEY}"
    assert headers["openai-project"] == "proj_x"


def test_refusal_and_cut_off_reply(server: Server) -> None:
    server.says(200, reply({"type": "refusal", "refusal": "no"}))
    assert ask(server).raw_meta["refusal"] is True
    details = {"reason": "max_output_tokens"}
    server.says(200, reply(status="incomplete", incomplete_details=details, output=[]))
    r = ask(server)
    assert (r.status, r.output) == (ResponseStatus.INCOMPLETE, "")
    assert r.raw_meta["incomplete_reason"] == "max_output_tokens"


@pytest.mark.parametrize(
    ("status", "error", "headers", "code", "billing", "retry", "wait"),
    [
        (401, {"code": "invalid_api_key"}, {}, "invalid_api_key", False, False, None),
        (400, {"code": "Bad key sk-1!"}, {}, "unspecified", False, False, None),
        (429, {"code": "rate_limit_exceeded"}, {"Retry_After": "2"}, None, False, True, 2.0),
        (429, {"code": "slow_down"}, {"Retry_After_Ms": "500"}, None, False, True, 0.5),
        (429, {}, {}, "rate_limit_exceeded", False, True, None),
        (429, {"type": "insufficient_quota"}, {}, "insufficient_quota", True, False, None),
        (429, {"code": "project_spend_limit_exceeded"}, {}, None, True, False, None),
        (503, {"code": "server_is_overloaded"}, {}, None, False, True, None),
        (
            503,
            {"code": "server_is_overloaded"},
            {"X_Should_Retry": "false"},
            "server_is_overloaded.no_retry",
            False,
            False,
            None,
        ),
        (
            429,
            {"code": "rate_limit_exceeded"},
            {"Retry_After": "3600"},
            "rate_limit_exceeded.no_retry",
            False,
            False,
            None,
        ),
    ],
)
def test_definite_refusals(
    server: Server,
    status: int,
    error: dict[str, str],
    headers: dict[str, str],
    code: str | None,
    billing: bool,
    retry: bool,
    wait: float | None,
) -> None:
    server.says(status, {"error": {"message": f"key {KEY}", **error}}, **headers)
    with pytest.raises(ProviderError) as e:
        ask(server)
    assert e.value.code == (code or error["code"])
    assert (e.value.is_billing, e.value.is_retryable) == (billing, retry)
    assert e.value.retry_after_s == wait
    assert KEY not in str(e.value)


def test_outcomes_that_may_have_been_billed(server: Server) -> None:
    server.says(500, {"error": {"code": "server_error"}})
    with pytest.raises(ProviderTimeoutError):
        ask(server)
    bad_usage = {"input_tokens": "9", "output_tokens": 1}
    bodies: list[object] = [[], {"status": "completed"}, reply(usage=None), reply(usage=bad_usage)]
    for body in bodies:
        server.says(200, body)
        with pytest.raises(ProviderTimeoutError):
            ask(server)
    server.drop = True
    with pytest.raises(ProviderTimeoutError):
        ask(server)


def test_nothing_is_sent_when_the_request_breaks_an_agreement(server: Server) -> None:
    for change in ({"store": True}, {"model": "other"}, {"max_output_tokens": 9999}):
        with pytest.raises(ProviderError):
            ask(server, **change)
    assert server.seen == []


def test_unreachable_service_costs_nothing() -> None:
    client = OpenAIResponsesClient(KEY, base_url="http://127.0.0.1:9/v1", timeout_s=2)
    with pytest.raises(ProviderError, match="connection_failed"):
        client.send(ProviderRequest("a#1", "gpt-6-luna", 50, PAYLOAD))


def test_the_key_stays_private() -> None:
    assert KEY not in repr(OpenAIResponsesClient(KEY))
    for bad in ("", "  ", "a\nb"):
        with pytest.raises(ValueError, match="malformed"):
            OpenAIResponsesClient(bad)
    for url in ("https://example.org/v1", "http://api.openai.com/v1"):
        with pytest.raises(ValueError, match="only be sent"):
            OpenAIResponsesClient(KEY, base_url=url)


def test_with_the_gateway(server: Server, ledger: SqliteLedger, prices: PriceTable) -> None:
    gw = LLMGateway(server.client, ledger, prices, budget(), clock=lambda: NOW, environ={})
    server.says(200, reply())
    # 500 plain * 0.10 + 100 read * 0.01 + 400 written * 0.125 + 30 out * 0.50, per million
    assert gw.call(LLMRequest("u", "a", "gpt-6-luna", "x", PAYLOAD, 50)).actual_micro == 116
    server.says(400, {"error": {"code": "invalid_json_schema"}})
    with pytest.raises(ProviderRequestError):
        gw.call(LLMRequest("u", "a", "gpt-6-luna", "x", PAYLOAD, 50))
    server.says(500, {})
    with pytest.raises(ProviderOutcomeUnknownError):
        gw.call(LLMRequest("u", "a", "gpt-6-luna", "x", PAYLOAD, 50))
    server.says(429, {"error": {"code": "credit_balance_exhausted"}})
    with pytest.raises(ProviderBillingError):
        gw.call(LLMRequest("u", "a", "gpt-6-luna", "x", PAYLOAD, 50))
    assert gw.kill_switch_active()
