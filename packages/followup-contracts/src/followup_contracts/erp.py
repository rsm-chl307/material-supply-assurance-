"""What the three ERP exports hold after the import, and the history of promised dates."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from domain_contracts.base import ContractModel, EntityId
from domain_contracts.provenance import DataOrigin

Qty = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6)]
Price = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6)]
# A number as the ERP writes it. Real ones hold spaces, "#", brackets or Chinese characters, which
# EntityId refuses; no control characters.
ErpCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=64, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
Text = Annotated[str, Field(min_length=1, max_length=200)]
UnitText = Annotated[str, Field(min_length=1, max_length=20)]


class WorkOrderNeed(ContractModel):
    """One material of one work order. Open need = required - issued."""

    work_order_id: ErpCode
    material_id: ErpCode
    need_date: date
    required_qty: Qty
    issued_qty: Qty = Decimal(0)
    unit: UnitText
    product: str | None = None
    line: str | None = None


class OpenPoLine(ContractModel):
    """One delivery schedule of an open purchase order line. Still to come = ordered - received."""

    po_id: ErpCode
    line_no: int = Field(ge=1)
    schedule_no: int = Field(default=1, ge=1)  # several delivery dates for one line are normal
    material_id: ErpCode
    supplier_id: ErpCode
    supplier_name: Text
    ordered_qty: Qty
    received_qty: Qty = Decimal(0)
    unit: UnitText
    due_date: date  # the promised date the ERP holds today
    unit_price: Price | None = None
    price_per: Decimal = Field(default=Decimal(1), gt=0)  # price for so many units
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    buyer: str | None = None
    shipped_date: date | None = None  # on its way since; None: not known or not shipped


class StockRow(ContractModel):
    """Usable stock of a material. What waits for inspection is not usable and kept apart."""

    material_id: ErpCode
    on_hand_qty: Decimal = Field(max_digits=18, decimal_places=6)  # below zero is an ERP error
    in_inspection_qty: Qty = Decimal(0)
    unit: UnitText


class InspectionLot(ContractModel):
    """Goods that arrived and wait for quality to release them. A rejected lot is none of them."""

    lot_no: ErpCode
    material_id: ErpCode
    quantity: Qty
    arrived_on: date


class Part(ContractModel):
    material_id: ErpCode
    name: Text
    unit: UnitText
    spec_version: str | None = None


class MaterialPlanning(ContractModel):
    """What the ERP plans with. The stock should not fall below the safety stock."""

    material_id: ErpCode
    safety_stock: Qty


class ApprovedSupplier(ContractModel):
    """Who may deliver a material, and on what terms."""

    material_id: ErpCode
    supplier_id: ErpCode
    supplier_name: Text
    priority: int = Field(ge=1)  # 1 is the main supplier
    lead_days: int = Field(ge=0, le=999)  # calendar days, as the ERP says
    usual_days_late: Decimal | None = Field(default=None, ge=0)  # measured; None: no delivery yet
    min_qty: Qty
    multiple_qty: Qty
    unit_price: Price | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class OpenRequisition(ContractModel):
    """Somebody asked for the material, but there is no order yet."""

    request_id: ErpCode
    material_id: ErpCode
    quantity: Qty
    need_date: date | None = None


class ErpSnapshot(ContractModel):
    """The state of one morning."""

    as_of: date
    data_origin: DataOrigin
    needs: tuple[WorkOrderNeed, ...]
    orders: tuple[OpenPoLine, ...]
    stock: tuple[StockRow, ...]
    parts: tuple[Part, ...] = ()
    # Empty when the ERP does not keep them, or when the data came from three files.
    planning: tuple[MaterialPlanning, ...] = ()
    suppliers: tuple[ApprovedSupplier, ...] = ()
    requisitions: tuple[OpenRequisition, ...] = ()
    lots: tuple[InspectionLot, ...] = ()  # open ones; their goods are in in_inspection_qty

    @model_validator(mode="after")
    def _no_duplicates(self) -> Self:
        lines = [(o.po_id, o.line_no, o.schedule_no) for o in self.orders]
        if len(lines) != len(set(lines)):
            raise ValueError("a purchase order line appears twice")
        materials = [s.material_id for s in self.stock]
        if len(materials) != len(set(materials)):
            raise ValueError("the stock of a material appears twice")
        return self


class PromiseSource(StrEnum):
    ERP_EXPORT = "ERP_EXPORT"
    SUPPLIER_REPLY = "SUPPLIER_REPLY"  # accepted by a person, perhaps not yet in the ERP
    MANUAL = "MANUAL"  # told by phone, typed by a person


class PromisedDate(ContractModel):
    """A promised date as it became known. The history is only added to, never changed."""

    po_id: ErpCode
    line_no: int = Field(ge=1)
    schedule_no: int = Field(default=1, ge=1)
    known_on: date
    promised_date: date
    quantity: Qty | None = None  # None: the whole open quantity
    source: PromiseSource
    entered_by: str | None = Field(default=None, max_length=200)  # None: from an export
    # Entries with the same id belong together, as in a split delivery. "R-..." is a supplier reply,
    # "T-..." a date told by phone.
    reply_id: EntityId | None = None


class ManualCount(ContractModel):
    """What really lies on the shelf. It replaces the ERP stock until the next export."""

    material_id: ErpCode
    counted_qty: Qty
    counted_at: AwareDatetime
    counted_by: Text


class ContactKind(StrEnum):
    INTERNAL = "INTERNAL"
    SUPPLIER = "SUPPLIER"


class ContactRole(StrEnum):
    """What a colleague decides about; the program chooses the recipient of a draft by it."""

    PURCHASING = "PURCHASING"
    MATERIAL_CONTROL = "MATERIAL_CONTROL"
    QUALITY = "QUALITY"
    MANAGER = "MANAGER"


class Contact(ContractModel):
    contact_id: EntityId
    name: Text
    email: str = Field(pattern=r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$", max_length=200)
    kind: ContactKind
    supplier_id: ErpCode | None = None
    role: ContactRole | None = None  # colleagues only

    @model_validator(mode="after")
    def _supplier_contact_names_its_supplier(self) -> Self:
        if (self.kind is ContactKind.SUPPLIER) != (self.supplier_id is not None):
            raise ValueError("a supplier contact names its supplier, an internal one does not")
        return self
