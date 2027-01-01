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
from typing import Annotated, Any, Literal

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, model_validator

DAY = date(2027, 1, 14)
ROOT = Path(__file__).resolve().parents[4]
PIPELINE = ROOT / "services" / "erp-pipeline"
SOURCE = ROOT / "data" / "synthetic" / "erp-month"
GUARD = threading.RLock()
TOKEN = secrets.token_urlsafe(32)
HISTORY: list[dict[str, Any]] = []


class ChangeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DueChange(ChangeBody):
    kind: Literal["due"]
    po_no: str
    line_no: int
    schedule_no: int
    expected: str
    value: date


class ReceiptChange(ChangeBody):
    kind: Literal["receipt"]
    po_no: str
    line_no: int
    schedule_no: int
    expected: Decimal
    value: Decimal


class InspectionChange(ChangeBody):
    kind: Literal["inspection"]
    lot_no: str
    expected: Literal["OPEN"]
    value: Literal["ACCEPTED", "REJECTED"]


class StockChange(ChangeBody):
    kind: Literal["stock"]
    item_no: str
    expected: Decimal
    value: Decimal


class NeedChange(ChangeBody):
    kind: Literal["need"]
    wo_no: str
    item_no: str
    need_date: str
    required_qty: Decimal
    field: Literal["need_date", "required_qty"]
    value: date | Decimal

    @model_validator(mode="after")
    def value_matches_field(self) -> NeedChange:
        if self.field == "need_date" and not isinstance(self.value, date):
            raise ValueError("need_date requires a date")
        if self.field == "required_qty" and not isinstance(self.value, Decimal):
            raise ValueError("required_qty requires a quantity")
        return self


class SafetyChange(ChangeBody):
    kind: Literal["safety"]
    item_no: str
    expected: Decimal
    value: Decimal


Edit = Annotated[
    DueChange | ReceiptChange | InspectionChange | StockChange | NeedChange | SafetyChange,
    Field(discriminator="kind"),
]


