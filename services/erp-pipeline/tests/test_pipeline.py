"""The way of the data in PostgreSQL. Everything is rolled back (see conftest)."""

from __future__ import annotations

import os
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg.rows import TupleRow, dict_row

from conftest import DAY, Tables, connect_or_skip, write_day
from erp_pipeline import run as run_module
from erp_pipeline.database import Refused, connect
from erp_pipeline.run import Busy, RunFailed, RunResult, run
from erp_pipeline.simulate import simulate
from erp_pipeline.status import status

Conn = psycopg.Connection[TupleRow]
VIEWS = (
    "followup_need",
    "followup_order",
    "followup_stock",
    "followup_problem",
    "supplier_delivery",
    "production_day",
    "capacity_week",
    "customer_order",
)


def take_over(conn: Conn, source: Path, tables: Tables, day: date = DAY) -> RunResult:
    write_day(source, tables, day)
    simulate(conn, source, day)
    return run(conn)


def mart(conn: Conn, view: str, day: date = DAY) -> list[dict[str, Any]]:
    cursor = conn.cursor(row_factory=dict_row)
    cursor.execute(
        f"SELECT * FROM mart.{view} v WHERE as_of = %s ORDER BY v::text".encode(), (day,)
    )
    return cursor.fetchall()


def blocked(conn: Conn) -> set[tuple[str, str]]:
    return {(p["material_id"], p["code"]) for p in mart(conn, "followup_problem") if p["blocks"]}


def test_good_morning_reaches_every_mart(db: Conn, tmp_path: Path, tables: Tables) -> None:
    result = take_over(db, tmp_path, tables)
    assert (result.as_of, result.problems, result.blocked_materials) == (DAY, 0, 0)

    needs = mart(db, "followup_need")
    assert [(n["work_order_id"], n["material_id"], n["open_qty"]) for n in needs] == [
        ("WO-2", "M-1", 120),
        ("WO-2", "M-2", 100),
    ]
    assert (needs[0]["material_name"], needs[0]["product_no"]) == ("Frame", "P-1")

    [order] = mart(db, "followup_order")  # the received schedule is not open
    assert (order["po_id"], order["line_no"], order["schedule_no"]) == ("PO-1", 1, 2)
    assert (order["open_qty"], order["due_date"]) == (80, date(2001, 2, 9))
    assert (order["supplier_name"], order["buyer_name"]) == ("Sun", "Buyer One")
    assert (order["unit_price"], order["currency"]) == (Decimal("2.5"), "TWD")

    stock = mart(db, "followup_stock")  # without scrap and without finished goods
    assert [(s["material_id"], s["on_hand_qty"], s["in_inspection_qty"]) for s in stock] == [
        ("M-1", 100, 30),
        ("M-2", 80, 0),
    ]

    [delivery] = mart(db, "supplier_delivery")
    assert (delivery["days_late_first"], delivery["days_late_present"]) == (3, -1)

    days = mart(db, "production_day")
    assert [(d["work_date"], d["planned_qty"], d["good_qty"], d["scrap_qty"]) for d in days] == [
        (date(2001, 1, 31), 20, 19, 1),
        (date(2001, 2, 2), 40, 10, 0),
    ]

    # 30 pieces are left, planned last week: 30 x 6 minutes and 30 x 3 minutes in this week.
    # The hours of last Friday are gone.
    weeks = mart(db, "capacity_week")
    assert [
        (w["work_center"], w["week_start"], w["needed_hours"], w["overdue_hours"]) for w in weeks
    ] == [("L-1", DAY, 3, 3), ("T-1", DAY, Decimal("1.5"), Decimal("1.5"))]
    assert [w["available_hours"] for w in weeks] == [24, 8]

    [sale] = mart(db, "customer_order")
    assert (sale["open_qty"], sale["promised_date"]) == (40, date(2001, 2, 15))
    assert (sale["work_orders"], sale["open_work_orders"]) == (["WO-1", "WO-2"], ["WO-2"])
    assert sale["last_ship_date"] == date(2001, 2, 1)


def test_a_number_leads_back_to_its_raw_row(db: Conn, tmp_path: Path, tables: Tables) -> None:
    tables["item"][0]["item_name"] = "  Frame "  # raw keeps the spaces, the mart does not
    result = take_over(db, tmp_path, tables)
    need = mart(db, "followup_need")[0]
    raw = db.execute(
        "SELECT payload FROM raw.source_row"
        " WHERE run_id = %s AND table_name = 'work_order_material' AND row_no = %s",
        (result.run_id, need["source_row"]),
    ).fetchall()
    assert raw[0][0]["wo_no"] == "WO-2"
    assert raw[0][0]["need_date"] == "2001/02/02"
    assert need["material_name"] == "Frame"
    names = db.execute(
        "SELECT payload ->> 'item_name' FROM raw.source_row"
        " WHERE run_id = %s AND table_name = 'item' AND payload ->> 'item_no' = 'M-1'",
        (result.run_id,),
    ).fetchall()
    assert names == [("  Frame ",)]


