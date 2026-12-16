"""Offline source-event normalization and in-memory revision handling."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from logistics_contracts.events import LogisticsEvent


@dataclass(frozen=True, slots=True)
class NormalizationIssue:
    source_record_id: str
    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class NormalizationResult:
    events: tuple[LogisticsEvent, ...]
    issues: tuple[NormalizationIssue, ...]


def deduplicate_snapshots(events: Iterable[LogisticsEvent]) -> tuple[LogisticsEvent, ...]:
    """Coalesce exact repeats and number changed values across supplied snapshots only.

    Persistent cross-run deduplication belongs to the future storage writer. Order is the
    observation order supplied by the caller, not an inferred event-time ordering.
    """

    latest: dict[str, LogisticsEvent] = {}
    output: list[LogisticsEvent] = []
    for event in events:
        key = event.idempotency_key
        previous = latest.get(key)
        if previous is None:
            normalized = event.model_copy(update={"revision": 1})
        elif previous.model_dump(exclude={"revision", "provenance"}) == event.model_dump(
            exclude={"revision", "provenance"}
        ):
            continue
        else:
            normalized = event.model_copy(update={"revision": previous.revision + 1})
        latest[key] = normalized
        output.append(normalized)
    return tuple(output)
