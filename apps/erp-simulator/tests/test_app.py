"""Local guard checks and rollback-only database cases for the ERP console."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from pydantic import TypeAdapter

from erp_simulator import app as console


def change(body: dict[str, Any]) -> dict[str, Any]:
    return console.change(TypeAdapter(console.Edit).validate_python(body))


def test_other_sites_cannot_write() -> None:
    client = TestClient(console.app)
    assert client.post("/api/pipeline").status_code == 403
    assert (
        client.post("/api/pipeline", headers={"Origin": "https://other.example"}).status_code == 403
    )
    assert (
        client.post("/api/pipeline", headers={"Origin": "http://127.0.0.1:8790"}).status_code == 403
    )


def test_missing_fields_and_local_page_guard() -> None:
    client = TestClient(console.app)
    origin = {"Origin": "http://127.0.0.1:5181"}
    assert client.post("/api/change", json={"kind": "due"}, headers=origin).status_code == 403
    answer = client.post(
        "/api/change",
        json={"kind": "due"},
        headers={**origin, "X-ERP-Simulator-Token": console.TOKEN},
    )
    assert answer.status_code == 422
    assert answer.json() == {"error": {"code": "invalid_input"}}


@pytest.mark.parametrize("quantity", ["0", "86400", "210"])
def test_work_order_quantity_is_not_parsed_as_a_date(quantity: str) -> None:
    body = TypeAdapter(console.Edit).validate_python(
        {
            "kind": "need",
            "wo_no": "WO-260171",
            "item_no": "RM-1183",
            "need_date": "2027/01/21",
            "required_qty": "250",
            "field": "required_qty",
            "value": quantity,
        }
    )
    assert body.value == Decimal(quantity)


def test_wrong_database_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_ERP_DEMO_SIM_URL", "postgresql://x@127.0.0.1/real_erp")
    with pytest.raises(RuntimeError, match="Only local msa_erp_demo"):
        console.database_url()


def test_failed_pipeline_has_no_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_ERP_DEMO_SIM_URL", "postgresql://x@127.0.0.1/msa_erp_demo")
    monkeypatch.setenv("MSA_ERP_DEMO_PIPELINE_URL", "postgresql://x@127.0.0.1/msa_erp_demo")

    def failed(*args: Any, **kwargs: Any) -> Any:
        return type("Result", (), {"returncode": 1, "stderr": "password=secret", "stdout": ""})()

    monkeypatch.setattr(subprocess, "run", failed)
    with pytest.raises(Exception, match="exit 1") as error:
        console.cli("run")
    assert "secret" not in str(error.value)


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    if not os.environ.get("MSA_ERP_DEMO_SIM_URL"):
        pytest.skip("MSA_ERP_DEMO_SIM_URL is unset; no PostgreSQL in CI")
    try:
        url = console.database_url()
        conn = psycopg.connect(url, row_factory=dict_row, autocommit=True)
    except (RuntimeError, psycopg.OperationalError):
        pytest.skip("local msa_erp_demo is unavailable")

    class Rollback(Exception):
        pass

    @contextmanager
    def borrowed() -> Iterator[psycopg.Connection[dict[str, Any]]]:
        yield conn

    try:
        with pytest.raises(Rollback), conn.transaction():
            monkeypatch.setattr(console, "connect", borrowed)
            yield conn
            raise Rollback
    finally:
        conn.close()


def test_stock_change_and_repeated_send(db: psycopg.Connection[dict[str, Any]]) -> None:
    row = console.one(db, "stock", {"item_no": "RM-1183", "warehouse_code": "W01"})
    system = db.execute("SELECT exported_at FROM erp.system_state").fetchone()
    assert system is not None
    old = row["qty"]
    answer = change({"kind": "stock", "item_no": "RM-1183", "expected": old, "value": old + 1})
    assert answer["after"]["W01"] == str(old + 1)
    with pytest.raises(Exception, match="Stock changed"):
        change({"kind": "stock", "item_no": "RM-1183", "expected": old, "value": old + 1})
    assert db.execute("SELECT exported_at FROM erp.system_state").fetchone() != system


def test_duplicate_and_negative_stock(db: psycopg.Connection[dict[str, Any]]) -> None:
    row = console.one(db, "stock", {"item_no": "RM-1183", "warehouse_code": "W01"})
    with pytest.raises(Exception, match="Quantity cannot be negative"):
        change({"kind": "stock", "item_no": "RM-1183", "expected": row["qty"], "value": -1})
    db.execute(
        "INSERT INTO erp.stock (item_no, warehouse_code, qty, uom) VALUES (%s,%s,%s,%s)",
        (row["item_no"], row["warehouse_code"], row["qty"], row["uom"]),
    )
    with pytest.raises(Exception, match="found 2"):
        change({"kind": "stock", "item_no": "RM-1183", "expected": row["qty"], "value": 1})


def test_receipt_cannot_exceed_due(db: psycopg.Connection[dict[str, Any]]) -> None:
    row = db.execute(
        "SELECT * FROM erp.purchase_order_schedule WHERE ordered_qty > received_qty LIMIT 1"
    ).fetchone()
    assert row is not None
    with pytest.raises(Exception, match="exceeds"):
        change(
            {
                "kind": "receipt",
                "po_no": row["po_no"],
                "line_no": row["line_no"],
                "schedule_no": row["schedule_no"],
                "expected": row["received_qty"],
                "value": row["ordered_qty"] - row["received_qty"] + 1,
            }
        )


def test_receipt_and_rejection_move_stock_together(db: psycopg.Connection[dict[str, Any]]) -> None:
    row = db.execute(
        "SELECT s.*, l.item_no FROM erp.purchase_order_schedule s"
        " JOIN erp.purchase_order_line l USING (po_no, line_no)"
        " WHERE s.ordered_qty > s.received_qty AND l.item_no <> 'RM-1183' LIMIT 1"
    ).fetchone()
    assert row is not None
    before = db.execute(
        "SELECT qty FROM erp.stock WHERE item_no = %s AND warehouse_code = 'W02'",
        (row["item_no"],),
    ).fetchone()
    old_waiting = before["qty"] if before else 0
    received = change(
        {
            "kind": "receipt",
            "po_no": row["po_no"],
            "line_no": row["line_no"],
            "schedule_no": row["schedule_no"],
            "expected": row["received_qty"],
            "value": 1,
        }
    )
    lot = received["after"]["lot_no"]
    assert db.execute(
        "SELECT qty FROM erp.stock WHERE item_no = %s AND warehouse_code = 'W02'",
        (row["item_no"],),
    ).fetchone() == {"qty": old_waiting + 1}
    assert db.execute(
        "SELECT qty, result FROM erp.inspection_lot WHERE lot_no = %s", (lot,)
    ).fetchone() == {"qty": 1, "result": "OPEN"}
    rejected = change(
        {"kind": "inspection", "lot_no": lot, "expected": "OPEN", "value": "REJECTED"}
    )
    assert rejected["after"]["W02"] == str(old_waiting)
    assert db.execute(
        "SELECT qty FROM erp.stock WHERE item_no = %s AND warehouse_code = 'W09'",
        (row["item_no"],),
    ).fetchone() == {"qty": 1}


def test_due_need_and_safety_are_replace_only(db: psycopg.Connection[dict[str, Any]]) -> None:
    schedule = db.execute(
        "SELECT * FROM erp.purchase_order_schedule WHERE po_no = 'PO-2701029'"
    ).fetchone()
    assert schedule is not None
    first = schedule["first_due_date"]
    change(
        {
            "kind": "due",
            "po_no": schedule["po_no"],
            "line_no": schedule["line_no"],
            "schedule_no": schedule["schedule_no"],
            "expected": schedule["due_date"],
            "value": "2027-01-25",
        }
    )
    assert db.execute(
        "SELECT first_due_date, due_date FROM erp.purchase_order_schedule"
        " WHERE po_no = 'PO-2701029'"
    ).fetchone() == {"first_due_date": first, "due_date": "2027/01/25"}
    need = db.execute(
        "SELECT * FROM erp.work_order_material WHERE item_no = 'RM-1008'"
        " AND required_qty > issued_qty LIMIT 1"
    ).fetchone()
    assert need is not None
    change(
        {
            "kind": "need",
            "wo_no": need["wo_no"],
            "item_no": need["item_no"],
            "need_date": need["need_date"],
            "required_qty": need["required_qty"],
            "field": "required_qty",
            "value": need["required_qty"] + 1,
        }
    )
    planning = db.execute("SELECT * FROM erp.item_planning WHERE item_no = 'RM-1008'").fetchone()
    assert planning is not None
    change(
        {
            "kind": "safety",
            "item_no": planning["item_no"],
            "expected": planning["safety_stock"],
            "value": planning["safety_stock"] + 1,
        }
    )


def test_zero_work_order_quantity_respects_issued_quantity(
    db: psycopg.Connection[dict[str, Any]],
) -> None:
    empty_issue = db.execute(
        "SELECT * FROM erp.work_order_material WHERE issued_qty = 0 AND required_qty > 0 LIMIT 1"
    ).fetchone()
    assert empty_issue is not None
    request = {
        "kind": "need",
        "wo_no": empty_issue["wo_no"],
        "item_no": empty_issue["item_no"],
        "need_date": empty_issue["need_date"],
        "required_qty": empty_issue["required_qty"],
        "field": "required_qty",
        "value": "0",
    }
    assert change(request)["after"]["required_qty"] == "0"
    request.update(required_qty=0, value="86400")
    assert change(request)["after"]["required_qty"] == "86400"
    request.update(required_qty=86400, value="210")
    assert change(request)["after"]["required_qty"] == "210"
    issued = db.execute(
        "SELECT * FROM erp.work_order_material WHERE issued_qty > 0 LIMIT 1"
    ).fetchone()
    assert issued is not None
    request.update(
        wo_no=issued["wo_no"],
        item_no=issued["item_no"],
        need_date=issued["need_date"],
        required_qty=issued["required_qty"],
        value="0",
    )
    with pytest.raises(Exception, match="below issued"):
        change(request)


def test_database_interruption_is_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> Any:
        raise psycopg.OperationalError("password=secret")

    monkeypatch.setattr(console, "connect", broken)
    with pytest.raises(Exception, match="unavailable") as error:
        console.state("RM-1183")
    assert "secret" not in str(error.value)


def test_search_finds_material_by_name_number_order_and_work_order(
    db: psycopg.Connection[dict[str, Any]],
) -> None:
    name = console.state("定位膠帶")
    code = console.state("RM-1183")
    order = console.state("PO-2701029")
    work = console.state("WO-260171")
    assert "RM-1183" in {item["item_no"] for item in name["items"]}
    assert {item["item_no"] for item in code["items"]} == {"RM-1183"}
    assert {item["item_no"] for item in order["items"]} == {"RM-1316"}
    assert work["items"]
    assert {row["item_no"] for row in work["needs"]} == {item["item_no"] for item in work["items"]}
    assert all(row["ordered_qty"] > row["received_qty"] for row in order["orders"])
    assert all(row["result"] == "OPEN" for row in code["lots"])


def test_api_quantity_errors_have_stable_codes(db: psycopg.Connection[dict[str, Any]]) -> None:
    client = TestClient(
        console.app,
        headers={"Origin": "http://127.0.0.1:5181", "X-ERP-Simulator-Token": console.TOKEN},
    )
    row = db.execute(
        "SELECT * FROM erp.purchase_order_schedule WHERE ordered_qty > received_qty LIMIT 1"
    ).fetchone()
    assert row is not None
    too_much = client.post(
        "/api/change",
        json={
            "kind": "receipt",
            "po_no": row["po_no"],
            "line_no": row["line_no"],
            "schedule_no": row["schedule_no"],
            "expected": str(row["received_qty"]),
            "value": str(row["ordered_qty"] - row["received_qty"] + 1),
        },
    )
    assert too_much.status_code == 422
    assert too_much.json() == {"error": {"code": "receipt_exceeds_due"}}
    stock = console.one(db, "stock", {"item_no": "RM-1183", "warehouse_code": "W01"})
    negative = client.post(
        "/api/change",
        json={"kind": "stock", "item_no": "RM-1183", "expected": str(stock["qty"]), "value": -1},
    )
    assert negative.status_code == 422
    assert negative.json() == {"error": {"code": "negative_quantity"}}
