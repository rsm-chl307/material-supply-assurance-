from __future__ import annotations

import csv
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from synthetic_data.erp_demo import COLUMNS, read_morning, write_erp
from synthetic_data.followup import write_followup

Rows = list[dict[str, str]]


@pytest.fixture(scope="module")
def folders(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    root = tmp_path_factory.mktemp("erp")
    write_followup(root / "example", root / "answers", 1, date(2027, 1, 4))
    write_erp(root / "example", root / "erp")
    return root / "example", root / "erp"


def table(folder: Path, name: str) -> Rows:
    with (folder / f"{name}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def mornings(folders: tuple[Path, Path]) -> list[tuple[Path, Path]]:
    example, erp = folders
    days = sorted(p.name for p in erp.iterdir() if p.is_dir())
    assert len(days) == 10
    return [(example / "days" / d, erp / d) for d in days]


def test_open_rows_are_those_of_the_example_files(folders: tuple[Path, Path]) -> None:
    for files, erp in mornings(folders):
        needs, orders, stock = read_morning(files)
        open_needs = Counter(
            (r["wo_no"], r["item_no"], r["need_date"], r["required_qty"], r["issued_qty"])
            for r in table(erp, "work_order_material")
            if int(r["issued_qty"]) < int(r["required_qty"])
        )
        assert open_needs == Counter(
            (n[0], n[2], n[4], n[5].replace(",", ""), n[6].replace(",", "")) for n in needs
        )
        # Also a doubled row and a date that does not exist are there as in the file.
        open_schedules = Counter(
            (r["po_no"], r["line_no"], r["schedule_no"], r["ordered_qty"], r["received_qty"])
            for r in table(erp, "purchase_order_schedule")
            if int(r["received_qty"]) < int(r["ordered_qty"])
        )
        assert open_schedules == Counter(
            (o[0], str(o[1]), str(o[2]), str(o[7]), str(o[8])) for o in orders
        )
        stock_rows = [r for r in table(erp, "stock") if r["warehouse_code"] != "W05"]
        assert [(r["item_no"], r["qty"], r["uom"]) for r in stock_rows] == [
            (s[0], s[3], s[4]) for s in stock
        ]
    dates = {
        r["due_date"] for _, erp in mornings(folders) for r in table(erp, "purchase_order_schedule")
    }
    assert "2027/02/30" in dates


def test_documents_fit_together(folders: tuple[Path, Path]) -> None:
    before: dict[str, list[tuple[str, ...]]] = {}
    for _, erp in mornings(folders):
        today = erp.name.replace("-", "/")
        not_maintained = {"item_planning", "item_supplier", "purchase_requisition"}
        not_maintained.add("inspection_lot")  # only the realistic month has them
        for name in COLUMNS:
            assert bool(table(erp, name)) == (name not in not_maintained), name
        # Receipts add up to what the schedules say was received.
        got: Counter[tuple[str, ...]] = Counter()
        for r in table(erp, "goods_receipt"):
            got[r["po_no"], r["line_no"], r["schedule_no"]] += int(r["qty"])
        for r in table(erp, "purchase_order_schedule"):
            key = (r["po_no"], r["line_no"], r["schedule_no"])
            assert got[key] == int(r["received_qty"]), key
        # Nobody makes more than planned, and a closed work order is complete.
        made: Counter[str] = Counter()
        for r in table(erp, "production_report"):
            made[r["wo_no"]] += int(r["good_qty"]) + int(r["scrap_qty"])
        for r in table(erp, "work_order"):
            assert made[r["wo_no"]] <= int(r["plan_qty"])
            assert (made[r["wo_no"]] == int(r["plan_qty"])) == (r["status"] == "CLOSED")
        # What was shipped, is shipped once.
        sent: Counter[str] = Counter()
        for r in table(erp, "shipment"):
            sent[r["so_no"]] += int(r["qty"])
        for r in table(erp, "sales_order_line"):
            assert sent[r["so_no"]] == int(r["shipped_qty"])
        # A work order names only customer orders that are there.
        sold = {r["so_no"] for r in table(erp, "sales_order_line")}
        assert {r["so_no"] for r in table(erp, "work_order")} <= sold | {""}
        # Documents lie before this morning and never change afterwards.
        for name, column in (
            ("goods_receipt", "receipt_date"),
            ("production_report", "report_date"),
            ("shipment", "ship_date"),
        ):
            rows = table(erp, name)
            assert all(r[column] < today for r in rows)
            now = [tuple(r.values()) for r in rows]
            assert set(before.get(name, [])) <= set(now)
            before[name] = now


def test_the_same_example_gives_the_same_bytes(folders: tuple[Path, Path], tmp_path: Path) -> None:
    example, erp = folders
    write_erp(example, tmp_path / "again")
    assert (tmp_path / "again/manifest.json").read_bytes() == (erp / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        write_erp(example, tmp_path / "again")
