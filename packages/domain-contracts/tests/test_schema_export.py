"""The committed JSON Schemas must match the Pydantic models (ADR-018)."""

from __future__ import annotations

import json
from pathlib import Path

from domain_contracts.schema_export import RECORD_MODELS, render_schemas

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def test_every_record_model_exported() -> None:
    assert len(render_schemas()) == len(RECORD_MODELS)


def test_committed_schemas_up_to_date() -> None:
    rendered = render_schemas()
    committed = {p.name: p.read_text(encoding="utf-8") for p in SCHEMA_DIR.glob("*.schema.json")}
    hint = "regenerate: uv run python -m domain_contracts.schema_export schemas"
    assert set(committed) == set(rendered), hint
    for name, text in rendered.items():
        assert committed[name] == text, f"{name} is stale; regenerate the schemas"


def test_schemas_require_provenance() -> None:
    for text in render_schemas().values():
        schema = json.loads(text)
        assert "provenance" in schema["required"]
