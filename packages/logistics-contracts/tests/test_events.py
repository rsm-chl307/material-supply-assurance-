"""Synthetic and documented public field shapes; no raw source rows are committed."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from domain_contracts.base import Quantity, Unit
from domain_contracts.logistics import ShipmentLine
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from domain_contracts.receiving import GoodsReceipt, ReceiptLine
from logistics_contracts.events import (
    EventSubject,
    EventTimeType,
    LogisticsEvent,
    NormalizedEventType,
    SubjectScope,
    validate_event_batch,
)
from logistics_contracts.schema_export import render_schemas

T0 = datetime(2026, 12, 1, 8, tzinfo=UTC)


def provenance(*fields: str) -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by="contract-tests",
        generator_version="1",
        recorded_at=T0,
        field_lineage=tuple(
            FieldLineage(field=f, data_origin=DataOrigin.SYNTHETIC) for f in fields
        ),
    )


def vessel_event(**overrides: object) -> LogisticsEvent:
    base: dict[str, object] = {
        "provider_id": "TWPORT",
        "dataset_id": "8157",
        "source_record_id": "VISA-001",
        "source_event_code": "SIGNAL_DT",
        "normalized_type": NormalizedEventType.PORT_SIGNAL,
        "time_type": EventTimeType.ACT,
        "subject": EventSubject(scope=SubjectScope.VESSEL_CALL, vessel_call_id="VISA-001"),
        "raw_time": "2026/12/01 下午 04:00",
        "location": "TWKHH",
        "provenance": provenance("raw_time"),
    }
    base.update(overrides)
    return LogisticsEvent.model_validate(base)


def test_documented_twport_shape_keeps_naive_source_time() -> None:
    event = vessel_event()
    assert event.event_at is None
    assert event.time_basis is None
    assert event.raw_time.endswith("下午 04:00")
    assert event.subject.vessel_imo is None  # allowed: IMO absent in some public rows


def test_public_source_shape_carries_traceable_provenance() -> None:
    source = Provenance(
        data_origin=DataOrigin.REAL_OBSERVED,
        source_reference="https://data.gov.tw/dataset/8157",
        retrieved_at=T0,
        recorded_at=T0,
        field_lineage=(
            FieldLineage(
                field="raw_time",
                data_origin=DataOrigin.REAL_OBSERVED,
                source_reference="TWPort 8157 SIGNAL_DT",
            ),
        ),
    )
    event = vessel_event(provenance=source)
    assert event.provenance.data_origin is DataOrigin.REAL_OBSERVED
    assert event.provenance.lineage_for("raw_time") is not None


def test_mpb_reported_entry_is_distinct_from_berth() -> None:
    event = vessel_event(
        provider_id="MPB",
        dataset_id="99641",
        source_event_code="actual_entry",
        normalized_type=NormalizedEventType.PORT_ENTRY_REPORTED,
        raw_time="115/12/01 1600",
    )
    assert event.normalized_type is NormalizedEventType.PORT_ENTRY_REPORTED


def test_normalized_time_requires_basis_and_lineage() -> None:
    with pytest.raises(ValidationError, match="event_at and time_basis"):
        vessel_event(event_at=T0)
    with pytest.raises(ValidationError, match="event_at needs field lineage"):
        vessel_event(event_at=T0, time_basis="documented provider UTC+08")
    event = vessel_event(
        event_at=T0,
        time_basis="documented provider UTC+08",
        provenance=provenance("raw_time", "event_at"),
    )
    assert event.event_at == T0


def test_missing_source_identity_and_raw_time_rejected() -> None:
    with pytest.raises(ValidationError):
        vessel_event(source_record_id="")
    with pytest.raises(ValidationError):
        vessel_event(raw_time="")
    with pytest.raises(ValidationError, match="raw_time needs field lineage"):
        vessel_event(provenance=provenance())
    with pytest.raises(ValidationError):
        vessel_event(schema_version="0.2.0")


def test_public_vessel_event_cannot_claim_shipment() -> None:
    with pytest.raises(ValidationError, match="cannot assert a shipment link"):
        EventSubject(
            scope=SubjectScope.VESSEL_CALL,
            vessel_call_id="VISA-001",
            shipment_id="S1",
        )


def test_port_event_on_shipment_needs_document_reference() -> None:
    subject = EventSubject(scope=SubjectScope.SHIPMENT, shipment_id="S1")
    with pytest.raises(ValidationError, match="document-backed vessel link"):
        vessel_event(subject=subject)
    linked = EventSubject(
        scope=SubjectScope.SHIPMENT,
        shipment_id="S1",
        vessel_call_id="VISA-001",
        vessel_link_reference="BL-001",
    )
    assert vessel_event(subject=linked).subject.shipment_id == "S1"


def test_facility_labels_are_not_vessel_events() -> None:
    with pytest.raises(ValidationError, match="facility receipt"):
        vessel_event(normalized_type=NormalizedEventType.GOODS_RECEIPT)
    subject = EventSubject(
        scope=SubjectScope.SHIPMENT_LINE, shipment_id="S1", shipment_line_id="L1"
    )
    event = vessel_event(
        subject=subject,
        normalized_type=NormalizedEventType.GOODS_RECEIPT,
        source_event_code="goods_receipt",
        time_type=EventTimeType.ACT,
    )
    assert event.subject.shipment_line_id == "L1"


def test_idempotency_key_stable_across_correction_but_revision_distinct() -> None:
    first = vessel_event()
    corrected = vessel_event(raw_time="2026/12/01 下午 04:30", revision=2)
    assert first.idempotency_key == corrected.idempotency_key
    validate_event_batch([first, corrected])
    with pytest.raises(ValueError, match="duplicate event revision"):
        validate_event_batch([first, first])
    with pytest.raises(ValueError, match="duplicate event revision"):
        validate_event_batch([first, vessel_event(raw_time="2026/12/01 下午 04:30")])


def test_idempotency_identity_separates_source_and_time_type() -> None:
    event = vessel_event()
    assert event.idempotency_key != vessel_event(source_record_id="VISA-002").idempotency_key
    assert event.idempotency_key != vessel_event(time_type=EventTimeType.EST).idempotency_key
    assert event.idempotency_key != vessel_event(provider_id="MPB").idempotency_key


def test_split_lines_and_partial_receipt_preserve_domain_identifiers() -> None:
    prov = provenance()
    line_a = ShipmentLine(
        shipment_line_id="L1",
        shipment_id="S1",
        po_line_id="PO-L1",
        shipped=Quantity(value=10, unit=Unit.PIECE),
        provenance=prov,
    )
    line_b = ShipmentLine(
        shipment_line_id="L2",
        shipment_id="S2",
        po_line_id="PO-L1",
        shipped=Quantity(value=10, unit=Unit.PIECE),
        provenance=prov,
    )
    receipt = GoodsReceipt(
        receipt_id="R1",
        plant_id="TW1",
        received_at=T0,
        provenance=provenance("received_at"),
    )
    partial = ReceiptLine(
        receipt_line_id="RL1",
        receipt_id=receipt.receipt_id,
        shipment_line_id=line_a.shipment_line_id,
        received=Quantity(value=4, unit=Unit.PIECE),
        provenance=prov,
    )
    subjects = [
        EventSubject(
            scope=SubjectScope.SHIPMENT_LINE,
            shipment_id=line.shipment_id,
            shipment_line_id=line.shipment_line_id,
        )
        for line in (line_a, line_b)
    ]
    assert subjects[0].shipment_line_id == partial.shipment_line_id
    assert subjects[1].shipment_line_id != partial.shipment_line_id


def test_schema_export_is_deterministic_and_committed() -> None:
    from pathlib import Path

    expected = render_schemas()
    schema_dir = Path(__file__).resolve().parents[1] / "schemas"
    actual = {path.name: path.read_text(encoding="utf-8") for path in schema_dir.glob("*.json")}
    assert expected == actual


def test_revision_can_arrive_in_separate_batch() -> None:
    event = vessel_event(revision=2, provenance=provenance("raw_time"))
    validate_event_batch([event])
    assert event.revision == 2


def test_pydantic_record_round_trip() -> None:
    event = vessel_event(
        event_at=T0 + timedelta(hours=8),
        time_basis="documented local time",
        provenance=provenance("raw_time", "event_at"),
    )
    restored = LogisticsEvent.model_validate_json(event.model_dump_json())
    assert restored == event
