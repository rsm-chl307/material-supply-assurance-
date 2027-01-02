"""When work orders are finished if something changes; small plans worked out by hand."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from order_followup.trial import CalendarTooShort, WorkOrder, days_later, place, schedule

MONDAY = date(2027, 1, 11)
# Assembly A takes one hour for a piece, the test line T half an hour.
MINUTES = {("P", "A"): Decimal(60), ("P", "T"): Decimal(30)}


def day(n: int) -> date:
    return MONDAY + timedelta(days=n)


def calendar(
    a: int = 10, t: int = 24, stopped: tuple[int, ...] = ()
) -> dict[tuple[str, date], Decimal]:
    hours = {("A", day(n)): Decimal(0 if n in stopped else a) for n in range(20)}
    return hours | {("T", day(n)): Decimal(t) for n in range(20)}


def plan(*pieces: int) -> list[WorkOrder]:
    return [WorkOrder(f"W{n}", "P", "A", Decimal(p), day(n)) for n, p in enumerate(pieces)]


def test_a_plan_that_fits_is_finished_on_its_days() -> None:
    assert schedule(plan(8, 8, 8), MINUTES, calendar(), MONDAY).finish == {
        "W0": day(0),
        "W1": day(1),
        "W2": day(2),
    }


def test_a_stopped_line_pushes_only_what_it_has_to() -> None:
    # Stopped on the first day. W0 takes 8 of 10 hours on day 1, W1 2 there and 6 on day 2,
    # W2 4 there and 4 on day 3. W3 has day 3 for itself: 6 hours are left, 5 are enough.
    work = plan(8, 8, 8, 5)
    before = schedule(work, MINUTES, calendar(), MONDAY)
    after = schedule(work, MINUTES, calendar(stopped=(0,)), MONDAY)
    assert days_later(before, after) == {"W0": 1, "W1": 1, "W2": 1}


def test_a_stopped_test_line_delays_what_is_assembled() -> None:
    hours = calendar()
    hours[("T", day(0))] = Decimal(0)
    work = plan(8, 8)
    before = schedule(work, MINUTES, calendar(), MONDAY)
    assert days_later(before, schedule(work, MINUTES, hours, MONDAY)) == {"W0": 1}


def test_an_overloaded_plan_moves_nothing_by_itself() -> None:
    work = plan(15, 15, 15)
    before = schedule(work, MINUTES, calendar(), MONDAY)
    assert before.finish["W2"] == day(4)  # 45 hours at 10 a day
    assert days_later(before, schedule(work, MINUTES, calendar(), MONDAY)) == {}


def test_overdue_work_is_done_first() -> None:
    late = WorkOrder("W-old", "P", "A", Decimal(4), day(-3))
    done = schedule([*plan(8), late], MINUTES, calendar(), MONDAY).finish
    assert done == {"W-old": day(0), "W0": day(1)}


def test_additional_pieces_fill_the_free_hours() -> None:
    # 2 hours a day are free: 5 pieces need day 0, 1 and 2.
    present = schedule(plan(8, 8, 8), MINUTES, calendar(), MONDAY)
    finish, made = place(present, "P", "A", Decimal(5), MINUTES, MONDAY)
    assert finish == day(2)
    assert made == {day(0): 2, day(1): 2, day(2): 1}
    assert present.free[("A", day(0))] == 2  # nothing is taken from the plan


def test_the_calendar_ends() -> None:
    with pytest.raises(CalendarTooShort):
        schedule(plan(500), MINUTES, calendar(), MONDAY)


def test_fewer_hours_never_finish_anything_earlier() -> None:
    work = plan(9, 12, 3, 10, 7, 11, 2)
    before = schedule(work, MINUTES, calendar(), MONDAY)
    for stopped in range(8):
        after = schedule(work, MINUTES, calendar(stopped=(stopped, stopped + 1)), MONDAY)
        for name, finish in after.finish.items():
            assert finish >= before.finish[name]
