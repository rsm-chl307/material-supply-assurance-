"""Import of the three exports: hand-made files, one rule each. SYNTHETIC."""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import Workbook

from domain_contracts.provenance import DataOrigin
from followup_contracts import ErpSnapshot, OpenPoLine
from order_followup.chase.fields import KINDS, Kind, propose_warehouse
from order_followup.chase.importer import (
    FileRows,
    RowProblem,
    check_mapping,
    keep_schedule_numbers,
    make_snapshot,
    propose_mapping,
    propose_warehouses,
    read_rows,
    warehouse_names,
)
from order_followup.chase.table import (
    MAX_BYTES,
    ImportRefused,
    parse_date,
    parse_number,
    read_table,
)

NEEDS = "工單號,料號,需求日,應發量,已發量,單位\n"
ORDERS = "採購單號,項次,交期序,料號,廠商代號,訂購量,已交量,單位,預交日\n"
STOCK = "料號,倉別,庫存數量,單位\n"


def load(
    needs: str = NEEDS, orders: str = ORDERS, stock: str = STOCK
) -> tuple[ErpSnapshot, list[RowProblem]]:
    texts: dict[Kind, str] = {"needs": needs, "orders": orders, "stock": stock}
    files: dict[Kind, FileRows] = {}
    uses = {"原料倉": "USABLE", "待驗倉": "INSPECTION", "不良倉": "IGNORE"}
    for kind in KINDS:
        table = read_table(kind, texts[kind].encode())
        mapping, _ = propose_mapping(kind, table.columns, None)
        check_mapping(kind, table.columns, mapping)
        files[kind] = read_rows(kind, table, mapping, uses)  # type: ignore[arg-type]
    return make_snapshot(date(2027, 3, 1), DataOrigin.SYNTHETIC, files, uses)  # type: ignore[arg-type]


def found(problems: list[RowProblem]) -> list[tuple[str, int | None, bool]]:
    return [(p.problem.code, p.problem.row, p.blocks) for p in problems]


@pytest.mark.parametrize(
    "text",
    ["2027/1/8", "2027-01-08", "20270108", "116/01/08", "1160108", "民國116年1月8日", "2027.1.8"],
)
def test_dates_that_are_certain(text: str) -> None:
    assert parse_date(text) == date(2027, 1, 8)


@pytest.mark.parametrize(
    "text",
    ["01/08/2027", "27/01/08", "1/8", "2027/02/30", "46395", "9999/12/31", "1900/1/1", "後補"],
)
def test_dates_that_are_not_guessed(text: str) -> None:
    assert parse_date(text) is None


def test_numbers() -> None:
    good = {"1,100": "1100", "1,234,567.5": "1234567.5", "-3": "-3", "3-": "-3", "0": "0"}
    for text, value in good.items():
        assert parse_number(text) == Decimal(value)
    for text in ("1.100,5", "1,10", "12 PCS", "1E+3", "-", "=1+1"):
        assert parse_number(text) is None


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp950", "utf-16"])
@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_encodings_and_delimiters(encoding: str, delimiter: str) -> None:
    text = (STOCK + 'M-1,原料倉,"1,100",PCS\n').replace(",", delimiter)
    text = text.replace(f"1{delimiter}100", "1,100")
    table = read_table("stock", text.encode(encoding))
    assert table.columns == ["料號", "倉別", "庫存數量", "單位"]
    assert table.rows == [(2, ["M-1", "原料倉", "1,100", "PCS"])]


def test_excel_with_titles_dates_and_a_formula() -> None:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["未結採購單"])
    sheet.append(["列印時間 116/03/01 07:40"])
    sheet.append(["採購單號", "項次", "料號", "廠商代號", "訂購量", "單位", "預交日"])
    sheet.append(["PO-1", 1, 1001, "S-1", 0.1 + 0.2, "PCS", datetime(2027, 3, 9)])
    sheet.append([])
    sheet.append(["PO-1", 2, 1002, "S-1", "=1+1", "PCS", datetime(2027, 3, 9)])
    out = io.BytesIO()
    book.save(out)
    table = read_table("orders", out.getvalue())
    assert table.exported_at is not None
    assert table.exported_at.isoformat() == "2027-03-01T07:40:00+08:00"
    assert table.rows[0] == (4, ["PO-1", "1", "1001", "S-1", "0.3", "PCS", "2027-03-09"])
    # The formula has no stored result and is not calculated.
    assert table.rows[1] == (6, ["PO-1", "2", "1002", "S-1", "", "PCS", "2027-03-09"])


