"""Optional: hits the real local PostgreSQL. Skipped unless MSA_DATABASE_URL is set."""

from __future__ import annotations

import pytest

from conftest import LOCAL_DATABASE_URL
from msa_backend.probes import postgres_probe

pytestmark = pytest.mark.localdb


@pytest.mark.skipif(LOCAL_DATABASE_URL is None, reason="MSA_DATABASE_URL not set (opt-in test)")
def test_local_database_reachable() -> None:
    assert LOCAL_DATABASE_URL is not None
    result = postgres_probe(LOCAL_DATABASE_URL, 2.0)
    assert result.reachable, result.detail
