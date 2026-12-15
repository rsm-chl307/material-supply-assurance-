"""Fail-closed integrity checks for a generated observed dataset."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import cast

from domain_contracts.base import Record
from domain_contracts.demand import DemandRequirement
from domain_contracts.logistics import Shipment, ShipmentLine
from domain_contracts.master import Material, Plant, Supplier
from domain_contracts.procurement import PurchaseOrder, PurchaseOrderLine
from domain_contracts.receiving import (
    GoodsReceipt,
    InventorySnapshot,
    IqcInspection,
    QaRelease,
    ReceiptLine,
)
from domain_contracts.reconciliation import reconcile_chain
from synthetic_data.observe import ObservedDataset


def _rows[R: Record](ds: ObservedDataset, name: str, kind: type[R]) -> list[R]:
    rows = ds[name]
    if not all(isinstance(r, kind) for r in rows):
        raise TypeError(f"table {name} holds unexpected record types")
    return cast(list[R], rows)


def _missing(kind: str, ids: Iterable[str], known: set[str]) -> list[str]:
    return [f"{kind}: unknown reference {i}" for i in sorted(set(ids) - known)]


def validate(ds: ObservedDataset) -> list[str]:
    """Return every problem found; an empty list means the dataset is consistent."""
    plants = {p.plant_id for p in _rows(ds, "plants", Plant)}
    materials = {m.material_id for m in _rows(ds, "materials", Material)}
    suppliers = {s.supplier_id for s in _rows(ds, "suppliers", Supplier)}
    pos = _rows(ds, "purchase_orders", PurchaseOrder)
    po_lines = _rows(ds, "purchase_order_lines", PurchaseOrderLine)
    ships = _rows(ds, "shipments", Shipment)
    ship_lines = _rows(ds, "shipment_lines", ShipmentLine)
    receipts = _rows(ds, "goods_receipts", GoodsReceipt)
    receipt_lines = _rows(ds, "receipt_lines", ReceiptLine)
    inspections = _rows(ds, "iqc_inspections", IqcInspection)
    releases = _rows(ds, "qa_releases", QaRelease)
    snapshots = _rows(ds, "inventory_snapshots", InventorySnapshot)
    demand = _rows(ds, "demand_requirements", DemandRequirement)

    problems: list[str] = [
        f"{v.code}: {v.entity_id}: {v.detail}"
        for v in reconcile_chain(po_lines, ship_lines, receipt_lines, inspections, releases)
    ]
    problems += _missing("po.supplier", (p.supplier_id for p in pos), suppliers)
    problems += _missing("po.plant", (p.plant_id for p in pos), plants)
    problems += _missing("po_line.po", (ln.po_id for ln in po_lines), {p.po_id for p in pos})
    problems += _missing("po_line.material", (ln.material_id for ln in po_lines), materials)
    problems += _missing("shipment.supplier", (s.supplier_id for s in ships), suppliers)
    problems += _missing("shipment.plant", (s.destination_plant_id for s in ships), plants)
    problems += _missing(
        "shipment_line.shipment",
        (sl.shipment_id for sl in ship_lines),
        {s.shipment_id for s in ships},
    )
    problems += _missing(
        "receipt_line.receipt",
        (rl.receipt_id for rl in receipt_lines),
        {r.receipt_id for r in receipts},
    )
    problems += _missing("demand.material", (d.material_id for d in demand), materials)
    problems += _missing("demand.plant", (d.plant_id for d in demand), plants)
    problems += _missing("snapshot.material", (s.material_id for s in snapshots), materials)

    # No information from after as_of may leak into observed records.
    t = ds.as_of
    stamps: list[tuple[str, datetime | None]] = []
    stamps += [(r.receipt_id, r.received_at) for r in receipts]
    stamps += [(i.inspection_id, i.completed_at) for i in inspections]
    stamps += [(q.release_id, q.released_at) for q in releases]
    stamps += [(f"{s.plant_id}:{s.material_id}", s.as_of) for s in snapshots]
    problems += [
        f"future leak: {rid} at {ts.isoformat()}" for rid, ts in stamps if ts is not None and ts > t
    ]
    problems += [f"future leak: PO {p.po_id}" for p in pos if p.order_date > t.date()]
    return problems
