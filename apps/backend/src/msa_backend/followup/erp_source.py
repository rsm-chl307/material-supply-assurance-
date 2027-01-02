"""A morning from the marts of the ERP pipeline (ADR-072, docs/architecture/ERP_PIPELINE.md).

Read only. The database holds SYNTHETIC data only, and so do the snapshots made here.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from followup_contracts import (
    ApprovedSupplier,
    ErpSnapshot,
    ImportProblem,
    InspectionLot,
    MaterialPlanning,
    OpenPoLine,
    OpenRequisition,
    Part,
    StockRow,
    WorkOrderNeed,
)
from order_followup.chase.fields import Kind
from order_followup.chase.importer import RowProblem
from order_followup.chase.table import TAIPEI
from psycopg.rows import DictRow, dict_row

from domain_contracts.provenance import DataOrigin
from msa_backend.errors import ApiError
from msa_backend.followup.chase_routes import DaySource


def connect(url: str) -> psycopg.Connection[DictRow]:
    try:
        return psycopg.connect(url, row_factory=dict_row, connect_timeout=3)
    except psycopg.OperationalError as error:
        # The message of the driver can hold the address, so it is not passed on.
        raise ApiError(503, "erp_unreachable", "The ERP data cannot be read now") from error


def plain(number: Decimal) -> Decimal:
    """972 instead of 972.000000: the digits are printed in letters and exports."""
    return Decimal(f"{number.normalize():f}")


def read_morning(
    url: str, day: date
) -> tuple[ErpSnapshot, list[RowProblem], dict[Kind, DaySource]]:
    # 1. The rows of this morning.
    with connect(url) as conn:
        need_rows = conn.execute(
            "SELECT * FROM mart.followup_need WHERE as_of = %s ORDER BY source_row", (day,)
        ).fetchall()
        order_rows = conn.execute(
            "SELECT * FROM mart.followup_order WHERE as_of = %s ORDER BY source_row", (day,)
        ).fetchall()
        stock_rows = conn.execute(
            "SELECT * FROM mart.followup_stock WHERE as_of = %s ORDER BY material_id", (day,)
        ).fetchall()
        problem_rows = conn.execute(
            "SELECT * FROM mart.followup_problem WHERE as_of = %s"
            " ORDER BY source_table, source_row",
            (day,),
        ).fetchall()
        planning_rows = conn.execute(
            "SELECT * FROM mart.material_planning WHERE as_of = %s ORDER BY material_id", (day,)
        ).fetchall()
        supplier_rows = conn.execute(
            "SELECT * FROM mart.material_supplier WHERE as_of = %s"
            " ORDER BY material_id, priority, supplier_id",
            (day,),
        ).fetchall()
        request_rows = conn.execute(
            "SELECT * FROM mart.open_requisition WHERE as_of = %s ORDER BY pr_no", (day,)
        ).fetchall()
        lot_rows = conn.execute(
            "SELECT * FROM mart.open_inspection_lot WHERE as_of = %s ORDER BY lot_no", (day,)
        ).fetchall()
        found = conn.execute("SELECT exported_at FROM mart.day WHERE as_of = %s", (day,)).fetchone()
    # Without needs or stock the list would be empty, which reads as "nothing is missing".
    if found is None or not need_rows or not stock_rows:
        raise ApiError(404, "day_unknown", "The ERP pipeline has no data for this day")

    # 2. In the form of the contract.
    needs = [
        WorkOrderNeed(
            work_order_id=r["work_order_id"],
            material_id=r["material_id"],
            need_date=r["need_date"],
            required_qty=plain(r["required_qty"]),
            issued_qty=plain(r["issued_qty"]),
            unit=r["unit"],
            product=r["product_no"],
        )
        for r in need_rows
    ]
    orders = [
        OpenPoLine(
            po_id=r["po_id"],
            line_no=r["line_no"],
            schedule_no=r["schedule_no"],
            material_id=r["material_id"],
            supplier_id=r["supplier_id"],
            supplier_name=r["supplier_name"] or r["supplier_id"],
            ordered_qty=plain(r["ordered_qty"]),
            received_qty=plain(r["received_qty"]),
            unit=r["unit"],
            due_date=r["due_date"],
            unit_price=None if r["unit_price"] is None else plain(r["unit_price"]),
            currency=r["currency"],
            buyer=r["buyer_name"],
            shipped_date=r["shipped_date"],
        )
        for r in order_rows
    ]
    stock = [
        StockRow(
            material_id=r["material_id"],
            on_hand_qty=plain(r["on_hand_qty"]),
            in_inspection_qty=plain(r["in_inspection_qty"]),
            unit=r["unit"],
        )
        for r in stock_rows
    ]
    parts: dict[str, Part] = {}
    for r in [*need_rows, *order_rows, *stock_rows]:
        if r["material_name"] and r["material_id"] not in parts:
            parts[r["material_id"]] = Part(
                material_id=r["material_id"], name=r["material_name"], unit=r["unit"]
            )
    snapshot = ErpSnapshot(
        as_of=day,
        data_origin=DataOrigin.SYNTHETIC,
        needs=tuple(needs),
        orders=tuple(orders),
        stock=tuple(stock),
        parts=tuple(parts.values()),
        planning=tuple(
            MaterialPlanning(material_id=r["material_id"], safety_stock=plain(r["safety_stock"]))
            for r in planning_rows
        ),
        suppliers=tuple(
            ApprovedSupplier(
                material_id=r["material_id"],
                supplier_id=r["supplier_id"],
                supplier_name=r["supplier_name"] or r["supplier_id"],
                priority=r["priority"],
                lead_days=r["lead_days"],
                usual_days_late=r["usual_days_late"],
                min_qty=plain(r["min_qty"]),
                multiple_qty=plain(r["multiple_qty"]),
                unit_price=None if r["unit_price"] is None else plain(r["unit_price"]),
                currency=r["currency"],
            )
            for r in supplier_rows
        ),
        lots=tuple(
            InspectionLot(
                lot_no=r["lot_no"],
                material_id=r["material_id"],
                quantity=plain(r["qty"]),
                arrived_on=r["arrived_on"],
            )
            for r in lot_rows
        ),
        requisitions=tuple(
            OpenRequisition(
                request_id=r["pr_no"],
                material_id=r["material_id"],
                quantity=plain(r["qty"]),
                need_date=r["need_date"],
            )
            for r in request_rows
        ),
    )

    # 3. What could not be used, and where the rows come from.
    problems = [
        RowProblem(
            material_id=r["material_id"],
            blocks=r["blocks"],
            problem=ImportProblem(
                file=r["file"],
                row=r["source_row"],
                code=r["code"],
                detail=r["detail"],
                used=r["used"],
            ),
        )
        for r in problem_rows
    ]
    sources: dict[Kind, DaySource] = {}
    exported_at: datetime | None
    try:
        exported_at = datetime.strptime(found["exported_at"], "%Y/%m/%d %H:%M")
        exported_at = exported_at.replace(tzinfo=TAIPEI)
    except (TypeError, ValueError):
        exported_at = None  # the ERP does not say it in this form
    rows_of: dict[Kind, list[DictRow]] = {
        "needs": need_rows,
        "orders": order_rows,
        "stock": stock_rows,
    }
    for kind, rows in rows_of.items():
        # The number of a raw row can change from day to day without a change of the data.
        content = [{k: v for k, v in r.items() if k != "as_of" and "source" not in k} for r in rows]
        sources[kind] = DaySource(
            name="ERP",
            exported_at=exported_at,
            rows=len(rows),
            sha256=hashlib.sha256(repr(content).encode()).hexdigest(),
        )
    return snapshot, problems, sources


def read_freshness(url: str, shown: date | None) -> dict[str, Any]:
    """How the morning that is shown was read, its problems, and the runs before it. If the
    database is down, the page says so. The example may hold later mornings already: they are not
    mentioned."""
    try:
        conn = connect(url)
    except ApiError:
        return {"reachable": False}
    with conn:
        fresh = conn.execute("SELECT * FROM mart.freshness").fetchone()
        if fresh is not None and shown is not None and shown < fresh["as_of"]:
            fresh = conn.execute(
                "SELECT d.as_of, d.run_id, d.exported_at, d.finished_at,"
                " count(p.code) AS problems,"
                " count(DISTINCT p.material_id) FILTER (WHERE p.blocks) AS blocked_materials,"
                " 'SUCCEEDED' AS last_attempt_status, d.finished_at AS last_attempt_at,"
                " d.as_of AS last_attempt_as_of"
                " FROM mart.day d LEFT JOIN mart.followup_problem p USING (as_of)"
                " WHERE d.as_of = %s"
                " GROUP BY d.as_of, d.run_id, d.exported_at, d.finished_at",
                (shown,),
            ).fetchone()
        if fresh is None:
            return {"reachable": True, "last_run": None, "rows_with_problems": [], "runs": []}
        problems = conn.execute(
            "SELECT * FROM mart.followup_problem WHERE as_of = %s"
            " ORDER BY blocks DESC, material_id, source_table LIMIT 200",
            (fresh["as_of"],),
        ).fetchall()
        # A failed run knows no day; it stands between the others by its number.
        runs = conn.execute(
            "SELECT * FROM mart.recent_run WHERE run_id <= %s OR as_of IS NULL AND %s"
            " ORDER BY run_id DESC LIMIT 10",
            (fresh["run_id"], fresh["last_attempt_status"] != "SUCCEEDED"),
        ).fetchall()
    return {"reachable": True, "last_run": fresh, "rows_with_problems": problems, "runs": runs}
