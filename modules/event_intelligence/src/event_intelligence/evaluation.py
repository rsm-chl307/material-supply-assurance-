"""Labelled synthetic matching evaluation; metrics are not commercial performance."""

from __future__ import annotations

from dataclasses import dataclass

from event_intelligence.matching import (
    EventCandidate,
    MatchCandidate,
    ShipmentExposure,
    match_candidate,
)


@dataclass(frozen=True, slots=True)
class LabelledCase:
    case_id: str
    event: EventCandidate
    shipment: ShipmentExposure
    expected_match: bool


@dataclass(frozen=True, slots=True)
class MatchEvaluation:
    sample_size: int
    true_positive: int
    false_positive: int
    false_negative: int
    true_negative: int
    precision: float | None
    recall: float | None
    predictions: tuple[MatchCandidate, ...]


def evaluate(cases: tuple[LabelledCase, ...]) -> MatchEvaluation:
    """Evaluate independent case labels; undefined denominators remain None."""

    if not cases or len({case.case_id for case in cases}) != len(cases):
        raise ValueError("nonempty cases with unique case_id are required")
    predictions = tuple(match_candidate(case.event, case.shipment) for case in cases)
    tp = sum(
        pred.matched and case.expected_match for pred, case in zip(predictions, cases, strict=True)
    )
    fp = sum(
        pred.matched and not case.expected_match
        for pred, case in zip(predictions, cases, strict=True)
    )
    fn = sum(
        not pred.matched and case.expected_match
        for pred, case in zip(predictions, cases, strict=True)
    )
    tn = sum(
        not pred.matched and not case.expected_match
        for pred, case in zip(predictions, cases, strict=True)
    )
    return MatchEvaluation(
        sample_size=len(cases),
        true_positive=tp,
        false_positive=fp,
        false_negative=fn,
        true_negative=tn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
        predictions=predictions,
    )
