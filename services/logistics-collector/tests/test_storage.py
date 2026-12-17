"""Collector storage tests: SQL rendering offline, local PostgreSQL opt-in."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from logistics_collector.storage import ingest_snapshot
from logistics_contracts.events import (
    EventSubject,
    EventTimeType,
    LogisticsEvent,
    NormalizedEventType,
    SubjectScope,
)

ROOT = Path(__file__).resolve().parents[1]
OWNER_URL = os.environ.get("MSA_MIGRATOR_DATABASE_URL")
COLLECTOR_URL = os.environ.get("MSA_COLLECTOR_DATABASE_URL")
NOW = datetime(2026, 12, 17, tzinfo=UTC)


def test_collector_migration_renders_offline() -> None:
    env = {key: value for key, value in os.environ.items() if key != "MSA_MIGRATOR_DATABASE_URL"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    for expected in (
        "CREATE TABLE logistics.snapshot",
        "CREATE TABLE logistics.event_revision",
        "CREATE VIEW logistics_api.vessel_event_latest",
        "logistics.alembic_version_collector",
        "REVOKE UPDATE, DELETE, TRUNCATE",
    ):
        assert expected in result.stdout


def _event(record_id: str, raw_time: str = "2026/12/17 上午 08:00:00") -> LogisticsEvent:
    return LogisticsEvent(
        provider_id="TEST",
        dataset_id="synthetic-snapshot",
        source_record_id=record_id,
        source_event_code="ACT_PORT_DT",
        normalized_type=NormalizedEventType.PORT_BERTH,
        time_type=EventTimeType.ACT,
        subject=EventSubject(scope=SubjectScope.VESSEL_CALL, vessel_call_id=record_id),
        raw_time=raw_time,
        provenance=Provenance(
            data_origin=DataOrigin.SYNTHETIC,
            generated_by="test_storage",
            generator_version="1",
            recorded_at=NOW,
            field_lineage=(FieldLineage(field="raw_time", data_origin=DataOrigin.SYNTHETIC),),
        ),
    )


@pytest.mark.skipif(
    not COLLECTOR_URL, reason="MSA_COLLECTOR_DATABASE_URL not set (opt-in local DB)"
)
def test_cross_batch_idempotency_revision_and_source_version() -> None:
    import psycopg

    assert COLLECTOR_URL is not None
    record_id = "TEST-" + uuid.uuid4().hex
    payload = record_id.encode()
    first = _event(record_id)
    changed = _event(record_id, "2026/12/17 上午 08:30:00")
    with psycopg.connect(COLLECTOR_URL) as conn:
        try:
            conn.execute("SELECT 1")  # Start an outer transaction; writer uses savepoints.
            one = ingest_snapshot(
                conn,
                provider_id="TEST",
                dataset_id="synthetic-snapshot",
                source_payload=payload,
                observed_at=NOW,
                data_origin=DataOrigin.SYNTHETIC,
                events=(first,),
            )
            repeat = ingest_snapshot(
                conn,
                provider_id="TEST",
                dataset_id="synthetic-snapshot",
                source_payload=payload,
                observed_at=NOW,
                data_origin=DataOrigin.SYNTHETIC,
                events=(first,),
            )
            same = ingest_snapshot(
                conn,
                provider_id="TEST",
                dataset_id="synthetic-snapshot",
                source_payload=payload,
                observed_at=NOW + timedelta(minutes=1),
                data_origin=DataOrigin.SYNTHETIC,
                events=(first,),
            )
            revision = ingest_snapshot(
                conn,
                provider_id="TEST",
                dataset_id="synthetic-snapshot",
                source_payload=payload + b":corrected",
                observed_at=NOW + timedelta(minutes=2),
                data_origin=DataOrigin.SYNTHETIC,
                events=(changed,),
            )
            rows = conn.execute(
                """SELECT revision, event_json->>'raw_time' FROM logistics.event_revision
                   WHERE idempotency_key=%s ORDER BY revision""",
                (first.idempotency_key,),
            ).fetchall()
            assert one.new_revisions == 1
            assert repeat.repeated_observation and repeat.snapshot_id == one.snapshot_id
            assert same.new_revisions == 0
            assert revision.new_revisions == 1
            assert rows == [(1, first.raw_time), (2, changed.raw_time)]
        finally:
            conn.rollback()
    with psycopg.connect(COLLECTOR_URL) as check_conn:
        count = check_conn.execute(
            "SELECT count(*) FROM logistics.snapshot WHERE source_version=%s",
            (hashlib.sha256(payload).hexdigest(),),
        ).fetchone()
        assert count == (0,)


@pytest.mark.skipif(not OWNER_URL, reason="MSA_MIGRATOR_DATABASE_URL not set (opt-in local DB)")
def test_msa_dev_rejects_real_data_and_backend_writer_has_no_logistics_write() -> None:
    import psycopg

    assert OWNER_URL is not None
    with psycopg.connect(OWNER_URL) as conn:
        try:
            if conn.execute("SELECT current_database()").fetchone() == ("msa_dev",):
                with pytest.raises(ValueError, match="synthetic"):
                    ingest_snapshot(
                        conn,
                        provider_id="TEST",
                        dataset_id="synthetic-snapshot",
                        source_payload=b"real-data",
                        observed_at=NOW,
                        data_origin=DataOrigin.REAL_OBSERVED,
                        events=(),
                    )
            privileges = conn.execute(
                """SELECT has_table_privilege(
                             'msa_backend_rw', 'logistics.event_revision', 'INSERT'),
                          has_table_privilege(
                             'msa_backend_rw', 'logistics.event_revision', 'SELECT'),
                          has_table_privilege(
                             'msa_collector_rw', 'logistics.event_revision', 'INSERT'),
                          has_table_privilege(
                             'msa_collector_rw', 'logistics.event_revision', 'UPDATE'),
                          has_table_privilege(
                             'msa_backend_rw', 'logistics_api.vessel_event_latest', 'SELECT')"""
            ).fetchone()
            assert privileges == (False, False, True, False, True)
        finally:
            conn.rollback()
