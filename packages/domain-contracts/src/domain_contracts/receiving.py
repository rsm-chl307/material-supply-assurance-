"""Goods receipt, IQC, QA release and inventory (PROJECT_SCOPE.md §4.1, §6.1).

Physical arrival (goods receipt) and Available-to-Use (QA release) are separate states.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import ClassVar, Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import EntityId, NonNegativeDecimal, Quantity, Record, Unit


class GoodsReceipt(Record):
    """``received_at`` is the Physical Arrival label, so it needs field lineage."""

    LINEAGE_FIELDS: ClassVar[frozenset[str]] = frozenset({"received_at"})

    receipt_id: EntityId
    plant_id: EntityId
    received_at: AwareDatetime


class ReceiptLine(Record):
    receipt_line_id: EntityId
    receipt_id: EntityId
    shipment_line_id: EntityId
    received: Quantity


class IqcResult(StrEnum):
    PENDING = "PENDING"
    PASS = "PASS"
    FAIL = "FAIL"
    PARTIAL = "PARTIAL"


class IqcInspection(Record):
    """One inspection attempt of a receipt line. A retest is a new attempt (``attempt`` + 1) of
    the same receipt line; the latest completed attempt is authoritative (see reconciliation)."""

    LINEAGE_FIELDS: ClassVar[frozenset[str]] = frozenset({"completed_at"})

    inspection_id: EntityId
    receipt_line_id: EntityId
    attempt: int = Field(ge=1)
    unit: Unit
    inspected_qty: NonNegativeDecimal
    accepted_qty: NonNegativeDecimal = Decimal(0)
    rejected_qty: NonNegativeDecimal = Decimal(0)
    result: IqcResult
    completed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _check_result(self) -> Self:
        if self.result is IqcResult.PENDING:
            if self.completed_at is not None or self.accepted_qty or self.rejected_qty:
                raise ValueError("PENDING inspection has no completion time or outcome quantities")
            return self
        if self.completed_at is None:
            raise ValueError(f"{self.result} inspection needs completed_at")
        if self.accepted_qty + self.rejected_qty != self.inspected_qty:
            raise ValueError("accepted_qty + rejected_qty must equal inspected_qty")
        expected = (
            IqcResult.PASS
            if self.rejected_qty == 0
            else IqcResult.FAIL
            if self.accepted_qty == 0
            else IqcResult.PARTIAL
        )
        if self.result is not expected:
            raise ValueError(
                f"result {self.result} inconsistent with quantities (expected {expected})"
            )
        return self


class QaReleaseStatus(StrEnum):
    RELEASED = "RELEASED"
    ON_HOLD = "ON_HOLD"


class QaRelease(Record):
    """Released quantity becomes available to use. ``released_at`` is the Available-to-Use label."""

    LINEAGE_FIELDS: ClassVar[frozenset[str]] = frozenset({"released_at"})

    release_id: EntityId
    inspection_id: EntityId
    status: QaReleaseStatus
    quantity: Quantity
    released_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _released_needs_time(self) -> Self:
        if (self.status is QaReleaseStatus.RELEASED) != (self.released_at is not None):
            raise ValueError("released_at is required exactly when status is RELEASED")
        return self


class InventorySnapshot(Record):
    """Point-in-time stock. Only ``available`` may be used for production."""

    plant_id: EntityId
    material_id: EntityId
    as_of: AwareDatetime
    available: Quantity
    quality_hold: Quantity
    blocked: Quantity

    @model_validator(mode="after")
    def _same_unit(self) -> Self:
        units = {self.available.unit, self.quality_hold.unit, self.blocked.unit}
        if len(units) != 1:
            raise ValueError("inventory quantities must share one unit")
        return self
