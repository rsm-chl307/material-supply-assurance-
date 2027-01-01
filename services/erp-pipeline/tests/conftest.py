"""Small hand-made source folders, and a database session that is always rolled back.

The SQL tests run in msa_erp_demo itself, as the owner of the tables, inside one transaction that
is rolled back: the functions under test open their own transactions, which become savepoints in
it. So no test row is ever visible to others, and the SQL needs no other schema names for tests.
The mornings of the tests lie in 2001, before every real one, so that "the good morning before" is
never a loaded one. All names and numbers are invented.
"""

from __future__ import annotations

import csv
import os
from collections.abc import Iterator
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg.rows import TupleRow

from erp_pipeline.database import connect

DAY = date(2001, 2, 5)  # a Monday

Tables = dict[str, list[dict[str, Any]]]

# One product of two materials, one open and one closed work order, one open purchase order.
GOOD: Tables = {
    "system_state": [{"as_of": "2001/02/05", "exported_at": "2001/02/05 07:40"}],
    "item": [
        {"item_no": "M-1", "item_name": "Frame", "item_type": "RM", "uom": "PCS"},
        {"item_no": "M-2", "item_name": "Film", "item_type": "RM", "uom": "M2"},
        {"item_no": "P-1", "item_name": "Module", "item_type": "FG", "uom": "PCS"},
    ],
    "buyer": [{"buyer_code": "B-1", "buyer_name": "Buyer One"}],
    "supplier": [
        {"supplier_no": "S-1", "supplier_name": "Sun", "currency": "TWD", "buyer_code": "B-1"}
    ],
    "customer": [{"customer_no": "C-1", "customer_name": "Roof"}],
    "bom": [
        {"parent_item": "P-1", "component_item": "M-1", "qty_per": 4},
        {"parent_item": "P-1", "component_item": "M-2", "qty_per": "2.5"},
    ],
    "warehouse": [
        {"warehouse_code": "W1", "warehouse_name": "Main", "usage_type": "AVAILABLE"},
        {"warehouse_code": "W2", "warehouse_name": "Check", "usage_type": "INSPECTION"},
        {"warehouse_code": "W5", "warehouse_name": "Goods", "usage_type": "FINISHED"},
        {"warehouse_code": "W9", "warehouse_name": "Scrap", "usage_type": "SCRAP"},
    ],
    "stock": [
        {"item_no": "M-1", "warehouse_code": "W1", "qty": 100, "uom": "PCS"},
        {"item_no": "M-1", "warehouse_code": "W2", "qty": 30, "uom": "PCS"},
        {"item_no": "M-1", "warehouse_code": "W9", "qty": 7, "uom": "PCS"},
        {"item_no": "M-2", "warehouse_code": "W1", "qty": 80, "uom": "M2"},
        {"item_no": "P-1", "warehouse_code": "W5", "qty": 12, "uom": "PCS"},
    ],
    "work_center": [
        {"work_center": "L-1", "work_center_name": "Line"},
        {"work_center": "T-1", "work_center_name": "Test"},
    ],
    "work_center_calendar": [
        {"work_center": "L-1", "work_date": "2001/02/02", "available_hours": 16},
        {"work_center": "L-1", "work_date": "2001/02/05", "available_hours": 16},
        {"work_center": "L-1", "work_date": "2001/02/06", "available_hours": 8},
        {"work_center": "T-1", "work_date": "2001/02/06", "available_hours": 8},
    ],
    "routing": [
        {"item_no": "P-1", "work_center": "L-1", "minutes_per_unit": 6},
        {"item_no": "P-1", "work_center": "T-1", "minutes_per_unit": 3},
    ],
    "sales_order_line": [
        {
            "so_no": "SO-1",
            "line_no": 1,
            "customer_no": "C-1",
            "item_no": "P-1",
            "order_qty": 60,
            "shipped_qty": 20,
            "uom": "PCS",
            "order_date": "2001/01/10",
            "promised_date": "2001/02/15",
        }
    ],
    "shipment": [
        {
            "ship_no": "SH-1",
            "so_no": "SO-1",
            "line_no": 1,
            "item_no": "P-1",
            "qty": 20,
            "ship_date": "2001/02/01",
        }
    ],
    "work_order": [
        {
            "wo_no": "WO-1",
            "item_no": "P-1",
            "work_center": "L-1",
            "so_no": "SO-1",
            "so_line_no": 1,
            "plan_qty": 20,
            "plan_date": "2001/01/31",
            "status": "CLOSED",
        },
        {
            "wo_no": "WO-2",
            "item_no": "P-1",
            "work_center": "L-1",
            "so_no": "SO-1",
            "so_line_no": 1,
            "plan_qty": 40,
            "plan_date": "2001/02/02",
            "status": "RELEASED",
        },
    ],
    "work_order_material": [
        {
            "wo_no": "WO-1",
            "item_no": "M-1",
            "need_date": "2001/01/31",
            "required_qty": 80,
            "issued_qty": 80,
            "uom": "PCS",
        },
        {
            "wo_no": "WO-2",
            "item_no": "M-1",
            "need_date": "2001/02/02",
            "required_qty": 160,
            "issued_qty": 40,
            "uom": "PCS",
        },
        {
            "wo_no": "WO-2",
            "item_no": "M-2",
            "need_date": "2001/02/02",
            "required_qty": 100,
            "issued_qty": 0,
            "uom": "M2",
        },
    ],
    "production_report": [
        {
            "report_no": "PR-1",
            "wo_no": "WO-1",
            "work_center": "L-1",
            "report_date": "2001/01/31",
            "good_qty": 19,
            "scrap_qty": 1,
            "run_hours": 2,
        },
        {
            "report_no": "PR-2",
            "wo_no": "WO-2",
            "work_center": "L-1",
            "report_date": "2001/02/02",
            "good_qty": 10,
            "scrap_qty": 0,
            "run_hours": 1,
        },
    ],
    "purchase_order_line": [
        {
            "po_no": "PO-1",
            "line_no": 1,
            "supplier_no": "S-1",
            "item_no": "M-1",
            "uom": "PCS",
            "unit_price": "2.5",
            "currency": "NTD",
            "buyer_code": "B-1",
            "order_date": "2001/01/02",
        }
    ],
    "purchase_order_schedule": [
        {
            "po_no": "PO-1",
            "line_no": 1,
            "schedule_no": 1,
            "ordered_qty": 50,
            "received_qty": 50,
            "due_date": "2001/01/26",
            "first_due_date": "2001/01/22",
            "confirmed_date": "2001/01/04",
            "shipped_date": "2001/01/24",
        },
        {
            "po_no": "PO-1",
            "line_no": 1,
            "schedule_no": 2,
            "ordered_qty": 90,
            "received_qty": 10,
            "due_date": "2001/02/09",
            "first_due_date": "2001/02/09",
            "confirmed_date": "2001/01/04",
            "shipped_date": "",
        },
    ],
    "goods_receipt": [
        {
            "receipt_no": "GR-1",
            "po_no": "PO-1",
            "line_no": 1,
            "schedule_no": 1,
            "item_no": "M-1",
            "qty": 50,
            "receipt_date": "2001/01/25",
            "entry_date": "2001/01/26",
            "movement": "RECEIPT",
            "reverses": "",
        }
    ],
    "item_planning": [
        {"item_no": "M-1", "safety_stock": 40, "receiving_days": 1, "planner": "Planner One"}
    ],
    "item_supplier": [
        {
            "item_no": "M-1",
            "supplier_no": "S-1",
            "priority": 1,
            "lead_days": 14,
            "min_qty": 20,
            "multiple_qty": 10,
            "unit_price": "2.5",
            "currency": "TWD",
            "status": "APPROVED",
        }
    ],
    "purchase_requisition": [
        {
            "pr_no": "PQ-1",
            "item_no": "M-1",
            "qty": 60,
            "uom": "PCS",
            "request_date": "2001/02/02",
            "need_date": "2001/02/20",
            "status": "OPEN",
            "po_no": "",
        }
    ],
    "inspection_lot": [
        {
            "lot_no": "QL-1",
            "receipt_no": "GR-1",
            "item_no": "M-1",
            "qty": 50,
            "lot_date": "2001/01/25",
            "result": "ACCEPTED",
        }
    ],
}


def write_day(source: Path, tables: Tables, day: date = DAY) -> None:
    """Write the CSV files of one morning. `system_state` gets this day."""
    folder = source / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    tables["system_state"][0]["as_of"] = f"{day:%Y/%m/%d}"
    for name, rows in tables.items():
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(GOOD[name][0]))
            writer.writeheader()
            writer.writerows(rows)


@pytest.fixture
def tables() -> Tables:
    """A copy of the good morning that a test may spoil."""
    return deepcopy(GOOD)


def connect_or_skip(variable: str) -> psycopg.Connection[TupleRow]:
    if not os.environ.get(variable):
        pytest.skip(f"{variable} is not set: this test needs the local database msa_erp_demo")
    return connect(variable)


@pytest.fixture
def db() -> Iterator[psycopg.Connection[TupleRow]]:
    with (
        connect_or_skip("MSA_ERP_DEMO_MIGRATOR_URL") as conn,
        conn.transaction(force_rollback=True),
    ):
        yield conn
