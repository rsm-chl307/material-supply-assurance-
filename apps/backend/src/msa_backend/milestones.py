"""Offline candidate intake for documented supplier/forwarder milestones.

The caller supplies trusted shipment, line and evidence indexes. This module never writes
authoritative business state and never infers a shipment from a public vessel event.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from io import StringIO

from pydantic import ValidationError

from domain_contracts.logistics import Shipment, ShipmentLine, TransportMode
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from logistics_contracts.events import (
    EventSubject,
    EventTimeType,
    LogisticsEvent,
    NormalizedEventType,
    SubjectScope,
)

FIELDS = frozenset(
    {
        "source_record_id",
        "shipment_id",
        "shipment_line_id",
        "source_event_code",
        "normalized_type",
        "time_type",
        "raw_time",
        "event_at",
        "vessel_call_id",
        "vessel_imo",
        "vessel_link_reference",
        "source_reference",
    }
)
REQUIRED = frozenset(
    {
        "source_record_id",
        "shipment_id",
        "source_event_code",
        "normalized_type",
        "time_type",
        "raw_time",
        "event_at",
        "source_reference",
    }
)


@dataclass(frozen=True, slots=True)
class IntakeIssue:
    row_number: int
    code: str


@dataclass(frozen=True, slots=True)
class IntakeResult:
    candidates: tuple[LogisticsEvent, ...]
    issues: tuple[IntakeIssue, ...]


def read_milestone_csv(text: str) -> tuple[dict[str, str], ...]:
    """Read a caller-provided CSV; reject ambiguous or malformed columns."""

    reader = csv.DictReader(StringIO(text, newline=""))
    names = reader.fieldnames or []
    if len(names) != len(set(names)) or not set(names) >= REQUIRED or set(names) - FIELDS:
        raise ValueError("invalid milestone CSV header")
    rows: list[dict[str, str]] = []
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("malformed milestone CSV row")
        rows.append({key: value for key, value in row.items() if value is not None})
    return tuple(rows)


def _aware_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("event_at needs an explicit UTC offset")
    return parsed


def import_milestones(
    rows: Iterable[Mapping[str, str]],
    *,
    shipments: Mapping[str, Shipment],
    shipment_lines: Mapping[str, ShipmentLine],
    verified_evidence: Mapping[str, str],
    data_origin: DataOrigin,
    received_at: datetime,
    generated_by: str | None = None,
    generator_version: str | None = None,
    previous_events: Iterable[LogisticsEvent] = (),
) -> IntakeResult:
    """Validate manual/CSV rows against backend-owned indexes and return candidates.

    Late arriving ACT observations are reported but retained. Exact repeats are suppressed;
    corrections increment revision. No authoritative write or public source lookup occurs.
    """

    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise ValueError("received_at must be timezone-aware")
    if data_origin is DataOrigin.SYNTHETIC and (not generated_by or not generator_version):
        raise ValueError("synthetic intake needs generator identity and version")
    latest = {event.idempotency_key: event for event in previous_events}
    candidates: list[LogisticsEvent] = []
    issues: list[IntakeIssue] = []
    for number, source in enumerate(rows, start=1):
        row = {key: value.strip() for key, value in source.items()}
        if set(row) - FIELDS or any(not row.get(key) for key in REQUIRED):
            issues.append(IntakeIssue(number, "INVALID_FIELDS"))
            continue
        shipment = shipments.get(row["shipment_id"])
        if shipment is None:
            issues.append(IntakeIssue(number, "UNKNOWN_SHIPMENT"))
            continue
        line_id = row.get("shipment_line_id") or None
        if line_id is not None:
            line = shipment_lines.get(line_id)
            if line is None or line.shipment_id != shipment.shipment_id:
                issues.append(IntakeIssue(number, "INVALID_SHIPMENT_LINE"))
                continue
        source_reference = row["source_reference"]
        if verified_evidence.get(source_reference) != shipment.shipment_id:
            issues.append(IntakeIssue(number, "UNVERIFIED_SOURCE"))
            continue
        vessel_call_id = row.get("vessel_call_id") or None
        vessel_imo = row.get("vessel_imo") or None
        link_reference = row.get("vessel_link_reference") or None
        if (vessel_call_id or vessel_imo or link_reference) and (
            shipment.mode is not TransportMode.OCEAN
            or not (vessel_call_id or vessel_imo)
            or verified_evidence.get(link_reference or "") != shipment.shipment_id
        ):
            issues.append(IntakeIssue(number, "UNVERIFIED_VESSEL_LINK"))
            continue
        try:
            event_at = _aware_time(row["event_at"])
            if _aware_time(row["raw_time"]) != event_at:
                raise ValueError("event_at differs from documented raw_time")
            provenance = Provenance(
                data_origin=data_origin,
                source_reference=source_reference,
                generated_by=generated_by,
                generator_version=generator_version,
                recorded_at=received_at,
                field_lineage=(
                    FieldLineage(
                        field="raw_time",
                        data_origin=data_origin,
                        source_reference=source_reference,
                    ),
                    FieldLineage(
                        field="event_at",
                        data_origin=data_origin,
                        source_reference=source_reference,
                        note="Explicit offset supplied by the source record",
                    ),
                ),
            )
            event = LogisticsEvent(
                provider_id="MANUAL_MILESTONE",
                dataset_id="documented_milestones",
                source_record_id=row["source_record_id"],
                source_event_code=row["source_event_code"],
                normalized_type=NormalizedEventType(row["normalized_type"]),
                time_type=EventTimeType(row["time_type"]),
                subject=EventSubject(
                    scope=SubjectScope.SHIPMENT_LINE if line_id else SubjectScope.SHIPMENT,
                    shipment_id=shipment.shipment_id,
                    shipment_line_id=line_id,
                    vessel_call_id=vessel_call_id,
                    vessel_imo=vessel_imo,
                    vessel_link_reference=link_reference,
                ),
                raw_time=row["raw_time"],
                event_at=event_at,
                time_basis="SOURCE_EXPLICIT_OFFSET",
                provenance=provenance,
            )
        except (ValueError, ValidationError):
            issues.append(IntakeIssue(number, "INVALID_EVENT"))
            continue
        prior = latest.get(event.idempotency_key)
        if prior is not None:
            if received_at < prior.provenance.recorded_at:
                issues.append(IntakeIssue(number, "STALE_REVISION"))
                continue
            if prior.model_dump(exclude={"revision", "provenance"}) == event.model_dump(
                exclude={"revision", "provenance"}
            ):
                issues.append(IntakeIssue(number, "DUPLICATE_EVENT"))
                continue
            event = event.model_copy(update={"revision": prior.revision + 1})
        elif event.time_type is EventTimeType.ACT and any(
            past.subject.shipment_id == event.subject.shipment_id
            and past.time_type is EventTimeType.ACT
            and past.event_at is not None
            and past.event_at > event_at
            for past in latest.values()
        ):
            issues.append(IntakeIssue(number, "OUT_OF_ORDER_OBSERVATION"))
        latest[event.idempotency_key] = event
        candidates.append(event)
    return IntakeResult(tuple(candidates), tuple(issues))
