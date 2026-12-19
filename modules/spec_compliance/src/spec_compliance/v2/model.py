"""Module-local data shapes for SPEC v2 control plans and lot certificates."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from domain_contracts.spec import ComplianceCheck, ComplianceOutcome, MeasureUnit, ValueKind


class Kind(StrEnum):
    """How a structured requirement can be judged.

    NUMERIC / CATEGORICAL go through the shared rule engine. ATTESTATION needs an explicit
    CONFORMS statement plus complete method, drawing and evidence references. HOLD needs a
    controlled reference that the fixture does not provide and is always NEEDS_REVIEW.
    INFORMATIONAL is reported, never judged.
    """

    NUMERIC = "NUMERIC"
    CATEGORICAL = "CATEGORICAL"
    ATTESTATION = "ATTESTATION"
    HOLD = "HOLD"
    INFORMATIONAL = "INFORMATIONAL"


class V2Reason(StrEnum):
    WITHIN_LIMITS = "WITHIN_LIMITS"
    BELOW_LOWER = "BELOW_LOWER"
    ABOVE_UPPER = "ABOVE_UPPER"
    ALLOWED = "ALLOWED"
    NOT_ALLOWED = "NOT_ALLOWED"
    ATTESTED = "ATTESTED"
    NOT_CONFORMING = "NOT_CONFORMING"
    UNRECOGNISED_ATTESTATION = "UNRECOGNISED_ATTESTATION"
    MISSING_VALUE = "MISSING_VALUE"
    METHOD_MISSING = "METHOD_MISSING"
    METHOD_MISMATCH = "METHOD_MISMATCH"
    EVIDENCE_MISSING = "EVIDENCE_MISSING"
    DRAWING_REVISION_MISMATCH = "DRAWING_REVISION_MISMATCH"
    HOLD_CONTROLLED_REFERENCE = "HOLD_CONTROLLED_REFERENCE"
    INFORMATIONAL_NOT_JUDGED = "INFORMATIONAL_NOT_JUDGED"
    REQUIREMENT_NOT_APPROVED = "REQUIREMENT_NOT_APPROVED"
    # Engine reasons for numeric rows that are not listed above keep their engine name.


class GateReason(StrEnum):
    APPLICABILITY_MISMATCH = "APPLICABILITY_MISMATCH"
    SPEC_REVISION_MISMATCH = "SPEC_REVISION_MISMATCH"


@dataclass(frozen=True, slots=True)
class Locator:
    file: str
    page: int | None = None
    cell: str | None = None


@dataclass(frozen=True, slots=True)
class ControlRow:
    """One row of a v2 SPEC control plan, as written."""

    clause: str
    section: str
    characteristic: str
    requirement: str
    applicability: str
    method: str
    condition: str
    sampling: str
    evidence: str
    criticality: str
    locator: Locator


@dataclass(frozen=True, slots=True)
class StructuredRequirement:
    key: str  # clause, plus a/b/... when one row carries several requirements
    clause: str
    parameter: str
    kind: Kind
    criticality: str
    method: str
    requires_drawing: bool
    drawing_relative: bool = False  # deviation from a drawing nominal
    value_kind: ValueKind | None = None
    unit: MeasureUnit | None = None
    lower: Decimal | None = None
    upper: Decimal | None = None
    nominal: Decimal | None = None
    tol_minus: Decimal | None = None
    tol_plus: Decimal | None = None
    allowed_values: tuple[str, ...] = ()
    hold_reason: str | None = None

    @property
    def critical(self) -> bool:
        return self.criticality == "CRITICAL"


@dataclass(frozen=True, slots=True)
class SpecV2:
    document_id: str
    revision: str
    status: str
    family: str
    variant: str
    drawing: str
    bom: str
    source_file: str
    rows: tuple[ControlRow, ...]
    requirements: tuple[StructuredRequirement, ...]
    issues: tuple[str, ...] = ()

    @property
    def profile(self) -> str:
        return self.document_id.removeprefix("SYN-SPEC2-")


@dataclass(frozen=True, slots=True)
class CoaRow:
    key: str
    characteristic: str
    method: str
    result: str
    unit: str
    evidence: str
    locator: Locator


@dataclass(frozen=True, slots=True)
class CoaV2:
    coa_id: str
    spec_reference: str
    variant: str
    drawing: str
    bom: str
    supplier: str
    lot: str
    issued: str
    status: str
    source_file: str
    rows: tuple[CoaRow, ...]
    issues: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RowCheck:
    key: str
    parameter: str
    kind: Kind
    critical: bool
    outcome: ComplianceOutcome
    reason: str
    check: ComplianceCheck | None = None
    locator: Locator | None = None


@dataclass(slots=True)
class V2Evaluation:
    coa_id: str
    spec_document_id: str
    verdict: ComplianceOutcome
    gate: GateReason | None
    rows: list[RowCheck] = field(default_factory=list)
    critical_not_passed: tuple[str, ...] = ()
    final_authority: str = "QA"
