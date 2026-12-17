"""Document-backed milestone intake using synthetic business records only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain_contracts.base import Quantity, Unit
from domain_contracts.logistics import Shipment, ShipmentLine, ShipmentStatus, TransportMode
from domain_contracts.provenance import DataOrigin, Provenance
from logistics_contracts.events import LogisticsEvent
from msa_backend.milestones import IntakeResult, import_milestones, read_milestone_csv

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def _provenance() -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by="test_milestones",
        generator_version="1",
        recorded_at=NOW,
    )


def _shipment(shipment_id: str = "SHIP-1", mode: TransportMode = TransportMode.OCEAN) -> Shipment:
    return Shipment(
        shipment_id=shipment_id,
        supplier_id="SUP-1",
        destination_plant_id="PLANT-1",
        mode=mode,
        status=ShipmentStatus.BOOKED,
        provenance=_provenance(),
    )


def _line(line_id: str, shipment_id: str) -> ShipmentLine:
    return ShipmentLine(
        shipment_line_id=line_id,
        shipment_id=shipment_id,
        po_line_id="POL-1",
        shipped=Quantity(value=Decimal("5"), unit=Unit.PIECE),
        provenance=_provenance(),
    )


def _row(**changes: str) -> dict[str, str]:
    row = {
        "source_record_id": "DOC-1-EVENT-1",
        "shipment_id": "SHIP-1",
        "shipment_line_id": "LINE-1",
        "source_event_code": "CARRIER_PORT_BERTH",
        "normalized_type": "PORT_BERTH",
        "time_type": "ACT",
        "raw_time": "2026-12-17T08:00:00+08:00",
        "event_at": "2026-12-17T08:00:00+08:00",
        "vessel_call_id": "VISA-1",
        "vessel_imo": "",
        "vessel_link_reference": "DOC-1",
        "source_reference": "DOC-1",
    }
    row.update(changes)
    return row


def _intake(
    rows: list[dict[str, str]],
    *,
    previous_events: tuple[LogisticsEvent, ...] = (),
    received_at: datetime = NOW,
    shipments: dict[str, Shipment] | None = None,
    lines: dict[str, ShipmentLine] | None = None,
) -> IntakeResult:
    return import_milestones(
        rows,
        shipments=shipments or {"SHIP-1": _shipment()},
        shipment_lines=lines or {"LINE-1": _line("LINE-1", "SHIP-1")},
        verified_evidence={"DOC-1": "SHIP-1"},
        data_origin=DataOrigin.SYNTHETIC,
        received_at=received_at,
        generated_by="test_milestones",
        generator_version="1",
        previous_events=previous_events,
    )


def test_csv_and_manual_rows_produce_same_candidate() -> None:
    row = _row()
    csv_text = ",".join(row) + "\n" + ",".join(row.values()) + "\n"
    parsed = read_milestone_csv(csv_text)
    manual = _intake([row])
    imported = _intake(list(parsed))
    assert imported == manual
    assert len(imported.candidates) == 1
    event = imported.candidates[0]
    assert event.subject.shipment_line_id == "LINE-1"
    assert event.subject.vessel_link_reference == "DOC-1"
    assert event.provenance.data_origin is DataOrigin.SYNTHETIC
    assert event.event_at == datetime(2026, 12, 17, tzinfo=UTC)


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"shipment_id": "UNKNOWN"}, "UNKNOWN_SHIPMENT"),
        ({"shipment_line_id": "LINE-2"}, "INVALID_SHIPMENT_LINE"),
        ({"vessel_link_reference": "UNVERIFIED"}, "UNVERIFIED_VESSEL_LINK"),
        ({"vessel_link_reference": ""}, "UNVERIFIED_VESSEL_LINK"),
        ({"source_reference": "UNVERIFIED"}, "UNVERIFIED_SOURCE"),
        ({"event_at": "2026-12-17T08:00:00"}, "INVALID_EVENT"),
        ({"event_at": "2026-12-17T09:00:00+08:00"}, "INVALID_EVENT"),
        ({"normalized_type": "UNKNOWN"}, "INVALID_EVENT"),
        ({"source_record_id": ""}, "INVALID_FIELDS"),
    ],
)
def test_invalid_rows_are_rejected(changes: dict[str, str], code: str) -> None:
    result = _intake([_row(**changes)])
    assert not result.candidates
    assert [issue.code for issue in result.issues] == [code]


def test_split_lines_must_belong_to_claimed_shipment() -> None:
    result = _intake(
        [_row()],
        shipments={"SHIP-1": _shipment(), "SHIP-2": _shipment("SHIP-2")},
        lines={"LINE-1": _line("LINE-1", "SHIP-2")},
    )
    assert not result.candidates
    assert result.issues[0].code == "INVALID_SHIPMENT_LINE"


def test_vessel_link_on_non_ocean_shipment_is_rejected() -> None:
    result = _intake([_row()], shipments={"SHIP-1": _shipment(mode=TransportMode.AIR)})
    assert not result.candidates
    assert result.issues[0].code == "UNVERIFIED_VESSEL_LINK"


def test_evidence_cannot_be_reused_for_another_shipment() -> None:
    result = _intake(
        [_row(shipment_id="SHIP-2", shipment_line_id="", vessel_call_id="")],
        shipments={"SHIP-2": _shipment("SHIP-2")},
    )
    assert not result.candidates
    assert result.issues[0].code == "UNVERIFIED_SOURCE"


def test_duplicate_correction_and_stale_revision() -> None:
    first = _intake([_row()]).candidates[0]
    duplicate = _intake([_row()], previous_events=(first,))
    assert not duplicate.candidates
    assert duplicate.issues[0].code == "DUPLICATE_EVENT"
    correction = _intake(
        [_row(raw_time="2026-12-17T09:00:00+08:00", event_at="2026-12-17T09:00:00+08:00")],
        previous_events=(first,),
        received_at=NOW + timedelta(hours=1),
    )
    assert correction.candidates[0].revision == 2
    stale = _intake(
        [_row(raw_time="2026-12-17T10:00:00+08:00", event_at="2026-12-17T10:00:00+08:00")],
        previous_events=correction.candidates,
        received_at=NOW,
    )
    assert not stale.candidates
    assert stale.issues[0].code == "STALE_REVISION"


def test_out_of_order_actual_event_is_retained_with_issue() -> None:
    first = _intake([_row()]).candidates[0]
    late = _intake(
        [
            _row(
                source_record_id="DOC-1-EVENT-0",
                raw_time="2026-12-16T08:00:00+08:00",
                event_at="2026-12-16T08:00:00+08:00",
            )
        ],
        previous_events=(first,),
    )
    assert len(late.candidates) == 1
    assert late.issues[0].code == "OUT_OF_ORDER_OBSERVATION"


def test_csv_rejects_ambiguous_header_and_malformed_row() -> None:
    with pytest.raises(ValueError, match="header"):
        read_milestone_csv("source_record_id,source_record_id\nx,y\n")
    with pytest.raises(ValueError, match="row"):
        read_milestone_csv(",".join(_row()) + "\nonly-one-field\n")


def test_intake_requires_synthetic_generator_identity() -> None:
    with pytest.raises(ValueError, match="generator"):
        import_milestones(
            [_row()],
            shipments={"SHIP-1": _shipment()},
            shipment_lines={"LINE-1": _line("LINE-1", "SHIP-1")},
            verified_evidence={"DOC-1": "SHIP-1"},
            data_origin=DataOrigin.SYNTHETIC,
            received_at=NOW,
        )
