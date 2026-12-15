"""Demand input interface (PROJECT_SCOPE.md §4.2). Demand is an upstream, replaceable input;
no demand forecasting is performed in this product scope."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from domain_contracts.base import EntityId, NonNegativeDecimal, Record, Unit


class DemandCategory(StrEnum):
    CONFIRMED = "CONFIRMED"
    FORECAST = "FORECAST"
    SCENARIO = "SCENARIO"


class DemandRequirement(Record):
    """Standard demand fields. Scope names map as: Plant_ID→plant_id, Material_ID→material_id,
    Required_Date→required_date, Required_Quantity→required_quantity, Unit→unit,
    Demand_Source→demand_source, Scenario_ID→scenario_id."""

    plant_id: EntityId
    material_id: EntityId
    required_date: date
    required_quantity: NonNegativeDecimal
    unit: Unit
    demand_source: str = Field(min_length=1)
    category: DemandCategory
    scenario_id: EntityId | None = None

    @model_validator(mode="after")
    def _scenario_id_for_scenarios(self) -> Self:
        if self.category is DemandCategory.SCENARIO and self.scenario_id is None:
            raise ValueError("SCENARIO demand needs scenario_id")
        return self
