# ruff: noqa: RUF001
"""What unclear words are about, what is suggested, and prices of later orders. SYNTHETIC."""

from __future__ import annotations

from decimal import Decimal

import pytest
from test_replies_example import compare, orders, short
from test_replies_report import line_of, schedules

from followup_contracts import DateBasis, DifferenceField, LineStatus, Topic
from order_followup.replies import correct_line


@pytest.mark.parametrize(
    ("words", "topics", "price"),
    [
        ("單價改 6.5 元未稅", (Topic.PRICE,), "6.5"),
        ("做不出來了，要取消", (Topic.CANCEL,), None),
        ("3/25", (Topic.DATE,), None),
        ("單價要調漲", (Topic.PRICE,), None),
        ("交期 2027/3/25 到廠，單價改 15 元未稅", (Topic.PRICE,), "15"),
    ],
)
def test_the_topic_of_unclear_words(words: str, topics: tuple[Topic, ...], price: str) -> None:
    line = line_of(f"PO-4711 第2項{words}", "PO-4711", 2)
    assert line.unclear and line.topics == topics
    assert line.suggested_price == (None if price is None else Decimal(price))


@pytest.mark.parametrize(
    ("words", "days"),
    [
        ("3/25", ["2027-03-25"]),  # what does the day mean?
        ("3/25，單價改 15 元", ["2027-03-25"]),  # the change is one of the price
        ("3/25 出貨", []),  # it leaves on that day
        ("大約 3/25 到貨", []),
        ("3/20打樣給您看，OK後七天交貨", []),
        ("3/25 取消", []),
        ("3/18 先到 300 片", []),
    ],
)
def test_only_a_value_with_an_open_meaning_is_suggested(words: str, days: list[str]) -> None:
    line = line_of(f"PO-4711 第2項 {words}", "PO-4711", 2)
    assert not any(d.field is DifferenceField.DATE for d in line.differences)
    assert [str(d.promised_date) for d in line.suggested] == days


def test_the_same_day_as_another_line_is_shown() -> None:
    comparison = compare("PO-4711 第2項 3/24 到貨 → PO-4820同日")[0]
    unclear = [n.po_id for n in comparison.lines if n.status is LineStatus.UNCLEAR]
    assert unclear == ["PO-4820"] * 3


def test_a_price_of_later_orders() -> None:
    [price] = line_of("PO-4711 第2項下一批起單價 15 元", "PO-4711", 2).differences
    assert price.from_later and price.amount == Decimal(500)
    [price] = line_of("PO-4711 第2項單價 13 元", "PO-4711", 2).differences
    assert not price.from_later and price.amount == Decimal(-500)
    [price] = line_of("PO-4820 第2項單價 60 元", "PO-4820", 2).differences
    assert price.amount == Decimal(80)  # 10,000 pieces, 8 more per 1,000


def test_a_cancellation_without_a_line_is_named() -> None:
    comparison = compare("PO-4711 如期。\n另外有一批要取消")[0]
    assert [s.code for s in comparison.other_sentences] == ["CANCEL"]


def test_confirming_and_correcting() -> None:
    of_line = schedules("PO-4711", 2)
    unclear = line_of("PO-4711 第2項 3/25", "PO-4711", 2)
    confirmed = correct_line(of_line, unclear, list(unclear.suggested), None)
    assert short(confirmed) == "DATE 2027-03-25 +7"
    assert confirmed.deliveries[0].basis is DateBasis.ARRIVAL
    assert confirmed.differences[0].corrected_by is None  # still the supplier's value
    typed = correct_line(of_line, unclear, list(unclear.suggested), None, "Lin")
    assert typed.differences[0].corrected_by == "Lin"

    # Confirming the day does not swallow the price that is still open.
    both = line_of("PO-4711 第2項 3/25，單價改 15 元未稅", "PO-4711", 2)
    day_done = correct_line(of_line, both, list(both.suggested), None)
    assert day_done.topics == (Topic.PRICE,) and day_done.unclear
    assert day_done.suggested_price == Decimal(15)
    all_done = correct_line(of_line, day_done, [], Decimal(15), "Lin")
    assert not all_done.unclear and not all_done.topics

    # Another sum in the typed deliveries is one decision.
    two = [
        d.model_copy(update={"quantity": Decimal(200), "basis": DateBasis.ARRIVAL})
        for d in (unclear.suggested[0], confirmed.deliveries[0])
    ]
    two[1] = two[1].model_copy(update={"promised_date": orders()[2].due_date})
    split = correct_line(of_line, unclear, two, None, "Lin")
    assert [d.field.value for d in split.differences] == ["SPLIT"]