@pytest.mark.parametrize(
    ("table", "row", "field", "value", "material", "code"),
    [
        ("purchase_order_schedule", 1, "due_date", "2001/02/30", "M-1", "BAD_DATE"),
        ("purchase_order_schedule", 1, "due_date", "", "M-1", "MISSING_VALUE"),
        ("purchase_order_schedule", 1, "ordered_qty", -5, "M-1", "BAD_NUMBER"),
        ("purchase_order_schedule", 1, "ordered_qty", "NaN", "M-1", "BAD_NUMBER"),
        ("purchase_order_line", 0, "supplier_no", "", "M-1", "MISSING_VALUE"),
        ("work_order_material", 1, "need_date", "tomorrow", "M-1", "BAD_DATE"),
        ("work_order_material", 1, "issued_qty", "", "M-1", "MISSING_VALUE"),
        ("work_order_material", 1, "issued_qty", "Infinity", "M-1", "BAD_NUMBER"),
        ("stock", 0, "qty", "NaN", "M-1", "BAD_NUMBER"),
        ("stock", 0, "uom", "", "M-1", "MISSING_VALUE"),
        ("stock", 0, "warehouse_code", "W7", "M-1", "UNKNOWN_REFERENCE"),
        ("stock", 3, "uom", "ROLL", "M-2", "DIFFERENT_UNITS"),
        ("work_order_material", 2, "uom", "ROLL", "M-2", "DIFFERENT_UNITS"),
        ("item", 1, "uom", "ROLL", "M-2", "DIFFERENT_UNITS"),
        ("purchase_order_line", 0, "uom", "KG", "M-1", "DIFFERENT_UNITS"),
        ("stock", 3, "item_no", "M-3", "M-2", "NO_STOCK_ROW"),
    ],
)
def test_a_row_that_cannot_be_used_blocks_its_material(
    db: Conn,
    tmp_path: Path,
    tables: Tables,
    table: str,
    row: int,
    field: str,
    value: Any,
    material: str,
    code: str,
) -> None:
    tables[table][row][field] = value
    take_over(db, tmp_path, tables)
    assert (material, code) in blocked(db)
    assert {name for name, _ in blocked(db)} == {material}


def test_a_warehouse_of_unknown_use_blocks_all_that_lies_in_it(
    db: Conn, tmp_path: Path, tables: Tables
) -> None:
    tables["warehouse"][0]["usage_type"] = "ATTIC"
    take_over(db, tmp_path, tables)
    assert blocked(db) == {("M-1", "UNKNOWN_REFERENCE"), ("M-2", "UNKNOWN_REFERENCE")}


def test_an_unusable_stock_row_leaves_no_partial_stock(
    db: Conn, tmp_path: Path, tables: Tables
) -> None:
    tables["stock"][1]["qty"] = "NaN"  # the inspection row; the main warehouse row is good
    take_over(db, tmp_path, tables)
    assert [s["material_id"] for s in mart(db, "followup_stock")] == ["M-2"]


@pytest.mark.parametrize(
    ("table", "row", "field", "value", "code"),
    [
        # Finished rows: received, issued.
        ("purchase_order_schedule", 0, "due_date", "2001/02/30", "BAD_DATE"),
        ("work_order_material", 0, "need_date", "", "MISSING_VALUE"),
        # Values that the shortage list does not need.
        ("purchase_order_schedule", 1, "first_due_date", "2001/02/30", "BAD_DATE"),
        ("purchase_order_line", 0, "unit_price", -1, "BAD_PRICE"),
        ("purchase_order_line", 0, "currency", "dollars", "BAD_CURRENCY"),
        ("purchase_order_line", 0, "supplier_no", "S-9", "UNKNOWN_REFERENCE"),
        ("work_order_material", 1, "wo_no", "WO-9", "UNKNOWN_REFERENCE"),
        ("stock", 0, "qty", -3, "NEGATIVE_STOCK"),
    ],
)
def test_reported_but_the_material_can_be_calculated(
    db: Conn,
    tmp_path: Path,
    tables: Tables,
    table: str,
    row: int,
    field: str,
    value: Any,
    code: str,
) -> None:
    tables[table][row][field] = value
    take_over(db, tmp_path, tables)
    problems = mart(db, "followup_problem")
    assert [(p["code"], p["source_table"], p["material_id"]) for p in problems] == [
        (code, table, "M-1")
    ]
    assert blocked(db) == set()
    assert {n["material_id"] for n in mart(db, "followup_need")} == {"M-1", "M-2"}
    assert len(mart(db, "followup_order")) == 1