def test_files_that_are_refused() -> None:
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * 160_000_000)
    assert len(bomb.getvalue()) < 1_000_000
    cases = {
        "file_too_large": [b"a" * (MAX_BYTES + 1), bomb.getvalue()],
        "old_excel_format": [b"\xd0\xcf\x11\xe0" + b"0" * 100],
        "not_readable": [b"PK\x03\x04broken"],
        "no_table": [b"", b"only one word"],
        "too_many_rows": [STOCK.encode() + b"M-1,A,1,PCS\n" * 50_001],
    }
    for code, files in cases.items():
        for data in files:
            with pytest.raises(ImportRefused) as refused:
                read_table("stock", data)
            assert refused.value.code == code


def test_mapping_by_other_names() -> None:
    header = ["製令單號", "元件品號", "主件品號", "預計領料日", "需領用量", "已領用量", "單位"]
    mapping, problems = propose_mapping("needs", header, None)
    chosen = {name: column for name, column in mapping.items() if column}
    assert chosen == {
        "work_order_id": "製令單號",
        "material_id": "元件品號",
        "product": "主件品號",
        "need_date": "預計領料日",
        "required_qty": "需領用量",
        "issued_qty": "已領用量",
        "unit": "單位",
    }
    assert problems == []
    english = ["PO Number", "Line No.", "Material", "Vendor", "Order Quantity", "UoM", "Due Date"]
    mapping, problems = propose_mapping("orders", english, None)
    assert mapping["due_date"] == "Due Date" and mapping["line_no"] == "Line No."
    assert problems == []


def test_a_remembered_mapping_and_a_renamed_column() -> None:
    old = ["料號", "倉別", "帳", "另一數量", "單位"]
    remembered = {
        "columns": old,
        "mapping": {"material_id": "料號", "on_hand_qty": "帳", "unit": "單位", "warehouse": None},
    }
    mapping, problems = propose_mapping("stock", old, remembered)
    assert mapping["on_hand_qty"] == "帳"
    assert mapping["warehouse"] is None  # the user left it out
    assert problems == []

    # An unknown new name in place of the lost one is proposed, and said.
    mapping, problems = propose_mapping(
        "stock", ["料號", "倉別", "帳二", "另一數量", "單位"], remembered
    )
    assert mapping["on_hand_qty"] == "帳二"
    assert [(p.code, p.detail) for p in problems] == [("COLUMN_RENAMED", "on_hand_qty: 帳 -> 帳二")]

    # Two new names: not guessed.
    mapping, problems = propose_mapping("stock", ["料號", "甲", "乙", "單位"], remembered)
    assert mapping["on_hand_qty"] is None
    assert [p.code for p in problems] == ["COLUMN_MISSING"]


def test_a_mapping_must_be_complete_and_certain() -> None:
    columns = ["a", "b", "c"]
    for mapping, code in (
        ({"material_id": "a", "on_hand_qty": "b"}, "mapping_incomplete"),
        ({"material_id": "a", "on_hand_qty": "b", "unit": "b"}, "mapping_column_twice"),
        ({"material_id": "a", "on_hand_qty": "b", "unit": "z"}, "mapping_unknown"),
    ):
        with pytest.raises(ImportRefused) as refused:
            check_mapping("stock", columns, mapping)
        assert refused.value.code == code


