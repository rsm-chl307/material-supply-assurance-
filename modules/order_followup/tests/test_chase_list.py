"""The chase list: small cases calculated by hand. 2027-03-01 is a Monday. SYNTHETIC."""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from openpyxl import load_workbook

from domain_contracts.provenance import DataOrigin
from followup_contracts import (
    ChaseItem,
    ChaseList,
    ChaseSettings,
    EnteredDate,
    ErpSnapshot,
    ImportProblem,
    ManualCount,
    OpenPoLine,
    Part,
    PromisedDate,
    PromiseSource,
    StockRow,
    WorkOrderNeed,
)
from order_followup.chase.calculate import DayData, add_workdays, build_list, stop_date
from order_followup.chase.export import to_csv, to_xlsx
from order_followup.chase.importer import RowProblem

PLAIN = ChaseSettings()


def march(day: int) -> date:
    return date(2027, 3, day)


def need(day: int, quantity: int, wo: str = "WO-1", issued: int = 0, m: str = "M-1") -> Any:
    return WorkOrderNeed(
        work_order_id=wo,
        material_id=m,
        need_date=march(day),
        required_qty=quantity,
        issued_qty=issued,
        unit="PCS",
    )


def order(day: int, quantity: int, po: str = "PO-1", received: int = 0, m: str = "M-1") -> Any:
    return OpenPoLine(
        po_id=po,
        line_no=1,
        material_id=m,
        supplier_id="S-1",
        supplier_name="甲公司",
        ordered_qty=quantity,
        received_qty=received,
        unit="PCS",
        due_date=march(day),
    )


def stock(quantity: int, inspection: int = 0, m: str = "M-1") -> Any:
    return StockRow(material_id=m, on_hand_qty=quantity, in_inspection_qty=inspection, unit="PCS")


def day(as_of: int, *rows: Any, **more: Any) -> DayData:
    snapshot = ErpSnapshot(
        as_of=march(as_of),
        data_origin=DataOrigin.SYNTHETIC,
        needs=tuple(r for r in rows if isinstance(r, WorkOrderNeed)),
        orders=tuple(r for r in rows if isinstance(r, OpenPoLine)),
        stock=tuple(r for r in rows if isinstance(r, StockRow)),
        parts=(Part(material_id="M-1", name="=鋁框", unit="PCS"),),
    )
    return DayData(snapshot=snapshot, **more)


def promise(known: int, day: int, source: str = "ERP_EXPORT", quantity: int | None = None) -> Any:
    return PromisedDate(
        po_id="PO-1",
        line_no=1,
        known_on=march(known),
        promised_date=march(day),
        quantity=quantity,
        source=PromiseSource(source),
    )


def chase(
    today: DayData, before: DayData | None = None, settings: ChaseSettings = PLAIN
) -> ChaseList:
    return build_list(today, before, settings, march(1))


def only(result: ChaseList) -> ChaseItem:
    assert len(result.items) == 1
    return result.items[0]


def test_workdays() -> None:
    assert add_workdays(march(5), 1, PLAIN) == march(8)
    assert add_workdays(march(8), -1, PLAIN) == march(5)
    assert add_workdays(march(6), 0, PLAIN) == march(6)
    assert add_workdays(march(5), 1, ChaseSettings(saturday_is_workday=True)) == march(6)
    special = ChaseSettings(holidays=(march(8),), extra_workdays=(march(7),))
    assert add_workdays(march(5), 1, special) == march(7)
    assert add_workdays(march(5), 2, special) == march(9)


def test_stop_date_missing_quantity_and_work_orders() -> None:
    # Stock 10. Need 4 on the 2nd, 5 + 3 on the 4th: 12 > 10. 20 more come on the 5th (Friday),
    # usable on Monday the 8th; the 6 of the 9th are covered.
    item = only(
        chase(
            day(
                1,
                stock(10),
                need(4, 3, "WO-3"),
                need(2, 4, "WO-1"),
                need(4, 5, "WO-2"),
                need(9, 6, "WO-4"),
                order(5, 20),
            )
        )
    )
    assert (item.stop_date, int(item.missing_qty)) == (march(4), 2)
    assert item.work_orders == ("WO-3",)  # WO-2 is served first: the smaller number
    assert item.days_late == 4
    assert item.next_delivery is not None and item.next_delivery.usable_from == march(8)
    assert [(d.day.day, int(d.balance)) for d in item.days] == [(2, 6), (4, -2), (8, 18), (9, 12)]
    assert (item.next_party, item.supplier_name) == ("BUYER", "甲公司")


