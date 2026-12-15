"""Shared fixtures. Tests are offline: no real database unless explicitly opted in."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from msa_backend.factory import create_app
from msa_backend.probes import ProbeResult
from msa_backend.settings import Settings

# Captured before the autouse fixture clears the environment; used only by the opt-in
# ``localdb`` test. Never printed.
LOCAL_DATABASE_URL = os.environ.get("MSA_DATABASE_URL") or None

SECRET_PASSWORD = "s3cr3t-Pa55word"
FAKE_DB_URL = f"postgresql://msa_app:{SECRET_PASSWORD}@db.invalid:5432/msa_dev"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate every test from the developer's MSA_* environment."""
    for name in list(os.environ):
        if name.upper().startswith("MSA_"):
            monkeypatch.delenv(name)
    yield


def fixed_probe(reachable: bool, detail: str | None = None) -> Callable[[str, float], ProbeResult]:
    calls: list[tuple[str, float]] = []

    def probe(url: str, timeout_s: float) -> ProbeResult:
        calls.append((url, timeout_s))
        return ProbeResult(reachable=reachable, detail=detail)

    probe.calls = calls  # type: ignore[attr-defined]
    return probe


def make_client(settings: Settings | None = None, **kwargs: object) -> TestClient:
    app = create_app(settings or Settings(), **kwargs)  # type: ignore[arg-type]
    return TestClient(app, raise_server_exceptions=False)
