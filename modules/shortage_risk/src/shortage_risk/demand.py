"""P6-WP2: demand plan from ``DemandRequirement`` rows (PROJECT_SCOPE.md §4.2).

Base plan = CONFIRMED + FORECAST rows. If both exist for the same plant x material x date,
CONFIRMED wins (reported). A demand scenario's SCENARIO rows **replace** the base quantity for
their plant x material x date. Rows in a unit other than the material's base unit are excluded
and reported — units are never converted implicitly. No forecasting is performed.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from domain_contracts.demand import DemandCategory, DemandRequirement
from domain_contracts.master import Material

Pair = tuple[str, str]


@dataclass(frozen=True, slots=True)
class DemandPlan:
    scenario_id: str | None
    by_pair: dict[Pair, dict[date, Decimal]]
    problems: tuple[str, ...]


def scenario_ids(rows: list[DemandRequirement]) -> tuple[str, ...]:
    return tuple(sorted({r.scenario_id for r in rows if r.scenario_id is not None}))


def build_demand(
    rows: list[DemandRequirement], materials: list[Material], scenario_id: str | None = None
) -> DemandPlan:
    units = {m.material_id: m.base_unit for m in materials}
    problems: list[str] = []
    base: dict[tuple[str, str, date], dict[DemandCategory, Decimal]] = defaultdict(dict)
    overrides: dict[tuple[str, str, date], Decimal] = {}
    for r in rows:
        key = (r.plant_id, r.material_id, r.required_date)
        if r.material_id not in units:
            problems.append(f"MISSING_REFERENCE demand material {r.material_id}")
            continue
        if r.unit is not units[r.material_id]:
            problems.append(f"UNIT_MISMATCH demand {key}: {r.unit} vs {units[r.material_id]}")
            continue
        if r.category is DemandCategory.SCENARIO:
            if r.scenario_id == scenario_id:
                if key in overrides:
                    problems.append(f"DUPLICATE scenario demand {key}")
                overrides[key] = r.required_quantity
            continue
        if r.category in base[key]:
            problems.append(f"DUPLICATE {r.category} demand {key}")
        base[key][r.category] = base[key].get(r.category, Decimal(0)) + r.required_quantity
    plan: dict[Pair, dict[date, Decimal]] = defaultdict(dict)
    for (plant, mat, day), cats in base.items():
        if len(cats) > 1:
            problems.append(f"CONFIRMED_OVER_FORECAST {(plant, mat, day)}")
        qty = cats.get(DemandCategory.CONFIRMED, cats.get(DemandCategory.FORECAST, Decimal(0)))
        plan[(plant, mat)][day] = qty
    for (plant, mat, day), qty in overrides.items():
        plan[(plant, mat)][day] = qty
    return DemandPlan(scenario_id, dict(plan), tuple(problems))
