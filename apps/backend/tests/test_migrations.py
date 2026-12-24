"""Migrations (ADR-026).

Offline tests render the SQL without a database and run everywhere (CI included).
Integration tests run only when the local database variables are set (opt-in, reported as
skipped otherwise); every write happens in a transaction that is rolled back.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _render() -> str:
    env = {k: v for k, v in os.environ.items() if k != "MSA_MIGRATOR_DATABASE_URL"}
    out = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout


def test_offline_sql_renders_expected_objects() -> None:
    sql = _render()
    for needle in (
        "CREATE TABLE audit.event",
        "CREATE TRIGGER event_no_update",
        "CREATE TRIGGER event_no_truncate",
        "CREATE FUNCTION audit.verify_chain()",
        "CREATE TABLE retrieval.chunk",
        "public.vector(1024)",
        "USING hnsw",
        "REVOKE INSERT, UPDATE, DELETE ON core.alembic_version_backend",
        "core.alembic_version_backend",
        "CREATE TABLE work.spec_requirement_draft",
        "CREATE TABLE core.spec_requirement",
        "CREATE TABLE core.compliance_verdict",
        "GRANT INSERT (requirement_id, payload, data_origin, unresolved_rows, created_by)",
        "CREATE TABLE core.milestone_event",
        "CREATE TABLE core.material_setting_version",
        "CREATE TRIGGER material_setting_version_no_change",
    ):
        assert needle in sql, needle


def test_revisions_are_hand_written_sql_only() -> None:
    for f in (ROOT / "migrations" / "versions").glob("*.py"):
        text = f.read_text()
        assert "op.execute(" in text, f.name
        assert "autogenerate" not in text and "sa.Column" not in text, f.name


def test_bootstrap_sets_no_password_and_revokes_public_create() -> None:
    text = (ROOT / "db" / "bootstrap.sql").read_text()
    assert "PASSWORD" not in text.upper().replace("PASSWORDS ARE NEVER SET", "")
    assert "REVOKE CREATE ON SCHEMA public FROM PUBLIC" in text


# ---------------------------------------------------------------- opt-in integration
APP_URL = os.environ.get("MSA_DATABASE_URL")
OWNER_URL = os.environ.get("MSA_MIGRATOR_DATABASE_URL")
needs_db = pytest.mark.skipif(
    not (APP_URL and OWNER_URL),
    reason="MSA_DATABASE_URL / MSA_MIGRATOR_DATABASE_URL not set (opt-in local DB test)",
)


@pytest.fixture
def app_conn() -> Iterator[object]:
    import psycopg

    assert APP_URL
    with psycopg.connect(APP_URL, connect_timeout=3) as conn:
        yield conn
        conn.rollback()


@pytest.fixture
def owner_conn() -> Iterator[object]:
    import psycopg

    assert OWNER_URL
    with psycopg.connect(OWNER_URL, connect_timeout=3) as conn:
        yield conn
        conn.rollback()


INSERT_EVENT = """
INSERT INTO audit.event (occurred_at, actor_kind, actor_id, action, entity_type, entity_id,
                         after, reason, annotations, data_origin)
VALUES (now(), 'HUMAN', 'demo-operator', 'TRANSITION', 'spec_requirement', %s,
        '{"status": "APPROVED"}', 'test', '{"note": "four-eyes disabled (demo profile, ADR-021)"}',
        'SYNTHETIC')
