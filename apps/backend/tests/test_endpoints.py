from __future__ import annotations

import json
import logging
import time

import pytest

from conftest import FAKE_DB_URL, SECRET_PASSWORD, fixed_probe, make_client
from domain_contracts import SCHEMA_VERSION
from msa_backend import __version__
from msa_backend.settings import Environment, Settings


def test_health() -> None:
    r = make_client().get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert r.headers["X-Request-ID"]


def test_version() -> None:
    r = make_client(Settings(env=Environment.TEST)).get("/version")
    assert r.status_code == 200
    assert r.json() == {"name": "msa-backend", "version": __version__, "env": "test"}


def test_contracts_schema_version() -> None:
    r = make_client().get("/contracts/schema-version")
    assert r.status_code == 200
    assert r.json() == {"package": "msa-domain-contracts", "schema_version": SCHEMA_VERSION}


def test_ready_without_database() -> None:
    probe = fixed_probe(True)
    r = make_client(database_probe=probe).get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == {
        "configured": False,
        "reachable": None,
        "url": None,
        "detail": None,
    }
    assert body["checks"]["llm_kill_switch"] == {"active": True}
    assert probe.calls == []  # type: ignore[attr-defined]
    versions = body["versions"]
    assert versions["msa-backend"] == __version__
    assert set(versions) == {"msa-backend", "msa-domain-contracts", "fastapi", "pydantic"}
    assert "not-installed" not in versions.values()


def test_ready_with_reachable_database_masks_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", FAKE_DB_URL)
    probe = fixed_probe(True)
    r = make_client(database_probe=probe).get("/ready")
    assert r.status_code == 200
    db = r.json()["checks"]["database"]
    assert db["configured"] is True
    assert db["reachable"] is True
    assert db["url"] == "postgresql://msa_app:***@db.invalid:5432/msa_dev"
    assert SECRET_PASSWORD not in r.text
    assert probe.calls == [(FAKE_DB_URL, 2.0)]  # type: ignore[attr-defined]


def test_ready_with_unreachable_database_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", FAKE_DB_URL)
    r = make_client(database_probe=fixed_probe(False, "OperationalError")).get("/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["reachable"] is False
    assert body["checks"]["database"]["detail"] == "OperationalError"
    assert SECRET_PASSWORD not in r.text


def test_ready_real_probe_unreachable_is_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real psycopg probe against a closed local port: refused quickly, no real DB needed."""
    url = f"postgresql://msa_app:{SECRET_PASSWORD}@127.0.0.1:1/msa_dev"
    monkeypatch.setenv("MSA_DATABASE_URL", url)
    monkeypatch.setenv("MSA_DB_CONNECT_TIMEOUT_S", "1")
    client = make_client()
    started = time.monotonic()
    r = client.get("/ready")
    elapsed = time.monotonic() - started
    assert r.status_code == 503
    assert r.json()["checks"]["database"]["reachable"] is False
    assert SECRET_PASSWORD not in r.text
    assert elapsed < 5.0


def test_kill_switch_reported_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_LLM_KILL_SWITCH", "0")
    r = make_client().get("/ready")
    assert r.json()["checks"]["llm_kill_switch"] == {"active": False}


@pytest.mark.parametrize("raw", [None, "1", "on", "garbage", ""])
def test_require_live_llm_503_when_on(monkeypatch: pytest.MonkeyPatch, raw: str | None) -> None:
    if raw is not None:
        monkeypatch.setenv("MSA_LLM_KILL_SWITCH", raw)
    r = make_client().get("/live-llm/probe", headers={"X-Request-ID": "req-123"})
    assert r.status_code == 503
    assert r.json() == {
        "error": {
            "code": "llm_kill_switch_on",
            "message": "Live LLM features are disabled (kill switch)",
            "request_id": "req-123",
        }
    }
    assert r.headers["X-Request-ID"] == "req-123"


def test_require_live_llm_allows_when_explicitly_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_LLM_KILL_SWITCH", "off")
    r = make_client().get("/live-llm/probe")
    assert r.status_code == 200
    assert r.json()["live_llm"] == "enabled"


def test_deterministic_endpoints_work_with_kill_switch_on() -> None:
    client = make_client()
    for path in ("/health", "/version", "/contracts/schema-version", "/ready"):
        assert client.get(path).status_code == 200, path


def test_not_found_uses_error_shape() -> None:
    r = make_client().get("/nope")
    assert r.status_code == 404
    error = r.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == r.headers["X-Request-ID"]


def test_method_not_allowed_uses_error_shape() -> None:
    r = make_client().post("/health")
    assert r.status_code == 405
    assert r.json()["error"]["code"] == "method_not_allowed"


def test_unhandled_error_is_generic_500() -> None:
    from msa_backend.factory import create_app

    app = create_app(Settings())

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError(f"internal detail {SECRET_PASSWORD}")

    from fastapi.testclient import TestClient

    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert SECRET_PASSWORD not in r.text


def test_validation_error_shape_does_not_echo_input() -> None:
    from msa_backend.factory import create_app

    app = create_app(Settings())

    @app.get("/typed")
    def typed(n: int) -> dict[str, int]:
        return {"n": n}

    from fastapi.testclient import TestClient

    r = TestClient(app).get("/typed", params={"n": SECRET_PASSWORD})
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["query", "n"]
    assert SECRET_PASSWORD not in r.text


@pytest.mark.parametrize("bad", ["x" * 65, "bad id", "a;b"])
def test_invalid_request_id_is_replaced(bad: str) -> None:
    r = make_client().get("/health", headers={"X-Request-ID": bad})
    rid = r.headers["X-Request-ID"]
    assert rid != bad
    assert len(rid) == 32


def test_startup_and_access_logs_are_json_without_secret(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", FAKE_DB_URL)
    client = make_client(database_probe=fixed_probe(True))
    client.get("/ready", headers={"X-Request-ID": "log-test"})
    err = capsys.readouterr().err
    assert SECRET_PASSWORD not in err
    records = [json.loads(line) for line in err.splitlines() if line.startswith("{")]
    created = [r for r in records if r["message"] == "app created"]
    assert created and created[-1]["database"].endswith(":***@db.invalid:5432/msa_dev")
    access = [r for r in records if r["message"] == "request"]
    assert access[-1]["request_id"] == "log-test"
    assert access[-1]["path"] == "/ready"
    assert access[-1]["status"] == 200
    assert logging.getLogger("msa_backend").propagate is False


def test_app_module_builds_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    monkeypatch.setenv("MSA_ENV", "test")
    import msa_backend.app as app_module

    app_module = importlib.reload(app_module)
    assert app_module.app.state.settings.env is Environment.TEST
