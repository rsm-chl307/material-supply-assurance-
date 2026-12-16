"""Offline adapter tests with invented vessel records only."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from defusedxml.common import EntitiesForbidden

from conftest import row, write_csv
from logistics_collector.normalization import deduplicate_snapshots
from logistics_collector.providers.mpb.normalize import normalize_call
from logistics_collector.providers.mpb.reader import read_mpb_file
from logistics_collector.providers.twport.normalize import normalize_row, valid_source_time
from logistics_collector.providers.twport.reader import parse_snapshot
from logistics_contracts.events import NormalizedEventType, SubjectScope, validate_event_batch

NOW = datetime(2026, 12, 16, tzinfo=UTC)


def _xml(**overrides: str) -> bytes:
    fields = {
        "PORT": "KHH",
        "VISA_NO": "VISA-TEST-1",
        "IMO": "",
        "ETA_DT": "2026/12/16 上午 08:00:00",
        "ACT_PORT_DT": "",
        "LEAVE_DT": "",
    }
    fields.update(overrides)
    tags = "".join(f"<{key}>{value}</{key}>" for key, value in fields.items())
    return (
        '<?xml version="1.0" encoding="BIG5"?>'
        f"<OPEN_DATA><SHIPS><SHIP>{tags}</SHIP></SHIPS></OPEN_DATA>"
    ).encode("cp950")


def test_twport_big5_snapshot_emits_raw_vessel_event() -> None:
    rows = parse_snapshot(_xml())
    result = normalize_row(rows[0], feed_type=5, retrieved_at=NOW, recorded_at=NOW)
    assert not result.issues
    assert len(result.events) == 1
    event = result.events[0]
    assert event.subject.scope is SubjectScope.VESSEL_CALL
    assert event.subject.shipment_id is None
    assert event.subject.vessel_imo is None
    assert event.source_record_id == "VISA-TEST-1"
    assert event.raw_time == "2026/12/16 上午 08:00:00"
    assert event.event_at is None  # source timezone is not documented
    assert event.location == "TWKHH"
    assert event.normalized_type is NormalizedEventType.PORT_BERTH
    assert event.provenance.retrieved_at == NOW


def test_twport_missing_visa_does_not_emit_and_reports_issue() -> None:
    result = normalize_row(
        parse_snapshot(_xml(VISA_NO=""))[0], feed_type=6, retrieved_at=NOW, recorded_at=NOW
    )
    assert not result.events
    assert result.issues[0].code == "MISSING_VISA_NO"


@pytest.mark.parametrize(
    "value",
    [
        "2026/02/30 上午 08:00:00",
        "2026/12/16 下午 13:00:00",
        "2026/12/16 上午 08:61:00",
        "not a time",
    ],
)
def test_twport_malformed_time_reported(value: str) -> None:
    assert not valid_source_time(value)
    result = normalize_row(
        parse_snapshot(_xml(ETA_DT=value))[0], feed_type=5, retrieved_at=NOW, recorded_at=NOW
    )
    assert not result.events
    assert result.issues[0].code == "MALFORMED_SOURCE_TIME"


def test_twport_snapshots_dedup_and_retain_correction() -> None:
    first = normalize_row(
        parse_snapshot(_xml())[0], feed_type=5, retrieved_at=NOW, recorded_at=NOW
    ).events[0]
    changed = normalize_row(
        parse_snapshot(_xml(ETA_DT="2026/12/16 上午 08:30:00"))[0],
        feed_type=5,
        retrieved_at=NOW,
        recorded_at=NOW,
    ).events[0]
    revisions = deduplicate_snapshots([first, first, changed, changed])
    assert [event.revision for event in revisions] == [1, 2]
    assert revisions[0].idempotency_key == revisions[1].idempotency_key
    validate_event_batch(list(revisions))


def test_twport_location_correction_is_new_revision() -> None:
    first = normalize_row(
        parse_snapshot(_xml(PORT="KHH"))[0], feed_type=5, retrieved_at=NOW, recorded_at=NOW
    ).events[0]
    corrected = normalize_row(
        parse_snapshot(_xml(PORT="UNKNOWN"))[0],
        feed_type=5,
        retrieved_at=NOW,
        recorded_at=NOW,
    ).events[0]
    revisions = deduplicate_snapshots([first, corrected])
    assert [event.revision for event in revisions] == [1, 2]


def test_twport_bad_imo_is_reported_without_losing_event() -> None:
    result = normalize_row(
        parse_snapshot(_xml(IMO="9074728"))[0], feed_type=5, retrieved_at=NOW, recorded_at=NOW
    )
    assert result.events[0].subject.vessel_imo is None
    assert result.issues[0].code == "INVALID_IMO"


def test_twport_unmapped_port_keeps_raw_identity() -> None:
    result = normalize_row(
        parse_snapshot(_xml(PORT="UNKNOWN"))[0], feed_type=5, retrieved_at=NOW, recorded_at=NOW
    )
    assert result.events[0].location is None
    assert result.issues[0].code == "UNMAPPED_PORT"


def test_twport_rejects_entity_expansion_and_bad_shape() -> None:
    with pytest.raises(EntitiesForbidden):
        parse_snapshot(
            b'<!DOCTYPE x [<!ENTITY e "test">]>'
            b"<OPEN_DATA><SHIPS><SHIP>&e;</SHIP></SHIPS></OPEN_DATA>"
        )
    with pytest.raises(ValueError, match="root"):
        parse_snapshot(b"<WRONG><SHIPS><SHIP/></SHIPS></WRONG>")
    with pytest.raises(ValueError, match="duplicate"):
        parse_snapshot(
            b"<OPEN_DATA><SHIPS><SHIP><PORT>KHH</PORT><PORT>KHH</PORT></SHIP></SHIPS></OPEN_DATA>"
        )


def test_mpb_reader_events_preserve_raw_and_reject_bad_time(tmp_path: Path) -> None:
    good = row(arr_date="20240110", arr_time="0830", dep_date="20240111", dep_time="1030")
    bad = row(call_sign="TEST2", arr_time="949", dep_date="", dep_time="")
    parsed = read_mpb_file(write_csv(tmp_path / "2024-01.csv", [good, bad]))
    first = normalize_call(parsed.calls[0], retrieved_at=NOW, recorded_at=NOW)
    assert len(first.events) == 2
    assert {event.normalized_type for event in first.events} == {
        NormalizedEventType.PORT_ENTRY_REPORTED,
        NormalizedEventType.PORT_EXIT_REPORTED,
    }
    assert first.events[0].raw_time == "20240110 0830"
    assert first.events[0].event_at is None
    assert first.events[0].subject.shipment_id is None
    second = normalize_call(parsed.calls[1], retrieved_at=NOW, recorded_at=NOW)
    assert not second.events
    assert {issue.code for issue in second.issues} >= {"UNPARSEABLE_TIME", "EVENT_NOT_EMITTED"}
