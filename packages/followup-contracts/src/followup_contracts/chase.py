"""The chase list of the material controller."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import ContractModel, EntityId
from domain_contracts.provenance import DataOrigin
from followup_contracts.erp import (
    ErpCode,
    OpenRequisition,
    Part,
    Price,
    PromisedDate,
    Qty,
    UnitText,
)
from followup_contracts.replies import DifferenceField, InternalAnswer


class ChaseState(StrEnum):
    """What changed since the export before. The first export knows no change."""

    FIRST = "FIRST"
    NEW = "NEW"
    DATE_MOVED = "DATE_MOVED"
    WORSE = "WORSE"
    BETTER = "BETTER"
    UNCHANGED = "UNCHANGED"
    SOLVED = "SOLVED"  # listed once more on the day it is solved


class ReceiptUse(ContractModel):
    """An expected delivery as the calculation used it."""

    po_id: ErpCode
    line_no: int = Field(ge=1)
    schedule_no: int = Field(default=1, ge=1)
    quantity: Qty
    promised_date: date
    usable_from: date | None  # None: overdue without a new date, not counted
    overdue_days: int = Field(ge=0)
    not_yet_in_erp: bool = False
    supplier_id: ErpCode | None = None


class NextParty(StrEnum):
    """Whom the material controller asks next."""

    BUYER = "BUYER"
    QUALITY = "QUALITY"  # the goods are here and wait for inspection
    PURCHASE_REQUEST = "PURCHASE_REQUEST"  # there is no open order
    NOBODY = "NOBODY"


class SolvedReason(StrEnum):
    RECEIVED = "RECEIVED"
    ORDER_CHANGED = "ORDER_CHANGED"  # an earlier date or a larger quantity
    NEED_CHANGED = "NEED_CHANGED"
    STOCK_CORRECTED = "STOCK_CORRECTED"
    FILE_INCOMPLETE = "FILE_INCOMPLETE"  # a file is much shorter than before: not to be believed
    UNKNOWN = "UNKNOWN"


class DayBalance(ContractModel):
    """Stock at the end of a day on which something happens."""

    day: date
    incoming: Qty
    needed: Qty
    balance: Decimal  # below zero: missing


class LotUse(ContractModel):
    """Goods in inspection. They count from the day on which the inspection should be over; if that
    day has passed without a release, they do not count until quality says something."""

    lot_no: ErpCode
    quantity: Qty
    arrived_on: date
    expected_on: date  # the inspection should be over, and the goods usable
    counts: bool  # False: the expected day has passed


class ReleaseNeeded(ContractModel):
    """The material lasts only because goods in inspection are expected to be released."""

    material_id: ErpCode
    material_name: str | None = None
    unit: UnitText
    quantity: Qty
    lots: tuple[LotUse, ...]
    release_by: date  # the last workday on which a release still prevents the stop
    stop_date_if_not: date  # the line stops then if nothing is released


class ActionCode(StrEnum):
    """What to do first about a lack. The first one of this order that helps is recommended:
    goods that are here or ordered come before a new purchase."""

    RELEASE_INSPECTION = "RELEASE_INSPECTION"
    GET_OVERDUE = "GET_OVERDUE"  # the overdue goods would be enough: get them and a date
    PULL_FORWARD = "PULL_FORWARD"  # the order that ends the lack must come earlier
    ORDER_REQUESTED = "ORDER_REQUESTED"  # a requisition waits to become an order
    BUY = "BUY"
    BUY_AND_RESCHEDULE = "BUY_AND_RESCHEDULE"  # nobody can deliver in time


class PurchaseOption(ContractModel):
    """What to buy from one approved supplier so that the safety stock is there again."""

    supplier_id: ErpCode
    supplier_name: str
    priority: int = Field(ge=1)
    lead_days: int
    usual_days_late: Decimal | None
    arrives: date  # lead time and the usual delay from now on, on a workday
    days_after_stop: int  # from the lack to the first day the goods can be used; <= 0: in time
    min_qty: Qty  # the smallest order the supplier takes
    quantity: Qty  # rounded up to the minimum and the multiple
    unit_price: Price | None
    currency: str | None


class Recommendation(ContractModel):
    """A proposal by fixed rules. Nothing is ordered, and suppliers are not ranked by cost."""

    action: ActionCode
    needed_by: date | None  # the last day on which the goods may arrive
    order: ReceiptUse | None = None  # which delivery to get or to pull forward
    requisition: OpenRequisition | None = None
    safety_stock: Qty | None  # None: not kept in the ERP, so it counts as zero
    lowest_balance: Decimal  # within the horizon, with everything ordered so far
    buy_qty: Qty  # before rounding: safety stock less the lowest balance
    options: tuple[PurchaseOption, ...]


class LowStock(ContractModel):
    """Never lacking within the horizon, but for a time below the safety stock."""

    material_id: ErpCode
    material_name: str | None = None
    unit: UnitText
    safety_stock: Qty
    below_from: date
    lowest_balance: Decimal
    lowest_on: date


class ChaseItem(ContractModel):
    rank: int = Field(ge=1)
    material_id: ErpCode
    material_name: str | None = None
    unit: UnitText
    stop_date: date | None  # first day a work order lacks this material; None: solved
    first_work_order: ErpCode | None
    work_orders: tuple[ErpCode, ...]  # all that lack it, first one first
    missing_qty: Qty  # on the stop date
    missing_total: Qty = Decimal(0)  # the largest lack until the delivery that ends the stop
    ended_by: ReceiptUse | None = None  # the delivery that ends the stop: the one to pull forward
    undated_qty: Qty = Decimal(0)  # ordered, but nobody knows a date; not counted
    next_delivery: ReceiptUse | None
    days_late: int | None  # from the stop date to the delivery that ends it; None: no such order
    supplier_id: ErpCode | None = None
    supplier_name: str | None = None
    buyer: str | None = None
    first_promised: date | None = None  # as far back as the imports go
    times_later: int = Field(ge=0)
    times_earlier: int = Field(ge=0)
    overdue: bool
    in_inspection_qty: Qty = Decimal(0)
    lots: tuple[LotUse, ...] = ()  # of in_inspection_qty; the rest has no known date
    state: ChaseState
    previous_stop_date: date | None = None
    previous_missing_qty: Qty | None = None
    solved_reason: SolvedReason | None = None
    # As if the overdue goods came today. None with overdue=True: then nothing would stop.
    stop_date_if_overdue_arrives: date | None = None
    next_party: NextParty
    recommendation: Recommendation | None = None  # None: solved
    counted: bool = False  # the stock was counted by a person, not taken from the ERP
    days: tuple[DayBalance, ...]
    receipts: tuple[ReceiptUse, ...]
    promises: tuple[PromisedDate, ...]


class ImportProblem(ContractModel):
    """A row that was not used, or was used with a doubt. Nothing is dropped silently."""

    file: str  # needs, orders or stock
    row: int | None
    code: str = Field(pattern=r"^[A-Z][A-Z_]+$")
    detail: str = ""
    used: bool = False


class Undetermined(ContractModel):
    """A material that cannot be calculated. It is on the list: hiding it would be dangerous."""

    material_id: ErpCode
    material_name: str | None = None
    first_need_date: date | None
    problems: tuple[ImportProblem, ...]


class SourceFile(ContractModel):
    kind: str = Field(pattern=r"^(needs|orders|stock)$")
    name: str
    exported_at: AwareDatetime | None  # typed or taken from the file; None: unknown
    rows: int = Field(ge=0)
    rows_before: int | None = None


class ChaseSettings(ContractModel):
    """Where factories differ. Every value is shown to the user with the list."""

    workdays_until_usable: int = Field(default=1, ge=0, le=30)  # after the delivery day
    inspection_workdays: int = Field(default=0, ge=0, le=60)
    preparation_workdays: int = Field(default=0, ge=0, le=30)  # before the need date
    saturday_is_workday: bool = False
    holidays: tuple[date, ...] = ()
    extra_workdays: tuple[date, ...] = ()
    near_days: int = Field(default=7, ge=1, le=60)  # calendar days: the first group of the list
    horizon_days: int = Field(default=30, ge=1, le=180)  # calendar days: the list looks so far

    @model_validator(mode="after")
    def _near_is_not_after_the_horizon(self) -> Self:
        if self.near_days > self.horizon_days:
            raise ValueError("the near range is longer than the whole list")
        return self


class CountConflict(ContractModel):
    """A person counted the stock, and a newer export says something else. Until somebody decides,
    the smaller quantity counts."""

    material_id: ErpCode
    material_name: str | None = None
    unit: UnitText
    counted_qty: Qty
    counted_at: AwareDatetime
    counted_by: str
    erp_qty: Decimal


class EnteredDate(ContractModel):
    """A date that a person typed in, for example after a phone call, and that still counts."""

    call_id: EntityId  # "T-..."
    po_id: ErpCode
    line_no: int = Field(ge=1)
    schedule_no: int = Field(ge=1)
    material_id: ErpCode
    material_name: str | None = None
    parts: tuple[PromisedDate, ...]


class InternalQuestion(ContractModel):
    """The buyer asks material control about a change that a supplier wants."""

    reply_id: EntityId
    supplier_name: str
    po_id: ErpCode
    line_no: int = Field(ge=1)
    material_id: ErpCode
    material_name: str | None = None
    field: DifferenceField
    ordered: str
    replied: str
    stop_date: date | None = None  # as if the change were accepted
    answer: InternalAnswer | None = None


class ChaseList(ContractModel):
    as_of: date
    previous_as_of: date | None
    data_origin: DataOrigin
    horizon_end: date
    near_end: date  # the last day of the first group (one week by default)
    history_since: date
    settings: ChaseSettings
    files: tuple[SourceFile, ...]
    items: tuple[ChaseItem, ...]
    undetermined: tuple[Undetermined, ...]
    materials_checked: int = Field(ge=0)
    # Checked, and nothing stops within the horizon. A missing name is its number.
    without_stop: tuple[Part, ...] = ()
    below_safety: tuple[LowStock, ...] = ()
    waiting_release: tuple[ReleaseNeeded, ...] = ()
    count_conflicts: tuple[CountConflict, ...] = ()
    questions: tuple[InternalQuestion, ...] = ()
    entered_dates: tuple[EnteredDate, ...] = ()
    problems: tuple[ImportProblem, ...]