def test_warehouses() -> None:
    names = {
        "原料倉": "USABLE",
        "待驗倉": "INSPECTION",
        "IQC": "INSPECTION",
        "不良品倉": "IGNORE",
        "非良品倉": "IGNORE",
        "NG area": "IGNORE",
        "Incoming": None,
        "A03": None,
    }
    for name, use in names.items():
        assert propose_warehouse(name) == use
    assert propose_warehouses(["A03", "原料倉"], {"A03": "IGNORE"}) == {
        "A03": "IGNORE",
        "原料倉": "USABLE",
    }
    table = read_table("stock", (STOCK + "M-1,A03,1,PCS\nM-2,原料倉,1,PCS\n").encode())
    assert warehouse_names(table, "倉別") == ["A03", "原料倉"]


def test_the_warehouses_of_a_material() -> None:
    stock = (
        "M-1,原料倉,10,PCS\nM-1,待驗倉,4,PCS\nM-1,不良倉,99,PCS\n"
        "M-2,不良倉,7,PCS\nM-3,原料倉,-5,PCS\n"
    )
    snapshot, problems = load(stock=STOCK + stock)
    rows = [(s.material_id, int(s.on_hand_qty), int(s.in_inspection_qty)) for s in snapshot.stock]
    assert rows == [("M-1", 10, 4), ("M-3", -5, 0), ("M-2", 0, 0)]
    assert found(problems) == [
        ("ONLY_IN_IGNORED_WAREHOUSE", 5, False),
        ("NEGATIVE_STOCK", 6, False),
    ]
    assert all(p.problem.used for p in problems)


def test_a_row_that_cannot_be_used_blocks_its_material() -> None:
    needs = (
        "WO-1,M-1,後補,5,0,PCS\nWO-1,M-2,2027/3/2,五,0,PCS\nWO-1,,2027/3/2,5,0,PCS\n合計,,,10,,\n"
    )
    snapshot, problems = load(needs=NEEDS + needs)
    assert snapshot.needs == ()
    assert found(problems) == [
        ("BAD_DATE", 2, True),
        ("BAD_NUMBER", 3, True),
        ("MISSING_VALUE", 4, False),
        ("TOTAL_ROW", 5, False),
    ]
    assert [p.material_id for p in problems] == ["M-1", "M-2", None, None]


def test_duplicates_and_conflicts() -> None:
    orders = (
        "PO-1,1,1,M-1,S-1,10,0,PCS,2027/3/5\n"
        "PO-1,1,1,M-1,S-1,10,0,PCS,2027/3/5\n"  # the same row: once
        "PO-1,1,2,M-1,S-1,20,0,PCS,2027/3/9\n"  # another delivery of the line
        "PO-2,1,1,M-2,S-1,10,0,PCS,2027/3/5\n"
        "PO-2,1,1,M-2,S-1,30,0,PCS,2027/3/5\n"  # which quantity is right?
    )
    snapshot, problems = load(orders=ORDERS + orders)
    assert [(o.po_id, o.schedule_no, int(o.ordered_qty)) for o in snapshot.orders] == [
        ("PO-1", 1, 10),
        ("PO-1", 2, 20),
    ]
    assert found(problems) == [
        ("DUPLICATE_ROW", 3, False),
        ("CONFLICTING_ROWS", 5, True),
        ("CONFLICTING_ROWS", 6, True),
    ]


def test_deliveries_without_a_schedule_column_are_numbered() -> None:
    header = "採購單號,項次,料號,廠商代號,訂購量,單位,預交日\n"
    rows = "PO-1,0010,M-1,S-1,10,PCS,2027/3/5\nPO-1,0010,M-1,S-1,20,PCS,2027/3/9\n"
    snapshot, problems = load(orders=header + rows)
    assert [(o.line_no, o.schedule_no) for o in snapshot.orders] == [(10, 1), (10, 2)]
    assert problems == []
    # The same day with another quantity is no second delivery for certain.
    snapshot, problems = load(orders=header + rows.replace("3/9", "3/5"))
    assert snapshot.orders == ()
    assert [p.problem.code for p in problems] == ["CONFLICTING_ROWS"] * 2


