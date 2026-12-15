"""Input boundary: observed domain records, ``ShortageForecast`` and ``EtaPrediction`` records.

Every record is parsed and validated through ``packages/domain-contracts``. Nothing from another
module's internals is imported (AGENTS.md §12.4).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from domain_contracts.logistics import Shipment, ShipmentLine
from domain_contracts.master import Material, SupplierMaterial
from domain_contracts.prediction import EtaPrediction
from domain_contracts.procurement import PurchaseOrder, PurchaseOrderLine
from domain_contracts.provenance import DataOrigin
from domain_contracts.receiving import IqcInspection, QaRelease, ReceiptLine
from domain_contracts.shortage import ShortageForecast


@dataclass(frozen=True, slots=True)
class Inputs:
    as_of: datetime
    data_origin: DataOrigin
    input_version: str
    materials: list[Material]
    supplier_materials: list[SupplierMaterial]
    purchase_orders: list[PurchaseOrder]
    po_lines: list[PurchaseOrderLine]
    shipments: list[Shipment]
    shipment_lines: list[ShipmentLine]
    receipt_lines: list[ReceiptLine]
    inspections: list[IqcInspection]
    releases: list[QaRelease]
    forecasts: list[ShortageForecast]
    predictions: list[EtaPrediction]


def load_jsonl[M: BaseModel](path: Path, model: type[M]) -> list[M]:
    with path.open(encoding="utf-8") as fh:
        return [model.model_validate_json(line) for line in fh if line.strip()]


def load_inputs(dataset_dir: Path, forecasts_path: Path, predictions_path: Path) -> Inputs:
    manifest: dict[str, Any] = json.loads((dataset_dir / "manifest.json").read_text("utf-8"))
    obs = dataset_dir / "observed"
    return Inputs(
        as_of=datetime.fromisoformat(manifest["as_of"]),
        data_origin=DataOrigin(manifest["data_origin"]),
        input_version=manifest["config_sha256"][:16],
        materials=load_jsonl(obs / "materials.jsonl", Material),
        supplier_materials=load_jsonl(obs / "supplier_materials.jsonl", SupplierMaterial),
        purchase_orders=load_jsonl(obs / "purchase_orders.jsonl", PurchaseOrder),
        po_lines=load_jsonl(obs / "purchase_order_lines.jsonl", PurchaseOrderLine),
        shipments=load_jsonl(obs / "shipments.jsonl", Shipment),
        shipment_lines=load_jsonl(obs / "shipment_lines.jsonl", ShipmentLine),
        receipt_lines=load_jsonl(obs / "receipt_lines.jsonl", ReceiptLine),
        inspections=load_jsonl(obs / "iqc_inspections.jsonl", IqcInspection),
        releases=load_jsonl(obs / "qa_releases.jsonl", QaRelease),
        forecasts=load_jsonl(forecasts_path, ShortageForecast),
        predictions=load_jsonl(predictions_path, EtaPrediction),
    )
