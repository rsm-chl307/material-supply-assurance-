"""ShortageForecast contract. All data is SYNTHETIC and exists only to exercise validation."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import T0, synthetic
from domain_contracts.base import Unit
from domain_contracts.shortage import RiskBand, ShortageForecast

H = 7


def forecast(**kw: Any) -> ShortageForecast:
    start = T0.date()
    base: dict[str, Any] = {
        "forecast_id": "SHF-1",
        "plant_id": "P01",
        "material_id": "MAT-1",
        "unit": Unit.SQUARE_METER,
        "as_of": T0,
        "horizon_end": start + timedelta(days=H),
        "shortage_probability": 0.4,
        "expected_max_shortfall": 10.0,
        "expected_shortage_days": 1.5,
        "first_shortage_p50": start + timedelta(days=5),
        "first_shortage_p10": start + timedelta(days=3),
        "daily_probability": (0.0,) * 4 + (0.2, 0.3, 0.4),
        "risk_band": RiskBand.MEDIUM,
        "shortage_probability_optimistic": 0.1,
        "expected_max_shortfall_optimistic": 2.0,
        "first_shortage_p50_optimistic": start + timedelta(days=6),
        "risk_band_optimistic": RiskBand.LOW,
        "is_critical_material": True,
        "starting_available": Decimal(100),
        "horizon_demand": Decimal(500),
        "known_supply": Decimal(300),
        "unknown_supply_qty": Decimal(50),
        "unknown_supply_lines": 1,
        "simulations": 2000,
        "random_seed": 1,
        "model_version": "m",
        "config_version": "c",
        "input_version": "i",
        "provenance": synthetic(),
    }
    return ShortageForecast(**(base | kw))


def test_valid_round_trip() -> None:
    f = forecast()
    assert ShortageForecast.model_validate_json(f.model_dump_json()) == f
    assert f.optimistic_assumption.startswith("ASSUMPTION")


@pytest.mark.parametrize(
    "kw",
    [
        {"shortage_probability_optimistic": 0.5},  # above primary
        {"daily_probability": (0.1,) * (H - 1)},  # wrong length
        {"daily_probability": (0.0,) * (H - 1) + (1.2,)},
        {"horizon_end": T0.date()},
        {"first_shortage_p50": T0.date() + timedelta(days=H + 1)},
        {"first_shortage_p10": T0.date() + timedelta(days=6)},  # after p50
        {"first_shortage_p50": None},  # probability > 0 needs a date
        {"shortage_probability": 0.0, "shortage_probability_optimistic": 0.0},  # date without risk
        {"unknown_supply_lines": 0},  # qty without lines
        {"starting_available": Decimal(-1)},
    ],
)
def test_invalid(kw: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        forecast(**kw)


def test_no_risk_has_no_dates() -> None:
    f = forecast(
        shortage_probability=0.0,
        shortage_probability_optimistic=0.0,
        first_shortage_p50=None,
        first_shortage_p10=None,
        first_shortage_p50_optimistic=None,
        risk_band=RiskBand.LOW,
    )
    assert f.first_shortage_p50 is None
    assert date.fromisoformat(f.horizon_end.isoformat()) > T0.date()
