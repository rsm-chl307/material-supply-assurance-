from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from logistics_collector.freshness import FreshnessStatus, assess_freshness

NOW = datetime(2026, 12, 17, tzinfo=UTC)


def test_missing_is_distinct_from_unknown_and_stale() -> None:
    missing = assess_freshness(None, now=NOW, max_age=None, threshold_reference=None)
    unknown = assess_freshness(
        NOW - timedelta(hours=1), now=NOW, max_age=None, threshold_reference=None
    )
    assert missing.status is FreshnessStatus.MISSING
    assert unknown.status is FreshnessStatus.UNKNOWN
    assert unknown.age == timedelta(hours=1)


def test_evidence_backed_threshold_classifies_boundary() -> None:
    reference = "source-metadata:2026-12-16"
    fresh = assess_freshness(
        NOW - timedelta(minutes=20),
        now=NOW,
        max_age=timedelta(minutes=20),
        threshold_reference=reference,
    )
    stale = assess_freshness(
        NOW - timedelta(minutes=21),
        now=NOW,
        max_age=timedelta(minutes=20),
        threshold_reference=reference,
    )
    assert fresh.status is FreshnessStatus.FRESH
    assert stale.status is FreshnessStatus.STALE
    assert stale.threshold_reference == reference


@pytest.mark.parametrize(
    ("latest", "max_age", "reference"),
    [
        (NOW, timedelta(0), "metadata"),
        (NOW, timedelta(minutes=10), None),
        (NOW, None, "metadata"),
        (NOW, timedelta(minutes=10), ""),
        (NOW + timedelta(seconds=1), None, None),
        (NOW.replace(tzinfo=None), None, None),
    ],
)
def test_invalid_inputs_fail_closed(
    latest: datetime, max_age: timedelta | None, reference: str | None
) -> None:
    with pytest.raises(ValueError):
        assess_freshness(latest, now=NOW, max_age=max_age, threshold_reference=reference)