RETURNING seq, prev_hash, hash
"""


@needs_db
def test_database_is_at_head(owner_conn: object) -> None:
    import psycopg

    assert isinstance(owner_conn, psycopg.Connection)
    row = owner_conn.execute("SELECT version_num FROM core.alembic_version_backend").fetchone()
    heads = sorted(p.name.split("_")[0] for p in (ROOT / "migrations/versions").glob("0*.py"))
    assert row is not None and row[0] == heads[-1]


@needs_db
def test_audit_hash_chain_links_and_verifies(app_conn: object) -> None:
    import psycopg

    assert isinstance(app_conn, psycopg.Connection)
    a = app_conn.execute(INSERT_EVENT, ("REQ-T1",)).fetchone()
    b = app_conn.execute(INSERT_EVENT, ("REQ-T2",)).fetchone()
    assert a is not None and b is not None
    assert b[0] == a[0] + 1 and b[1] == a[2]
    assert app_conn.execute("SELECT audit.verify_chain()").fetchone() == (None,)


@needs_db
def test_backend_role_cannot_update_or_delete_audit(app_conn: object) -> None:
    import psycopg

    assert isinstance(app_conn, psycopg.Connection)
    app_conn.execute(INSERT_EVENT, ("REQ-T3",))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_conn.execute("UPDATE audit.event SET reason = 'x' WHERE entity_id = 'REQ-T3'")


@needs_db
def test_owner_is_blocked_by_trigger_and_tampering_is_detected(owner_conn: object) -> None:
    import psycopg

    assert isinstance(owner_conn, psycopg.Connection)
    seq = owner_conn.execute(INSERT_EVENT, ("REQ-T4",)).fetchone()
    owner_conn.execute(INSERT_EVENT, ("REQ-T5",))
    assert seq is not None
    with pytest.raises(psycopg.errors.InsufficientPrivilege), owner_conn.transaction():
        owner_conn.execute("DELETE FROM audit.event WHERE entity_id = 'REQ-T4'")
    # A privileged actor who disables the trigger can change a row, but the chain shows it.
    owner_conn.execute("ALTER TABLE audit.event DISABLE TRIGGER event_no_update")
    owner_conn.execute("UPDATE audit.event SET reason = 'tampered' WHERE entity_id = 'REQ-T4'")
    broken = owner_conn.execute("SELECT audit.verify_chain()").fetchone()
    assert broken is not None and broken[0] is not None and broken[0] <= seq[0]


@needs_db
def test_backend_role_cannot_write_retrieval_or_public(app_conn: object) -> None:
    import psycopg

    assert isinstance(app_conn, psycopg.Connection)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), app_conn.transaction():
        app_conn.execute(
            "INSERT INTO retrieval.embedding_model VALUES "
            "('m', 'local', 'x', 'r', 3, true, '{}', now())"
        )
    with pytest.raises(psycopg.errors.InsufficientPrivilege), app_conn.transaction():
        app_conn.execute("CREATE TABLE public.should_fail (x int)")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), app_conn.transaction():
        app_conn.execute("UPDATE core.alembic_version_backend SET version_num = 'x'")


@needs_db
def test_retrieval_vector_roundtrip_and_cosine_search(owner_conn: object) -> None:
    import psycopg

    assert isinstance(owner_conn, psycopg.Connection)
    owner_conn.execute(
        "INSERT INTO retrieval.document VALUES ('D:1', 'D', 'SPEC', 'pdf', %s, 'test', "
        "'SOLAR_GLASS', 'S', '1', 'SYNTHETIC', 'p', now())",
        ("0" * 64,),
    )
    for i, txt in enumerate(["glass thickness 3.2 mm", "transmittance 91.5 %"]):
        owner_conn.execute(
            "INSERT INTO retrieval.chunk (chunk_id, document_key, kind, ordinal, text, "
            "text_sha256) VALUES (%s, 'D:1', 'table_row', %s, %s, %s)",
            (f"C{i}", i, txt, "0" * 64),
        )
    owner_conn.execute(
        "INSERT INTO retrieval.embedding_model VALUES "
        "('bge-m3@test', 'local', 'BAAI/bge-m3', 'test', 1024, true, '{}', now())"
    )
    for i in range(2):
        vec = "[" + ",".join("1" if j == i else "0" for j in range(1024)) + "]"
        owner_conn.execute(
            "INSERT INTO retrieval.emb_bge_m3_v1 VALUES (%s, 'bge-m3@test', %s::vector, now())",
            (f"C{i}", vec),
        )
    q = "[" + ",".join("1" if j == 1 else "0" for j in range(1024)) + "]"
    top = owner_conn.execute(
        "SELECT chunk_id FROM retrieval.emb_bge_m3_v1 WHERE model_key = 'bge-m3@test' "
        "ORDER BY embedding <=> %s::vector LIMIT 1",
        (q,),
    ).fetchone()
    assert top == ("C1",)
    hits = owner_conn.execute(
        "SELECT chunk_id FROM retrieval.chunk WHERE document_key = 'D:1' "
        "AND lexical @@ plainto_tsquery('simple', 'thickness')"
    ).fetchall()
    assert hits == [("C0",)]