class RestoreBody(ChangeBody):
    confirm: Literal["RESTORE 2027-01-14"]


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
    try:
        result = subprocess.run(
            ["uv", "run", "msa-erp", *args],
            cwd=PIPELINE,
            text=True,
            capture_output=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise HTTPException(503, "msa-erp did not finish") from error
    if result.returncode:
        # CLI errors can include connection addresses. Never return or log stderr.
        raise HTTPException(503, f"msa-erp {args[0]} failed (exit {result.returncode})")
    return result.stdout.strip()


app = FastAPI(title="Local synthetic ERP simulator", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.exception_handler(RequestValidationError)
def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    return JSONResponse({"error": {"code": "invalid_input"}}, status_code=422)


@app.exception_handler(HTTPException)
def failed_request(_request: Request, error: HTTPException) -> JSONResponse:
    message = str(error.detail)
    if "expected one matching row" in message or "expected at most one matching row" in message:
        code = "row_not_unique"
    elif "changed; search again" in message or "no longer open" in message:
        code = "stale_row"
    elif "already this value" in message:
        code = "unchanged_value"
    elif "exceeds the quantity still due" in message:
        code = "receipt_exceeds_due"
    elif "cannot be negative" in message:
        code = "negative_quantity"
    elif "below issued quantity" in message:
        code = "below_issued"
    elif "exceeds stock in W02" in message:
        code = "inspection_exceeds_waiting"
    elif "valid quantity" in message or "date in YYYY-MM-DD" in message:
        code = "invalid_input"
    elif "later export minute" in message:
        code = "export_day_full"
    elif "Restore the 2027-01-14" in message:
        code = "source_day_mismatch"
    elif "Confirm the restore" in message:
        code = "restore_confirmation"
    elif "msa-erp" in message:
        code = "source_update_failed"
    elif "database is unavailable" in message:
        code = "database_unavailable"
    else:
        code = "invalid_input" if error.status_code == 422 else "source_conflict"
    return JSONResponse({"error": {"code": code}}, status_code=error.status_code)


@app.middleware("http")
async def local_writes(request: Request, call_next: Any) -> Any:
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        allowed = os.environ.get(
            "MSA_ERP_SIM_ORIGINS", "http://127.0.0.1:5181,http://localhost:5181"
        ).split(",")
        if origin not in allowed:
            return JSONResponse({"error": {"code": "local_page_required"}}, status_code=403)
        if request.headers.get("x-erp-simulator-token") != TOKEN:
            return JSONResponse({"error": {"code": "page_token_missing"}}, status_code=403)
    return await call_next(request)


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
                    "SELECT i.item_no, i.item_name, i.uom FROM erp.item i"
                    " WHERE i.item_no ILIKE %s OR i.item_name ILIKE %s"
                    " OR EXISTS (SELECT 1 FROM erp.purchase_order_line l"
                    " WHERE l.item_no = i.item_no AND l.po_no ILIKE %s)"
                    " OR EXISTS (SELECT 1 FROM erp.work_order_material w"
                    " WHERE w.item_no = i.item_no AND w.wo_no ILIKE %s)"
                    " ORDER BY i.item_no LIMIT 30",
                    (f"%{term}%",) * 4,
                ).fetchall()
                if term
                else []
            )
            matched = [item["item_no"] for item in items]
            orders = (
                conn.execute(
                    "SELECT l.po_no, l.line_no, l.item_no, s.schedule_no, s.ordered_qty,"
                    " s.received_qty, s.due_date, s.first_due_date FROM erp.purchase_order_line l"
                    " JOIN erp.purchase_order_schedule s USING (po_no, line_no)"
                    " WHERE l.item_no = ANY(%s) AND s.ordered_qty > s.received_qty"
                    " ORDER BY l.po_no, l.line_no, s.schedule_no",
                    (matched,),
                ).fetchall()
                if matched
                else []
            )
            stock = (
                conn.execute(
                    "SELECT item_no, warehouse_code, qty, uom FROM erp.stock"
                    " WHERE item_no = ANY(%s) ORDER BY item_no, warehouse_code",
                    (matched,),
                ).fetchall()
                if matched
                else []
            )
            planning = (
                conn.execute(
                    "SELECT item_no, safety_stock FROM erp.item_planning"
                    " WHERE item_no = ANY(%s) ORDER BY item_no",
                    (matched,),
                ).fetchall()
                if matched
                else []
            )
            needs = (
                conn.execute(
                    "SELECT wo_no, item_no, need_date, required_qty, issued_qty"
                    " FROM erp.work_order_material WHERE item_no = ANY(%s)"
                    " AND required_qty > issued_qty ORDER BY need_date, wo_no",
                    (matched,),
                ).fetchall()
                if matched
                else []
            )
            lots = (
                conn.execute(
                    "SELECT lot_no, receipt_no, item_no, qty, result FROM erp.inspection_lot"
                    " WHERE item_no = ANY(%s) AND result = 'OPEN'"
                    " ORDER BY lot_no DESC",
                    (matched,),
                ).fetchall()
                if matched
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
def change(body: Edit) -> dict[str, Any]:
    values = body.model_dump(mode="json")
    kind = values["kind"]
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    material_id = ""
    reference = ""
    with GUARD:
        try:
            with connect() as conn, conn.transaction():
                current = conn.execute("SELECT as_of FROM erp.system_state").fetchall()
                if len(current) != 1 or current[0]["as_of"] != DAY.strftime("%Y/%m/%d"):
                    raise HTTPException(409, "Restore the 2027-01-14 morning first")
                system = one(conn, "system_state", {"as_of": DAY.strftime("%Y/%m/%d")})
                if kind == "due":
                    key = {k: values[k] for k in ("po_no", "line_no", "schedule_no")}
                    row = one(conn, "purchase_order_schedule", key)
                    line = one(
                        conn, "purchase_order_line", {k: values[k] for k in ("po_no", "line_no")}
                    )
                    material_id, reference = line["item_no"], values["po_no"]
                    if row["due_date"] != values.get("expected"):
                        raise HTTPException(409, "Delivery date changed; search again")
                    value: str | Decimal = erp_date(values.get("value"))
                    if value == row["due_date"]:
                        raise HTTPException(409, "Delivery date is already this value")
                    before, after = {"due_date": row["due_date"]}, {"due_date": value}
                    replace(conn, "purchase_order_schedule", row, after)
                elif kind == "receipt":
                    key = {k: values[k] for k in ("po_no", "line_no", "schedule_no")}
                    row = one(conn, "purchase_order_schedule", key)
                    line = one(
                        conn, "purchase_order_line", {k: values[k] for k in ("po_no", "line_no")}
                    )
                    material_id, reference = line["item_no"], values["po_no"]
                    qty = number(values.get("value"))
                    if qty == 0 or row["received_qty"] != number(values.get("expected")):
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
                    row = one(conn, "inspection_lot", {"lot_no": values["lot_no"]})
                    material_id, reference = row["item_no"], values["lot_no"]
                    if row["result"] != "OPEN" or values.get("expected") != "OPEN":
                        raise HTTPException(409, "Inspection lot is no longer open")
                    result = values.get("value")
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
                    material_id = values["item_no"]
                    row = one(
                        conn, "stock", {"item_no": values["item_no"], "warehouse_code": "W01"}
                    )
                    if row["qty"] != number(values.get("expected")):
                        raise HTTPException(409, "Stock changed; search again")
                    value = number(values.get("value"))
                    if value == row["qty"]:
                        raise HTTPException(409, "Stock is already this value")
                    before, after = {"W01": row["qty"]}, {"W01": value}
                    replace(conn, "stock", row, {"qty": value})
                elif kind == "need":
                    material_id, reference = values["item_no"], values["wo_no"]
                    key = {k: values[k] for k in ("wo_no", "item_no", "need_date", "required_qty")}
                    row = one(conn, "work_order_material", key)
                    if values.get("field") == "need_date":
                        value = erp_date(values.get("value"))
                    elif values.get("field") == "required_qty":
                        value = number(values.get("value"))
                        if value < row["issued_qty"]:
                            raise HTTPException(
                                422, "Required quantity cannot be below issued quantity"
                            )
                    else:
                        raise HTTPException(422, "Choose demand date or quantity")
                    field = str(values["field"])
                    if value == row[field]:
                        raise HTTPException(409, "Demand is already this value")
                    before, after = {field: row[field]}, {field: value}
                    replace(conn, "work_order_material", row, after)
                elif kind == "safety":
                    material_id = values["item_no"]
                    row = one(conn, "item_planning", {"item_no": values["item_no"]})
                    if row["safety_stock"] != number(values.get("expected")):
                        raise HTTPException(409, "Safety stock changed; search again")
                    value = number(values.get("value"))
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
                item = one(conn, "item", {"item_no": material_id})
        except psycopg.Error as error:
            raise HTTPException(503, "Local ERP database is unavailable") from error
        entry = {
            "operation": kind,
            "material_id": material_id,
            "material_name": item["item_name"],
            "unit": item["uom"],
            "reference": reference,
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
def restore(body: RestoreBody) -> dict[str, str]:
    with GUARD:
        cli("simulate", "--source", str(SOURCE), "--day", DAY.isoformat())
        result = cli("run")
        HISTORY.clear()
        return {"result": result}


def serve() -> None:
    database_url()
    pipeline_url()
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MSA_ERP_SIM_PORT", "8790")))
