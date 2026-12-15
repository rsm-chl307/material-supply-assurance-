"""ETA prediction records (PROJECT_SCOPE.md §6.3-§6.5)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import EntityId, Record
from domain_contracts.logistics import EtaStage
from domain_contracts.provenance import DataOrigin


class PredictionTarget(StrEnum):
    """Evaluated separately; Available-to-Use is the primary business KPI."""

    PHYSICAL_ARRIVAL = "PHYSICAL_ARRIVAL"
    AVAILABLE_TO_USE = "AVAILABLE_TO_USE"


class PredictionAvailability(StrEnum):
    """Whether a numeric value can be emitted. ``UNKNOWN`` = no defensible basis, no numbers."""

    AVAILABLE = "AVAILABLE"
    UNKNOWN = "UNKNOWN"


class BorrowingLevel(StrEnum):
    """Hierarchical data borrowing level that produced the estimate (§6.3)."""

    SUPPLIER_ROUTE = "SUPPLIER_ROUTE"
    ROUTE_MODE = "ROUTE_MODE"
    SIMILAR_ROUTE = "SIMILAR_ROUTE"
    PROXY_OR_SYNTHETIC = "PROXY_OR_SYNTHETIC"


class EtaPrediction(Record):
    """One versioned prediction for a PO line (pre-shipment) or a shipment line.

    ``evidence_origin`` states the evidence behind the estimate: a SYNTHETIC-based estimate is a
    scenario simulation, not a real-world forecast claim.
    """

    prediction_id: EntityId
    target: PredictionTarget
    po_line_id: EntityId | None = None
    shipment_line_id: EntityId | None = None
    predicted_at: AwareDatetime
    availability: PredictionAvailability
    unknown_reason: str | None = Field(default=None, min_length=1)
    p50: AwareDatetime | None = None
    p80: AwareDatetime | None = None
    p90: AwareDatetime | None = None
    required_date: date | None = None
    prob_by_required_date: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_origin: DataOrigin
    borrowing_levels: dict[EtaStage, BorrowingLevel] = Field(default_factory=dict)
    completed_stages: tuple[EtaStage, ...] = ()
    model_version: str = Field(min_length=1)
    config_version: str = Field(min_length=1)
    input_version: str = Field(min_length=1)
    random_seed: int | None = None
    simulation_count: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if (self.po_line_id is None) == (self.shipment_line_id is None):
            raise ValueError("exactly one of po_line_id or shipment_line_id is required")
        quantiles = (self.p50, self.p80, self.p90)
        if self.availability is PredictionAvailability.UNKNOWN:
            if any(q is not None for q in quantiles) or self.prob_by_required_date is not None:
                raise ValueError("UNKNOWN prediction must not carry numeric outputs")
            if self.unknown_reason is None:
                raise ValueError("UNKNOWN prediction needs unknown_reason")
            return self
        if self.unknown_reason is not None:
            raise ValueError("unknown_reason is only valid for UNKNOWN predictions")
        if self.p50 is None or self.p80 is None or self.p90 is None:
            raise ValueError("AVAILABLE prediction needs p50, p80 and p90")
        if not self.p50 <= self.p80 <= self.p90:
            raise ValueError("quantiles must satisfy p50 <= p80 <= p90")
        if (self.required_date is None) != (self.prob_by_required_date is None):
            raise ValueError("required_date and prob_by_required_date go together")
        if self.random_seed is None or self.simulation_count is None:
            raise ValueError("AVAILABLE prediction needs random_seed and simulation_count")
        return self
