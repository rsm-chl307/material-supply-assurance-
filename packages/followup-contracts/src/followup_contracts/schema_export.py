"""Write the JSON Schemas: python -m followup_contracts.schema_export OUT_DIR"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from followup_contracts import SCHEMA_VERSION, ChaseList, ErpSnapshot, InternalReport, SupplierDraft


def render_schemas() -> dict[str, str]:
    out: dict[str, str] = {}
    for model in (ErpSnapshot, ChaseList, InternalReport, SupplierDraft):
        schema = model.model_json_schema()
        schema["$comment"] = f"followup-contracts schema_version {SCHEMA_VERSION}; generated"
        out[f"{model.__name__}.schema.json"] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    for name, content in render_schemas().items():
        (target / name).write_text(content, encoding="utf-8")
