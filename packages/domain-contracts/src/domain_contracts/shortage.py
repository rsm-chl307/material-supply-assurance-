"""Shortage-risk forecast per Plant x Material (PROJECT_SCOPE.md §7).

Produced by ``modules/shortage_risk``; consumed by Action Recommendation (P8) and the UI.

* ``shortage_probability`` is the primary, **conservative** value: open supply without a usable
  Available-to-Use ETA is not assumed to arrive.
* ``*_optimistic`` fields ASSUME that supply becomes available on its PO line required date
  (Owner decision 2026-12-15). The optimistic probability is never above the primary one.
* Risk bands are illustrative placeholders (§7), not calibrated thresholds.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import EntityId, NonNegativeDecimal, Record, Unit

BAND_NOTE = "illustrative placeholder bands (PROJECT_SCOPE.md §7); not calibrated thresholds"
OPTIMISTIC_NOTE = (
    "ASSUMPTION: supply without a usable ETA becomes available on its PO line required date "
    "(next day if overdue); lower bound of shortage risk, not a forecast"
)


class RiskBand(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


Probability = float


class ShortageForecast(Record):
    forecast_id: EntityId
    plant_id: EntityId
    material_id: EntityId
    unit: Unit | None
    as_of: AwareDatetime
    horizon_end: date
    demand_scenario: EntityId | None = None

    shortage_probability: Probability = Field(ge=0, le=1)
    expected_max_shortfall: float = Field(ge=0)
    expected_shortage_days: float = Field(ge=0)
    first_shortage_p50: date | None
    first_shortage_p10: date | None
    daily_probability: tuple[Probability, ...]
    risk_band: RiskBand

    shortage_probability_optimistic: Probability = Field(ge=0, le=1)
    expected_max_shortfall_optimistic: float = Field(ge=0)
    first_shortage_p50_optimistic: date | None
    risk_band_optimistic: RiskBand
    optimistic_assumption: str = OPTIMISTIC_NOTE
    band_note: str = BAND_NOTE

    is_critical_material: bool
    starting_available: NonNegativeDecimal
    horizon_demand: NonNegativeDecimal
    known_supply: NonNegativeDecimal
    unknown_supply_qty: NonNegativeDecimal
    unknown_supply_lines: int = Field(ge=0)

    simulations: int = Field(ge=1)
    random_seed: int
    model_version: str = Field(min_length=1)
    config_version: str = Field(min_length=1)
    input_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        start = self.as_of.date()
        if self.horizon_end <= start:
            raise ValueError("horizon_end must be after as_of")
        if len(self.daily_probability) != (self.horizon_end - start).days:
            raise ValueError("daily_probability needs one value per horizon day")
        if any(not 0 <= p <= 1 for p in self.daily_probability):
            raise ValueError("daily_probability values must be within [0, 1]")
        if self.shortage_probability_optimistic > self.shortage_probability + 1e-12:
            raise ValueError("optimistic probability cannot exceed the primary probability")
        for d in (
            self.first_shortage_p50,
            self.first_shortage_p10,
            self.first_shortage_p50_optimistic,
        ):
            if d is not None and not start < d <= self.horizon_end:
                raise ValueError("first-shortage dates must fall inside the horizon")
        if (self.first_shortage_p50 is None) != (self.shortage_probability == 0):
            raise ValueError("first_shortage_p50 is set exactly when shortage_probability > 0")
        if (self.first_shortage_p10 is None) != (self.first_shortage_p50 is None):
            raise ValueError("first_shortage_p10 and first_shortage_p50 go together")
        if (
            self.first_shortage_p10 is not None
            and self.first_shortage_p50 is not None
            and self.first_shortage_p10 > self.first_shortage_p50
        ):
            raise ValueError("first_shortage_p10 must not be after first_shortage_p50")
        if self.unknown_supply_lines == 0 and self.unknown_supply_qty != Decimal(0):
            raise ValueError("unknown_supply_qty without unknown_supply_lines")
        return self