def test_two_stock_rows_count_together_only_with_a_lot() -> None:
    _, problems = load(stock=STOCK + "M-1,原料倉,10,PCS\nM-1,原料倉,20,PCS\n")
    assert [p.problem.code for p in problems] == ["CONFLICTING_ROWS"] * 2
    with_lot = "料號,倉別,批號,庫存數量,單位\nM-1,原料倉,A,10,PCS\nM-1,原料倉,B,20,PCS\n"
    snapshot, problems = load(stock=with_lot)
    assert snapshot.stock[0].on_hand_qty == 30 and problems == []


def test_different_units_are_not_added() -> None:
    needs, stock = "WO-1,M-1,2027/3/2,5,0,pcs\n", "M-1,原料倉,2,箱\n"
    _, problems = load(needs=NEEDS + needs, stock=STOCK + stock)
    assert found(problems) == [("DIFFERENT_UNITS", 2, True), ("DIFFERENT_UNITS", 2, True)]
    _, problems = load(needs=NEEDS + needs, stock=STOCK + stock.replace("箱", "PC"))
    assert problems == []


def test_an_unreadable_price_does_not_hide_the_delivery() -> None:
    header = ORDERS.strip() + ",單價,幣別\n"
    row = "PO-1,1,1,M-1,S-1,10,0,PCS,2027/3/5,面議,NTD\n"
    snapshot, problems = load(orders=header + row)
    assert snapshot.orders[0].unit_price is None and snapshot.orders[0].currency == "TWD"
    assert found(problems) == [("BAD_PRICE", 2, False)] and problems[0].problem.used


def workbook(*sheets: tuple[str, list[list[object]]]) -> bytes:
    book = Workbook()
    book.remove(book.worksheets[0])
    for title, rows in sheets:
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_sheets_with_the_same_header_are_one_table() -> None:
    header: list[object] = ["料號", "倉別", "庫存數量", "單位"]
    data = workbook(
        ("一廠", [header, ["M-1", "原料倉", 5, "PCS"]]),
        ("二廠", [["標題"], header, ["M-2", "原料倉", "x", "PCS"], ["M-1", "原料倉", 5, "PCS"]]),
        ("單價", [["料號", "單價"], ["M-1", 3]]),
        ("說明", [["由 ERP 匯出"]]),
    )
    table = read_table("stock", data)
    assert table.sheets == ["一廠", "二廠", "二廠"]
    assert [(p.code, p.detail, p.used) for p in table.problems] == [("OTHER_SHEET", "單價", False)]
    mapping, _ = propose_mapping("stock", table.columns, None)
    rows = read_rows("stock", table, mapping, {"原料倉": "USABLE"})
    assert [(p.problem.code, p.problem.row, p.problem.detail) for p in rows.problems] == [
        ("BAD_NUMBER", 3, "M-2: on_hand_qty: x [二廠]"),
        ("DUPLICATE_ROW", 4, "M-1: = 2 [一廠] [二廠]"),
    ]
    assert [r.material_id for r in rows.rows] == ["M-1"]


def test_one_sheet_is_not_named() -> None:
    table = read_table("stock", workbook(("A", [["料號", "庫存數量", "單位"], ["M-1", 1, "PCS"]])))
    assert table.sheets == [""] and table.problems == []


def test_a_component_twice_in_a_work_order_is_added_up() -> None:
    needs = (
        "WO-1,M-1,2027/3/2,5,0,PCS\nWO-1,M-1,2027/3/2,7,0,PCS\n"
        "WO-1,M-1,2027/3/4,5,0,PCS\nWO-1,M-1,2027/3/2,5,0,PCS\n"
    )
    snapshot, problems = load(needs=NEEDS + needs)
    assert [int(n.required_qty) for n in snapshot.needs] == [5, 7, 5]
    assert found(problems) == [("DUPLICATE_ROW", 5, False)]


