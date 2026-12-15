"""P6-WP3: Plant x Material x Date Monte Carlo shortage simulation (PROJECT_SCOPE.md §7).

For each plant x material, every open supply line's Available-to-Use time is sampled from its
``EtaPrediction`` quantile grid (inverse-CDF interpolation). Daily balance =
available now + cumulative arrivals - cumulative demand; unmet demand is carried as backlog.
A day is short when the balance is negative.

Supply without a usable AVAILABLE prediction (UNKNOWN, missing, stale or wrong target) is **not**
assumed to arrive in the primary result: it is excluded and reported as ``unknown_supply_*`` so
the shortage probability is never silently optimistic. Next to it, ``*_optimistic`` fields give
the bound obtained by ASSUMING every unknown line becomes available on its PO line required date
(the next day if that date has passed), using the same random draws. The optimistic probability
is therefore never higher than the primary one; the true value is expected between the two.
Inter-plant transfers are not modelled.

Risk bands are the illustrative placeholders of §7 (Low 0-20%, Medium 20-40%, High 40-70%,
Critical 70-100%); they are **not** calibrated thresholds.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from domain_contracts.prediction import (
    QUANTILE_LEVELS,
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from domain_contracts.provenance import DataOrigin
from shortage_risk import __version__
from shortage_risk.demand import DemandPlan
from shortage_risk.positions import Pair, Position, SupplyLine

ILLUSTRATIVE_BANDS: tuple[tuple[float, str], ...] = (
    (0.20, "LOW"),
    (0.40, "MEDIUM"),
    (0.70, "HIGH"),
    (1.00, "CRITICAL"),
)
BAND_NOTE = "illustrative placeholder bands (PROJECT_SCOPE.md §7); not calibrated thresholds"
OPTIMISTIC_NOTE = (
    "ASSUMPTION: supply without a usable ETA becomes available on its PO line required date "
    "(next day if overdue); lower bound of shortage risk, not a forecast"
)
_LEVELS = np.asarray(QUANTILE_LEVELS)


@dataclass(frozen=True, slots=True)
class ShortageConfig:
    horizon_days: int = 56
    simulations: int = 2000
    seed: int = 20261215

    def __post_init__(self) -> None:
        if not 1 <= self.horizon_days <= 365:
            raise ValueError("horizon_days must be within [1, 365]")
        if self.simulations < 100:
            raise ValueError("simulations must be >= 100")

    @property
    def version(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:12]


class ShortageForecast(BaseModel):
    """Module output per plant x material (a shared contract is defined when P8 consumes it)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plant_id: str
    material_id: str
    unit: str
    as_of: datetime
    horizon_end: date
    demand_scenario: str | None
    data_origin: DataOrigin
    shortage_probability: float = Field(ge=0, le=1)
    expected_max_shortfall: float = Field(ge=0)
    expected_shortage_days: float = Field(ge=0)
    first_shortage_p50: date | None
    first_shortage_p10: date | None
    daily_probability: tuple[float, ...]
    risk_band: str
    shortage_probability_optimistic: float = Field(ge=0, le=1)
    expected_max_shortfall_optimistic: float = Field(ge=0)
    first_shortage_p50_optimistic: date | None
    risk_band_optimistic: str
    optimistic_assumption: str = OPTIMISTIC_NOTE
    band_note: str = BAND_NOTE
    is_critical_material: bool
    starting_available: Decimal
    horizon_demand: Decimal
    known_supply: Decimal
    unknown_supply_qty: Decimal
    unknown_supply_lines: int
    simulations: int
    random_seed: int
    model_version: str
    config_version: str
    input_version: str


def band(probability: float) -> str:
    for upper, name in ILLUSTRATIVE_BANDS:
        if probability <= upper:
            return name
    return ILLUSTRATIVE_BANDS[-1][1]


def usable(pred: EtaPrediction | None, as_of: datetime) -> bool:
    return (
        pred is not None
        and pred.target is PredictionTarget.AVAILABLE_TO_USE
        and pred.availability is PredictionAvailability.AVAILABLE
        and pred.predicted_at == as_of
        and len(pred.quantiles) == len(QUANTILE_LEVELS)
    )


def _pair_seed(cfg: ShortageConfig, pair: Pair, scenario: str | None, input_version: str) -> int:
    blob = f"{cfg.seed}|{pair[0]}|{pair[1]}|{scenario}|{input_version}".encode()
    return int.from_bytes(hashlib.sha256(blob).digest()[:8], "big") >> 1


def sample_days(pred: EtaPrediction, as_of: datetime, u: np.ndarray) -> np.ndarray:
    """Calendar-day offsets (from as_of's date) of sampled Available-to-Use times."""
    base = datetime.combine(as_of.date(), datetime.min.time(), tzinfo=as_of.tzinfo)
    grid = np.array([(q - base).total_seconds() / 86400 for q in pred.quantiles])
    days: np.ndarray = np.floor(np.interp(u, _LEVELS, grid)).astype(np.int64)
    return days


