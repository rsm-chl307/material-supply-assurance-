"""Connections. Only the demo database or a test database is accepted: SYNTHETIC data only."""

from __future__ import annotations

import os
import re

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import TupleRow

# The source tables of migrations 0001 and 0006; each has one file per day.
TABLES = (
    "system_state",
    "item",
    "buyer",
    "supplier",
    "customer",
    "bom",
    "warehouse",
    "stock",
    "work_center",
    "work_center_calendar",
    "routing",
    "sales_order_line",
    "shipment",
    "work_order",
    "work_order_material",
    "production_report",
    "purchase_order_line",
    "purchase_order_schedule",
    "goods_receipt",
    "item_planning",
    "item_supplier",
    "purchase_requisition",
    "inspection_lot",
)


class Refused(Exception):
    """The command cannot be carried out as it was given. Nothing was changed."""


def connect(variable: str) -> psycopg.Connection[TupleRow]:
    """Connect with the address in this environment variable. The address is never shown."""
    url = os.environ.get(variable, "").strip()
    if not url:
        raise Refused(f"{variable} is not set")
    try:
        name = str(conninfo_to_dict(url).get("dbname", ""))
    except psycopg.Error as error:
        raise Refused(f"{variable} is not a PostgreSQL address") from error
    if not re.fullmatch(r"msa_erp_demo(_test)?", name):
        raise Refused(f"database {name!r} is refused: only msa_erp_demo or msa_erp_demo_test")

    # Autocommit: every `with conn.transaction()` is one real transaction. Repeatable read: all
    # tables of the ERP are read as they were at one moment. ClientCursor: a .sql file with
    # several statements and parameters is sent as it is.
    conn = psycopg.connect(url, autocommit=True, cursor_factory=psycopg.ClientCursor)
    conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
    return conn
