"""Deterministic referential-integrity and quantity-reconciliation checks for the chain
PO Line -> Shipment Line -> Receipt Line -> IQC -> QA Release -> Available (PROJECT_SCOPE.md §4.1).

Conventions:
- Quantities are compared only within the same unit; a mismatch is reported, never converted.
- Retest: several IQC attempts on one receipt line inspect the same goods; the latest *completed*
  attempt is authoritative. Releases against a superseded attempt are violations.
- Only RELEASED QA quantities are available to use; ON_HOLD or unreleased quantities never are.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from domain_contracts.base import Unit
from domain_contracts.logistics import ShipmentLine
from domain_contracts.procurement import PurchaseOrderLine
from domain_contracts.receiving import (
    IqcInspection,
    IqcResult,
    QaRelease,
    QaReleaseStatus,
    ReceiptLine,
)


class ViolationCode(StrEnum):
    DUPLICATE_ID = "DUPLICATE_ID"
    MISSING_REFERENCE = "MISSING_REFERENCE"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    OVER_SHIPPED = "OVER_SHIPPED"
    OVER_RECEIVED = "OVER_RECEIVED"
    OVER_INSPECTED = "OVER_INSPECTED"
    DUPLICATE_ATTEMPT = "DUPLICATE_ATTEMPT"
    RELEASE_FROM_SUPERSEDED_INSPECTION = "RELEASE_FROM_SUPERSEDED_INSPECTION"
    RELEASE_FROM_PENDING_INSPECTION = "RELEASE_FROM_PENDING_INSPECTION"
    OVER_RELEASED = "OVER_RELEASED"


@dataclass(frozen=True, slots=True)
class Violation:
    code: ViolationCode
    entity_id: str
    detail: str


def find_duplicate_ids[T](records: Iterable[T], key: Callable[[T], str]) -> list[Violation]:
    seen: set[str] = set()
    out: list[Violation] = []
    for record in records:
        k = key(record)
        if k in seen:
            out.append(Violation(ViolationCode.DUPLICATE_ID, k, "duplicate id"))
        seen.add(k)
    return out


def authoritative_inspections(inspections: Iterable[IqcInspection]) -> dict[str, IqcInspection]:
    """Latest completed attempt per receipt line."""
    latest: dict[str, IqcInspection] = {}
    for insp in inspections:
        if insp.result is IqcResult.PENDING:
            continue
        current = latest.get(insp.receipt_line_id)
        if current is None or insp.attempt > current.attempt:
            latest[insp.receipt_line_id] = insp
    return latest


def available_by_receipt_line(
    inspections: Iterable[IqcInspection], releases: Iterable[QaRelease]
) -> dict[str, tuple[Decimal, Unit]]:
    """Released quantity per receipt line, counting only releases on authoritative inspections."""
    auth = authoritative_inspections(inspections)
    auth_ids = {insp.inspection_id: insp.receipt_line_id for insp in auth.values()}
    totals: dict[str, tuple[Decimal, Unit]] = {}
    for rel in releases:
        if rel.status is not QaReleaseStatus.RELEASED or rel.inspection_id not in auth_ids:
            continue
        line_id = auth_ids[rel.inspection_id]
        prev, _ = totals.get(line_id, (Decimal(0), rel.quantity.unit))
        totals[line_id] = (prev + rel.quantity.value, rel.quantity.unit)
    return totals


def reconcile_chain(
    po_lines: Sequence[PurchaseOrderLine],
    shipment_lines: Sequence[ShipmentLine],
    receipt_lines: Sequence[ReceiptLine],
    inspections: Sequence[IqcInspection],
    releases: Sequence[QaRelease],
) -> list[Violation]:
    """Return every integrity/reconciliation violation found (empty list = consistent)."""
    v: list[Violation] = []
    v += find_duplicate_ids(po_lines, lambda r: r.po_line_id)
    v += find_duplicate_ids(shipment_lines, lambda r: r.shipment_line_id)
    v += find_duplicate_ids(receipt_lines, lambda r: r.receipt_line_id)
    v += find_duplicate_ids(inspections, lambda r: r.inspection_id)
    v += find_duplicate_ids(releases, lambda r: r.release_id)

    po_by_id = {r.po_line_id: r for r in po_lines}
    sl_by_id = {r.shipment_line_id: r for r in shipment_lines}
    rl_by_id = {r.receipt_line_id: r for r in receipt_lines}

    # PO line -> shipment lines (split shipments)
    shipped: dict[str, Decimal] = defaultdict(Decimal)
    for sl in shipment_lines:
        po = po_by_id.get(sl.po_line_id)
        if po is None:
            v.append(
                Violation(
                    ViolationCode.MISSING_REFERENCE,
                    sl.shipment_line_id,
                    f"unknown po_line_id {sl.po_line_id}",
                )
            )
            continue
        if not sl.shipped.same_unit(po.ordered):
            v.append(
                Violation(
                    ViolationCode.UNIT_MISMATCH,
                    sl.shipment_line_id,
                    f"{sl.shipped.unit} vs PO line {po.ordered.unit}",
                )
            )
            continue
        shipped[po.po_line_id] += sl.shipped.value
    for po_id, total in shipped.items():
        ordered = po_by_id[po_id].ordered.value
        if total > ordered:
            v.append(
                Violation(ViolationCode.OVER_SHIPPED, po_id, f"shipped {total} > ordered {ordered}")
            )

    # Shipment line -> receipt lines (partial receipts)
    received: dict[str, Decimal] = defaultdict(Decimal)
    for rl in receipt_lines:
        parent_sl = sl_by_id.get(rl.shipment_line_id)
        if parent_sl is None:
            v.append(
                Violation(
                    ViolationCode.MISSING_REFERENCE,
                    rl.receipt_line_id,
                    f"unknown shipment_line_id {rl.shipment_line_id}",
                )
            )
            continue
        if not rl.received.same_unit(parent_sl.shipped):
            v.append(
                Violation(
                    ViolationCode.UNIT_MISMATCH,
                    rl.receipt_line_id,
                    f"{rl.received.unit} vs shipment line {parent_sl.shipped.unit}",
                )
            )
            continue
        received[parent_sl.shipment_line_id] += rl.received.value
    for sl_id, total in received.items():
        sent = sl_by_id[sl_id].shipped.value
        if total > sent:
            v.append(
                Violation(ViolationCode.OVER_RECEIVED, sl_id, f"received {total} > shipped {sent}")
            )

    # Receipt line -> IQC attempts (retests)
    attempts: set[tuple[str, int]] = set()
    insp_by_id = {i.inspection_id: i for i in inspections}
    for insp in inspections:
        parent_rl = rl_by_id.get(insp.receipt_line_id)
        if parent_rl is None:
            v.append(
                Violation(
                    ViolationCode.MISSING_REFERENCE,
                    insp.inspection_id,
                    f"unknown receipt_line_id {insp.receipt_line_id}",
                )
            )
            continue
        key = (insp.receipt_line_id, insp.attempt)
        if key in attempts:
            v.append(
                Violation(
                    ViolationCode.DUPLICATE_ATTEMPT,
                    insp.inspection_id,
                    f"attempt {insp.attempt} repeated for {insp.receipt_line_id}",
                )
            )
        attempts.add(key)
        if insp.unit is not parent_rl.received.unit:
            v.append(
                Violation(
                    ViolationCode.UNIT_MISMATCH,
                    insp.inspection_id,
                    f"{insp.unit} vs receipt line {parent_rl.received.unit}",
                )
            )
        elif insp.inspected_qty > parent_rl.received.value:
            v.append(
                Violation(
                    ViolationCode.OVER_INSPECTED,
                    insp.inspection_id,
                    f"inspected {insp.inspected_qty} > received {parent_rl.received.value}",
                )
            )

    # IQC -> QA releases (staged / partial releases)
    auth = authoritative_inspections(inspections)
    auth_ids = {i.inspection_id for i in auth.values()}
    released: dict[str, Decimal] = defaultdict(Decimal)
    for rel in releases:
        source = insp_by_id.get(rel.inspection_id)
        if source is None:
            v.append(
                Violation(
                    ViolationCode.MISSING_REFERENCE,
                    rel.release_id,
                    f"unknown inspection_id {rel.inspection_id}",
                )
            )
            continue
        if source.result is IqcResult.PENDING:
            v.append(
                Violation(
                    ViolationCode.RELEASE_FROM_PENDING_INSPECTION,
                    rel.release_id,
                    f"inspection {source.inspection_id} is PENDING",
                )
            )
            continue
        if source.inspection_id not in auth_ids:
            v.append(
                Violation(
                    ViolationCode.RELEASE_FROM_SUPERSEDED_INSPECTION,
                    rel.release_id,
                    f"inspection {source.inspection_id} superseded by a later attempt",
                )
            )
            continue
        if rel.quantity.unit is not source.unit:
            v.append(
                Violation(
                    ViolationCode.UNIT_MISMATCH,
                    rel.release_id,
                    f"{rel.quantity.unit} vs inspection {source.unit}",
                )
            )
            continue
        if rel.status is QaReleaseStatus.RELEASED:
            released[source.inspection_id] += rel.quantity.value
    for insp_id, total in released.items():
        accepted = insp_by_id[insp_id].accepted_qty
        if total > accepted:
            v.append(
                Violation(
                    ViolationCode.OVER_RELEASED, insp_id, f"released {total} > accepted {accepted}"
                )
            )
    return v
