# ruff: noqa: RUF001
"""A doubt never becomes a suggestion, and half a number never a value. SYNTHETIC."""

from __future__ import annotations

import pytest
from test_replies_example import compare

DOUBTS = [
    "PO-4711 第2項您上次問的 3/18，答案是不行",
    "PO-4711 第2項 3/18 對我們來說太趕",
    "PO-4711 item 2: no chance to keep March 18",
    "PO-4711 第2項單價打 95 折",
    "PO-4711 第2項 3/18 很勉強",
    "PO-4711 第2項 3/18 我看懸了",
    "PO-4711 第2項 3/18 是老闆隨口講的",
    "PO-4711 第2項 3/18 再說吧",
    "PO-4711 第2項 3/18 只是理想狀況",
    "PO-4711 第2項 3/18 別抱太大期望",
    "PO-4711 第2項 3/18 恐怕有變數",
    "PO-4711 第2項 3/18 壓力很大",
    "PO-4711 第2項 3/18 那天我們尾牙",
    "PO-4711 第2項 3/18 機會渺茫",
    "PO-4711 第2項 3/18 業務答應的，工廠沒同意",
    "PO-4711 第2項您要的 3/18 我得問問主管",
    "PO-4711 第2項 3/18 有點危險",
    "PO-4711 第2項 3/18 是別家客戶的",
    "PO-4711 第2項 3/18 算我白講",
    "PO-4711 第2項 3/24 看船公司臉色",
    "PO-4711 item 2: March 18 is a stretch",
    "PO-4711 item 2: March 18 is wishful thinking",
    "PO-4711 item 2: March 18 looks tight",
    "PO-4711 item 2: forget March 18",
    "PO-4711 item 2: March 18 is out of the question",
    "PO-4711 item 2: we struggle with March 18",
    "PO-4711 item 2: March 18 is ambitious",
    "PO-4711 item 2: who promised you March 18?",
    "PO-4711 item 2: March 18 is off the table",
    "PO-4711 item 2: I doubt March 18",
    "PO-4711 item 2: March 24 if the vessel keeps its schedule",
    "PO-4711 item 2: March 18 is the day of our audit",
    "PO-4711 item 2: March 18 was for another customer",
    "PO-4711 item 2: 5% discount",
    "PO-4711 第2項單價打九折",
    "PO-4711 第2項單價 85 折優惠",
    "PO-4711 item 2: price 10 % off",
    "PO-4711 as ordered. Our plant burned down.",
    "PO-4711 如期。老闆跑路了",
    "PO-4711 all on time. Our union decides tomorrow.",
    "PO-4711 第2項 3/18 沒把握",
    "PO-4711 第2項 3/18 那班船滿了",
    "PO-4711 第2項 3/18 只有我一個人上班",
    "PO-4711 第2項 3/18 你想得美",
    "PO-4711 第2項 3/18 交貨的機率一半一半",
    "PO-4711 第2項上次那張 3/18 寫錯",
    "PO-4711 第2項 3/18 客人那邊先",
    "PO-4711 第2項單價打 9.5 折",
    "PO-4711 第2項單價可以給您 3% 折讓",
    "PO-4711 item 2: March 18 would be a miracle",
    "PO-4711 item 2: keep fingers crossed for March 18",
    "PO-4711 item 2: March 18 comes too soon",
    "PO-4711 item 2: March 18, you must be joking",
    "PO-4711 item 2: 2% cash discount",
    "PO-4711 item 2: March 18 is the last day of our lease",
    "PO-4711 如期。客戶搶貨中",
    "PO-4711 on schedule. Our boss is in hospital.",
    "PO-4711 第2項 3/18 是今天才知道的",
    "PO-4711 第2項 3/18 才有原料",
    "PO-4711 第2項 3/18 是原料到廠",
]
LATER_ORDERS = [
    "PO-4820 item 1 is confirmed. From the next order on, our price will be USD 78.50/pc.",
    "PO-4711 item 2 is confirmed. From the next order on, our price will be TWD 15.",
    "PO-4711 第2項如期。下一張訂單單價改為 15 元。",
    "PO-4711 第2項單價 15 元，往後都是這個價。",
    "PO-4711 第2項如期，之後的單單價 15 元。",
    "PO-4711 item 2 as ordered. The unit price is TWD 15 for future orders.",
    "PO-4711 item 2 as ordered. This concerns subsequent orders only. The unit price is TWD 15.",
    "PO-4711 第2項如期。以下是下一張訂單的條件。單價 15 元。",
    "PO-4711 item 2 OK. In future we must charge TWD 15 per pc.",
    "PO-4711 第2項如期交貨。今後單價為 15 元。",
    "PO-4711 第2項沒問題。下批起，單價 15 元。",
    "PO-4711 item 2: price TWD 15 (valid for upcoming orders)",
]
SCALES = [
    "PO-4711 item 2: price 13.40 is for 3000 pcs, for 1500 pcs it is 14.90",
    "PO-4711 item 2: price 13.40 is for 500 pcs, for 250 pcs it is 14.90",
    "PO-4711 第2項單價：1000 片 13 元，500 片 14.5 元",
    "PO-4711 第2項最低訂購量 800 片",
    "PO-4711 item 2: minimum order quantity 800 pcs",
    "PO-4711 第2項每箱 50 片裝",
    "PO-4711 item 2: packed in boxes of 50 pcs",
    "PO-4711 第2項滿 1000 片單價 13 元",
    "PO-4711 item 2: up to 500 pcs TWD 14.5, more than 500 pcs TWD 13",
    "PO-4711 第2項 500 片以上單價 13 元",
    "PO-4711 第2項單價：小量 15 元，大量 13 元",
    "PO-4711 item 2: MOQ 800 pcs at TWD 13",
    "PO-4711 item 2: 1 pallet = 250 pcs",
]
NUMBERS = [
    ("PO-4711 item 2: TWD 13,65 per pc", "13.65"),
    ("PO-4711 item 2: price TWD 13,5", "13.5"),
    ("PO-4711 item 2: price TWD 13.6.5", None),
    ("PO-4711 item 2: price TWD 1,23,4", None),
    ("PO-4711 item 2: price TWD 13'65", None),
    ("PO-4711 第2項單價 13,65 元", "13.65"),
    ("PO-4711 item 2 price TWD 14,250.5.1", None),
    ("PO-4711 第2項單價 13.5萬", None),
    ("PO-4711 第2項單價 13½ 元", None),
    ("PO-4711 item 2: price TWD 1.3e1", None),
    ("PO-4711 item 2: unit price 13 / 14 / 15 TWD", None),
]


