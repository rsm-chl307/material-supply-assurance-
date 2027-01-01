"""The realistic month (ADR-073): shortages are rare, seen early and have a cause."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta
from typing import Any

import pytest

from synthetic_data.factory_month import HOLIDAYS, build_month

FIRST = date(2027, 1, 4)
Built = tuple[dict[str, bytes], dict[str, bytes], list[Any]]


@pytest.fixture(scope="module")
def built() -> Built:
    return build_month(1, FIRST)


def rows(erp: dict[str, bytes], day: date, table: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(erp[f"{day}/{table}.csv"].decode())))


def as_date(value: str) -> date:
    year, month, day = value.split("/")
    return date(int(year), int(month), int(day))


def first_lack(erp: dict[str, bytes], today: date) -> dict[str, int]:
    """Days until each material lacks, within 30 days. Worked out from the tables alone."""
    left = {
        r["item_no"]: int(r["qty"])
        for r in rows(erp, today, "stock")
        if r["item_no"][0] == "R" and r["warehouse_code"] == "W01"
    }
    change: dict[tuple[str, date], int] = {}
    for r in rows(erp, today, "work_order_material"):
        rest = int(r["required_qty"]) - int(r["issued_qty"])
        key = (r["item_no"], max(as_date(r["need_date"]), today))
        change[key] = change.get(key, 0) - rest
    item_of = {r["po_no"]: r["item_no"] for r in rows(erp, today, "purchase_order_line")}
    for r in rows(erp, today, "purchase_order_schedule"):
        due = as_date(r["due_date"])
        if due < today:
            continue
        usable = due + timedelta(days=1)
        while usable.weekday() > 4 or usable in HOLIDAYS:
            usable += timedelta(days=1)
        key = (item_of[r["po_no"]], usable)
        change[key] = change.get(key, 0) + int(r["ordered_qty"]) - int(r["received_qty"])
    lacks: dict[str, int] = {}
    for item, quantity in left.items():
        for i in range(31):
            quantity += change.get((item, today + timedelta(days=i)), 0)
            if quantity < 0:
                lacks[item] = i
                break
    return lacks


def test_the_same_seed_gives_the_same_bytes(built: Built) -> None:
    assert build_month(1, FIRST) == built


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_shortages_are_rare_and_seen_early(seed: int) -> None:
    _, erp, causes = build_month(seed, FIRST)
    planted = {c["material_id"] for c in causes}
    in_a_week = []
    in_a_month = []
    for i in range(30):
        lacks = first_lack(erp, FIRST + timedelta(days=i))
        assert set(lacks) <= planted  # no shortage without a cause
        assert 0 not in lacks.values()  # no line really stops
        in_a_week.append(len([d for d in lacks.values() if d <= 7]))
        in_a_month.append(len(lacks))
    assert max(in_a_week) <= 2
    assert in_a_week.count(0) >= 13  # none on many mornings, mostly none or one
    assert in_a_week.count(2) <= 3
    assert max(in_a_month) <= 6
    assert 3 <= sum(in_a_month) / 30 <= 5


def test_stock_is_never_negative_and_lines_run_on_sundays(built: Built) -> None:
    _, erp, _ = built
    sunday = FIRST + timedelta(days=13)
    for i in range(30):
        assert min(int(r["qty"]) for r in rows(erp, FIRST + timedelta(days=i), "stock")) >= 0
    made = {
        r["work_center"]
        for r in rows(erp, sunday, "production_report")
        if as_date(r["report_date"]) == sunday - timedelta(days=7)
    }
    assert made == {"WC-A"}
    last = rows(erp, FIRST + timedelta(days=29), "goods_receipt")
    assert all(as_date(r["entry_date"]).weekday() < 5 for r in last if r["movement"] == "RECEIPT")


def test_late_postings_reversals_and_a_failed_read(built: Built) -> None:
    example, erp, _ = built
    last = rows(erp, FIRST + timedelta(days=29), "goods_receipt")
    assert [r for r in last if r["entry_date"] > r["receipt_date"] and not r["reverses"]]
    numbers = {r["receipt_no"] for r in last}
    reversals = [r for r in last if r["movement"] == "REVERSAL"]
    assert reversals
    assert {r["reverses"] for r in reversals} <= numbers
    assert [name for name in erp if name.endswith("system_state.first.csv")]
    messages = [
        m
        for name, body in example.items()
        if name.startswith("messages/")
        for m in json.loads(body)
    ]
    assert 30 <= len(messages) <= 90
