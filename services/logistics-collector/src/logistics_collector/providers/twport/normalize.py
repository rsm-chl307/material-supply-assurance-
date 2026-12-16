"""Turn a TWPort XML snapshot into source-preserving vessel events."""

from __future__ import annotations

import re
from datetime import datetime

from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from logistics_collector.normalization import NormalizationIssue, NormalizationResult
from logistics_collector.providers.mpb.reader import imo_check_digit_ok
from logistics_collector.providers.twport.reader import TwportRow
from logistics_contracts.events import (
    EventSubject,
    EventTimeType,
    LogisticsEvent,
    NormalizedEventType,
    SubjectScope,
)

SOURCE_URLS = {
    5: "https://data.gov.tw/dataset/8157",
    6: "https://data.gov.tw/dataset/16826",
    7: "https://data.gov.tw/dataset/16826",
}
PORT_LOCODES = {"KHH": "TWKHH"}
TIME_FIELDS = (
    ("SIGNAL_DT", NormalizedEventType.PORT_SIGNAL, EventTimeType.ACT),
    ("ETA_DT", NormalizedEventType.PORT_BERTH, EventTimeType.EST),
    ("ETD_DT", NormalizedEventType.PORT_EXIT_REPORTED, EventTimeType.EST),
    ("ACT_PORT_DT", NormalizedEventType.PORT_BERTH, EventTimeType.ACT),
    ("LEAVE_DT", NormalizedEventType.PORT_EXIT_REPORTED, EventTimeType.ACT),
)
_TIME_PATTERN = re.compile(
    r"^(\d{4})/(\d{1,2})/(\d{1,2})\s+(上午|下午)\s+"
    r"(\d{1,2}):(\d{2})(?::(\d{2}))?$"
)


def valid_source_time(value: str) -> bool:
    """Check calendar and clock syntax without asserting a timezone."""

    match = _TIME_PATTERN.fullmatch(value)
    if match is None:
        return False
    year, month, day = (int(match[i]) for i in (1, 2, 3))
    hour, minute = int(match[5]), int(match[6])
    second = int(match[7] or "0")
    if not 1 <= hour <= 12:
        return False
    hour24 = hour % 12 + (12 if match[4] == "下午" else 0)
    try:
        datetime(year, month, day, hour24, minute, second)
    except ValueError:
        return False
    return True


def normalize_row(
    row: TwportRow, *, feed_type: int, retrieved_at: datetime, recorded_at: datetime
) -> NormalizationResult:
    if feed_type not in SOURCE_URLS:
        raise ValueError("unsupported TWPort feed type")
    source_url = SOURCE_URLS[feed_type]
    visa = (row.get("VISA_NO") or "").strip()
    if not visa:
        return NormalizationResult(
            (), (NormalizationIssue(str(row.number), "MISSING_VISA_NO", ""),)
        )
    port = (row.get("PORT") or "").strip()
    location = PORT_LOCODES.get(port)
    issues: list[NormalizationIssue] = []
    if location is None:
        issues.append(NormalizationIssue(visa, "UNMAPPED_PORT", port))
    imo = (row.get("IMO") or "").strip()
    if imo and not imo_check_digit_ok(imo):
        issues.append(NormalizationIssue(visa, "INVALID_IMO", imo))
        imo = ""
    subject = EventSubject(
        scope=SubjectScope.VESSEL_CALL, vessel_call_id=visa, vessel_imo=imo or None
    )
    events: list[LogisticsEvent] = []
    for name, normalized_type, time_type in TIME_FIELDS:
        raw = (row.get(name) or "").strip()
        if not raw:
            continue
        if not valid_source_time(raw):
            issues.append(NormalizationIssue(visa, "MALFORMED_SOURCE_TIME", name))
            continue
        provenance = Provenance(
            data_origin=DataOrigin.REAL_OBSERVED,
            source_reference=f"{source_url}#feed={feed_type},visa={visa}",
            retrieved_at=retrieved_at,
            recorded_at=recorded_at,
            field_lineage=(
                FieldLineage(
                    field="raw_time",
                    data_origin=DataOrigin.REAL_OBSERVED,
                    source_reference=f"{source_url}#feed={feed_type},visa={visa},field={name}",
                ),
            ),
        )
        events.append(
            LogisticsEvent(
                provider_id="TWPORT",
                dataset_id=f"type{feed_type}",
                source_record_id=visa,
                source_event_code=name,
                normalized_type=normalized_type,
                time_type=time_type,
                subject=subject,
                raw_time=raw,
                location=location,
                provenance=provenance,
            )
        )
    return NormalizationResult(tuple(events), tuple(issues))
