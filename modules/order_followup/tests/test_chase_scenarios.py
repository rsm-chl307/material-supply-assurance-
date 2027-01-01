"""The scenarios of the meeting mode, worked out by hand. 2027-03-03 is a Wednesday. SYNTHETIC."""

from __future__ import annotations

from test_chase_list import day, march, need, order, stock

from followup_contracts import ChaseSettings
from order_followup.chase.scenarios import compare


def test_each_scenario_changes_one_thing() -> None:
    today = day(
        3,
        # In inspection: enough if it is released today.
        *(stock(0, inspection=50), need(4, 50)),
        # Should have come yesterday.
        *(stock(0, m="M-2"), need(5, 100, "WO-2", m="M-2"), order(2, 100, "PO-2", m="M-2")),
        # Usable on the 11th, needed on the 8th: three workdays too late.
        *(stock(0, m="M-3"), need(8, 10, "WO-3", m="M-3"), order(10, 10, "PO-3", m="M-3")),
        # Comes just in time.
        *(stock(0, m="M-4"), need(5, 10, "WO-4", m="M-4"), order(4, 10, "PO-4", m="M-4")),
        # Stops today: nothing can arrive in time.
        *(stock(0, m="M-5"), need(3, 10, "WO-5", m="M-5"), order(4, 10, "PO-5", m="M-5")),
    )
    found = {s.code: s for s in compare(today, ChaseSettings())}
    present = found["PRESENT"]
    assert [(s.material_id, s.stop_date) for s in present.stops] == [
        ("M-5", march(3)),
        ("M-1", march(4)),
        ("M-2", march(5)),
        ("M-3", march(8)),
    ]
    assert (present.soon, present.work_orders) == (4, 4)  # all within a week
    assert not (present.solved or present.later or present.worse)
    assert found["INSPECTION_TODAY"].solved == ("M-1",)
    assert found["OVERDUE_TODAY"].solved == ("M-2",)
    assert found["EARLIER"].solved == ("M-3",)
    assert [s.material_id for s in found["ALL_ACTIONS"].stops] == ["M-5"]
    assert found["LATER"].worse == ("M-4",)
    assert len(found["LATER"].stops) == 5


def test_a_stop_can_move_without_being_solved() -> None:
    # 50 in inspection cover the first work order, nothing covers the second one.
    today = day(3, stock(0, inspection=50), need(4, 50), need(9, 50, "WO-2"))
    inspection = compare(today, ChaseSettings())[1]
    assert inspection.solved == () and inspection.later == ("M-1",)
    assert (inspection.stops[0].stop_date, inspection.work_orders) == (march(9), 1)