def test_exactly_enough_is_no_stop() -> None:
    assert chase(day(1, stock(9), need(2, 4), need(4, 5, "WO-2"))).items == ()


def test_finished_and_over_issued_needs_are_zero_and_old_needs_count_today() -> None:
    item = only(
        chase(
            day(
                3,
                stock(0),
                need(1, 5, "WO-1", issued=5),
                need(1, 5, "WO-2", issued=9),
                need(2, 5, "WO-3", issued=3),
            )
        )
    )
    assert (item.stop_date, int(item.missing_qty), item.work_orders) == (march(3), 2, ("WO-3",))


def test_an_overdue_order_does_not_count() -> None:
    result = chase(day(3, stock(0), need(5, 4), need(9, 4, "WO-2"), order(2, 4)))
    item = only(result)
    assert item.overdue and item.stop_date == march(5) and item.days_late is None
    assert item.next_delivery is not None
    assert (item.next_delivery.usable_from, item.next_delivery.overdue_days) == (None, 1)
    # If the 4 came today they were usable tomorrow, and the 9th would lack them.
    assert item.stop_date_if_overdue_arrives == march(9)
    # A delivery of today is not overdue.
    assert chase(day(3, stock(0), need(5, 4), order(3, 4))).items == ()


def test_settings_change_the_dates() -> None:
    rows = (stock(0), need(5, 4), order(3, 4))  # usable on the 4th
    assert chase(day(1, *rows)).items == ()
    inspected = ChaseSettings(inspection_workdays=2)  # usable on the 8th
    assert only(chase(day(1, *rows), settings=inspected)).stop_date == march(5)
    prepared = ChaseSettings(preparation_workdays=2)  # needed on the 3rd
    assert only(chase(day(1, *rows), settings=prepared)).stop_date == march(3)
    same_day = ChaseSettings(workdays_until_usable=0, preparation_workdays=2)
    assert chase(day(1, *rows), settings=same_day).items == ()


def test_the_horizon() -> None:
    # 30 calendar days after the 1st is the 31st; one week after it is the 8th.
    april = need(31, 1, "WO-2").model_copy(update={"need_date": date(2027, 4, 1)})
    result = chase(day(1, stock(0), april))
    assert (result.near_end, result.horizon_end, result.items) == (march(8), march(31), ())
    item = only(chase(day(1, stock(0), need(31, 1), april)))
    assert item.work_orders == ("WO-1",)
    with pytest.raises(ValueError, match="longer than the whole list"):
        ChaseSettings(near_days=31)


def test_negative_stock_is_calculated() -> None:
    assert only(chase(day(1, stock(-2), need(2, 3)))).missing_qty == 5


def test_undetermined() -> None:
    bad = ImportProblem(file="orders", row=7, code="BAD_DATE")
    problems = [RowProblem(material_id="M-2", blocks=True, problem=bad)]
    result = chase(
        day(1, need(4, 5), need(2, 5, m="M-2"), stock(0, m="M-2"), problems=problems),
    )
    assert result.items == () and result.materials_checked == 0
    assert [(u.material_id, u.first_need_date) for u in result.undetermined] == [
        ("M-2", march(2)),
        ("M-1", march(4)),
    ]
    assert [p.code for p in result.problems] == ["BAD_DATE", "NO_STOCK_ROW"]


def count(quantity: int) -> ManualCount:
    return ManualCount(
        material_id="M-1",
        counted_qty=quantity,
        counted_at=datetime(2027, 3, 1, tzinfo=UTC),
        counted_by="QA",
    )


def test_counted_stock() -> None:
    item = only(chase(day(1, stock(100), need(2, 5), counts=[count(3)])))
    assert item.counted and item.missing_qty == 2
    # It also makes up for a missing stock row.
    result = chase(day(1, need(2, 5), counts=[count(3)]))
    assert result.undetermined == () and only(result).missing_qty == 2


