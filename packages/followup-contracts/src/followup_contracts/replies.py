"""A supplier's message and its comparison with the orders."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import ContractModel, EntityId
from domain_contracts.provenance import DataOrigin
from followup_contracts.erp import ErpCode, Price, Qty


class MessageKind(StrEnum):
    ORDER_REPLY = "ORDER_REPLY"
    SPECIFICATION = "SPECIFICATION"
    OTHER = "OTHER"


class SupplierMessage(ContractModel):
    """The words of a supplier: untrusted text, never an instruction to the program."""

    message_id: EntityId
    received_at: AwareDatetime
    supplier_id: ErpCode | None = None
    sender: str | None = Field(default=None, max_length=300)
    subject: str = Field(default="", max_length=500)
    body: str = Field(max_length=100_000)
    attachments: tuple[str, ...] = ()
    data_origin: DataOrigin


class DateBasis(StrEnum):
    ARRIVAL = "ARRIVAL"
    SHIPMENT = "SHIPMENT"  # leaves the supplier; not the day it can be used
    UNKNOWN = "UNKNOWN"


class Delivery(ContractModel):
    promised_date: date | None = None
    quantity: Qty | None = None
    basis: DateBasis = DateBasis.UNKNOWN


class ReplyLine(ContractModel):
    """What the message says about one order line, with its words."""

    po_id: ErpCode | None = None
    line_no: int | None = Field(default=None, ge=1)
    material_id: ErpCode | None = None
    deliveries: tuple[Delivery, ...] = ()
    unit_price: Price | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    confirmed_unchanged: bool = False  # "as ordered", without repeating the values
    quote: str = Field(min_length=1)
    unclear: tuple[str, ...] = ()  # words that could not be read for certain


class DifferenceField(StrEnum):
    DATE = "DATE"
    QUANTITY = "QUANTITY"
    SPLIT = "SPLIT"
    PRICE = "PRICE"
    CURRENCY = "CURRENCY"


class Decision(StrEnum):
    ACCEPT = "ACCEPT"
    REFUSE = "REFUSE"
    ASK_BACK = "ASK_BACK"
    ASK_INTERNAL = "ASK_INTERNAL"  # material control or the manager decides
    NOT_THIS_ORDER = "NOT_THIS_ORDER"  # a price for later orders: noted, this order stays


class InternalAnswer(ContractModel):
    """What material control thinks of the change. The buyer still decides."""

    acceptable: bool
    note: str = Field(default="", max_length=500)
    answered_by: str = Field(min_length=1, max_length=200)


class Difference(ContractModel):
    field: DifferenceField
    ordered: str
    replied: str
    quote: str = Field(min_length=1)
    days: int | None = None  # DATE: later (+) or earlier (-)
    decision: Decision | None = None
    amount: Decimal | None = None  # PRICE: what the open quantity costs more (+) or less (-)
    from_later: bool = False  # PRICE: the words speak of later orders, so this one may not be meant
    corrected_by: str | None = None  # a person typed this value; the quote is still the supplier's
    internal_answer: InternalAnswer | None = None


class Topic(StrEnum):
    """What unclear words are about, as far as the program can tell."""

    DATE = "DATE"
    QUANTITY = "QUANTITY"
    PRICE = "PRICE"
    CANCEL = "CANCEL"
    OTHER = "OTHER"


class LineStatus(StrEnum):
    SAME = "SAME"  # the message says so
    CHANGED = "CHANGED"
    NOT_MENTIONED = "NOT_MENTIONED"  # never the same as "unchanged"
    UNCLEAR = "UNCLEAR"  # a person reads the words


class LineResult(ContractModel):
    po_id: ErpCode
    line_no: int = Field(ge=1)
    material_id: ErpCode
    status: LineStatus
    differences: tuple[Difference, ...] = ()
    deliveries: tuple[Delivery, ...] = ()
    quote: str | None = None
    unclear: tuple[str, ...] = ()
    topics: tuple[Topic, ...] = ()  # of the unclear words
    suggested: tuple[Delivery, ...] = ()  # read but not certain: "1/12, is this the arrival day?"
    suggested_price: Price | None = None
    # Days that stand in the words of an unclear line. Nothing is known about their meaning: the
    # person is asked beside the full words, and none is chosen or typed in beforehand.
    mentioned_days: tuple[date, ...] = ()
    confirmed_on: date | None = None  # an earlier reply confirmed the values known today
    stop_date: date | None = None  # of the material, with the replied values; internal only

    @model_validator(mode="after")
    def _changed_means_a_difference(self) -> Self:
        if (self.status is LineStatus.CHANGED) != bool(self.differences):
            raise ValueError("only a changed line has differences, and it has at least one")
        return self


class MessageWarning(ContractModel):
    code: str = Field(pattern=r"^[A-Z][A-Z_]+$")
    quote: str = ""


class OtherSentence(ContractModel):
    """A sentence with an amount, a price or a condition that belongs to no compared line."""

    quote: str = Field(min_length=1)
    code: str = Field(pattern=r"^[A-Z][A-Z_]+$")
    decision: Literal["ASK_BACK", "NOTED"] | None = None  # needed for a price or a cancellation


class ReplyComparison(ContractModel):
    message_id: EntityId
    supplier_id: ErpCode
    lines: tuple[LineResult, ...]
    not_assigned: tuple[ReplyLine, ...]  # a person assigns these
    other_sentences: tuple[OtherSentence, ...]
    old_text: str = ""  # quoted earlier mails: shown folded, not compared
    missing_attachments: tuple[str, ...]
    warnings: tuple[MessageWarning, ...]
