"""The log of changes: a run reads only what differs, and everything when that is not enough."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import pytest

from conftest import DAY, Tables, write_day
from erp_pipeline.run import RunFailed, run
from erp_pipeline.simulate import simulate

NEXT = date(2001, 2, 6)
Conn = psycopg.Connection[tuple[Any, ...]]


def load(db: Conn, folder: Path, tables: Tables, day: date) -> None:
    write_day(folder, tables, day)
    simulate(db, folder, day)


def how(db: Conn, run_id: int) -> tuple[Any, ...] | None:
    return db.execute(
        "SELECT read_mode, changed_rows FROM ops.run WHERE run_id = %s", (run_id,)
    ).fetchone()


def image_is_the_erp(db: Conn) -> bool:
    row = db.execute(
        "SELECT (SELECT jsonb_agg(payload ORDER BY payload) FROM raw.image"
        " WHERE table_name = 'stock')"
        " = (SELECT jsonb_agg(to_jsonb(s) ORDER BY to_jsonb(s)) FROM erp.stock s)"
    ).fetchone()
    return row == (True,)


def test_the_second_day_reads_only_the_changes(db: Conn, tmp_path: Path, tables: Tables) -> None:
    load(db, tmp_path, tables, DAY)
    run(db)
    tables["stock"][0]["qty"] = 90
    tables["stock"].append(dict(tables["stock"][3]))  # a doubled row
    load(db, tmp_path, tables, NEXT)
    second = run(db)
    # The state and the stock row change, each as one row less and one more; and the doubled row.
    assert how(db, second.run_id) == ("CHANGES", 5)
    assert image_is_the_erp(db)


def test_a_failed_run_loses_no_change(db: Conn, tmp_path: Path, tables: Tables) -> None:
    load(db, tmp_path, tables, DAY)
    run(db)
    tables["stock"][0]["qty"] = 90
    load(db, tmp_path, tables, NEXT)
    db.execute("DELETE FROM erp.system_state")
    with pytest.raises(RunFailed):
        run(db)
    simulate(db, tmp_path, NEXT)
    assert run(db).as_of == NEXT
    assert image_is_the_erp(db)


def test_everything_is_read_on_sunday_and_when_rows_are_missing(
    db: Conn, tmp_path: Path, tables: Tables
) -> None:
    load(db, tmp_path, tables, DAY)
    run(db)
    db.execute("DELETE FROM raw.image WHERE table_name = 'stock'")
    load(db, tmp_path, tables, NEXT)
    assert (how(db, run(db).run_id) or ("",))[0] == "FULL"
    assert image_is_the_erp(db)
    load(db, tmp_path, tables, date(2001, 2, 11))
    assert (how(db, run(db).run_id) or ("",))[0] == "FULL"


def test_planning_suppliers_and_requisitions_reach_the_marts(
    db: Conn, tmp_path: Path, tables: Tables
) -> None:
    load(db, tmp_path, tables, DAY)
    run(db)
    day = (DAY,)
    assert db.execute(
        "SELECT material_id, safety_stock::int FROM mart.material_planning WHERE as_of = %s", day
    ).fetchall() == [("M-1", 40)]
    assert db.execute(
        "SELECT supplier_id, lead_days, min_qty::int, usual_days_late::int, deliveries"
        " FROM mart.material_supplier WHERE as_of = %s",
        day,
    ).fetchall() == [("S-1", 14, 20, 3, 1)]
    assert db.execute(
        "SELECT pr_no, qty::int FROM mart.open_requisition WHERE as_of = %s", day
    ).fetchall() == [("PQ-1", 60)]


def test_a_reversed_receipt_did_not_happen(db: Conn, tmp_path: Path, tables: Tables) -> None:
    receipt = tables["goods_receipt"][0]
    wrong = {**receipt, "receipt_no": "GR-0"}
    undo = {**receipt, "receipt_no": "GR-X", "movement": "REVERSAL", "reverses": "GR-0"}
    tables["goods_receipt"] = [wrong, undo, receipt]
    load(db, tmp_path, tables, DAY)
    run(db)
    found = db.execute("SELECT receipt_no FROM mart.supplier_delivery WHERE as_of = %s", (DAY,))
    assert found.fetchall() == [("GR-1",)]