def test_doubled_and_contradicting_rows(db: Conn, tmp_path: Path, tables: Tables) -> None:
    schedule = tables["purchase_order_schedule"]
    schedule.append(dict(schedule[1]))
    take_over(db, tmp_path, tables)
    assert [o["open_qty"] for o in mart(db, "followup_order")] == [80]  # once
    assert [p["code"] for p in mart(db, "followup_problem")] == ["DUPLICATE_ROW"]
    assert blocked(db) == set()

    schedule[2]["due_date"] = "2001/02/20"
    take_over(db, tmp_path, tables)
    assert mart(db, "followup_order") == []
    assert blocked(db) == {("M-1", "CONFLICTING_ROWS")}


def test_a_material_twice_in_a_work_order_is_two_operations(
    db: Conn, tmp_path: Path, tables: Tables
) -> None:
    tables["work_order_material"].append(dict(tables["work_order_material"][1], required_qty=60))
    take_over(db, tmp_path, tables)
    open_rows = [n["open_qty"] for n in mart(db, "followup_need") if n["material_id"] == "M-1"]
    assert sorted(open_rows) == [20, 120]
    assert mart(db, "followup_problem") == []


def test_every_raw_row_is_good_or_refused(db: Conn, tmp_path: Path, tables: Tables) -> None:
    tables["stock"].append(dict(tables["stock"][0]))
    tables["stock"].append({"item_no": "", "warehouse_code": "W1", "qty": 1, "uom": "PCS"})
    result = take_over(db, tmp_path, tables)
    counts = db.execute(
        "SELECT raw_rows, good_rows, refused_rows FROM ops.table_count"
        " WHERE run_id = %s AND table_name = 'stock'",
        (result.run_id,),
    ).fetchone()
    assert counts == (7, 5, 2)
    without_material = [p for p in mart(db, "followup_problem") if p["material_id"] is None]
    assert [(p["code"], p["field"], p["blocks"]) for p in without_material] == [
        ("MISSING_VALUE", "item_no", False)
    ]


def test_a_day_again_gives_the_same_marts(db: Conn, tmp_path: Path, tables: Tables) -> None:
    tables["stock"][0]["qty"] = -4
    first = take_over(db, tmp_path, tables)
    before = {view: mart(db, view) for view in VIEWS}
    for rows in tables.values():
        rows.reverse()  # another order in the files is the same morning
    second = take_over(db, tmp_path, tables)
    assert second.run_id > first.run_id
    assert {view: mart(db, view) for view in VIEWS} == before
    left = db.execute(
        "SELECT count(*) FROM raw.source_row WHERE run_id = %s", (first.run_id,)
    ).fetchone()
    assert left == (0,)


def test_earlier_mornings_stay_and_a_short_table_is_reported(
    db: Conn, tmp_path: Path, tables: Tables
) -> None:
    take_over(db, tmp_path, tables)
    later = date(2001, 2, 6)
    tables["stock"] = tables["stock"][:2]
    take_over(db, tmp_path, tables, later)
    assert len(mart(db, "followup_stock")) == 2
    fell = [p for p in mart(db, "followup_problem", later) if p["code"] == "ROWS_FELL"]
    assert [(p["file"], p["found"], p["blocks"]) for p in fell] == [
        ("stock", "2 (before: 5)", False)
    ]