@pytest.mark.parametrize("body", DOUBTS)
def test_a_doubt_is_shown_and_nothing_is_suggested(body: str) -> None:
    comparison = compare(body)[0]
    for line in comparison.lines:
        assert not line.differences and not line.suggested and line.suggested_price is None
    open_lines = [line for line in comparison.lines if line.unclear]
    assert open_lines or comparison.other_sentences or comparison.not_assigned


@pytest.mark.parametrize("body", LATER_ORDERS)
def test_the_price_of_later_orders_is_marked(body: str) -> None:
    lines = compare(body)[0].lines
    prices = [d for line in lines for d in line.differences if d.field.value == "PRICE"]
    assert prices or any(line.unclear for line in lines)
    assert all(price.from_later for price in prices)
    assert all(line.suggested_price is None for line in lines)


@pytest.mark.parametrize("body", SCALES)
def test_a_price_scale_is_a_question(body: str) -> None:
    comparison = compare(body)[0]
    for line in comparison.lines:
        assert not line.differences and line.suggested_price is None
    assert any(line.unclear for line in comparison.lines) or comparison.other_sentences


@pytest.mark.parametrize(("body", "price"), NUMBERS)
def test_a_number_is_taken_whole_or_not_at_all(body: str, price: str | None) -> None:
    [line] = [n for n in compare(body)[0].lines if n.line_no == 2 and n.po_id == "PO-4711"]
    assert line.unclear and not line.differences
    assert (None if line.suggested_price is None else str(line.suggested_price)) == price


def test_a_comma_before_three_digits_is_a_thousand() -> None:
    line = compare("PO-4711 第3項 2,000 片，3/22 到貨")[0].lines[2]
    assert line.status.value == "SAME"
