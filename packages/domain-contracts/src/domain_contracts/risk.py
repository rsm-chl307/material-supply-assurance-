"""Risk events and action recommendations (PROJECT_SCOPE.md §8, §9).

Evidence scoring and matching are defined later (P7); this module fixes only the record shape
and the authority boundaries.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import ContractModel, EntityId, Record
from domain_contracts.logistics import EtaStage


class RiskEventStatus(StrEnum):
    """Weak evidence → POTENTIAL; a POTENTIAL event must not change an authoritative ETA."""

    POTENTIAL = "POTENTIAL"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class RiskEvent(Record):
    risk_event_id: EntityId
    title: str = Field(min_length=1)
    status: RiskEventStatus
    detected_at: AwareDatetime
    evidence_references: tuple[str, ...] = Field(min_length=1)
    affected_shipment_ids: tuple[EntityId, ...] = ()
    affected_stages: tuple[EtaStage, ...] = ()


class ActionType(StrEnum):
    SUPPLIER_FOLLOW_UP = "SUPPLIER_FOLLOW_UP"
    EXPEDITE = "EXPEDITE"
    CHANGE_RECEIVING_PRIORITY = "CHANGE_RECEIVING_PRIORITY"
    CHANGE_IQC_PRIORITY = "CHANGE_IQC_PRIORITY"
    ASSESS_ALTERNATE_SOURCE = "ASSESS_ALTERNATE_SOURCE"


COMMERCIAL_ACTIONS: frozenset[ActionType] = frozenset(
    {ActionType.EXPEDITE, ActionType.ASSESS_ALTERNATE_SOURCE}
)


class RecommendationStatus(StrEnum):
    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class RecommendationTarget(ContractModel):
    """What a recommendation is about (traceability, P8-WP1)."""

    plant_id: EntityId
    material_id: EntityId
    supplier_id: EntityId | None = None
    po_line_id: EntityId | None = None
    shipment_line_id: EntityId | None = None
    receipt_line_id: EntityId | None = None


class ActionRecommendation(Record):
    """Advisory only. The product never executes procurement or supplier changes itself.

    ``evidence_ids`` reference the records the rule used (e.g. ShortageForecast.forecast_id,
    EtaPrediction.prediction_id); ``rule_id`` / ``rule_version`` identify the deterministic rule.
    """

    recommendation_id: EntityId
    action_type: ActionType
    status: RecommendationStatus
    rationale: str = Field(min_length=1)
    risk_event_id: EntityId | None = None
    target: RecommendationTarget | None = None
    priority: int | None = Field(default=None, ge=1)  # 1 = most urgent
    rule_id: str | None = Field(default=None, min_length=1)
    rule_version: str | None = Field(default=None, min_length=1)
    evidence_ids: tuple[EntityId, ...] = ()
    created_at: AwareDatetime | None = None
    requires_human_approval: bool
    decided_by: str | None = Field(default=None, min_length=1)
    decided_at: AwareDatetime | None = None
    decision_reason: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _check_authority(self) -> Self:
        if self.action_type in COMMERCIAL_ACTIONS and not self.requires_human_approval:
            raise ValueError(f"{self.action_type} is a commercial action and needs human approval")
        decided = self.status in {RecommendationStatus.APPROVED, RecommendationStatus.REJECTED}
        has_decision = self.decided_by is not None and self.decided_at is not None
        if decided and not has_decision:
            raise ValueError(f"{self.status} recommendation needs decided_by and decided_at")
        if not decided and (self.decided_by is not None or self.decided_at is not None):
            raise ValueError("decision fields are only valid for APPROVED or REJECTED")
        if self.status is RecommendationStatus.REJECTED and self.decision_reason is None:
            raise ValueError("REJECTED recommendation needs decision_reason")
        return self
