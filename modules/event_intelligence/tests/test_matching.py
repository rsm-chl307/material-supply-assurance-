from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from domain_contracts.logistics import EtaStage
from domain_contracts.risk import RiskEventStatus

from event_intelligence.benchmark import load_cases
from event_intelligence.evaluation import LabelledCase, evaluate
from event_intelligence.matching import (
    EventCandidate,
    EventScope,
    MatchReason,
    ShipmentExposure,
    match_candidate,
)

NOW = datetime(2026, 12, 17, tzinfo=UTC)
FIXTURE = Path(__file__).parent / "fixtures" / "matching_cases.csv"


def event(scope: EventScope = EventScope.PORT, **changes: object) -> EventCandidate:
    values: dict[str, object] = dict(
        event_id="EV-1",
        evidence_reference="SYN-NOTICE-1",
        scope=scope,
        port="TWKHH",
        start=NOW,
        end=NOW + timedelta(hours=4),
        vessel_imo="1234567" if scope is EventScope.VESSEL else None,
    )
    values.update(changes)
    return EventCandidate(**values)  # type: ignore[arg-type]


def shipment(**changes: object) -> ShipmentExposure:
    values: dict[str, object] = dict(
        shipment_id="SHIP-1",
        port="TWKHH",
        stage=EtaStage.MAIN_CARRIAGE,
        start=NOW - timedelta(hours=1),
        end=NOW + timedelta(hours=5),
    )
    values.update(changes)
    return ShipmentExposure(**values)  # type: ignore[arg-type]


def test_port_match_is_candidate_only_and_keeps_evidence() -> None:
    matched = match_candidate(event(), shipment())
    assert matched.matched
    assert matched.reason is MatchReason.PORT_AND_WINDOW
    assert matched.status is RiskEventStatus.POTENTIAL
    assert matched.evidence_references == ("SYN-NOTICE-1",)


def test_vessel_match_requires_documented_link() -> None:
    notice = event(EventScope.VESSEL)
    assert match_candidate(notice, shipment(vessel_imo="1234567")).reason is (
        MatchReason.UNVERIFIED_VESSEL_LINK
    )
    linked = match_candidate(notice, shipment(vessel_imo="1234567", vessel_link_reference="DOC-1"))
    assert linked.matched
    assert linked.evidence_references == ("SYN-NOTICE-1", "DOC-1")
    assert not match_candidate(
        notice, shipment(vessel_imo="7654321", vessel_link_reference="DOC-1")
    ).matched


def test_window_boundary_and_stage_limit() -> None:
    assert match_candidate(event(), shipment(start=NOW + timedelta(hours=4))).reason is (
        MatchReason.WINDOW_MISMATCH
    )
    assert match_candidate(event(), shipment(stage=EtaStage.IMPORT_CUSTOMS)).reason is (
        MatchReason.STAGE_MISMATCH
    )


def test_invalid_extraction_proposal_fails_closed() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        event(start=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="end must be after"):
        event(end=NOW)
    with pytest.raises(ValueError, match="vessel_imo"):
        event(EventScope.VESSEL, vessel_imo=None)
    with pytest.raises(ValueError, match="UN/LOCODE"):
        shipment(port="KHH")


def test_fixed_synthetic_benchmark_reports_false_positives_and_negatives() -> None:
    cases = load_cases(FIXTURE)
    result = evaluate(cases)
    assert result.sample_size == 14
    assert (
        result.true_positive,
        result.false_positive,
        result.false_negative,
        result.true_negative,
    ) == (
        5,
        2,
        1,
        6,
    )
    assert result.precision == pytest.approx(5 / 7)
    assert result.recall == pytest.approx(5 / 6)
    assert all(pred.status is RiskEventStatus.POTENTIAL for pred in result.predictions)


def test_evaluation_rejects_repeated_cases_and_handles_no_positive_predictions() -> None:
    case = LabelledCase("only", event(), shipment(port="TWKEL"), False)
    result = evaluate((case,))
    assert result.precision is None
    assert result.recall is None
    with pytest.raises(ValueError, match="unique"):
        evaluate((case, case))