def test_whom_to_ask() -> None:
    def party(*rows: Any) -> str:
        return only(chase(day(1, need(2, 5), need(4, 5, "WO-2"), *rows))).next_party

    assert party(stock(0)) == "PURCHASE_REQUEST"
    assert party(stock(0), order(9, 10)) == "BUYER"
    assert party(stock(0, inspection=5), order(9, 10)) == "QUALITY"
    assert party(stock(0, inspection=1), order(9, 10)) == "BUYER"  # 1 does not run the line


def test_an_accepted_date_replaces_the_erp_date() -> None:
    rows = (stock(0), need(10, 5), order(5, 5))
    assert chase(day(1, *rows, promises=[promise(1, 5)])).items == ()
    accepted = [promise(1, 5), promise(1, 12, "SUPPLIER_REPLY")]
    item = only(chase(day(1, *rows, promises=accepted)))
    assert item.next_delivery is not None and item.next_delivery.not_yet_in_erp
    assert item.next_delivery.promised_date == march(12)
    assert (item.first_promised, item.times_later, item.times_earlier) == (march(5), 1, 0)
    # A newer date of the ERP counts again.
    newer = [*accepted, promise(2, 5)]
    assert chase(day(2, *rows, promises=newer)).items == ()


def test_a_split_delivery_counts_only_its_quantities() -> None:
    split = [
        promise(1, 5),
        promise(1, 4, "SUPPLIER_REPLY", quantity=4),
        promise(1, 9, "SUPPLIER_REPLY", quantity=3),
    ]
    item = only(chase(day(1, stock(0), need(12, 10), order(5, 10), promises=split)))
    assert [(r.promised_date.day, int(r.quantity)) for r in item.receipts] == [(4, 4), (9, 3)]
    assert item.missing_qty == 3
    assert (item.times_later, item.times_earlier) == (1, 0)  # complete on the 9th
    # The first 4 have come: what is open belongs to the later date.
    came = day(5, stock(4), need(12, 10), order(5, 10, received=7), promises=split)
    assert [(r.promised_date.day, int(r.quantity)) for r in only(chase(came)).receipts] == [(9, 3)]


@pytest.mark.parametrize(
    ("today", "state"),
    [
        ((stock(0), need(4, 5), order(9, 5)), "UNCHANGED"),
        ((stock(0), need(4, 5), order(10, 5)), "DATE_MOVED"),
        ((stock(0), need(3, 5), order(9, 5)), "WORSE"),
        ((stock(0), need(4, 6), order(9, 5)), "WORSE"),
        ((stock(1), need(4, 5), order(9, 5)), "BETTER"),
        ((stock(0), need(5, 5), order(9, 5)), "BETTER"),
    ],
)
def test_change_since_the_day_before(today: tuple[Any, ...], state: str) -> None:
    before = day(1, stock(0), need(4, 5), order(9, 5))
    item = only(chase(day(2, *today), before))
    assert (item.state, item.previous_stop_date) == (state, march(4))
    assert only(chase(before)).state == "FIRST"
    assert only(chase(day(2, *today), day(1, stock(9)))).state == "NEW"


def test_a_stop_that_lasts_is_not_better_the_next_day() -> None:
    before = day(1, stock(0), need(1, 5))
    assert only(chase(day(2, stock(0), need(1, 5)), before)).state == "UNCHANGED"


@pytest.mark.parametrize(
    ("today", "reason"),
    [
        ((stock(8), need(4, 5)), "RECEIVED"),  # the order line is finished and gone
        ((stock(5), need(4, 5), order(9, 8, received=5)), "RECEIVED"),
        ((stock(0), need(4, 5), order(3, 8)), "ORDER_CHANGED"),
        ((stock(0), order(9, 8)), "NEED_CHANGED"),
        ((stock(5), need(4, 5), order(9, 8)), "STOCK_CORRECTED"),
    ],
)
def test_solved_with_its_reason(today: tuple[Any, ...], reason: str) -> None:
    before = day(1, stock(0), need(4, 5), order(9, 8))
    item = only(chase(day(2, *today), before))
    assert (item.state, item.stop_date, item.solved_reason) == ("SOLVED", None, reason)
    assert item.next_party == "NOBODY" and item.missing_qty == 0


