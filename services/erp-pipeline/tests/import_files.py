"""Not a test: run by test_against_import.py in the environment of modules/order_followup.

Reads the three files of each morning with the import code of the follow-up tool and prints what
it gives as JSON. Columns and warehouses are taken as proposed, as a user would accept them.
"""

# The packages below are not installed in this service, so mypy cannot look into them here.
# mypy: ignore-errors

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from domain_contracts.provenance import DataOrigin
from followup_contracts import ChaseSettings
from order_followup.chase.calculate import DayData, material_states
from order_followup.chase.importer import (
    make_snapshot,
    propose_mapping,
    propose_warehouses,
    read_rows,
    warehouse_names,
)
from order_followup.chase.table import read_table

remembered: dict[str, Any] = {}
result: dict[str, Any] = {}
for folder in sorted(Path(sys.argv[1]).iterdir()):
    read: dict[Any, Any] = {}
    warehouses: dict[str, Any] = {}
    for kind in ("needs", "orders", "stock"):
        path = next(folder.glob(f"{kind}.*"))
        before = remembered.get(kind)
        table = read_table(kind, path.read_bytes(), before["columns"] if before else None)
        mapping, _ = propose_mapping(kind, table.columns, before)
        if kind == "stock":
            names = warehouse_names(table, mapping.get("warehouse"))
            warehouses = propose_warehouses(names, before["warehouses"] if before else {})
        read[kind] = read_rows(kind, table, mapping, warehouses)
        remembered[kind] = {"mapping": mapping, "columns": table.columns, "warehouses": warehouses}
    snapshot, problems = make_snapshot(
        date.fromisoformat(folder.name), DataOrigin.SYNTHETIC, read, warehouses
    )
    # The materials that the shortage list cannot calculate, with the reasons it gives.
    _, undetermined = material_states(DayData(snapshot, problems=problems), ChaseSettings())
    blocked: list[tuple[str, str]] = []
    for material in undetermined:
        for problem in material.problems:
            blocked.append((material.material_id, problem.code))
    result[folder.name] = {"snapshot": snapshot.model_dump(mode="json"), "blocked": blocked}
print(json.dumps(result, ensure_ascii=False))
