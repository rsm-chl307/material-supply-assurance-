"""Goods in inspection count from the day on which the inspection should be over (ADR-077)."""

from datetime import date
from decimal import Decimal

from domain_contracts.provenance import DataOrigin
from followup_contracts import (
    ActionCode,
    ChaseList,
    ChaseSettings,
    ErpSnapshot,
    InspectionLot,
    NextParty,
    StockRow,
    WorkOrderNeed,
)
from order_followup.chase.actions import with_actions
from order_followup.chase.calculate import DayData, build_list
from order_followup.chase.scenarios import compare

MONDAY = date(2027, 1, 11)
SETTINGS = ChaseSettings()  # usable one workday after the arrival


def morning(as_of: date, *lots: tuple[str, int, date], in_inspection: int = 100) -> DayData:
    """50 in stock; 40 are needed on the 14th and 40 on Monday the 18th."""
    return DayData(
        ErpSnapshot(
            as_of=as_of,
            data_origin=DataOrigin.SYNTHETIC,
            needs=tuple(
                WorkOrderNeed(
                    work_order_id=f"WO-{day}",
                    material_id="M",
                    need_date=date(2027, 1, day),
                    required_qty=Decimal(40),
                    issued_qty=Decimal(0),
                    unit="PCS",
                )
                for day in (14, 18)
            ),
            orders=(),
            stock=(
                StockRow(
                    material_id="M",
                    on_hand_qty=Decimal(50),
                    in_inspection_qty=Decimal(in_inspection),
                    unit="PCS",
                ),
            ),
            lots=tuple(
                InspectionLot(lot_no=n, material_id="M", quantity=Decimal(q), arrived_on=d)
                for n, q, d in lots
            ),
        )
    )


def listed(day: DayData, before: DayData | None = None) -> ChaseList:
    return with_actions(build_list(day, before, SETTINGS, MONDAY), day)


def test_goods_in_inspection_count_from_the_expected_day_and_the_list_names_the_last_day() -> None:
    chase = listed(morning(MONDAY, ("L1", 100, MONDAY)))
    assert chase.items == ()
    (waiting,) = chase.waiting_release
    assert waiting.lots[0].expected_on == date(2027, 1, 12)
    assert waiting.stop_date_if_not == date(2027, 1, 18)
    assert waiting.release_by == date(2027, 1, 15)  # the Friday before


def test_after_the_expected_day_they_do_not_count_and_quality_is_asked() -> None:
    day = morning(date(2027, 1, 13), ("L1", 100, MONDAY))
    chase = listed(day)
    (item,) = chase.items
    assert item.stop_date == date(2027, 1, 18)
    assert item.next_party is NextParty.QUALITY
    assert item.recommendation and item.recommendation.action is ActionCode.RELEASE_INSPECTION
    assert [lot.counts for lot in item.lots] == [False]
    assert chase.waiting_release == ()


def test_without_an_arrival_date_they_do_not_count() -> None:
    (item,) = listed(morning(MONDAY)).items
    assert item.stop_date == date(2027, 1, 18) and item.next_party is NextParty.QUALITY


def test_lots_never_count_for_more_than_the_stock_in_inspection() -> None:
    # 20 are left in inspection: 50 + 20 is less than the 80 that are needed.
    (item,) = listed(morning(MONDAY, ("L1", 100, MONDAY), in_inspection=20)).items
    assert item.missing_qty == 10


def test_an_arrival_never_brings_the_stop_forward_and_solves_it_as_received() -> None:
    before = morning(MONDAY, in_inspection=0)
    chase = listed(morning(date(2027, 1, 12), ("L1", 100, date(2027, 1, 12))), before)
    (item,) = chase.items
    assert item.stop_date is None and item.solved_reason == "RECEIVED"


def test_goods_that_change_nothing_are_not_mentioned() -> None:
    chase = listed(morning(MONDAY, ("L1", 20, MONDAY)))
    assert chase.items[0].stop_date == date(2027, 1, 18) and chase.waiting_release == ()


def test_the_present_scenario_equals_the_list() -> None:
    for arrived in (MONDAY, date(2027, 1, 7)):
        day = morning(MONDAY, ("L1", 100, arrived))
        stops = {i.material_id: i.stop_date for i in listed(day).items}
        present = compare(day, SETTINGS)[0]
        assert {s.material_id: s.stop_date for s in present.stops} == stops
