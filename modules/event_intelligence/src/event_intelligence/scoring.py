"""P7-WP1 candidate assessment. Scores are heuristics, never probabilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from typing import Literal

from domain_contracts.risk import RiskEventStatus

Signal = Literal[-1, 0, 1]
RULE_VERSION = "event-evidence-0.1.0"
MAX_AGE = timedelta(days=30)  # Provisional synthetic fixture horizon, not source policy.


@dataclass(frozen=True)
class Evidence:
    """One identified claim; source_id denotes an assumed independent publisher."""

    reference: str
    source_id: str
    observed_at: datetime
    authority: float
    event_relevance: float
    impact_relevance: float
    event_signal: Signal
    impact_signal: Signal

    def __post_init__(self) -> None:
        if not self.reference or not self.source_id:
            raise ValueError("evidence reference and source_id are required")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        for name in ("authority", "event_relevance", "impact_relevance"):
            value = getattr(self, name)
            if not isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be finite and within [0, 1]")
        if self.event_signal not in (-1, 0, 1) or self.impact_signal not in (-1, 0, 1):
            raise ValueError("signals must be -1, 0 or 1")


@dataclass(frozen=True)
class EvidenceScore:
    """Dimension values and combined heuristic score, all within [0, 1]."""

    authority: float
    recency: float
    corroboration: float
    relevance: float
    contradiction_ratio: float
    value: float
    supporting_sources: int
    contradicting_sources: int


@dataclass(frozen=True)
class EventAssessment:
    event: EvidenceScore
    impact: EvidenceScore
    status: RiskEventStatus
    evidence_references: tuple[str, ...]
    rule_version: str = RULE_VERSION


def _recency(observed_at: datetime, as_of: datetime) -> float:
    age = as_of - observed_at
    if age < timedelta(0):
        raise ValueError("evidence cannot be observed after as_of")
    return max(0.0, 1.0 - age / MAX_AGE)


def _score(
    evidence: tuple[Evidence, ...], as_of: datetime, dimension: Literal["event", "impact"]
) -> EvidenceScore:
    # Repeated claims from one publisher count once per direction. A publisher
    # that both supports and contradicts remains visible on both sides.
    support: dict[str, tuple[float, float, float]] = {}
    contradiction: dict[str, float] = {}
    for item in evidence:
        recency = _recency(item.observed_at, as_of)
        signal = item.event_signal if dimension == "event" else item.impact_signal
        relevance = item.event_relevance if dimension == "event" else item.impact_relevance
        strength = item.authority * recency * relevance
        if signal == 1:
            candidate = (item.authority, recency, relevance)
            existing = support.get(item.source_id)
            if existing is None or (strength, candidate) > (
                existing[0] * existing[1] * existing[2],
                existing,
            ):
                support[item.source_id] = candidate
        elif signal == -1:
            contradiction[item.source_id] = max(contradiction.get(item.source_id, 0.0), strength)

    if not support:
        return EvidenceScore(
            0.0, 0.0, 0.0, 0.0, 1.0 if contradiction else 0.0, 0.0, 0, len(contradiction)
        )

    count = len(support)
    authority = sum(row[0] for row in support.values()) / count
    recency = sum(row[1] for row in support.values()) / count
    relevance = sum(row[2] for row in support.values()) / count
    corroboration = min(1.0, (count - 1) / 2)
    support_strength = sum(a * r * v for a, r, v in support.values())
    contradiction_strength = sum(contradiction.values())
    contradiction_ratio = (
        contradiction_strength / (support_strength + contradiction_strength)
        if support_strength + contradiction_strength > 0
        else 0.0
    )
    base = 0.30 * authority + 0.25 * recency + 0.25 * corroboration + 0.20 * relevance
    # Zero-strength supporting claims never produce a positive result.
    value = base * (1 - contradiction_ratio) if support_strength > 0 else 0.0
    return EvidenceScore(
        authority,
        recency,
        corroboration,
        relevance,
        contradiction_ratio,
        value,
        count,
        len(contradiction),
    )


def assess_event(evidence: tuple[Evidence, ...], *, as_of: datetime) -> EventAssessment:
    """Score a synthetic candidate without confirming it or writing business state."""

    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    if not evidence:
        raise ValueError("at least one evidence item is required")
    references = [item.reference for item in evidence]
    if len(references) != len(set(references)):
        raise ValueError("duplicate evidence reference")
    return EventAssessment(
        event=_score(evidence, as_of, "event"),
        impact=_score(evidence, as_of, "impact"),
        status=RiskEventStatus.POTENTIAL,
        evidence_references=tuple(sorted(references)),
    )
