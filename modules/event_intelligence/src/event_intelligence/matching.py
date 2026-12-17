"""P7-WP2 source-neutral, synthetic-only candidate shipment matching."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from re import fullmatch

from domain_contracts.logistics import EtaStage
from domain_contracts.risk import RiskEventStatus

RULE_VERSION = "event-match-0.1.0"


class EventScope(StrEnum):
    PORT = "PORT"
    VESSEL = "VESSEL"


class MatchReason(StrEnum):
    PORT_AND_WINDOW = "PORT_AND_WINDOW"
    DOCUMENTED_VESSEL_AND_WINDOW = "DOCUMENTED_VESSEL_AND_WINDOW"
    PORT_MISMATCH = "PORT_MISMATCH"
    STAGE_MISMATCH = "STAGE_MISMATCH"
    WINDOW_MISMATCH = "WINDOW_MISMATCH"
    UNVERIFIED_VESSEL_LINK = "UNVERIFIED_VESSEL_LINK"


def _validate_window(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must be timezone-aware")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("end must be timezone-aware")
    if end <= start:
        raise ValueError("end must be after start")


@dataclass(frozen=True, slots=True)
class EventCandidate:
    """Validated extraction proposal; fixture inputs do not imply a live source or LLM call."""

    event_id: str
    evidence_reference: str
    scope: EventScope
    port: str
    start: datetime
    end: datetime
    vessel_imo: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.scope, EventScope):
            raise ValueError("event scope is invalid")
        if (
            not self.event_id
            or not self.evidence_reference
            or not fullmatch(r"[A-Z]{2}[A-Z2-9]{3}", self.port)
        ):
            raise ValueError("event identity, evidence reference and UN/LOCODE port are required")
        _validate_window(self.start, self.end)
        if (self.scope is EventScope.VESSEL) != (self.vessel_imo is not None):
            raise ValueError("VESSEL scope needs vessel_imo; PORT scope must omit it")
        if self.vessel_imo is not None and not fullmatch(r"[0-9]{7}", self.vessel_imo):
            raise ValueError("vessel_imo must be seven digits")


@dataclass(frozen=True, slots=True)
class ShipmentExposure:
    """Server-trusted route/window input. A vessel link needs a document reference."""

    shipment_id: str
    port: str
    stage: EtaStage
    start: datetime
    end: datetime
    vessel_imo: str | None = None
    vessel_link_reference: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.stage, EtaStage):
            raise ValueError("shipment stage is invalid")
        if not self.shipment_id or not fullmatch(r"[A-Z]{2}[A-Z2-9]{3}", self.port):
            raise ValueError("shipment identity and UN/LOCODE port are required")
        _validate_window(self.start, self.end)
        if self.vessel_link_reference and not self.vessel_imo:
            raise ValueError("vessel link reference needs vessel_imo")
        if self.vessel_imo is not None and not fullmatch(r"[0-9]{7}", self.vessel_imo):
            raise ValueError("vessel_imo must be seven digits")


@dataclass(frozen=True, slots=True)
class MatchCandidate:
    event_id: str
    shipment_id: str
    matched: bool
    reason: MatchReason
    status: RiskEventStatus
    evidence_references: tuple[str, ...]
    rule_version: str = RULE_VERSION


def match_candidate(event: EventCandidate, shipment: ShipmentExposure) -> MatchCandidate:
    """Flag a possible exposure; never confirm delay or modify ETA."""

    if event.port != shipment.port:
        reason = MatchReason.PORT_MISMATCH
    elif shipment.stage is not EtaStage.MAIN_CARRIAGE:
        reason = MatchReason.STAGE_MISMATCH
    elif event.start >= shipment.end or shipment.start >= event.end:
        reason = MatchReason.WINDOW_MISMATCH
    elif event.scope is EventScope.VESSEL and (
        event.vessel_imo != shipment.vessel_imo or not shipment.vessel_link_reference
    ):
        reason = MatchReason.UNVERIFIED_VESSEL_LINK
    elif event.scope is EventScope.VESSEL:
        reason = MatchReason.DOCUMENTED_VESSEL_AND_WINDOW
    else:
        reason = MatchReason.PORT_AND_WINDOW
    matched = reason in (MatchReason.PORT_AND_WINDOW, MatchReason.DOCUMENTED_VESSEL_AND_WINDOW)
    references: tuple[str, ...] = (event.evidence_reference,)
    if matched and event.scope is EventScope.VESSEL:
        assert shipment.vessel_link_reference is not None
        references += (shipment.vessel_link_reference,)
    return MatchCandidate(
        event_id=event.event_id,
        shipment_id=shipment.shipment_id,
        matched=matched,
        reason=reason,
        status=RiskEventStatus.POTENTIAL,
        evidence_references=references,
    )
