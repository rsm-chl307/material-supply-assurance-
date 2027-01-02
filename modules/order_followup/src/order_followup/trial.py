"""When work orders would be finished if a line stood still or an order grew (ADR-076).

Each line works through its work orders in the order of the plan. The same calculation runs with
and without the change, and only the difference moves a work order. So without a change nothing
moves, whatever the plan looks like.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

ZERO = Decimal(0)
Hours = Mapping[tuple[str, date], Decimal]  # (line, day) -> hours


@dataclass(frozen=True)
class WorkOrder:
    wo_no: str
    item_no: str
    line: str  # where it is assembled; other steps of its product come after that
    pieces: Decimal  # still to make
    plan_date: date


@dataclass(frozen=True)
class Schedule:
    finish: dict[str, date]  # of each work order, after its last step
    free: dict[tuple[str, date], Decimal]  # hours that are left


class CalendarTooShort(Exception):
    """The hours of the calendar end before the work does."""


def take_hours(
    free: dict[tuple[str, date], Decimal], line: str, start: date, hours: Decimal
) -> tuple[date, dict[date, Decimal]]:
    """Use the next free hours of a line from `start` on. The last day, and the hours of each."""
    last_day = max((day for name, day in free if name == line), default=start)
    used_on: dict[date, Decimal] = {}
    day = start
    while hours > 0:
        if day > last_day:
            raise CalendarTooShort(line)
        used = min(free.get((line, day), ZERO), hours)
        if used > 0:
            free[(line, day)] -= used
            hours -= used
            used_on[day] = used
        if hours > 0:
            day += timedelta(days=1)
    return day, used_on


def schedule(
    work_orders: Sequence[WorkOrder],
    minutes: Mapping[tuple[str, str], Decimal],  # (product, line) -> minutes per piece
    hours: Hours,
    as_of: date,
) -> Schedule:
    free = dict(hours)

    # 1. Assembly, in the order of the plan.
    assembled: list[tuple[date, WorkOrder]] = []
    for wo in sorted(work_orders, key=lambda w: (w.plan_date, w.wo_no)):
        needed = wo.pieces * minutes.get((wo.item_no, wo.line), ZERO) / 60
        done, _ = take_hours(free, wo.line, max(wo.plan_date, as_of), needed)
        assembled.append((done, wo))

    # 2. The other steps, in the order in which the work orders leave the assembly.
    finish: dict[str, date] = {}
    assembled.sort(key=lambda x: (x[0], x[1].plan_date, x[1].wo_no))
    for done, wo in assembled:
        end = done
        for (item_no, line), per_piece in sorted(minutes.items()):
            if item_no == wo.item_no and line != wo.line:
                ready, _ = take_hours(free, line, done, wo.pieces * per_piece / 60)
                end = max(end, ready)
        finish[wo.wo_no] = end
    return Schedule(finish, free)


def days_later(before: Schedule, after: Schedule) -> dict[str, int]:
    """By how many days each work order is finished later. Those that do not move are left out."""
    moved: dict[str, int] = {}
    for wo_no, day in after.finish.items():
        days = (day - before.finish[wo_no]).days
        if days > 0:
            moved[wo_no] = days
    return moved


def place(
    present: Schedule,
    item_no: str,
    line: str,
    pieces: Decimal,
    minutes: Mapping[tuple[str, str], Decimal],
    start: date,
) -> tuple[date, dict[date, Decimal]]:
    """Put additional pieces into the free hours from `start` on; nothing else moves.
    The day on which the last piece is finished, and the pieces assembled on each day."""
    free = dict(present.free)
    needed = pieces * minutes.get((item_no, line), ZERO) / 60
    done, used_on = take_hours(free, line, start, needed)
    end = done
    for (product, other), per_piece in sorted(minutes.items()):
        if product == item_no and other != line:
            ready, _ = take_hours(free, other, done, pieces * per_piece / 60)
            end = max(end, ready)
    return end, {day: pieces * used / needed for day, used in used_on.items()}