def test_a_material_that_is_missing_today_is_not_solved() -> None:
    before = day(1, stock(0), need(4, 5))
    result = chase(day(2, stock(3, m="M-9")), before)
    assert result.items == ()
    assert [u.material_id for u in result.undetermined] == ["M-1"]


def test_the_order_of_the_list() -> None:
    result = chase(
        day(
            1,
            *(stock(0, m=m) for m in ("M-1", "M-2", "M-3", "M-4", "M-5")),
            need(4, 1, m="M-1"),
            order(4, 1, "PO-1", m="M-1"),  # one day late
            need(4, 1, m="M-2"),
            order(9, 1, "PO-2", m="M-2"),  # later
            need(4, 1, m="M-3"),  # no delivery at all
            need(4, 1, m="M-4"),
            need(4, 1, "WO-2", m="M-4"),  # none either, and two work orders
            need(3, 1, m="M-5"),  # the first stop
        )
    )
    assert [i.material_id for i in result.items] == ["M-5", "M-4", "M-3", "M-2", "M-1"]
    assert [i.rank for i in result.items] == [1, 2, 3, 4, 5]


def test_stop_date_of_one_material() -> None:
    today = day(1, stock(0), need(10, 5), order(5, 5), promises=[promise(1, 11, "MANUAL")])
    assert stop_date(today, PLAIN, "M-1") == march(10)
    assert stop_date(today, PLAIN, "M-7") is None


def test_the_delivery_that_ends_the_stop_and_the_largest_lack() -> None:
    # 5 lack on the 2nd. The 3 of the 2nd come too late and are too few; 4 more are needed on the
    # 4th: 6 lack. The 10 of the 8th end it on the 9th. The 9 of the 10th open a new stop.
    item = only(
        chase(
            day(
                1,
                stock(0),
                need(2, 5),
                need(4, 4, "WO-2"),
                need(10, 9, "WO-3"),
                order(2, 3, "PO-1"),
                order(8, 10, "PO-2"),
            )
        )
    )
    assert (item.stop_date, int(item.missing_qty), int(item.missing_total)) == (
        march(2),
        5,
        6,
    )
    assert item.next_delivery is not None and item.next_delivery.po_id == "PO-1"
    assert item.ended_by is not None and item.ended_by.po_id == "PO-2"
    assert item.days_late == 7 and item.work_orders == ("WO-1", "WO-2", "WO-3")
    # Nothing ends it: the largest lack up to the horizon, the 31st.
    april = need(31, 9, "WO-3").model_copy(update={"need_date": date(2027, 4, 1)})
    item = only(chase(day(1, stock(0), need(2, 5), need(31, 4, "WO-2"), april)))
    assert (item.ended_by, item.days_late, int(item.missing_total)) == (None, None, 9)


def test_the_supplier_belongs_to_the_order_to_chase() -> None:
    late = order(8, 10, "PO-2").model_copy(update={"supplier_name": "乙公司"})
    item = only(chase(day(1, stock(0), need(2, 5), order(2, 3), late)))
    assert item.supplier_name == "乙公司"


def test_a_quantity_without_a_date_does_not_count() -> None:
    told = [promise(1, 5), promise(1, 4, "MANUAL", quantity=4)]
    key = ("PO-1", 1, 1)
    today = day(1, stock(0), need(9, 10), order(5, 10), promises=told, undated={key: Decimal(6)})
    item = only(chase(today))
    assert (int(item.missing_qty), int(item.undated_qty), item.next_party) == (6, 6, "BUYER")
    # The 4 have come. The rest still has no date and must not take their place.
    came = day(
        5, stock(4), need(9, 10), order(5, 10, received=4), promises=told, undated={key: Decimal(6)}
    )
    item = only(chase(came))
    assert (int(item.missing_qty), int(item.undated_qty), item.receipts) == (6, 6, ())
    assert (item.next_party, item.supplier_name) == ("BUYER", "甲公司")


