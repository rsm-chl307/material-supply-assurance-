"""What would change if something were done, or if deliveries slipped (meeting mode, ADR-072).

The same calculation as the chase list with one assumption changed. Nothing is stored, and no
scenario says whether a supplier can really do it.
"""

from __future__ import annotations

from datetime import date, timedelta

from domain_contracts.base import ContractModel
from followup_contracts import ChaseSettings, ErpCode
from order_followup.chase.calculate import (
    DayData,
    add_workdays,
    balance_of,
    horizon_end,
    material_states,
)

SHIFT = 3  # workdays that deliveries come earlier or later; an assumption shown to the user

# Code, and what it assumes: inspection done today, overdue goods come today, shift in workdays.
SCENARIOS = (
    ("PRESENT", False, False, 0),
    ("INSPECTION_TODAY", True, False, 0),
    ("OVERDUE_TODAY", False, True, 0),
    ("EARLIER", False, False, -SHIFT),
    ("ALL_ACTIONS", True, True, -SHIFT),
    ("LATER", False, False, SHIFT),
)


class ScenarioStop(ContractModel):
    material_id: ErpCode
    material_name: str | None
    stop_date: date


class Scenario(ContractModel):
    code: str
    shift_workdays: int
    stops: tuple[ScenarioStop, ...]  # within the horizon, first one first
    soon: int  # within the near range of the settings, one week by default
    work_orders: int
    # Compared with the present: no stop any more, stops later, stops earlier or newly.
    solved: tuple[ErpCode, ...]
    later: tuple[ErpCode, ...]
    worse: tuple[ErpCode, ...]


def compare(day: DayData, settings: ChaseSettings) -> tuple[Scenario, ...]:
    """Every scenario for all materials that can be calculated; the present one is the first."""
    as_of = day.snapshot.as_of
    end = horizon_end(as_of, settings)
    near_end = as_of + timedelta(days=settings.near_days)
    until_usable = settings.workdays_until_usable + settings.inspection_workdays
    # Goods that leave today cannot be used before this day.
    earliest = add_workdays(as_of, until_usable, settings)
    names = {p.material_id: p.name for p in day.snapshot.parts}
    states, _ = material_states(day, settings)

    scenarios: list[Scenario] = []
    present: dict[str, date] = {}
    for code, inspected, overdue_comes, shift in SCENARIOS:
        stop_dates: dict[str, date] = {}
        work_orders: set[str] = set()
        for material, state in states.items():
            stock = state.on_hand
            if inspected:
                stock += state.inspection
            supplies = []
            for r in state.receipts:
                usable_from = r.usable_from
                if usable_from is None:
                    if not overdue_comes:
                        continue
                    usable_from = earliest
                elif shift > 0:
                    usable_from = add_workdays(usable_from, shift, settings)
                elif shift < 0:
                    # Never earlier than possible, and never later than it is planned already.
                    moved = max(add_workdays(usable_from, shift, settings), earliest)
                    usable_from = min(moved, usable_from)
                supplies.append((usable_from, r.quantity))
            if not inspected:
                supplies += [(lot.expected_on, lot.quantity) for lot in state.lots if lot.counts]
            balance = balance_of(stock, state.needs, supplies)
            if balance.stop_date is None or balance.stop_date > end:
                continue
            stop_dates[material] = balance.stop_date
            work_orders |= {n.work_order_id for n in balance.lacking if n.day <= end}
        if code == "PRESENT":
            present = stop_dates

        stops = sorted(stop_dates.items(), key=lambda stop: (stop[1], stop[0]))
        solved = [m for m in present if m not in stop_dates]
        later = [m for m in present if m in stop_dates and stop_dates[m] > present[m]]
        worse = [m for m in stop_dates if m not in present or stop_dates[m] < present[m]]
        scenarios.append(
            Scenario(
                code=code,
                shift_workdays=shift,
                stops=tuple(
                    ScenarioStop(material_id=m, material_name=names.get(m), stop_date=d)
                    for m, d in stops
                ),
                soon=len([d for d in stop_dates.values() if d <= near_end]),
                work_orders=len(work_orders),
                solved=tuple(sorted(solved)),
                later=tuple(sorted(later)),
                worse=tuple(sorted(worse)),
            )
        )
    return tuple(scenarios)
