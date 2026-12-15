"""Purchase orders: the start of the prediction lifecycle (PROJECT_SCOPE.md §4)."""

from __future__ import annotations

from datetime import date

from pydantic import Field

from domain_contracts.base import EntityId, Quantity, Record


class PurchaseOrder(Record):
    po_id: EntityId
    supplier_id: EntityId
    plant_id: EntityId
    order_date: date


class PurchaseOrderLine(Record):
    po_line_id: EntityId
    po_id: EntityId
    line_no: int = Field(ge=1)
    material_id: EntityId
    ordered: Quantity
    required_date: date
    supplier_promised_date: date | None = None
