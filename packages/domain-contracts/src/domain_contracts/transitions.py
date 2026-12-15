"""Allowed state transitions. Backend validation uses these before any authoritative change."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from domain_contracts.logistics import ShipmentStatus
from domain_contracts.master import SpecVersionStatus
from domain_contracts.risk import RecommendationStatus, RiskEventStatus
from domain_contracts.spec import RequirementStatus


class InvalidTransitionError(ValueError):
    def __init__(self, kind: str, current: StrEnum, target: StrEnum) -> None:
        super().__init__(f"invalid {kind} transition: {current} -> {target}")
        self.kind = kind
        self.current = current
        self.target = target


_S = ShipmentStatus
SHIPMENT_TRANSITIONS: Mapping[ShipmentStatus, frozenset[ShipmentStatus]] = {
    _S.PLANNED: frozenset({_S.BOOKED, _S.CANCELLED}),
    _S.BOOKED: frozenset({_S.DEPARTED_ORIGIN, _S.CANCELLED}),
    _S.DEPARTED_ORIGIN: frozenset({_S.ARRIVED_DISCHARGE_PORT}),
    _S.ARRIVED_DISCHARGE_PORT: frozenset({_S.IMPORT_CLEARED}),
    _S.IMPORT_CLEARED: frozenset({_S.DELIVERED}),
    _S.DELIVERED: frozenset(),
    _S.CANCELLED: frozenset(),
}

_R = RecommendationStatus
RECOMMENDATION_TRANSITIONS: Mapping[RecommendationStatus, frozenset[RecommendationStatus]] = {
    _R.DRAFT: frozenset({_R.PENDING_APPROVAL, _R.WITHDRAWN}),
    _R.PENDING_APPROVAL: frozenset({_R.APPROVED, _R.REJECTED, _R.WITHDRAWN}),
    _R.APPROVED: frozenset(),
    _R.REJECTED: frozenset(),
    _R.WITHDRAWN: frozenset(),
}

_V = SpecVersionStatus
SPEC_VERSION_TRANSITIONS: Mapping[SpecVersionStatus, frozenset[SpecVersionStatus]] = {
    _V.DRAFT: frozenset({_V.APPROVED}),
    _V.APPROVED: frozenset({_V.RETIRED}),
    _V.RETIRED: frozenset(),
}

_Q = RequirementStatus
REQUIREMENT_TRANSITIONS: Mapping[RequirementStatus, frozenset[RequirementStatus]] = {
    _Q.DRAFT: frozenset({_Q.REVIEWED, _Q.REJECTED}),
    _Q.REVIEWED: frozenset({_Q.APPROVED, _Q.DRAFT, _Q.REJECTED}),
    _Q.APPROVED: frozenset({_Q.RETIRED}),
    _Q.REJECTED: frozenset(),
    _Q.RETIRED: frozenset(),
}

_E = RiskEventStatus
RISK_EVENT_TRANSITIONS: Mapping[RiskEventStatus, frozenset[RiskEventStatus]] = {
    _E.POTENTIAL: frozenset({_E.CONFIRMED, _E.DISMISSED}),
    _E.CONFIRMED: frozenset({_E.DISMISSED}),
    _E.DISMISSED: frozenset(),
}


def check_transition[T: StrEnum](
    kind: str, table: Mapping[T, frozenset[T]], current: T, target: T
) -> None:
    """Raise ``InvalidTransitionError`` unless ``current -> target`` is allowed.

    A same-state "transition" is rejected too, so duplicate events are handled explicitly by the
    caller (idempotency) rather than silently accepted here.
    """
    if target not in table[current]:
        raise InvalidTransitionError(kind, current, target)
