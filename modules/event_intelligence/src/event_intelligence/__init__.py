"""Offline, deterministic event evidence assessment and candidate matching."""

from event_intelligence.evaluation import LabelledCase, MatchEvaluation, evaluate
from event_intelligence.matching import (
    EventCandidate,
    EventScope,
    MatchCandidate,
    MatchReason,
    ShipmentExposure,
    match_candidate,
)
from event_intelligence.scoring import (
    EventAssessment,
    Evidence,
    EvidenceScore,
    assess_event,
)

__all__ = [
    "EventAssessment",
    "EventCandidate",
    "EventScope",
    "Evidence",
    "EvidenceScore",
    "LabelledCase",
    "MatchCandidate",
    "MatchEvaluation",
    "MatchReason",
    "ShipmentExposure",
    "assess_event",
    "evaluate",
    "match_candidate",
]
