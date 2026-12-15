"""Censor the simulated world to what an operator could observe at ``as_of``.

Nothing after ``as_of`` leaks into the observed records. Items still in progress are kept and
shown in their current state (right-censoring): open shipments, PENDING inspections and ON_HOLD
quantities. Their eventual outcomes exist only in the ground-truth tables.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from domain_contracts.base import Quantity, Record, Unit
from domain_contracts.demand import DemandCategory, DemandRequirement
from domain_contracts.logistics import (
    EtaStage,
    Shipment,
    ShipmentLine,
    ShipmentStatus,
    TransportMode,
)
from domain_contracts.master import (
    Material,
    MaterialSpecification,
    Plant,
    SpecificationVersion,
    SpecVersionStatus,
    Supplier,
    SupplierMaterial,
)
from domain_contracts.procurement import PurchaseOrder, PurchaseOrderLine
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from domain_contracts.receiving import (
    GoodsReceipt,
    IqcInspection,
    IqcResult,
    QaRelease,
    QaReleaseStatus,
    ReceiptLine,
)
from domain_contracts.receiving import InventorySnapshot as Snapshot
from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.world import ReceiptLineSim, ShipmentSim, World

# Output table order (also the file order in the written dataset).
TABLES: tuple[str, ...] = (
    "plants",
    "materials",
    "suppliers",
    "supplier_materials",
    "material_specifications",
    "specification_versions",
    "demand_requirements",
    "purchase_orders",
    "purchase_order_lines",
    "shipments",
    "shipment_lines",
    "goods_receipts",
    "receipt_lines",
    "iqc_inspections",
    "qa_releases",
    "inventory_snapshots",
)


@dataclass(slots=True)
class ObservedDataset:
    as_of: datetime
    tables: dict[str, list[Record]] = field(default_factory=lambda: {t: [] for t in TABLES})

    def __getitem__(self, name: str) -> list[Record]:
        return self.tables[name]

    def counts(self) -> dict[str, int]:
        return {name: len(rows) for name, rows in self.tables.items()}


class _Prov:
    """Caches Provenance objects: records with the same lineage share one immutable instance."""

    def __init__(self, as_of: datetime, config_sha: str) -> None:
        self.as_of = as_of
        self.ref = f"synthetic-config:{config_sha[:16]}"
        self._cache: dict[tuple[tuple[str, tuple[str, ...]], ...], Provenance] = {}

    def __call__(self, *lineage: tuple[str, tuple[str, ...]]) -> Provenance:
        key = tuple(lineage)
        prov = self._cache.get(key)
        if prov is None:
            prov = Provenance(
                data_origin=DataOrigin.SYNTHETIC,
                source_reference=self.ref,
                generated_by=GENERATOR_NAME,
                generator_version=__version__,
                recorded_at=self.as_of,
                field_lineage=tuple(
                    FieldLineage(
                        field=f,
                        data_origin=DataOrigin.SYNTHETIC,
                        derived_from=src,
                        note="simulated from assumption-based durations; see manifest",
                    )
                    for f, src in lineage
                ),
            )
            self._cache[key] = prov
        return prov


def _q(value: int, unit: Unit) -> Quantity:
    return Quantity(value=Decimal(value), unit=unit)


def _status(s: ShipmentSim, t: datetime) -> ShipmentStatus:
    checks = (
        (EtaStage.DESTINATION_INLAND, ShipmentStatus.DELIVERED),
        (EtaStage.IMPORT_CUSTOMS, ShipmentStatus.IMPORT_CLEARED),
        (EtaStage.MAIN_CARRIAGE, ShipmentStatus.ARRIVED_DISCHARGE_PORT),
    )
    for stage, status in checks:
        if s.stage_end(stage) <= t:
            return status
    if s.stages[EtaStage.MAIN_CARRIAGE][0] <= t:
        return ShipmentStatus.DEPARTED_ORIGIN
    return ShipmentStatus.BOOKED


def observe(world: World, as_of: datetime | None = None) -> ObservedDataset:
    t = as_of or world.config.as_of
    c = world.config
    prov = _Prov(t, c.sha256())
    plain = prov()
    out = ObservedDataset(t)
    T = out.tables
    mats = world.materials_by_id

    # master data ---------------------------------------------------------------------------
    T["plants"] += [Plant(plant_id=p.plant_id, name=p.name, provenance=plain) for p in world.plants]
    T["materials"] += [
        Material(
            material_id=m.material_id,
            family=m.family,
            name=m.name,
            base_unit=m.unit,
            encapsulant_type=m.encapsulant_type,
            is_critical=m.is_critical,
            provenance=plain,
        )
        for m in world.materials
    ]
    T["suppliers"] += [
        Supplier(
            supplier_id=s.supplier_id,
            name=f"Synthetic Supplier {s.supplier_id.removeprefix('SUP-')}",
            country=s.country,
            provenance=plain,
        )
        for s in world.suppliers
    ]
    T["supplier_materials"] += [
        SupplierMaterial(
            supplier_id=s.supplier_id, material_id=m.material_id, approved=True, provenance=plain
        )
        for s in world.suppliers
        for m in world.materials
        if m.family is s.family
    ]
    T["material_specifications"] += [
        MaterialSpecification(
            spec_id=f"SPEC-{m.material_id}",
            material_id=m.material_id,
            title=f"Incoming specification for {m.name}",
            provenance=plain,
        )
        for m in world.materials
    ]
    T["specification_versions"] += [
        SpecificationVersion(
            spec_id=v.spec_id,
            version=v.version,
            status=(
                SpecVersionStatus.RETIRED
                if v.effective_to is not None and v.effective_to <= t.date()
                else SpecVersionStatus.APPROVED
            ),
            effective_from=v.effective_from,
            effective_to=v.effective_to,
            provenance=plain,
        )
        for v in world.spec_versions
    ]

    # demand ----------------------------------------------------------------------------------
    horizon = t.date() + timedelta(days=c.confirmed_demand_days)
    T["demand_requirements"] += [
        DemandRequirement(
            plant_id=d.plant_id,
            material_id=d.material_id,
            required_date=d.required_date,
            required_quantity=Decimal(d.qty),
            unit=d.unit,
            demand_source="synthetic-demand-plan",
            category=(
                DemandCategory.CONFIRMED if d.required_date <= horizon else DemandCategory.FORECAST
            ),
            provenance=plain,
        )
        for d in world.demand
    ]

    # procurement -------------------------------------------------------------------------------
    for po in world.pos:
        if po.order_at > t:
            continue
        T["purchase_orders"].append(
            PurchaseOrder(
                po_id=po.po_id,
                supplier_id=po.supplier.supplier_id,
                plant_id=po.plant.plant_id,
                order_date=po.order_at.date(),
                provenance=plain,
            )
        )
        T["purchase_order_lines"] += [
            PurchaseOrderLine(
                po_line_id=ln.po_line_id,
                po_id=po.po_id,
                line_no=ln.line_no,
                material_id=ln.material_id,
                ordered=_q(ln.qty, ln.unit),
                required_date=ln.required_date,
                supplier_promised_date=ln.promised_date,
                provenance=plain,
            )
            for ln in po.lines
        ]

    # logistics, receiving, quality ---------------------------------------------------------------
    released: dict[tuple[str, str], int] = defaultdict(int)
    hold: dict[tuple[str, str], int] = defaultdict(int)
    blocked: dict[tuple[str, str], int] = defaultdict(int)
    for s in world.shipments:
        if s.booking_at > t:
            continue
        status = _status(s, t)
        departed = s.stages[EtaStage.MAIN_CARRIAGE][0] <= t
        T["shipments"].append(
            Shipment(
                shipment_id=s.shipment_id,
                supplier_id=s.po.supplier.supplier_id,
                destination_plant_id=s.po.plant.plant_id,
                mode=s.mode,
                status=status,
                port_of_loading=s.port_of_loading,
                port_of_discharge=s.port_of_discharge,
                booking_no=f"SYN-BK-{s.shipment_id}",
                bill_of_lading_no=(
                    f"SYN-BL-{s.shipment_id}"
                    if departed and s.mode is TransportMode.OCEAN
                    else None
                ),
                provenance=plain,
            )
        )
        T["shipment_lines"] += [
            ShipmentLine(
                shipment_line_id=sl.shipment_line_id,
                shipment_id=s.shipment_id,
                po_line_id=sl.po_line_id,
                shipped=_q(sl.qty, sl.unit),
                provenance=plain,
            )
            for sl in s.lines
        ]
        for rc in s.receipts:
            if rc.received_at > t:
                continue
            stage6 = (f"assumption:destination_inland.{rc.mode.value}",)
            T["goods_receipts"].append(
                GoodsReceipt(
                    receipt_id=rc.receipt_id,
                    plant_id=rc.plant_id,
                    received_at=rc.received_at,
                    provenance=prov(("received_at", stage6)),
                )
            )
            for rl in rc.lines:
                T["receipt_lines"].append(
                    ReceiptLine(
                        receipt_line_id=rl.receipt_line_id,
                        receipt_id=rc.receipt_id,
                        shipment_line_id=rl.shipment_line_id,
                        received=_q(rl.qty, rl.unit),
                        provenance=plain,
                    )
                )
                _quality(rl, t, prov, T, released, hold, blocked)

    # inventory ------------------------------------------------------------------------------------
    consumed: dict[tuple[str, str], int] = defaultdict(int)
    for d in world.demand:
        if d.required_date <= t.date():
            consumed[(d.plant_id, d.material_id)] += d.qty
    for pair in world.usage:
        unit = mats[pair[1]].unit
        opening = world.opening_stock[pair]
        T["inventory_snapshots"].append(
            Snapshot(
                plant_id=pair[0],
                material_id=pair[1],
                as_of=c.start_datetime,
                available=_q(opening, unit),
                quality_hold=_q(0, unit),
                blocked=_q(0, unit),
                provenance=plain,
            )
        )
        available = max(0, opening + released[pair] - consumed[pair])
        T["inventory_snapshots"].append(
            Snapshot(
                plant_id=pair[0],
                material_id=pair[1],
                as_of=t,
                available=_q(available, unit),
                quality_hold=_q(hold[pair], unit),
                blocked=_q(blocked[pair], unit),
                provenance=plain,
            )
        )
    return out


def _quality(
    rl: ReceiptLineSim,
    t: datetime,
    prov: _Prov,
    T: dict[str, list[Record]],
    released: dict[tuple[str, str], int],
    hold: dict[tuple[str, str], int],
    blocked: dict[tuple[str, str], int],
) -> None:
    pair = (rl.plant_id, rl.material_id)
    iqc_src = (f"assumption:iqc.{rl.family.value}",)
    latest_done = None
    for att in rl.attempts:
        if att.completed_at <= t:
            result = (
                IqcResult.PASS
                if att.rejected == 0
                else IqcResult.FAIL
                if att.accepted == 0
                else IqcResult.PARTIAL
            )
            T["iqc_inspections"].append(
                IqcInspection(
                    inspection_id=att.inspection_id,
                    receipt_line_id=rl.receipt_line_id,
                    attempt=att.attempt,
                    unit=rl.unit,
                    inspected_qty=Decimal(rl.qty),
                    accepted_qty=Decimal(att.accepted),
                    rejected_qty=Decimal(att.rejected),
                    result=result,
                    completed_at=att.completed_at,
                    provenance=prov(("completed_at", iqc_src)),
                )
            )
            latest_done = att
        else:
            T["iqc_inspections"].append(
                IqcInspection(
                    inspection_id=att.inspection_id,
                    receipt_line_id=rl.receipt_line_id,
                    attempt=att.attempt,
                    unit=rl.unit,
                    inspected_qty=Decimal(rl.qty),
                    result=IqcResult.PENDING,
                    provenance=prov(),
                )
            )
            break  # a later attempt cannot start before this one completes
    if latest_done is None:
        hold[pair] += rl.qty
        return
    blocked[pair] += latest_done.rejected
    if latest_done.accepted == 0:
        return
    is_final = latest_done is rl.attempts[-1]
    if is_final and rl.released_at is not None and rl.released_at <= t:
        T["qa_releases"].append(
            QaRelease(
                release_id=f"QA-{rl.receipt_line_id}",
                inspection_id=latest_done.inspection_id,
                status=QaReleaseStatus.RELEASED,
                quantity=_q(latest_done.accepted, rl.unit),
                released_at=rl.released_at,
                provenance=prov(("released_at", ("assumption:qa_release",))),
            )
        )
        released[pair] += latest_done.accepted
    else:
        T["qa_releases"].append(
            QaRelease(
                release_id=f"QA-{rl.receipt_line_id}",
                inspection_id=latest_done.inspection_id,
                status=QaReleaseStatus.ON_HOLD,
                quantity=_q(latest_done.accepted, rl.unit),
                provenance=prov(),
            )
        )
        hold[pair] += latest_done.accepted
