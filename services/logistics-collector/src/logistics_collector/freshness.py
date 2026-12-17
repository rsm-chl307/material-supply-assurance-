"""Deterministic source freshness with explicit, evidence-backed thresholds."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class FreshnessStatus(StrEnum):
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"
    FRESH = "FRESH"
    STALE = "STALE"


@dataclass(frozen=True, slots=True)
class FreshnessAssessment:
    status: FreshnessStatus
    latest_observed_at: datetime | None
    age: timedelta | None
    threshold: timedelta | None
    threshold_reference: str | None


def assess_freshness(
    latest_observed_at: datetime | None,
    *,
    now: datetime,
    max_age: timedelta | None,
    threshold_reference: str | None,
) -> FreshnessAssessment:
    """Classify a source observation only when its threshold has documented evidence."""

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if (max_age is None) != (threshold_reference is None):
        raise ValueError("threshold and its evidence reference must be supplied together")
    if threshold_reference is not None and not threshold_reference.strip():
        raise ValueError("threshold_reference cannot be empty")
    if max_age is not None and max_age <= timedelta(0):
        raise ValueError("max_age must be positive")
    if latest_observed_at is None:
        return FreshnessAssessment(
            FreshnessStatus.MISSING, None, None, max_age, threshold_reference
        )
    if latest_observed_at.tzinfo is None or latest_observed_at.utcoffset() is None:
        raise ValueError("latest_observed_at must be timezone-aware")
    age = now - latest_observed_at
    if age < timedelta(0):
        raise ValueError("latest observation cannot be in the future")
    if max_age is None:
        status = FreshnessStatus.UNKNOWN
    else:
        status = FreshnessStatus.FRESH if age <= max_age else FreshnessStatus.STALE
    return FreshnessAssessment(status, latest_observed_at, age, max_age, threshold_reference)
