"""Open supply items, ETA lookup and observed lead times, derived from contract records only.

Each open quantity is attributed to exactly one item, so it can be the target of a
recommendation:

    ON_ORDER     PO line quantity not yet on a shipment line           (target: po_line_id)
    IN_TRANSIT   shipment line quantity not yet received               (target: shipment_line_id)
    IN_QUALITY   received, neither released nor rejected (IQC pending  (target: receipt_line_id)
                 or QA hold), per the authoritative inspection

Records with missing references or a unit that differs from the material's base unit are
reported as problems, never silently repaired.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from statistics import median

from action_recommendation.inputs import Inputs
from domain_contracts.base import Unit
from domain_contracts.prediction import (
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from domain_contracts.receiving import IqcResult, QaReleaseStatus
from domain_contracts.reconciliation import authoritative_inspections

Pair = tuple[str, str]  # (plant_id, material_id)


class ItemKind(StrEnum):
    ON_ORDER = "ON_ORDER"
    IN_TRANSIT = "IN_TRANSIT"
    IN_QUALITY = "IN_QUALITY"


@dataclass(frozen=True, slots=True)
class OpenItem:
    kind: ItemKind
    item_id: str
    plant_id: str
    material_id: str
    supplier_id: str
    po_line_id: str
    shipment_line_id: str | None
    receipt_line_id: str | None
    quantity: Decimal
    unit: Unit
    required_date: date
    record_ids: tuple[str, ...]  # input records that establish this item (traceability)
    detail: str = ""

    @property
    def prediction_key(self) -> str:
        """ETA predictions are keyed by PO line (pre-shipment) or shipment line."""
        return self.shipment_line_id or self.po_line_id


@dataclass(frozen=True, slots=True)
class SupplyView:
    items: dict[Pair, list[OpenItem]]
    problems: list[str]


def build_open_items(inp: Inputs) -> SupplyView:
    problems: list[str] = []
    units = {m.material_id: m.base_unit for m in inp.materials}
    pos = {po.po_id: po for po in inp.purchase_orders}
    po_lines = {pl.po_line_id: pl for pl in inp.po_lines}
    shipments = {s.shipment_id: s for s in inp.shipments}
    sl_by_id = {sl.shipment_line_id: sl for sl in inp.shipment_lines}
    items: dict[Pair, list[OpenItem]] = defaultdict(list)

    shipped: dict[str, Decimal] = defaultdict(Decimal)
    for sl in inp.shipment_lines:
        shipped[sl.po_line_id] += sl.shipped.value
    received: dict[str, Decimal] = defaultdict(Decimal)
    for rl in inp.receipt_lines:
        received[rl.shipment_line_id] += rl.received.value

    for pl in inp.po_lines:
        po = pos.get(pl.po_id)
        unit = units.get(pl.material_id)
        if po is None or unit is None:
            problems.append(f"MISSING_REFERENCE po_line {pl.po_line_id}")
            continue
        if pl.ordered.unit is not unit:
            problems.append(f"UNIT_MISMATCH po_line {pl.po_line_id}")
            continue
        remaining = pl.ordered.value - shipped[pl.po_line_id]
        if remaining > 0:
            items[(po.plant_id, pl.material_id)].append(
                OpenItem(
                    ItemKind.ON_ORDER,
                    pl.po_line_id,
                    po.plant_id,
                    pl.material_id,
                    po.supplier_id,
                    pl.po_line_id,
                    None,
                    None,
                    remaining,
                    unit,
                    pl.required_date,
                    (pl.po_line_id, po.po_id),
                    f"{remaining} {unit.value} not yet shipped",
                )
            )

    for sl in inp.shipment_lines:
        ship = shipments.get(sl.shipment_id)
        pl_ = po_lines.get(sl.po_line_id)
        po_ = pos.get(pl_.po_id) if pl_ is not None else None
        if ship is None or pl_ is None or po_ is None:
            problems.append(f"MISSING_REFERENCE shipment_line {sl.shipment_line_id}")
            continue
        if sl.shipped.unit is not units.get(pl_.material_id):
            problems.append(f"UNIT_MISMATCH shipment_line {sl.shipment_line_id}")
            continue
        in_transit = sl.shipped.value - received[sl.shipment_line_id]
        if in_transit > 0:
            items[(ship.destination_plant_id, pl_.material_id)].append(
                OpenItem(
                    ItemKind.IN_TRANSIT,
                    sl.shipment_line_id,
                    ship.destination_plant_id,
                    pl_.material_id,
                    ship.supplier_id,
                    pl_.po_line_id,
                    sl.shipment_line_id,
                    None,
                    in_transit,
                    sl.shipped.unit,
                    pl_.required_date,
                    (sl.shipment_line_id, ship.shipment_id, pl_.po_line_id),
                    f"{in_transit} {sl.shipped.unit.value} in transit ({ship.status.value})",
                )
            )

    auth = authoritative_inspections(inp.inspections)
    attempts: dict[str, list[str]] = defaultdict(list)
    pending: set[str] = set()
    for insp in inp.inspections:
        attempts[insp.receipt_line_id].append(insp.inspection_id)
        if insp.result is IqcResult.PENDING:
            pending.add(insp.receipt_line_id)
    auth_ids = {i.inspection_id: rl_id for rl_id, i in auth.items()}
    released: dict[str, Decimal] = defaultdict(Decimal)
    release_ids: dict[str, list[str]] = defaultdict(list)
    on_hold: set[str] = set()
    for rel in inp.releases:
        rl_id = auth_ids.get(rel.inspection_id)
        if rl_id is None:
            continue
        release_ids[rl_id].append(rel.release_id)
        if rel.status is QaReleaseStatus.RELEASED:
            released[rl_id] += rel.quantity.value
        else:
            on_hold.add(rl_id)

    for rl in inp.receipt_lines:
        rsl = sl_by_id.get(rl.shipment_line_id)
        pl_ = po_lines.get(rsl.po_line_id) if rsl is not None else None
        ship = shipments.get(rsl.shipment_id) if rsl is not None else None
        if rsl is None or pl_ is None or ship is None:
            problems.append(f"MISSING_REFERENCE receipt_line {rl.receipt_line_id}")
            continue
        if rl.received.unit is not units.get(pl_.material_id):
            problems.append(f"UNIT_MISMATCH receipt_line {rl.receipt_line_id}")
            continue
        ainsp = auth.get(rl.receipt_line_id)
        rejected = ainsp.rejected_qty if ainsp is not None else Decimal(0)
        in_quality = rl.received.value - released[rl.receipt_line_id] - rejected
        if in_quality <= 0:
            continue
        states = []
        if ainsp is None or rl.receipt_line_id in pending:
            states.append("IQC pending")
        if rl.receipt_line_id in on_hold:
            states.append("QA on hold")
        if not states:
            states.append("awaiting QA release")
        items[(ship.destination_plant_id, pl_.material_id)].append(
            OpenItem(
                ItemKind.IN_QUALITY,
                rl.receipt_line_id,
                ship.destination_plant_id,
                pl_.material_id,
                ship.supplier_id,
                pl_.po_line_id,
                rsl.shipment_line_id,
                rl.receipt_line_id,
                in_quality,
                rl.received.unit,
                pl_.required_date,
                (
                    rl.receipt_line_id,
                    rsl.shipment_line_id,
                    *sorted(attempts[rl.receipt_line_id]),
                    *sorted(release_ids[rl.receipt_line_id]),
                ),
                f"{in_quality} {rl.received.unit.value} received, not released "
                f"({', '.join(states)})",
            )
        )

    for lst in items.values():
        lst.sort(key=lambda i: (i.kind.value, i.item_id))
    return SupplyView(dict(items), problems)


class EtaIndex:
    """Latest-run ETA lookup. Duplicate predictions for one key/target are reported."""

    def __init__(self, predictions: list[EtaPrediction], as_of: datetime) -> None:
        self.as_of = as_of
        self.problems: list[str] = []
        self._by: dict[tuple[PredictionTarget, str], EtaPrediction] = {}
        for p in sorted(predictions, key=lambda p: p.prediction_id):
            key = (p.target, p.po_line_id or p.shipment_line_id or "")
            if key in self._by:
                self.problems.append(f"DUPLICATE_PREDICTION {key[0].value} {key[1]}")
                continue
            self._by[key] = p

    def get(self, target: PredictionTarget, key: str) -> EtaPrediction | None:
        return self._by.get((target, key))

    def usable(self, target: PredictionTarget, key: str) -> EtaPrediction | None:
        """AVAILABLE prediction made at ``as_of`` with P50/P80/P90; otherwise ``None``."""
        p = self.get(target, key)
        if (
            p is None
            or p.availability is not PredictionAvailability.AVAILABLE
            or p.predicted_at != self.as_of
            or p.p50 is None
        ):
            return None
        return p

    def unusable_reason(self, target: PredictionTarget, key: str) -> str:
        p = self.get(target, key)
        if p is None:
            return "no ETA prediction"
        if p.availability is PredictionAvailability.UNKNOWN:
            return f"ETA UNKNOWN ({p.unknown_reason})"
        if p.predicted_at != self.as_of:
            return f"stale ETA (predicted_at {p.predicted_at.isoformat()})"
        return "ETA not usable"


@dataclass(frozen=True, slots=True)
class LeadTime:
    median_days: float
    observations: int


def observed_lead_times(inp: Inputs) -> dict[tuple[str, str], LeadTime]:
    """Observed PO order date -> QA release date, per (supplier, material), up to ``as_of``.

    Historical evidence only; it is not a quotation and not a forecast.
    """
    auth = authoritative_inspections(inp.inspections)
    auth_rl = {i.inspection_id: rl_id for rl_id, i in auth.items()}
    rl_sl = {rl.receipt_line_id: rl.shipment_line_id for rl in inp.receipt_lines}
    sl_pl = {sl.shipment_line_id: sl.po_line_id for sl in inp.shipment_lines}
    pl_by = {pl.po_line_id: pl for pl in inp.po_lines}
    po_by = {po.po_id: po for po in inp.purchase_orders}
    first_release: dict[str, datetime] = {}
    for rel in inp.releases:
        if rel.released_at is None or rel.released_at > inp.as_of:
            continue
        rl_id = auth_rl.get(rel.inspection_id)
        pl_id = sl_pl.get(rl_sl.get(rl_id, ""), "") if rl_id is not None else ""
        if pl_id and (pl_id not in first_release or rel.released_at < first_release[pl_id]):
            first_release[pl_id] = rel.released_at
    days: dict[tuple[str, str], list[int]] = defaultdict(list)
    for pl_id, released_at in first_release.items():
        pl = pl_by.get(pl_id)
        po = po_by.get(pl.po_id) if pl is not None else None
        if pl is None or po is None:
            continue
        days[(po.supplier_id, pl.material_id)].append((released_at.date() - po.order_date).days)
    return {k: LeadTime(float(median(v)), len(v)) for k, v in days.items()}