def test_the_smaller_quantity_counts_until_somebody_decides() -> None:
    counted = day(1, stock(9), need(4, 10), counts=[count(3)])
    item = only(chase(counted))
    assert (int(item.missing_qty), item.counted) == (7, True)
    # The newer export says 100: the count still holds, and nothing got better.
    result = chase(day(2, stock(100), need(4, 10), old_counts=[count(3)]), counted)
    item = only(result)
    assert (int(item.missing_qty), item.state, item.counted) == (7, "UNCHANGED", True)
    assert [(int(c.counted_qty), int(c.erp_qty)) for c in result.count_conflicts] == [(3, 100)]
    # The export says less than the count: the export holds.
    lower = day(2, stock(1), need(4, 10), old_counts=[count(3)])
    item = only(chase(lower, counted))
    assert (int(item.missing_qty), item.state, item.counted) == (9, "WORSE", False)
    # The day after it says 2. Which number is right is still open: not better.
    again = day(3, stock(2), need(4, 10), old_counts=[count(3)])
    assert only(chase(again, lower)).state == "UNCHANGED"
    # The need is smaller: that is better whichever number is right.
    less = day(3, stock(2), need(4, 5), old_counts=[count(3)])
    assert only(chase(less, lower)).state == "BETTER"
    # Enough by either number, but still undecided: it stays on the list.
    short = day(2, stock(1), need(4, 3), old_counts=[count(3)])
    item = only(chase(day(3, stock(100), need(4, 3), old_counts=[count(3)]), short))
    assert (item.state, item.stop_date) == ("UNCHANGED", march(4))
    # Both say the same: no conflict.
    assert chase(day(2, stock(3), need(4, 10), old_counts=[count(3)])).count_conflicts == ()


def test_a_day_that_passes_moves_no_stop() -> None:
    before = day(1, stock(0), need(1, 5), need(2, 4, "WO-2"))
    item = only(chase(day(2, stock(0), need(1, 5), need(2, 4, "WO-2")), before))
    # The lack is larger than on the last list, which is WORSE; the stop is not earlier.
    assert item.state == "WORSE" and item.stop_date == march(2)
    assert item.previous_stop_date == march(1) and item.previous_missing_qty == 5
    assert int(item.missing_qty) == 9
    change = list(
        csv.reader(
            io.StringIO(to_csv(chase(day(2, stock(0), need(1, 9)), before)).decode("utf-8-sig"))
        )
    )
    assert change[2][22] == "缺量增加"


def test_an_incomplete_file_solves_nothing_for_another_reason() -> None:
    short = ImportProblem(file="needs", row=None, code="FILE_INCOMPLETE", used=True)
    today = day(2, stock(0), problems=[RowProblem(blocks=False, problem=short)])
    item = only(chase(today, day(1, stock(0), need(4, 5))))
    assert (item.state, item.solved_reason) == ("SOLVED", "FILE_INCOMPLETE")


def test_the_file_has_every_row_of_the_list_in_words() -> None:
    bad = ImportProblem(file="orders", row=7, code="BAD_DATE", detail="x")
    problems = [RowProblem(material_id="M-9", blocks=True, problem=bad)]
    result = chase(
        day(
            4,  # a Thursday: the 9th is within a week
            *(stock(0, m=m) for m in ("M-1", "M-2", "M-3")),
            need(5, 1, m="M-1"),
            need(9, 1, m="M-2"),
            need(23, 1, m="M-3"),
            need(5, 1, m="M-9"),
            problems=problems,
        )
    )
    rows = list(csv.reader(io.StringIO(to_csv(result).decode("utf-8-sig"))))
    assert rows[2][1] == "M-9" and rows[2][-1] == "日期不正確(採購單檔第 7 列)"
    assert [r[1] for r in rows[3:]] == [i.material_id for i in result.items]
    assert [r[0] for r in rows[3:]] == ["2027-03-11 前", "2027-03-11 前", "2027-04-03 前"]
    assert all(len(r) == len(rows[1]) for r in rows[2:])


def told(known: int, day: int, call: str, quantity: int | None = None) -> Any:
    entry = promise(known, day, "MANUAL", quantity)
    return entry.model_copy(update={"reply_id": call, "entered_by": "王"})


