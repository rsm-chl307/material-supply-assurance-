"""The ledger in Cloud Storage: survives a restart, and refuses whenever it is not certain."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from llm_gateway.errors import BudgetExceededError, GatewayUnavailableError
from llm_gateway.gcs_ledger import GcsLedger
from llm_gateway.ledger import AttemptStatus, Caps, ReservationRequest

NAME = "gs://test-ledger/spec-ai/ledger.sqlite3"
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)
CAPS = Caps(1000, 500, 300, 500, 300)


class Storage(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        self.data: bytes | None = b""  # as the deployment creates it
        self.generation, self.writes, self.fail_write = 1, 0, 0
        super().__init__(("127.0.0.1", 0), Handler)


class Handler(BaseHTTPRequestHandler):
    server: Storage

    def _send(self, status: int, body: bytes = b"") -> None:
        self.send_response(status)
        self.send_header("x-goog-generation", str(self.server.generation))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        assert unquote(path) == "/storage/v1/b/test-ledger/o/spec-ai/ledger.sqlite3"
        assert "%2F" in path  # the object name is one path segment
        if self.headers["Authorization"] != "Bearer right":
            return self._send(403)
        return self._send(404) if self.server.data is None else self._send(200, self.server.data)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        query = parse_qs(urlsplit(self.path).query)
        assert query["name"] == ["spec-ai/ledger.sqlite3"]
        if self.server.fail_write:
            return self._send(self.server.fail_write)
        if query["ifGenerationMatch"] != [str(self.server.generation)]:
            return self._send(412)
        self.server.data = body
        self.server.generation += 1
        self.server.writes += 1
        return self._send(200, b"{}")

    def log_message(self, *_: object) -> None: ...


@pytest.fixture
def storage() -> Iterator[Storage]:
    s = Storage()
    threading.Thread(target=s.serve_forever, args=(0.01,), daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def ledger(s: Storage, token: str = "right") -> GcsLedger:
    return GcsLedger(NAME, base_url=f"http://127.0.0.1:{s.server_port}", token=lambda: token)


def ask(attempt: str, micro: int = 200, user: str = "a") -> ReservationRequest:
    return ReservationRequest(attempt, attempt, user, "spec_web", "m", micro, "v", NOW)


def test_limits_and_the_kill_switch_survive_a_restart(storage: Storage) -> None:
    first = ledger(storage)
    first.reserve(ask("1"), CAPS)
    first.settle("1", 150, NOW, "ok")
    first.set_control("llm_kill_switch", "1", "test", NOW)
    again = ledger(storage)  # a new instance of the service
    assert again.committed_micro() == 150
    assert again.attempt("1") == (AttemptStatus.SETTLED, 200, 150)
    assert again.get_control("llm_kill_switch") == "1"
    with pytest.raises(BudgetExceededError):
        again.reserve(ask("2"), CAPS)  # 150 + 200 > 300 for this visitor
    again.reserve(ask("3", user="b"), CAPS)
    assert ledger(storage).committed_micro() == 350


def test_reading_writes_nothing(storage: Storage) -> None:
    book = ledger(storage)
    assert (book.committed_micro(), book.get_control("x"), book.events()) == (0, None, [])
    with pytest.raises(BudgetExceededError):
        book.reserve(ask("1", 400), CAPS)
    assert storage.writes == 0


@pytest.mark.parametrize("problem", ["missing", "forbidden", "damaged", "unreachable", "write"])
def test_every_problem_refuses(storage: Storage, problem: str) -> None:
    book = ledger(storage, "wrong" if problem == "forbidden" else "right")
    if problem == "missing":
        storage.data = None
    elif problem == "damaged":
        storage.data = b"not a database" * 100
    elif problem == "unreachable":
        book = GcsLedger(NAME, base_url="http://127.0.0.1:1", token=lambda: "right")
    elif problem == "write":
        storage.fail_write = 503
    with pytest.raises(GatewayUnavailableError):
        book.reserve(ask("1"), CAPS)
    assert storage.writes == 0


def test_a_change_by_someone_else_is_never_overwritten(storage: Storage) -> None:
    book, other = ledger(storage), ledger(storage)
    with pytest.raises(GatewayUnavailableError, match="412"), book._tx() as conn:
        conn.execute("INSERT INTO controls VALUES ('x', '1', '', '')")
        other.reserve(ask("1"), CAPS)
    assert ledger(storage).committed_micro() == 200
    assert ledger(storage).get_control("x") is None


def test_a_lost_settlement_keeps_the_full_reservation(storage: Storage) -> None:
    book = ledger(storage)
    book.reserve(ask("1"), CAPS)
    storage.fail_write = 503
    with pytest.raises(GatewayUnavailableError):
        book.settle("1", 10, NOW, "ok")
    storage.fail_write = 0
    assert ledger(storage).committed_micro() == 200


def test_threads_of_one_instance_wait_for_each_other(storage: Storage) -> None:
    book = ledger(storage)
    done: list[str] = []

    def one(n: int) -> None:
        try:
            book.reserve(ask(str(n), 100, f"u{n}"), CAPS)
            done.append("ok")
        except BudgetExceededError:
            done.append("limit")

    threads = [threading.Thread(target=one, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert (done.count("ok"), done.count("limit")) == (5, 3)  # the daily limit is 500
    assert book.committed_micro() == 500


def test_only_cloud_storage_gets_the_token() -> None:
    with pytest.raises(ValueError):
        GcsLedger(NAME, base_url="https://storage.example.com")
    for wrong in ("ledger.sqlite3", "gs://bucket", "gs://B/x", "gs://bucket/a?b"):
        with pytest.raises(ValueError):
            GcsLedger(wrong)
