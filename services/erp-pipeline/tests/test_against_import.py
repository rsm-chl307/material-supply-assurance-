"""The follow-up marts against the file import, for the same generated mornings (ERP_PIPELINE §4).

Both sides are read from generated folders that are not in Git, so this skips without them. The
import code runs in its own environment (modules/order_followup), as a separate process: this
service does not import it. If needs, orders, stock and blocked materials are the same, the
shortage list is the same, because it is calculated from nothing else.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg.rows import TupleRow, dict_row

from erp_pipeline.run import run
from erp_pipeline.simulate import simulate

REPOSITORY = Path(__file__).parents[3]
# Another worktree has no generated data; then this names the folder data/synthetic to use.
GENERATED = Path(os.environ.get("MSA_SYNTHETIC_DIR", REPOSITORY / "data" / "synthetic"))
ERP_DAYS = GENERATED / "erp-demo"
FILE_DAYS = GENERATED / "followup-demo" / "days"


def test_marts_equal_the_file_import(db: psycopg.Connection[TupleRow]) -> None:
    if not ERP_DAYS.is_dir() or not FILE_DAYS.is_dir():
        pytest.skip(f"no generated mornings in {GENERATED} (MSA_SYNTHETIC_DIR)")
    if shutil.which("uv") is None:
        pytest.skip("uv is needed to run the import code in its own environment")
    module = str(REPOSITORY / "modules" / "order_followup")
    script = str(Path(__file__).with_name("import_files.py"))
    command = ["uv", "run", "--isolated", "--frozen", "--offline", "--project", module]
    command += ["python", script, str(FILE_DAYS)]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    imported: dict[str, Any] = json.loads(done.stdout)
    assert len(imported) == 10

    cursor = db.cursor(row_factory=dict_row)
    for name, files in imported.items():
        day = date.fromisoformat(name)
        simulate(db, ERP_DAYS, day)
        run(db)

        # Needs. The file may hold rows that are already issued; the mart holds open ones only.
        expected_needs: Counter[tuple[Any, ...]] = Counter()
        for n in files["snapshot"]["needs"]:
            required, issued = Decimal(n["required_qty"]), Decimal(n["issued_qty"])
            if required > issued:
                key = (n["work_order_id"], n["material_id"], n["product"], n["need_date"])
                expected_needs[(*key, required, issued, n["unit"])] += 1
        found_needs: Counter[tuple[Any, ...]] = Counter()
        cursor.execute("SELECT * FROM mart.followup_need WHERE as_of = %s", (day,))
        for n in cursor.fetchall():
            key = (n["work_order_id"], n["material_id"], n["product_no"], str(n["need_date"]))
            found_needs[(*key, n["required_qty"], n["issued_qty"], n["unit"])] += 1
        assert found_needs == expected_needs, name

        # Orders.
        expected_orders: set[tuple[Any, ...]] = set()
        for o in files["snapshot"]["orders"]:
            ordered, received = Decimal(o["ordered_qty"]), Decimal(o["received_qty"])
            if ordered > received:
                key = (o["po_id"], o["line_no"], o["schedule_no"], o["material_id"])
                values = (ordered, received, o["unit"], o["due_date"])
                price = (Decimal(o["unit_price"]) / Decimal(o["price_per"]), o["currency"])
                people = (o["supplier_id"], o["supplier_name"], o["buyer"])
                expected_orders.add((*key, *values, *price, *people))
        found_orders: set[tuple[Any, ...]] = set()
        cursor.execute("SELECT * FROM mart.followup_order WHERE as_of = %s", (day,))
        for o in cursor.fetchall():
            key = (o["po_id"], o["line_no"], o["schedule_no"], o["material_id"])
            values = (o["ordered_qty"], o["received_qty"], o["unit"], str(o["due_date"]))
            price = (o["unit_price"], o["currency"])
            people = (o["supplier_id"], o["supplier_name"], o["buyer_name"])
            found_orders.add((*key, *values, *price, *people))
        assert found_orders == expected_orders, name

        # Materials that cannot be calculated, and why.
        cursor.execute(
            "SELECT DISTINCT material_id, code FROM mart.followup_problem"
            " WHERE as_of = %s AND blocks",
            (day,),
        )
        found_blocked = {(p["material_id"], p["code"]) for p in cursor.fetchall()}
        assert found_blocked == {(material, code) for material, code in files["blocked"]}, name

        # Stock.
        expected_stock: set[tuple[Any, ...]] = set()
        for s in files["snapshot"]["stock"]:
            usable, waiting = Decimal(s["on_hand_qty"]), Decimal(s["in_inspection_qty"])
            expected_stock.add((s["material_id"], usable, waiting, s["unit"]))
        found_stock: set[tuple[Any, ...]] = set()
        cursor.execute("SELECT * FROM mart.followup_stock WHERE as_of = %s", (day,))
        for s in cursor.fetchall():
            row = (s["material_id"], s["on_hand_qty"], s["in_inspection_qty"], s["unit"])
            found_stock.add(row)
        assert found_stock == expected_stock, name