def test_a_date_corrected_on_the_same_day_is_one_move() -> None:
    first, second = told(2, 9, "T-0001"), told(2, 11, "T-0002")
    rows = (stock(0), need(4, 5), order(8, 5))
    item = only(chase(day(2, *rows, promises=[promise(1, 8), first, second])))
    assert (item.times_later, item.times_earlier) == (1, 0)
    # On a later day it is a second move, and so is a supplier's reply of the same day.
    item = only(chase(day(3, *rows, promises=[promise(1, 8), first, told(3, 11, "T-0002")])))
    assert item.times_later == 2
    reply = told(2, 9, "R-0001")
    item = only(chase(day(2, *rows, promises=[promise(1, 8), reply, second])))
    assert item.times_later == 2


def test_a_count_is_no_stock_that_came_in() -> None:
    # Counted 0 while the ERP says 8. WO-1 takes the 8; WO-2 moves behind the delivery.
    before = day(3, stock(8), need(3, 8), need(4, 5, "WO-2"), order(8, 5), counts=[count(0)])
    today = day(4, stock(0), need(10, 5, "WO-2"), order(8, 5))
    assert only(chase(today, before)).solved_reason == "NEED_CHANGED"
    # A count that is not what solves it is not the reason either.
    today = day(4, stock(0), need(10, 5, "WO-2"), order(8, 5), counts=[count(0)])
    assert only(chase(today, before)).solved_reason == "NEED_CHANGED"
    # The ERP was right after all, or a count solves it: the stock is the reason.
    today = day(4, stock(8), need(3, 8), order(8, 5))
    assert only(chase(today, before)).solved_reason == "STOCK_CORRECTED"
    today = day(4, stock(0), need(4, 5, "WO-2"), order(8, 5), counts=[count(5)])
    assert only(chase(today, before)).solved_reason == "STOCK_CORRECTED"


def test_the_file_says_what_a_person_typed_and_that_a_file_is_incomplete() -> None:
    short = ImportProblem(
        file="needs", row=None, code="FILE_INCOMPLETE", detail="9 -> 2", used=True
    )
    problems = [RowProblem(blocks=False, problem=short)]
    result = chase(day(1, stock(9), need(2, 5), counts=[count(0)], problems=problems))
    typed = [
        EnteredDate(
            call_id="T-0001",
            po_id="PO-1",
            line_no=1,
            schedule_no=1,
            material_id=material,
            parts=(told(1, 9, "T-0001", 4),),
        )
        for material in ("M-1", "M-7")
    ]
    result = result.model_copy(update={"entered_dates": tuple(typed)})
    rows = list(csv.reader(io.StringIO(to_csv(result).decode("utf-8-sig"))))
    assert "工單用料檔可能不完整(列數 9 -> 2)" in rows[1][0] and rows[2][0] == "分類"
    by_phone = "電話確認的交期,ERP 尚未更新:PO-1-1 2027-03-09 到貨 4(王)"
    counted = f"實盤數量:0; {by_phone}; 累計缺量計算至 {result.horizon_end}"
    assert (rows[3][1], rows[3][-1]) == ("M-1", counted)
    assert (rows[4][0], rows[4][1], rows[4][-1]) == ("不在清單上", "M-7", by_phone)
    sheet = load_workbook(io.BytesIO(to_xlsx(result))).active
    assert sheet is not None and sheet.freeze_panes == "A4"
    assert sheet.cell(2, 1).value == rows[1][0] and sheet.cell(4, 26).value == counted


def test_the_meeting_list() -> None:
    result = chase(day(1, stock(0), need(2, 5), need(2, 5, m="M-2")))
    rows = list(csv.reader(io.StringIO(to_csv(result).decode("utf-8-sig"))))
    assert "SYNTHETIC" in rows[0][0]
    assert rows[2][:2] == ["無法計算", "M-2"]
    assert rows[3][:4] == ["2027-03-08 前", "M-1", "'=鋁框", "2027-03-02"]
    sheet = load_workbook(io.BytesIO(to_xlsx(result))).worksheets[0]
    assert sheet["C4"].value == "'=鋁框" and sheet["C4"].data_type == "s"


def test_what_was_checked_and_does_not_stop_is_named() -> None:
    result = chase(
        day(
            1,
            *(stock(100), need(3, 50)),
            *(stock(0, m="M-2"), need(3, 50, m="M-2")),
            stock(5, m="M-3"),  # no work order needs it
        )
    )
    assert [p.name for p in result.without_stop] == ["=鋁框"]
    assert [i.material_id for i in result.items] == ["M-2"]
    assert result.materials_checked == 2
