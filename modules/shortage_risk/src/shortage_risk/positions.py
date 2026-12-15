"""P6-WP1: Available-to-Use positions and open supply quantities.

Per plant x material at ``as_of`` the quantity is split into mutually exclusive states:

    ON_ORDER     ordered, not yet shipped                (PO line - shipment lines)
    IN_TRANSIT   shipped, not yet received               (shipment line - receipt lines)
    IN_QUALITY   received, inspection pending or QA hold  (receipt - released - rejected)
    BLOCKED      rejected by the authoritative inspection
    AVAILABLE    released and usable                     (inventory snapshot)

Only AVAILABLE counts as usable. IN_QUALITY and BLOCKED are cross-checked against the
inventory snapshot's ``quality_hold`` / ``blocked``; disagreement is reported, never hidden.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from domain_contracts.receiving import InventorySnapshot, QaReleaseStatus
from domain_contracts.reconciliation import authoritative_inspections
from shortage_risk.inputs import Inputs

Pair = tuple[str, str]  # (plant_id, material_id)


class SupplyState(StrEnum):
    ON_ORDER = "ON_ORDER"
    IN_TRANSIT = "IN_TRANSIT"
    IN_QUALITY = "IN_QUALITY"


@dataclass(frozen=True, slots=True)
class SupplyLine:
    """Quantity still expected to become available, keyed to the predicted item."""

    item_id: str  # po_line_id (ON_ORDER) or shipment_line_id
    state: SupplyState
    plant_id: str
    material_id: str
    quantity: Decimal
    required_date: date  # the PO line's required date (used only by the optimistic bound)


@dataclass(slots=True)
class Position:
    plant_id: str
    material_id: str
    unit: str
    available: Decimal = Decimal(0)
    in_quality: Decimal = Decimal(0)
    blocked: Decimal = Decimal(0)
    in_transit: Decimal = Decimal(0)
    on_order: Decimal = Decimal(0)
    snapshot_quality_hold: Decimal = Decimal(0)
    snapshot_blocked: Decimal = Decimal(0)


@dataclass(frozen=True, slots=True)
class PositionResult:
    positions: dict[Pair, Position]
    supply: list[SupplyLine]
    problems: list[str]


def build_positions(inp: Inputs) -> PositionResult:
    problems: list[str] = []
    units = {m.material_id: m.base_unit for m in inp.materials}
    po_plant = {po.po_id: po.plant_id for po in inp.purchase_orders}
    po_lines = {pl.po_line_id: pl for pl in inp.po_lines}
    ship_plant = {s.shipment_id: s.destination_plant_id for s in inp.shipments}
    positions: dict[Pair, Position] = {}

    def pos(pair: Pair) -> Position:
        if pair not in positions:
            positions[pair] = Position(pair[0], pair[1], units[pair[1]].value)
        return positions[pair]

    # Inventory: latest snapshot at or before as_of.
    latest: dict[Pair, InventorySnapshot] = {}
    for snap in inp.snapshots:
        pair = (snap.plant_id, snap.material_id)
        if snap.as_of > inp.as_of:
            continue
        if pair in latest and snap.as_of == latest[pair].as_of:
            problems.append(f"DUPLICATE_SNAPSHOT {pair} at {snap.as_of.isoformat()}")
        elif pair not in latest or snap.as_of > latest[pair].as_of:
            latest[pair] = snap
    for pair, snap in latest.items():
        if snap.available.unit is not units[pair[1]]:
            problems.append(f"UNIT_MISMATCH snapshot {pair}")
            continue
        p = pos(pair)
        p.available = snap.available.value
        p.snapshot_quality_hold = snap.quality_hold.value
        p.snapshot_blocked = snap.blocked.value

    # Shipped / received / released / rejected per line.
    shipped: dict[str, Decimal] = defaultdict(Decimal)
    for sl in inp.shipment_lines:
        shipped[sl.po_line_id] += sl.shipped.value
    received: dict[str, Decimal] = defaultdict(Decimal)
    for rl in inp.receipt_lines:
        received[rl.shipment_line_id] += rl.received.value
    auth = authoritative_inspections(inp.inspections)
    released: dict[str, Decimal] = defaultdict(Decimal)
    auth_ids = {i.inspection_id: rl_id for rl_id, i in auth.items()}
    for rel in inp.releases:
        if rel.status is QaReleaseStatus.RELEASED and rel.inspection_id in auth_ids:
            released[auth_ids[rel.inspection_id]] += rel.quantity.value
    rl_by_sl: dict[str, list[str]] = defaultdict(list)
    rl_qty: dict[str, Decimal] = {}
    for rl in inp.receipt_lines:
        rl_by_sl[rl.shipment_line_id].append(rl.receipt_line_id)
        rl_qty[rl.receipt_line_id] = rl.received.value

    supply: list[SupplyLine] = []
    for pl in inp.po_lines:
        plant = po_plant.get(pl.po_id)
        if plant is None:
            problems.append(f"MISSING_REFERENCE po_line {pl.po_line_id}")
            continue
        if pl.ordered.unit is not units[pl.material_id]:
            problems.append(f"UNIT_MISMATCH po_line {pl.po_line_id}")
            continue
        remaining = pl.ordered.value - shipped[pl.po_line_id]
        if remaining > 0:
            pos((plant, pl.material_id)).on_order += remaining
            supply.append(
                SupplyLine(
                    pl.po_line_id,
                    SupplyState.ON_ORDER,
                    plant,
                    pl.material_id,
                    remaining,
                    pl.required_date,
                )
            )

    for sl in inp.shipment_lines:
        plant = ship_plant.get(sl.shipment_id)
        po_line = po_lines.get(sl.po_line_id)
        if plant is None or po_line is None:
            problems.append(f"MISSING_REFERENCE shipment_line {sl.shipment_line_id}")
            continue
        pair = (plant, po_line.material_id)
        p = pos(pair)
        in_transit = sl.shipped.value - received[sl.shipment_line_id]
        in_quality = Decimal(0)
        for rl_id in rl_by_sl[sl.shipment_line_id]:
            insp = auth.get(rl_id)
            rejected = insp.rejected_qty if insp is not None else Decimal(0)
            p.blocked += rejected
            in_quality += rl_qty[rl_id] - released[rl_id] - rejected
        p.in_transit += in_transit
        p.in_quality += in_quality
        remaining = in_transit + in_quality
        if remaining > 0:
            state = SupplyState.IN_TRANSIT if in_transit > 0 else SupplyState.IN_QUALITY
            supply.append(
                SupplyLine(
                    sl.shipment_line_id,
                    state,
                    plant,
                    po_line.material_id,
                    remaining,
                    po_line.required_date,
                )
            )

    for pair, p in sorted(positions.items()):
        if p.in_quality != p.snapshot_quality_hold or p.blocked != p.snapshot_blocked:
            problems.append(
                f"POSITION_MISMATCH {pair}: in_quality {p.in_quality} vs snapshot hold "
                f"{p.snapshot_quality_hold}; blocked {p.blocked} vs {p.snapshot_blocked}"
            )
    supply.sort(key=lambda s: (s.plant_id, s.material_id, s.item_id))
    return PositionResult(positions, supply, problems)
