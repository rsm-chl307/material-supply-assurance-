"""Export stable JSON Schema artifacts from Pydantic source models."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from logistics_contracts.events import SCHEMA_VERSION, EventSubject, LogisticsEvent


def render_schemas() -> dict[str, str]:
    out: dict[str, str] = {}
    for model in (EventSubject, LogisticsEvent):
        schema = model.model_json_schema()
        schema["$comment"] = f"logistics-contracts schema_version {SCHEMA_VERSION}; generated"
        out[f"{model.__name__}.schema.json"] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m logistics_contracts.schema_export <output-dir>", file=sys.stderr)
        return 2
    target = Path(argv[1])
    target.mkdir(parents=True, exist_ok=True)
    for name, content in render_schemas().items():
        path = target / name
        path.write_text(content, encoding="utf-8")
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
