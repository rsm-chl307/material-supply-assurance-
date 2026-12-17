"""Transactional, documented milestone intake into backend-owned formal storage."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from domain_contracts.logistics import Shipment, ShipmentLine
from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import ActorKind
from logistics_contracts.events import LogisticsEvent
from msa_backend.milestones import IntakeResult, import_milestones
from msa_backend.spec_authority import AuthorityError, Principal, _audit, _synthetic_only_in_dev


@dataclass(frozen=True, slots=True)
class TrustedMilestoneContext:
    """Server-owned shipment/line/document indexes, never supplied by an HTTP client."""

    shipments: Mapping[str, Shipment]
    shipment_lines: Mapping[str, ShipmentLine]
    verified_evidence: Mapping[str, str]


def persist_milestones(
    conn: Connection[Any],
    rows: Sequence[Mapping[str, str]],
    *,
    context: TrustedMilestoneContext,
    principal: Principal,
    data_origin: DataOrigin,
    received_at: datetime,
    generated_by: str | None = None,
    generator_version: str | None = None,
) -> IntakeResult:
    """Validate and append accepted revisions; keep issues for rejected rows.

    A transaction-scoped advisory lock serializes batches so duplicate and revision checks
    read committed history. This modest-throughput manual intake prioritizes correctness.
    """

    if principal.kind is not ActorKind.HUMAN or "LOGISTICS_EDITOR" not in principal.roles:
        raise AuthorityError("formal milestone intake requires a logistics editor human")
    if len(rows) > 1000:
        raise AuthorityError("milestone batch exceeds 1000 rows")
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise AuthorityError("received_at must be timezone-aware")
    with conn.transaction():
        _synthetic_only_in_dev(conn, data_origin)
        conn.execute("SELECT pg_advisory_xact_lock(545156619017343334)")
        shipment_ids = list({row.get("shipment_id", "") for row in rows} - {""})
        prior_rows = (
            conn.execute(
                "SELECT payload FROM core.milestone_event WHERE shipment_id = ANY(%s) "
                "ORDER BY idempotency_key, revision",
                (shipment_ids,),
            ).fetchall()
            if shipment_ids
            else []
        )
        prior = tuple(LogisticsEvent.model_validate(row[0]) for row in prior_rows)
        result = import_milestones(
            rows,
            shipments=context.shipments,
            shipment_lines=context.shipment_lines,
            verified_evidence=context.verified_evidence,
            data_origin=data_origin,
            received_at=received_at,
            generated_by=generated_by,
            generator_version=generator_version,
            previous_events=prior,
        )
        for event in result.candidates:
            conn.execute(
                """INSERT INTO core.milestone_event
                   (idempotency_key,revision,shipment_id,shipment_line_id,payload,
                    data_origin,received_at,accepted_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    event.idempotency_key,
                    event.revision,
                    event.subject.shipment_id,
                    event.subject.shipment_line_id,
                    Jsonb(event.model_dump(mode="json")),
                    data_origin.value,
                    received_at,
                    principal.actor_id,
                ),
            )
            _audit(
                conn,
                at=received_at,
                principal=principal,
                action="ACCEPT_MILESTONE",
                entity_type="milestone_event",
                entity_id=f"{event.idempotency_key}:{event.revision}",
                origin=data_origin,
                after=event.model_dump(mode="json"),
            )
        return result
