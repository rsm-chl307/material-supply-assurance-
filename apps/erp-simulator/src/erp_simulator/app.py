"""A small local console for changing one morning of the simulated ERP (ADR-074)."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import threading
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

DAY = date(2027, 1, 14)
ROOT = Path(__file__).resolve().parents[4]
PIPELINE = ROOT / "services" / "erp-pipeline"
SOURCE = ROOT / "data" / "synthetic" / "erp-month"
GUARD = threading.RLock()
TOKEN = secrets.token_urlsafe(32)
HISTORY: list[dict[str, Any]] = []


def database_url() -> str:
    url = os.environ.get("MSA_ERP_DEMO_SIM_URL", "").strip()
    try:
        parts = conninfo_to_dict(url)
    except psycopg.Error as error:
        raise RuntimeError("MSA_ERP_DEMO_SIM_URL is not a PostgreSQL address") from error
    if parts.get("dbname") != "msa_erp_demo" or parts.get("host") not in ("127.0.0.1", "localhost"):
        raise RuntimeError("Only local msa_erp_demo is allowed")
    return url


def pipeline_url() -> str:
    url = os.environ.get("MSA_ERP_DEMO_PIPELINE_URL", "").strip()
    try:
        parts = conninfo_to_dict(url)
    except psycopg.Error as error:
        raise RuntimeError("MSA_ERP_DEMO_PIPELINE_URL is not a PostgreSQL address") from error
    if parts.get("dbname") != "msa_erp_demo" or parts.get("host") not in ("127.0.0.1", "localhost"):
        raise RuntimeError("Only local msa_erp_demo is allowed")
    return url


def connect() -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(database_url(), row_factory=dict_row, connect_timeout=3)


def one(
    conn: psycopg.Connection[dict[str, Any]], table: str, where: dict[str, Any]
) -> dict[str, Any]:
    """Find exactly one source row; duplicate keys must be resolved by a person."""
    predicates = sql.SQL(" AND ").join(
        sql.SQL("{} = %s").format(sql.Identifier(key)) for key in where
    )
    query = sql.SQL("SELECT ctid::text AS _ctid, * FROM erp.{} WHERE {}").format(
        sql.Identifier(table), predicates
    )
    rows = conn.execute(query, tuple(where.values())).fetchall()
    if len(rows) != 1:
        raise HTTPException(409, f"{table}: expected one matching row, found {len(rows)}")
    return rows[0]


def stock_slot(
    conn: psycopg.Connection[dict[str, Any]], item_no: str, warehouse_code: str
) -> dict[str, Any] | None:
    rows = conn.execute(
        "SELECT ctid::text AS _ctid, * FROM erp.stock WHERE item_no = %s AND warehouse_code = %s",
        (item_no, warehouse_code),
    ).fetchall()
    if len(rows) > 1:
        raise HTTPException(409, f"stock: expected at most one matching row, found {len(rows)}")
    return rows[0] if rows else None


def replace(
    conn: psycopg.Connection[dict[str, Any]],
    table: str,
    row: dict[str, Any],
    changes: dict[str, Any],
) -> None:
    """The simulator role has DELETE and INSERT, but no UPDATE permission."""
    old = dict(row)
    ctid = old.pop("_ctid")
    new = {**old, **changes}
    deleted = conn.execute(
        sql.SQL("DELETE FROM erp.{} WHERE ctid = %s::tid").format(sql.Identifier(table)),
        (ctid,),
    )
    if deleted.rowcount != 1:
        raise HTTPException(409, f"{table}: row changed; search again")
    columns = sql.SQL(", ").join(sql.Identifier(key) for key in new)
    values = sql.SQL(", ").join(sql.Placeholder() for _ in new)
    conn.execute(
        sql.SQL("INSERT INTO erp.{} ({}) VALUES ({})").format(
            sql.Identifier(table), columns, values
        ),
        tuple(new.values()),
    )


def number(value: Any) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as error:
        raise HTTPException(422, "A valid quantity is required") from error
    if not result.is_finite() or result < 0:
        raise HTTPException(422, "Quantity cannot be negative")
    return result


def erp_date(value: Any) -> str:
    try:
        return date.fromisoformat(str(value)).strftime("%Y/%m/%d")
    except ValueError as error:
        raise HTTPException(422, "A date in YYYY-MM-DD form is required") from error


def cli(*args: str) -> str:
    database_url()
    pipeline_url()
    result = subprocess.run(
        ["uv", "run", "msa-erp", *args],
        cwd=PIPELINE,
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    if result.returncode:
        # CLI errors can include connection addresses. Never return or log stderr.
        raise HTTPException(503, f"msa-erp {args[0]} failed (exit {result.returncode})")
    return result.stdout.strip()


app = FastAPI(title="Local synthetic ERP simulator", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_writes(request: Request, call_next: Any) -> Any:
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin not in ("http://127.0.0.1:8790", "http://localhost:8790"):
            return JSONResponse(
                {"detail": "Only this local page may change ERP data"}, status_code=403
            )
        if request.headers.get("x-erp-simulator-token") != TOKEN:
            return JSONResponse({"detail": "Page token missing"}, status_code=403)
    return await call_next(request)


@app.get("/")
def page() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/api/state")
def state(search: str = "") -> dict[str, Any]:
    term = search.strip().upper()[:60]
    try:
        with connect() as conn:
            system = conn.execute("SELECT * FROM erp.system_state").fetchall()
            if len(system) != 1:
                raise HTTPException(409, "ERP system_state is missing or duplicated")
            items = (
                conn.execute(
                    "SELECT item_no, item_name, uom FROM erp.item"
                    " WHERE item_no ILIKE %s OR item_name ILIKE %s ORDER BY item_no LIMIT 30",
                    (f"%{term}%", f"%{term}%"),
                ).fetchall()
                if term
                else []
            )
            orders = (
                conn.execute(
                    "SELECT l.po_no, l.line_no, l.item_no, s.schedule_no, s.ordered_qty,"
                    " s.received_qty, s.due_date, s.first_due_date FROM erp.purchase_order_line l"
                    " JOIN erp.purchase_order_schedule s USING (po_no, line_no)"
                    " WHERE l.po_no ILIKE %s OR l.item_no ILIKE %s"
                    " ORDER BY l.po_no, l.line_no, s.schedule_no LIMIT 40",
                    (f"%{term}%", f"%{term}%"),
                ).fetchall()
                if term
                else []
            )
            stock = (
                conn.execute(
                    "SELECT item_no, warehouse_code, qty, uom FROM erp.stock"
                    " WHERE item_no ILIKE %s ORDER BY item_no, warehouse_code LIMIT 40",
                    (f"%{term}%",),
                ).fetchall()
                if term
                else []
            )
            planning = (
                conn.execute(
                    "SELECT item_no, safety_stock FROM erp.item_planning"
                    " WHERE item_no ILIKE %s ORDER BY item_no LIMIT 30",
                    (f"%{term}%",),
                ).fetchall()
                if term
                else []
            )
            needs = (
                conn.execute(
                    "SELECT wo_no, item_no, need_date, required_qty, issued_qty"
                    " FROM erp.work_order_material WHERE (item_no ILIKE %s OR wo_no ILIKE %s)"
                    " AND required_qty > issued_qty ORDER BY need_date, wo_no LIMIT 50",
                    (f"%{term}%", f"%{term}%"),
                ).fetchall()
                if term
                else []
            )
            lots = (
                conn.execute(
                    "SELECT lot_no, receipt_no, item_no, qty, result FROM erp.inspection_lot"
                    " WHERE item_no ILIKE %s OR lot_no ILIKE %s"
                    " ORDER BY lot_no DESC LIMIT 30",
                    (f"%{term}%", f"%{term}%"),
                ).fetchall()
                if term
                else []
            )
        return {
            "as_of": system[0]["as_of"],
            "exported_at": system[0]["exported_at"],
            "items": items,
            "orders": orders,
            "stock": stock,
            "planning": planning,
            "needs": needs,
            "lots": lots,
            "history": HISTORY[-20:],
            "token": TOKEN,
        }
    except psycopg.Error as error:
        raise HTTPException(503, "Local ERP database is unavailable") from error


@app.post("/api/change")
def change(body: dict[str, Any]) -> dict[str, Any]:
    kind = body.get("kind")
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    with GUARD:
        try:
            with connect() as conn, conn.transaction():
                system = one(conn, "system_state", {"as_of": DAY.strftime("%Y/%m/%d")})
                if kind == "due":
                    key = {k: body[k] for k in ("po_no", "line_no", "schedule_no")}
                    row = one(conn, "purchase_order_schedule", key)
                    if row["due_date"] != body.get("expected"):
                        raise HTTPException(409, "Delivery date changed; search again")
                    value: str | Decimal = erp_date(body.get("value"))
                    if value == row["due_date"]:
                        raise HTTPException(409, "Delivery date is already this value")
                    before, after = {"due_date": row["due_date"]}, {"due_date": value}
                    replace(conn, "purchase_order_schedule", row, after)
                elif kind == "receipt":
                    key = {k: body[k] for k in ("po_no", "line_no", "schedule_no")}
                    row = one(conn, "purchase_order_schedule", key)
                    line = one(
                        conn, "purchase_order_line", {k: body[k] for k in ("po_no", "line_no")}
                    )
                    qty = number(body.get("value"))
                    if qty == 0 or row["received_qty"] != number(body.get("expected")):
                        raise HTTPException(
                            409, "Received quantity changed or is zero; search again"
                        )
                    if row["received_qty"] + qty > row["ordered_qty"]:
                        raise HTTPException(422, "Receipt exceeds the quantity still due")
                    stock = stock_slot(conn, line["item_no"], "W02")
                    stock_qty = stock["qty"] if stock else Decimal(0)
                    receipt_no = f"SIM-{secrets.token_hex(6).upper()}"
                    lot_no = f"QL-{secrets.token_hex(6).upper()}"
                    before = {"received_qty": row["received_qty"], "W02": stock_qty}
                    after = {
                        "received_qty": row["received_qty"] + qty,
                        "W02": stock_qty + qty,
                        "receipt_no": receipt_no,
                        "lot_no": lot_no,
                    }
                    replace(
                        conn,
                        "purchase_order_schedule",
                        row,
                        {"received_qty": after["received_qty"]},
                    )
                    conn.execute(
                        "INSERT INTO erp.goods_receipt (receipt_no,po_no,line_no,schedule_no,"
                        "item_no,qty,receipt_date,entry_date,movement,reverses)"
                        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'RECEIPT',NULL)",
                        (
                            receipt_no,
                            *key.values(),
                            line["item_no"],
                            qty,
                            DAY.strftime("%Y/%m/%d"),
                            DAY.strftime("%Y/%m/%d"),
                        ),
                    )
                    conn.execute(
                        "INSERT INTO erp.inspection_lot VALUES (%s,%s,%s,%s,%s,'OPEN')",
                        (lot_no, receipt_no, line["item_no"], qty, DAY.strftime("%Y/%m/%d")),
                    )
                    if stock:
                        replace(conn, "stock", stock, {"qty": after["W02"]})
                    else:
                        conn.execute(
                            "INSERT INTO erp.stock VALUES (%s, 'W02', %s, %s)",
                            (line["item_no"], after["W02"], line["uom"]),
                        )
                elif kind == "inspection":
                    row = one(conn, "inspection_lot", {"lot_no": body["lot_no"]})
                    if row["result"] != "OPEN" or body.get("expected") != "OPEN":
                        raise HTTPException(409, "Inspection lot is no longer open")
                    result = body.get("value")
                    if result not in ("ACCEPTED", "REJECTED"):
                        raise HTTPException(422, "Choose release or rejection")
                    waiting = one(
                        conn, "stock", {"item_no": row["item_no"], "warehouse_code": "W02"}
                    )
                    destination = "W01" if result == "ACCEPTED" else "W09"
                    target = stock_slot(conn, row["item_no"], destination)
                    target_qty = target["qty"] if target else Decimal(0)
                    if waiting["qty"] < row["qty"]:
                        raise HTTPException(422, "Inspected quantity exceeds stock in W02")
                    before = {"result": "OPEN", "W02": waiting["qty"], destination: target_qty}
                    after = {
                        "result": result,
                        "W02": waiting["qty"] - row["qty"],
                        destination: target_qty + row["qty"],
                    }
                    replace(conn, "inspection_lot", row, {"result": result})
                    replace(conn, "stock", waiting, {"qty": after["W02"]})
                    if target:
                        replace(conn, "stock", target, {"qty": after[destination]})
                    else:
                        conn.execute(
                            "INSERT INTO erp.stock VALUES (%s, %s, %s, %s)",
                            (row["item_no"], destination, after[destination], waiting["uom"]),
                        )
                elif kind == "stock":
                    row = one(conn, "stock", {"item_no": body["item_no"], "warehouse_code": "W01"})
                    if row["qty"] != number(body.get("expected")):
                        raise HTTPException(409, "Stock changed; search again")
                    value = number(body.get("value"))
                    if value == row["qty"]:
                        raise HTTPException(409, "Stock is already this value")
                    before, after = {"W01": row["qty"]}, {"W01": value}
                    replace(conn, "stock", row, {"qty": value})
                elif kind == "need":
                    key = {k: body[k] for k in ("wo_no", "item_no", "need_date", "required_qty")}
                    row = one(conn, "work_order_material", key)
                    if body.get("field") == "need_date":
                        value = erp_date(body.get("value"))
                    elif body.get("field") == "required_qty":
                        value = number(body.get("value"))
                        if value < row["issued_qty"]:
                            raise HTTPException(
                                422, "Required quantity cannot be below issued quantity"
                            )
                    else:
                        raise HTTPException(422, "Choose demand date or quantity")
                    field = str(body["field"])
                    if value == row[field]:
                        raise HTTPException(409, "Demand is already this value")
                    before, after = {field: row[field]}, {field: value}
                    replace(conn, "work_order_material", row, after)
                elif kind == "safety":
                    row = one(conn, "item_planning", {"item_no": body["item_no"]})
                    if row["safety_stock"] != number(body.get("expected")):
                        raise HTTPException(409, "Safety stock changed; search again")
                    value = number(body.get("value"))
                    if value == row["safety_stock"]:
                        raise HTTPException(409, "Safety stock is already this value")
                    before, after = {"safety_stock": row["safety_stock"]}, {"safety_stock": value}
                    replace(conn, "item_planning", row, after)
                else:
                    raise HTTPException(422, "Unknown operation")

                old_time = datetime.strptime(system["exported_at"], "%Y/%m/%d %H:%M")
                new_time = old_time + timedelta(minutes=1)
                if new_time.date() != DAY:
                    raise HTTPException(409, "No later export minute remains on this day")
                replace(
                    conn,
                    "system_state",
                    system,
                    {"exported_at": new_time.strftime("%Y/%m/%d %H:%M")},
                )
        except psycopg.Error as error:
            raise HTTPException(503, "Local ERP database is unavailable") from error
        entry = {
            "operation": kind,
            "before": before,
            "after": after,
            "exported_at": new_time.strftime("%Y/%m/%d %H:%M"),
        }
        HISTORY.append(json.loads(json.dumps(entry, default=str)))
        return HISTORY[-1]


@app.post("/api/pipeline")
def run_pipeline() -> dict[str, str]:
    with GUARD:
        try:
            with connect() as conn:
                row = conn.execute("SELECT as_of FROM erp.system_state").fetchall()
                if len(row) != 1 or row[0]["as_of"] != DAY.strftime("%Y/%m/%d"):
                    raise HTTPException(409, "Restore the 2027-01-14 morning first")
        except psycopg.Error as error:
            raise HTTPException(503, "Local ERP database is unavailable") from error
        return {"result": cli("run")}


@app.post("/api/restore")
def restore(body: dict[str, Any]) -> dict[str, str]:
    if body.get("confirm") != "RESTORE 2027-01-14":
        raise HTTPException(409, "Confirm the restore on the page")
    with GUARD:
        cli("simulate", "--source", str(SOURCE), "--day", DAY.isoformat())
        result = cli("run")
        HISTORY.clear()
        return {"result": result}


def serve() -> None:
    database_url()
    pipeline_url()
    uvicorn.run(app, host="127.0.0.1", port=8790)
