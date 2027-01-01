"""What to do about a lack: small cases calculated by hand. 2027-03-01 is a Monday. SYNTHETIC."""

from __future__ import annotations

from typing import Any

from test_chase_list import PLAIN, day, march, need, order, stock

from followup_contracts import (
    ApprovedSupplier,
    ChaseItem,
    ChaseList,
    MaterialPlanning,
    OpenRequisition,
)
from order_followup.chase.actions import with_actions
from order_followup.chase.calculate import DayData, build_list


def supplier(number: int, lead: int, minimum: int, multiple: int, late: int | None = None) -> Any:
    return ApprovedSupplier(
        material_id="M-1",
        supplier_id=f"S-{number}",
        supplier_name=f"Supplier {number}",
        priority=number,
        lead_days=lead,
        usual_days_late=late,
        min_qty=minimum,
        multiple_qty=multiple,
    )


def planned(data: DayData, safety: int, *suppliers: Any, request: int = 0) -> ChaseList:
    asked = OpenRequisition(request_id="PR-1", material_id="M-1", quantity=request or 1)
    snapshot = data.snapshot.model_copy(
        update={
            "planning": (MaterialPlanning(material_id="M-1", safety_stock=safety),),
            "suppliers": suppliers,
            "requisitions": (asked,) if request else (),
        }
    )
    data = DayData(snapshot=snapshot)
    return with_actions(build_list(data, None, PLAIN, march(1)), data)


def only(chase: ChaseList) -> ChaseItem:
    (item,) = chase.items
    return item


def advice(chase: ChaseList) -> Any:
    found = only(chase).recommendation
    assert found is not None
    return found


def test_how_much_to_buy_and_from_whom() -> None:
    # 100 in stock, 60 needed on the 10th and 90 on the 20th: 50 lack on the 20th. With a safety
    # stock of 80, 130 are missing.
    rows = (stock(100), need(10, 60), need(20, 90, "WO-2"))
    found = advice(
        planned(day(1, *rows), 80, supplier(1, 21, 100, 50, 2), supplier(2, 7, 200, 100))
    )
    assert (found.action, found.buy_qty, found.lowest_balance) == ("BUY", 130, -50)
    main, other = found.options
    assert (main.min_qty, other.min_qty) == (100, 200)
    # 130 is two and a half lots of 50, so 150. 21 and 2 days after the 1st is Wednesday the 24th;
    # usable on the 25th, five days after the 20th.
    assert (main.quantity, main.arrives, main.days_after_stop) == (150, march(24), 5)
    # The smallest order is 200. Monday the 8th, usable on the 9th.
    assert (other.quantity, other.arrives, other.days_after_stop) == (200, march(8), -11)
    # The 20th is a Saturday: what comes on Thursday is usable on Friday; Friday is too late,
    # because nothing is received on Saturday.
    assert found.needed_by == march(18)


def test_an_order_is_pulled_forward_before_more_is_bought() -> None:
    rows = (stock(10), need(16, 30), order(22, 100))
    found = advice(planned(day(1, *rows), 20, supplier(1, 7, 10, 10)))
    assert (found.action, found.order.po_id, found.needed_by) == ("PULL_FORWARD", "PO-1", march(15))
    assert (found.buy_qty, found.options[0].quantity) == (40, 40)
    assert found.order.supplier_id == only(planned(day(1, *rows), 20)).supplier_id
    # It is on its way already: nobody can send it earlier.
    sent = order(22, 100).model_copy(update={"shipped_date": march(1)})
    found = advice(planned(day(1, *rows[:2], sent), 20, supplier(1, 7, 10, 10)))
    assert found.action == "BUY"


def test_goods_that_are_here_come_first() -> None:
    inspected = day(1, stock(0, inspection=50), need(10, 30), order(15, 100))
    assert advice(planned(inspected, 0)).action == "RELEASE_INSPECTION"
    overdue = day(3, stock(0), need(10, 30), order(2, 100), order(15, 100, "PO-2"))
    found = advice(planned(overdue, 0))
    assert (found.action, found.order.po_id) == ("GET_OVERDUE", "PO-1")


def test_a_requisition_becomes_an_order_before_a_second_one_is_written() -> None:
    found = advice(planned(day(1, stock(0), need(20, 30)), 0, supplier(1, 7, 10, 10), request=40))
    assert (found.action, found.requisition.request_id) == ("ORDER_REQUESTED", "PR-1")


def test_nobody_can_deliver_in_time() -> None:
    found = advice(planned(day(1, stock(0), need(1, 30)), 0, supplier(1, 7, 10, 10)))
    assert (found.action, found.needed_by) == ("BUY_AND_RESCHEDULE", None)
    # Without data about suppliers and safety stock the amount is the lack itself.
    data = day(1, stock(0), need(5, 30))
    found = advice(with_actions(build_list(data, None, PLAIN, march(1)), data))
    assert (found.safety_stock, found.buy_qty, found.options) == (None, 30, ())


def test_below_the_safety_stock_is_a_list_of_its_own() -> None:
    chase = planned(day(1, stock(50), need(10, 20), need(12, 20, "WO-2"), order(15, 90)), 40)
    assert chase.items == ()
    (low,) = chase.below_safety
    assert (low.below_from, int(low.lowest_balance), low.lowest_on) == (march(10), 10, march(12))
    # A material that will lack is on the other list only.
    assert planned(day(1, stock(50), need(10, 60)), 40).below_safety == ()
    assert planned(day(1, stock(50), need(10, 10)), 40).below_safety == ()
