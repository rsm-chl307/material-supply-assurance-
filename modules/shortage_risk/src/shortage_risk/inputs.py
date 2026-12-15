"""Input boundary: observed domain records + ``EtaPrediction`` records (shared contracts only).

Records are parsed and validated through ``domain_contracts``; nothing from another module's
internals is imported.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from domain_contracts.demand import DemandRequirement
from domain_contracts.logistics import Shipment, ShipmentLine
from domain_contracts.master import Material
from domain_contracts.prediction import EtaPrediction
from domain_contracts.procurement import PurchaseOrder, PurchaseOrderLine
from domain_contracts.provenance import DataOrigin
from domain_contracts.receiving import (
    InventorySnapshot,
    IqcInspection,
    QaRelease,
    ReceiptLine,
)


@dataclass(frozen=True, slots=True)
class Inputs:
    as_of: datetime
    data_origin: DataOrigin
    input_version: str
    materials: list[Material]
    snapshots: list[InventorySnapshot]
    demand: list[DemandRequirement]
    purchase_orders: list[PurchaseOrder]
    po_lines: list[PurchaseOrderLine]
    shipments: list[Shipment]
    shipment_lines: list[ShipmentLine]
    receipt_lines: list[ReceiptLine]
    inspections: list[IqcInspection]
    releases: list[QaRelease]
    predictions: list[EtaPrediction]


def _load[M: BaseModel](path: Path, model: type[M]) -> list[M]:
    with path.open(encoding="utf-8") as fh:
        return [model.model_validate_json(line) for line in fh if line.strip()]


def load_dataset(dataset_dir: Path, predictions_path: Path) -> Inputs:
    manifest: dict[str, Any] = json.loads((dataset_dir / "manifest.json").read_text("utf-8"))
    obs = dataset_dir / "observed"
    return Inputs(
        as_of=datetime.fromisoformat(manifest["as_of"]),
        data_origin=DataOrigin(manifest["data_origin"]),
        input_version=manifest["config_sha256"][:16],
        materials=_load(obs / "materials.jsonl", Material),
        snapshots=_load(obs / "inventory_snapshots.jsonl", InventorySnapshot),
        demand=_load(obs / "demand_requirements.jsonl", DemandRequirement),
        purchase_orders=_load(obs / "purchase_orders.jsonl", PurchaseOrder),
        po_lines=_load(obs / "purchase_order_lines.jsonl", PurchaseOrderLine),
        shipments=_load(obs / "shipments.jsonl", Shipment),
        shipment_lines=_load(obs / "shipment_lines.jsonl", ShipmentLine),
        receipt_lines=_load(obs / "receipt_lines.jsonl", ReceiptLine),
        inspections=_load(obs / "iqc_inspections.jsonl", IqcInspection),
        releases=_load(obs / "qa_releases.jsonl", QaRelease),
        predictions=_load(predictions_path, EtaPrediction),
    )