def _summarise(
    balance: np.ndarray, start: date
) -> tuple[np.ndarray, float, date | None, date | None, np.ndarray]:
    short: np.ndarray = balance[:, 1:] < 0
    any_short = short.any(axis=1)
    first = np.where(any_short, short.argmax(axis=1) + 1, -1)
    firsts = first[first > 0]
    p50 = p10 = None
    if firsts.size:
        p50 = start + timedelta(days=int(np.quantile(firsts, 0.5, method="lower")))
        p10 = start + timedelta(days=int(np.quantile(firsts, 0.1, method="lower")))
    shortfall: np.ndarray = np.maximum(-balance[:, 1:], 0).max(axis=1)
    return short, float(any_short.mean()), p50, p10, shortfall


def simulate(
    positions: dict[Pair, Position],
    supply: list[SupplyLine],
    predictions: dict[str, EtaPrediction],
    demand: DemandPlan,
    critical: dict[str, bool],
    as_of: datetime,
    data_origin: DataOrigin,
    input_version: str,
    cfg: ShortageConfig,
) -> list[ShortageForecast]:
    h = cfg.horizon_days
    start = as_of.date()
    by_pair: dict[Pair, list[SupplyLine]] = {}
    for s in supply:
        by_pair.setdefault((s.plant_id, s.material_id), []).append(s)
    pairs = sorted(set(positions) | set(demand.by_pair))
    out: list[ShortageForecast] = []
    for pair in pairs:
        position = positions.get(pair)
        unit = position.unit if position is not None else ""
        stock0 = float(position.available) if position is not None else 0.0
        demand_vec = np.zeros(h + 1)
        for day, qty in demand.by_pair.get(pair, {}).items():
            offset = (day - start).days
            if 1 <= offset <= h:
                demand_vec[offset] += float(qty)
        seed = _pair_seed(cfg, pair, demand.scenario_id, input_version)
        rng = np.random.default_rng(seed)
        n = cfg.simulations
        arrivals = np.zeros((n, h + 1))
        assumed = np.zeros(h + 1)
        unknown_qty = Decimal(0)
        unknown_lines = 0
        known = Decimal(0)
        for line in by_pair.get(pair, []):
            pred = predictions.get(line.item_id)
            if pred is None or not usable(pred, as_of):
                unknown_qty += line.quantity
                unknown_lines += 1
                offset = max(1, (line.required_date - start).days)
                if offset <= h:
                    assumed[offset] += float(line.quantity)
                continue
            known += line.quantity
            days = np.clip(sample_days(pred, as_of, rng.random(n)), 1, h + 1)
            inside = days <= h
            np.add.at(arrivals, (np.nonzero(inside)[0], days[inside]), float(line.quantity))
        balance = stock0 + np.cumsum(arrivals - demand_vec, axis=1)
        short, prob, p50, p10, shortfall = _summarise(balance, start)
        balance_opt = balance + np.cumsum(assumed)
        _, prob_opt, p50_opt, _, shortfall_opt = _summarise(balance_opt, start)
        out.append(
            ShortageForecast(
                plant_id=pair[0],
                material_id=pair[1],
                unit=unit,
                as_of=as_of,
                horizon_end=start + timedelta(days=h),
                demand_scenario=demand.scenario_id,
                data_origin=data_origin,
                shortage_probability=prob,
                expected_max_shortfall=float(shortfall.mean()),
                expected_shortage_days=float(short.sum(axis=1).mean()),
                first_shortage_p50=p50,
                first_shortage_p10=p10,
                daily_probability=tuple(round(float(v), 4) for v in short.mean(axis=0)),
                risk_band=band(prob),
                shortage_probability_optimistic=prob_opt,
                expected_max_shortfall_optimistic=float(shortfall_opt.mean()),
                first_shortage_p50_optimistic=p50_opt,
                risk_band_optimistic=band(prob_opt),
                is_critical_material=critical.get(pair[1], False),
                starting_available=Decimal(str(stock0)),
                horizon_demand=Decimal(str(float(demand_vec.sum()))),
                known_supply=known,
                unknown_supply_qty=unknown_qty,
                unknown_supply_lines=unknown_lines,
                simulations=n,
                random_seed=seed,
                model_version=f"shortage-mc-{__version__}",
                config_version=cfg.version,
                input_version=input_version,
            )
        )
    return out


def scenario_impact(
    base: list[ShortageForecast], scenario: list[ShortageForecast]
) -> dict[Pair, float]:
    """Demand Scenario Impact: change in shortage probability, scenario minus base."""
    b = {(f.plant_id, f.material_id): f.shortage_probability for f in base}
    return {
        (f.plant_id, f.material_id): f.shortage_probability
        - b.get((f.plant_id, f.material_id), 0.0)
        for f in scenario
    }
