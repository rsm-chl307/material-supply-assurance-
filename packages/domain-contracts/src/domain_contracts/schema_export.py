"""Export JSON Schema for every record contract (ADR-018: Pydantic is the source of truth,
JSON Schema is the exported form for non-Python consumers).

Usage: ``uv run python -m domain_contracts.schema_export schemas/``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from domain_contracts.base import SCHEMA_VERSION
from domain_contracts.demand import DemandRequirement
from domain_contracts.logistics import Shipment, ShipmentLine
from domain_contracts.master import (
    Material,
    MaterialSpecification,
    Plant,
    SpecificationVersion,
    Supplier,
    SupplierMaterial,
)
from domain_contracts.prediction import EtaPrediction
from domain_contracts.procurement import PurchaseOrder, PurchaseOrderLine
from domain_contracts.receiving import (
    GoodsReceipt,
    InventorySnapshot,
    IqcInspection,
    QaRelease,
    ReceiptLine,
)
from domain_contracts.risk import ActionRecommendation, RiskEvent
from domain_contracts.shortage import ShortageForecast
from domain_contracts.spec import (
    ComplianceCheck,
    ComplianceVerdict,
    ExceptionClause,
    RequirementAudit,
    SpecMeasurement,
    SpecRequirement,
)

RECORD_MODELS: tuple[type[BaseModel], ...] = (
    Supplier,
    Plant,
    Material,
    SupplierMaterial,
    MaterialSpecification,
    SpecificationVersion,
    PurchaseOrder,
    PurchaseOrderLine,
    Shipment,
    ShipmentLine,
    GoodsReceipt,
    ReceiptLine,
    IqcInspection,
    QaRelease,
    InventorySnapshot,
    DemandRequirement,
    EtaPrediction,
    ShortageForecast,
    RiskEvent,
    ActionRecommendation,
    SpecRequirement,
    ExceptionClause,
    SpecMeasurement,
    ComplianceCheck,
    ComplianceVerdict,
    RequirementAudit,
)


def render_schemas() -> dict[str, str]:
    """File name -> JSON text, deterministic (sorted keys, trailing newline)."""
    out: dict[str, str] = {}
    for model in RECORD_MODELS:
        schema = model.model_json_schema()
        schema["$comment"] = f"domain-contracts schema_version {SCHEMA_VERSION}; generated"
        out[f"{model.__name__}.schema.json"] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    return out


def write_schemas(target: Path) -> list[Path]:
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in render_schemas().items():
        path = target / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m domain_contracts.schema_export <output-dir>", file=sys.stderr)
        return 2
    for path in write_schemas(Path(argv[1])):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