def test_simplified_chinese_files() -> None:
    header = "工单号,物料编码,物料名称,需求日期,需求数量,已领数量,计量单位\n"
    text = header + "WO-1,M-1,铝框长边,2027/3/2,5,1,PCS\n"
    table = read_table("needs", text.encode("gb18030"))
    assert table.rows[0][1][2] == "铝框长边"
    mapping, problems = propose_mapping("needs", table.columns, None)
    assert problems == [] and mapping["issued_qty"] == "已领数量"
    # The bytes of these names are valid Big5 as well; only one reading has known names.
    both = "料号,仓库,库存数量,单位\nM-1,A,1,PCS\n".encode("gb18030")
    both.decode("cp950")
    assert read_table("stock", both).columns == ["料号", "仓库", "库存数量", "单位"]
    traditional = STOCK.encode("cp950")
    assert read_table("stock", traditional + b"M-1,A,1,PCS\n").columns[0] == "料號"
    assert propose_warehouse("待检仓") == "INSPECTION" and propose_warehouse("报废仓") == "IGNORE"


def test_a_point_that_may_separate_thousands_is_reported() -> None:
    stock = 'M-1,原料倉,1.900,PCS\nM-2,原料倉,"1,234",PCS\nM-3,原料倉,2.5,PCS\n'
    snapshot, problems = load(stock=STOCK + stock)
    assert snapshot.stock[0].on_hand_qty == Decimal("1.9")
    assert found(problems) == [("NUMBER_DOUBTFUL", 2, False)] and problems[0].problem.used
    _, problems = load(stock=STOCK + "M-1,原料倉,1.900,PCS\n")  # three decimals everywhere
    assert problems == []


Deliveries = list[tuple[int, int, int]]  # schedule number, day in March, quantity


def renumbered(before: Deliveries, now: Deliveries, highest: int) -> tuple[Deliveries, list[str]]:
    lines: list[tuple[OpenPoLine, ...]] = []
    for deliveries in (before, now):
        orders = [
            OpenPoLine(
                po_id="PO-1",
                line_no=1,
                schedule_no=number,
                material_id="M-1",
                supplier_id="S-1",
                supplier_name="S",
                ordered_qty=Decimal(quantity),
                unit="PCS",
                due_date=date(2027, 3, day),
            )
            for number, day, quantity in deliveries
        ]
        lines.append(tuple(orders))
    snapshot = ErpSnapshot(
        as_of=date(2027, 3, 1),
        data_origin=DataOrigin.SYNTHETIC,
        needs=(),
        orders=lines[1],
        stock=(),
    )
    line = ("PO-1", 1)
    result, problems = keep_schedule_numbers(snapshot, {line: list(lines[0])}, {line: highest})
    numbers = [(o.schedule_no, o.due_date.day, int(o.ordered_qty)) for o in result.orders]
    return numbers, [p.problem.code for p in problems]


@pytest.mark.parametrize(
    ("before", "now", "expected", "codes"),
    [
        # The first delivery is finished: the second stays the second.
        ([(1, 4, 5), (2, 8, 5)], [(1, 8, 5)], [(2, 8, 5)], []),
        # Another order of the rows.
        ([(1, 4, 5), (2, 8, 6)], [(1, 8, 6), (2, 4, 5)], [(2, 8, 6), (1, 4, 5)], []),
        # Moved to another day: known by its quantity.
        ([(1, 4, 5), (2, 8, 6)], [(1, 12, 6)], [(2, 12, 6)], []),
        # Date and quantity changed, one before and one now.
        ([(1, 4, 5), (2, 8, 6)], [(1, 4, 5), (2, 12, 9)], [(1, 4, 5), (2, 12, 9)], []),
        # Which of two equal ones was moved? Not guessed.
        ([(1, 4, 5), (2, 8, 5)], [(1, 12, 5)], [(4, 12, 5)], ["DELIVERY_NOT_MATCHED"]),
        # A delivery is added in front; nothing is lost, so nothing is reported.
        ([(1, 8, 5)], [(1, 4, 5), (2, 8, 5)], [(4, 4, 5), (1, 8, 5)], []),
    ],
)
def test_deliveries_keep_their_numbers(
    before: Deliveries, now: Deliveries, expected: Deliveries, codes: list[str]
) -> None:
    assert renumbered(before, now, highest=3) == (expected, codes)