def test_a_failed_run_leaves_the_last_good_data(
    db: Conn, tmp_path: Path, tables: Tables, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = take_over(db, tmp_path / "source", tables)
    before = {view: mart(db, view) for view in VIEWS}

    # The last step of the next run breaks after everything else was written.
    broken = tmp_path / "sql"
    shutil.copytree(run_module.SQL_FOLDER, broken)
    with (broken / "05_check_day.sql").open("a") as file:
        file.write("SELECT 1 / 0;")
    monkeypatch.setattr(run_module, "SQL_FOLDER", broken)
    tables["stock"][0]["qty"] = 1
    with pytest.raises(RunFailed, match="division by zero"):
        take_over(db, tmp_path / "source", tables)

    assert {view: mart(db, view) for view in VIEWS} == before
    last = db.execute(
        "SELECT as_of, status, error FROM ops.run ORDER BY run_id DESC LIMIT 1"
    ).fetchone()
    assert last == (DAY, "FAILED", "division by zero")
    shown = db.execute("SELECT run_id FROM ops.day WHERE as_of = %s", (DAY,)).fetchone()
    assert shown == (good.run_id,)


def test_an_erp_without_a_day_fails(db: Conn) -> None:
    db.execute("DELETE FROM erp.system_state")
    with pytest.raises(RunFailed, match="0 rows instead of one"):
        run(db)
    db.execute("INSERT INTO erp.system_state VALUES ('2001/02/30', '')")
    with pytest.raises(RunFailed, match="is not a date"):
        run(db)


def test_a_killed_run_is_closed_by_the_next(db: Conn, tmp_path: Path, tables: Tables) -> None:
    killed = db.execute("INSERT INTO ops.run (status) VALUES ('RUNNING') RETURNING run_id")
    row = killed.fetchone()
    take_over(db, tmp_path, tables)
    state = db.execute("SELECT status, error FROM ops.run WHERE run_id = %s", row).fetchone()
    assert state == ("FAILED", "interrupted")


def test_two_runs_at_once_are_refused(db: Conn) -> None:
    with connect("MSA_ERP_DEMO_MIGRATOR_URL") as other:
        other.execute("SELECT pg_advisory_lock(%s)", (run_module.LOCK,))
        with pytest.raises(Busy):
            run(db)


def test_files_that_do_not_fit_change_nothing(db: Conn, tmp_path: Path, tables: Tables) -> None:
    write_day(tmp_path, tables)
    simulate(db, tmp_path, DAY)
    path = tmp_path / "2001-02-05" / "stock.csv"
    path.write_text("item_no,warehouse_code,qty\nM-1,W1,1\n")
    with pytest.raises(Refused, match="the header must be"):
        simulate(db, tmp_path, DAY)

    write_day(tmp_path, tables, date(2001, 2, 6))
    shutil.rmtree(tmp_path / "2001-02-05")
    (tmp_path / "2001-02-06").rename(tmp_path / "2001-02-05")
    with pytest.raises(Refused, match="does not say 2001/02/05"):
        simulate(db, tmp_path, DAY)
    assert db.execute("SELECT count(*) FROM erp.stock").fetchone() == (5,)
    assert db.execute("SELECT as_of FROM erp.system_state").fetchall() == [("2001/02/05",)]


def test_freshness_and_status(db: Conn, tmp_path: Path, tables: Tables) -> None:
    latest = date(2099, 1, 5)  # after every loaded morning
    tables["purchase_order_schedule"][1]["due_date"] = "2099/02/30"
    result = take_over(db, tmp_path, tables, latest)
    db.execute("DELETE FROM erp.system_state")
    with pytest.raises(RunFailed):
        run(db)

    cursor = db.cursor(row_factory=dict_row)
    [fresh] = cursor.execute("SELECT * FROM mart.freshness").fetchall()
    assert (fresh["as_of"], fresh["run_id"]) == (latest, result.run_id)
    assert (fresh["blocked_materials"], fresh["last_attempt_status"]) == (1, "FAILED")

    text = "\n".join(status(db))
    assert "stock: 5 = 5 + 0" in text
    assert (
        "[PO-1 / 1 / 2]: not a date of the calendar (due_date: 2099/02/30)"
        " -> M-1 cannot be calculated"
    ) in text


def test_each_role_has_its_rights_and_no_more(tmp_path: Path, tables: Tables) -> None:
    denied = psycopg.errors.InsufficientPrivilege
    write_day(tmp_path, tables)
    with (
        connect_or_skip("MSA_ERP_DEMO_SIM_URL") as sim,
        sim.transaction(force_rollback=True),
    ):
        simulate(sim, tmp_path, DAY)
        with pytest.raises(denied), sim.transaction():
            sim.execute("SELECT 1 FROM raw.source_row")

    with (
        connect_or_skip("MSA_ERP_DEMO_PIPELINE_URL") as pipeline,
        pipeline.transaction(force_rollback=True),
    ):
        if pipeline.execute("SELECT count(*) FROM erp.system_state").fetchone() == (1,):
            run(pipeline)
        with pytest.raises(denied), pipeline.transaction():
            pipeline.execute("DELETE FROM erp.stock")

    with connect_or_skip("MSA_ERP_DEMO_MART_URL") as reader:
        for view in (*VIEWS, "freshness"):
            reader.execute(f"SELECT * FROM mart.{view} LIMIT 1".encode())
        for table in ("erp.stock", "raw.source_row", "staging.stock", "core.stock", "ops.run"):
            with pytest.raises(denied):
                reader.execute(f"SELECT 1 FROM {table}".encode())


def test_no_test_row_is_left() -> None:
    if not os.environ.get("MSA_ERP_DEMO_PIPELINE_URL"):
        pytest.skip("MSA_ERP_DEMO_PIPELINE_URL is not set")
    with connect("MSA_ERP_DEMO_PIPELINE_URL") as conn:
        left = conn.execute(
            "SELECT count(*) FROM ops.day WHERE as_of < '2002-01-01' OR as_of > '2098-12-31'"
        ).fetchone()
        assert left == (0,)
