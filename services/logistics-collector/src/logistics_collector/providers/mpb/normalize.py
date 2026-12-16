"""Map parsed MPB 99641 calls to vessel-scoped shared events."""

from __future__ import annotations

from datetime import datetime

from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from logistics_collector.normalization import NormalizationIssue, NormalizationResult
from logistics_collector.providers.mpb.model import MpbPortCall
from logistics_contracts.events import (
    EventSubject,
    EventTimeType,
    LogisticsEvent,
    NormalizedEventType,
    SubjectScope,
)

SOURCE_URL = "https://data.gov.tw/dataset/99641"


def normalize_call(
    call: MpbPortCall, *, retrieved_at: datetime, recorded_at: datetime
) -> NormalizationResult:
    """Emit source-reported entry/exit, retaining raw dates and times.

    The reader's parsed datetimes are used to reject malformed values, but are not exported
    as authoritative instants because the published timestamp basis is not established here.
    """

    record_id = f"{call.source_file}:{call.row_number}"
    issues = [
        NormalizationIssue(record_id, issue.code.value, issue.detail) for issue in call.issues
    ]
    subject = EventSubject(
        scope=SubjectScope.VESSEL_CALL,
        vessel_call_id=record_id,
        vessel_imo=call.imo if call.imo_valid else None,
    )
    events: list[LogisticsEvent] = []
    for prefix, event_type in (
        ("arrival", NormalizedEventType.PORT_ENTRY_REPORTED),
        ("departure", NormalizedEventType.PORT_EXIT_REPORTED),
    ):
        source_time = getattr(call, prefix)
        date_raw = call.raw_value(f"{prefix}_date")
        time_raw = call.raw_value(f"{prefix}_time")
        if source_time is None or date_raw is None or time_raw is None:
            issues.append(NormalizationIssue(record_id, "EVENT_NOT_EMITTED", prefix))
            continue
        raw_time = f"{date_raw.strip()} {time_raw.strip()}"
        source_field = f"{prefix}_date+{prefix}_time"
        provenance = Provenance(
            data_origin=DataOrigin.REAL_OBSERVED,
            source_reference=f"{SOURCE_URL}#{record_id}",
            retrieved_at=retrieved_at,
            recorded_at=recorded_at,
            field_lineage=(
                FieldLineage(
                    field="raw_time",
                    data_origin=DataOrigin.REAL_OBSERVED,
                    source_reference=f"{SOURCE_URL}#{record_id}:{source_field}",
                ),
            ),
        )
        events.append(
            LogisticsEvent(
                provider_id="MPB",
                dataset_id="99641",
                source_record_id=record_id,
                source_event_code=source_field,
                normalized_type=event_type,
                time_type=EventTimeType.ACT,
                subject=subject,
                raw_time=raw_time,
                provenance=provenance,
            )
        )
    return NormalizationResult(tuple(events), tuple(issues))
