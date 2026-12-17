"""Collector-owned, synthetic-only local event writer with cross-run revisions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from domain_contracts.provenance import DataOrigin
from logistics_contracts.events import LogisticsEvent, SubjectScope


@dataclass(frozen=True, slots=True)
class IngestResult:
    snapshot_id: int
    new_revisions: int
    repeated_observation: bool


def _content_hash(event: LogisticsEvent) -> str:
    content = event.model_dump(mode="json", exclude={"revision", "provenance"})
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def ingest_snapshot(
    conn: Connection[Any],
    *,
    provider_id: str,
    dataset_id: str,
    source_payload: bytes,
    observed_at: datetime,
    data_origin: DataOrigin,
    events: tuple[LogisticsEvent, ...],
    issue_count: int = 0,
) -> IngestResult:
    """Append one observation and any changed event revisions in a transaction.

    `msa_dev` is a synthetic-only database. Public/real observations must use a separately
    approved database; this writer fails closed for them in `msa_dev`.
    """

    source_version = hashlib.sha256(source_payload).hexdigest()
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    if issue_count < 0:
        raise ValueError("issue_count cannot be negative")
    if not provider_id or not dataset_id:
        raise ValueError("provider_id and dataset_id are required")
    for event in events:
        if event.provider_id != provider_id or event.dataset_id != dataset_id:
            raise ValueError("event provider/dataset does not match snapshot")
        if event.subject.scope is not SubjectScope.VESSEL_CALL:
            raise ValueError("collector may store vessel events only")
        if event.provenance.data_origin is not data_origin:
            raise ValueError("one snapshot cannot mix evidence classes")
    with conn.transaction():
        database_row = conn.execute("SELECT current_database()").fetchone()
        assert database_row is not None
        if database_row[0] == "msa_dev" and data_origin is not DataOrigin.SYNTHETIC:
            raise ValueError("msa_dev accepts synthetic events only")
        row = conn.execute(
            """INSERT INTO logistics.snapshot
               (provider_id,dataset_id,source_version,observed_at,data_origin,event_count,issue_count)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (provider_id,dataset_id,observed_at,source_version) DO NOTHING
               RETURNING snapshot_id""",
            (
                provider_id,
                dataset_id,
                source_version,
                observed_at,
                data_origin.value,
                len(events),
                issue_count,
            ),
        ).fetchone()
        if row is None:
            existing = conn.execute(
                """SELECT snapshot_id FROM logistics.snapshot WHERE provider_id=%s
                   AND dataset_id=%s AND observed_at=%s AND source_version=%s""",
                (provider_id, dataset_id, observed_at, source_version),
            ).fetchone()
            assert existing is not None
            return IngestResult(existing[0], 0, True)
        snapshot_id = row[0]
        inserted = 0
        for event in events:
            key = event.idempotency_key
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))
            prior = conn.execute(
                """SELECT revision, content_hash, recorded_at FROM logistics.event_revision
                   WHERE idempotency_key=%s ORDER BY revision DESC LIMIT 1""",
                (key,),
            ).fetchone()
            content_hash = _content_hash(event)
            if prior is not None:
                if observed_at < prior[2]:
                    raise ValueError("stale snapshot cannot revise an event")
                if prior[1] == content_hash:
                    continue
            revision = prior[0] + 1 if prior is not None else 1
            stored = event.model_copy(update={"revision": revision})
            conn.execute(
                """INSERT INTO logistics.event_revision
                   (idempotency_key,revision,content_hash,snapshot_id,data_origin,recorded_at,event_json)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (
                    key,
                    revision,
                    content_hash,
                    snapshot_id,
                    data_origin.value,
                    observed_at,
                    Jsonb(stored.model_dump(mode="json")),
                ),
            )
            inserted += 1
        return IngestResult(snapshot_id, inserted, False)
