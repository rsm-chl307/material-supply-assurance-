"""The internal report and the draft to a supplier: two types that share no parent.

Neither can be built from the other. The draft has no field for stock, a line stop, a target price
or a chase item, so such data cannot reach a supplier by way of a field.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, Field

from domain_contracts.base import ContractModel, EntityId
from domain_contracts.provenance import DataOrigin
from followup_contracts.erp import ErpCode
from followup_contracts.replies import (
    LineResult,
    MessageKind,
    MessageWarning,
    OtherSentence,
)


class ReportVerdict(StrEnum):
    ACTION_NEEDED = "ACTION_NEEDED"
    WAITING_FOR_SUPPLIER = "WAITING_FOR_SUPPLIER"
    WAITING_INTERNAL = "WAITING_INTERNAL"
    NOTHING_TO_DO = "NOTHING_TO_DO"


class NextStep(ContractModel):
    code: str = Field(pattern=r"^[A-Z][A-Z_]+$")
    owner: str | None = None
    due: date | None = None
    po_id: ErpCode | None = None
    line_no: int | None = None


class SummaryAuthor(StrEnum):
    PROGRAM = "PROGRAM"
    AI = "AI"


class InternalReport(ContractModel):
    schema_id: Literal["followup-report/1"] = "followup-report/1"
    report_id: EntityId
    audience: Literal["INTERNAL"] = "INTERNAL"
    created_at: AwareDatetime
    created_by: str
    data_origin: DataOrigin
    verdict: ReportVerdict
    kind: MessageKind
    message_id: EntityId
    supplier_id: ErpCode
    supplier_name: str
    lines: tuple[LineResult, ...]
    other_sentences: tuple[OtherSentence, ...]
    missing: tuple[str, ...]
    warnings: tuple[MessageWarning, ...]
    next_steps: tuple[NextStep, ...]
    summary: str
    summary_author: SummaryAuthor


class SupplierDraft(ContractModel):
    """A text for the user to send. The program never sends it."""

    draft_id: EntityId
    audience: Literal["SUPPLIER"] = "SUPPLIER"
    supplier_id: ErpCode
    language: Literal["zh-TW", "en"]
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)
