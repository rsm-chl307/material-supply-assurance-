from datetime import UTC, datetime, timedelta

import pytest
from domain_contracts.risk import RiskEventStatus

from event_intelligence import Evidence, assess_event

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def claim(source: str, *, reference: str | None = None, **changes: object) -> Evidence:
    values: dict[str, object] = dict(
        reference=reference or source,
        source_id=source,
        observed_at=NOW,
        authority=1.0,
        event_relevance=1.0,
        impact_relevance=1.0,
        event_signal=1,
        impact_signal=0,
    )
    values.update(changes)
    return Evidence(**values)  # type: ignore[arg-type]


def test_event_and_impact_are_separate_and_candidate_only() -> None:
    result = assess_event((claim("agency"),), as_of=NOW)
    assert result.event.value > 0
    assert result.impact.value == 0
    assert result.status is RiskEventStatus.POTENTIAL
    assert result.event.supporting_sources == 1


def test_independent_corroboration_and_duplicate_publisher() -> None:
    one = assess_event((claim("a"),), as_of=NOW)
    duplicate = assess_event((claim("a"), claim("a", reference="a2")), as_of=NOW)
    two = assess_event((claim("a"), claim("b")), as_of=NOW)
    assert duplicate.event == one.event
    assert two.event.corroboration > one.event.corroboration
    assert two.event.value > one.event.value


def test_contradiction_reduces_score_and_is_order_independent() -> None:
    support = claim("a")
    opposing = claim("b", event_signal=-1, impact_signal=-1)
    baseline = assess_event((support,), as_of=NOW)
    both = assess_event((support, opposing), as_of=NOW)
    reversed_result = assess_event((opposing, support), as_of=NOW)
    assert both == reversed_result
    assert both.event.value < baseline.event.value
    assert both.event.contradicting_sources == 1


def test_stale_and_zero_strength_evidence_cannot_raise_score() -> None:
    fresh = assess_event((claim("a"),), as_of=NOW)
    stale = assess_event((claim("a", observed_at=NOW - timedelta(days=31)),), as_of=NOW)
    zero = assess_event((claim("a", authority=0.0),), as_of=NOW)
    assert fresh.event.value > 0
    assert stale.event.value == 0
    assert zero.event.value == 0


def test_impact_can_be_supported_without_event_confirmation() -> None:
    result = assess_event((claim("a", event_signal=0, impact_signal=1),), as_of=NOW)
    assert result.event.value == 0
    assert result.impact.value > 0
    assert result.status is RiskEventStatus.POTENTIAL


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -0.1, 1.1])
def test_invalid_dimension_rejected(bad: float) -> None:
    with pytest.raises(ValueError, match="authority"):
        claim("a", authority=bad)


def test_invalid_times_and_duplicate_references_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        claim("a", observed_at=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="timezone-aware"):
        assess_event((claim("a"),), as_of=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="after as_of"):
        assess_event((claim("a", observed_at=NOW + timedelta(seconds=1)),), as_of=NOW)
    with pytest.raises(ValueError, match="duplicate evidence"):
        assess_event((claim("a"), claim("b", reference="a")), as_of=NOW)
