"""Ground-truth tables produced alongside the observed records.

Ground truth is the full simulated outcome, including events after ``as_of``. It is kept apart
from the observed (censored) records so that a model can be evaluated on what it could not see.
These tables are generator outputs for evaluation, **not** shared operational contracts: the
logistics-event contract is defined later in ``packages/logistics-contracts`` (P5).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from domain_contracts.base import EntityId, Unit
from domain_contracts.logistics import EtaStage, TransportMode


class ScenarioType(StrEnum):
    """The exception scenarios required by PROJECT_SCOPE.md §3.4."""

    SUPPLIER_DELAY = "SUPPLIER_DELAY"
    PARTIAL_SHIPMENT = "PARTIAL_SHIPMENT"
    SHIPMENT_DELAY = "SHIPMENT_DELAY"
    CUSTOMS_HOLD = "CUSTOMS_HOLD"
    PORT_DISRUPTION = "PORT_DISRUPTION"
    NONCONFORMANCE = "NONCONFORMANCE"
    PARTIAL_RECEIPT = "PARTIAL_RECEIPT"
    IQC_FAILURE_RETEST = "IQC_FAILURE_RETEST"
    QA_RELEASE_DELAY = "QA_RELEASE_DELAY"
    INVENTORY_SHORTAGE = "INVENTORY_SHORTAGE"


class _Truth(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    data_origin: Literal["SYNTHETIC"] = "SYNTHETIC"


class ScenarioLabel(_Truth):
    label_id: EntityId
    scenario: ScenarioType
    entity_type: str
    entity_id: str
    stage: EtaStage | None = None
    magnitude_days: Decimal | None = None
    magnitude_fraction: Decimal | None = None
    related_id: str | None = None
    effective_at: AwareDatetime


class StageTiming(_Truth):
    shipment_id: EntityId
    mode: TransportMode
    stage: EtaStage
    start: AwareDatetime
    end: AwareDatetime
    duration_days: Decimal


class ReceiptLineOutcome(_Truth):
    """Per receipt line: Physical Arrival and Available-to-Use labels (evaluated separately)."""

    receipt_line_id: EntityId
    shipment_line_id: EntityId
    po_line_id: EntityId
    plant_id: EntityId
    material_id: EntityId
    unit: Unit
    received_qty: Decimal
    physical_arrival_at: AwareDatetime
    iqc_attempts: int = Field(ge=1)
    accepted_qty: Decimal
    rejected_qty: Decimal
    available_at: AwareDatetime | None


class ShortageLabel(_Truth):
    plant_id: EntityId
    material_id: EntityId
    unit: Unit
    first_shortage_date: date
    max_shortfall: Decimal
    shortage_days: int
    injected: bool


class DisruptionWindow(_Truth):
    disruption_id: EntityId
    port: str
    start: AwareDatetime
    end: AwareDatetime


class ShipmentBooking(_Truth):
    """When a shipment became visible (booked). Lets consumers re-censor at an earlier cutoff."""

    shipment_id: EntityId
    po_id: EntityId
    booked_at: AwareDatetime
