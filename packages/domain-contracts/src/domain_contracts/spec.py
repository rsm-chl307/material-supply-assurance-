"""Specification requirements, measurements and compliance results (PROJECT_SCOPE.md §5).

Deterministic code decides numeric compliance; an LLM may only *propose* requirements or
measurements (``ExtractionMethod.LLM_PROPOSAL``), never approve them or decide pass/fail.
QA retains final compliance authority (§5.3).

``value_kind`` semantics:

- MIN: ``lower`` (+ ``lower_inclusive``); value >= lower (> if exclusive).
- MAX: ``upper`` (+ ``upper_inclusive``); value <= upper (< if exclusive).
- RANGE: ``lower`` and ``upper`` (+ inclusivity).
- NOMINAL_TOL: ``nominal``, ``tol_minus``, ``tol_plus``; nominal - tol_minus .. nominal + tol_plus.
- TYPICAL: ``nominal`` only; informational, **never an acceptance limit**.
- CATEGORICAL: ``allowed_values``; the value must equal one of them.
- BIN: ``allowed_values`` are bin labels; the value's bin label must be one of them.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from domain_contracts.base import ContractModel, EntityId, Record
from domain_contracts.master import MaterialCode


class MeasureUnit(StrEnum):
    """Canonical codes for physical measurement units (not inventory quantities; see ``Unit``).
    Conversions between them are deterministic and live in the Spec Compliance module."""

    MILLIMETER = "mm"
    MICROMETER = "um"
    CENTIMETER = "cm"
    METER = "m"
    PERCENT = "%"
    PPM = "ppm"
    PASCAL = "Pa"
    KILOPASCAL = "kPa"
    MEGAPASCAL = "MPa"
    GIGAPASCAL = "GPa"
    NEWTON = "N"
    KILONEWTON = "kN"
    NEWTON_PER_CM = "N/cm"  # 0.5.0: peel / adhesion force per width
    DEGREE = "deg"  # 0.5.0: plane angle
    SQUARE_MILLIMETER = "mm2"  # 0.5.0: conductor cross-section
    MONTH = "month"  # 0.7.0: calendar months (shelf life); not convertible to hours
    PERCENT_PER_DEGC = "%/degC"  # 0.7.0: temperature coefficient
    GRAM_PER_CM3 = "g/cm3"
    KILOGRAM_PER_M3 = "kg/m3"
    KILOGRAM_PER_M2 = "kg/m2"
    GRAM_PER_M2 = "g/m2"
    OHM = "ohm"
    MILLIOHM = "mohm"
    KILOOHM = "kohm"
    MEGAOHM = "Mohm"
    OHM_CM = "ohm*cm"
    VOLT = "V"
    KILOVOLT = "kV"
    MILLIVOLT = "mV"
    AMPERE = "A"
    MILLIAMPERE = "mA"
    MILLIAMPERE_PER_CM2 = "mA/cm2"
    WATT = "W"
    DEGREE_CELSIUS = "degC"
    KELVIN = "K"
    HOUR = "h"
    MINUTE = "min"
    SECOND = "s"
    # 0.9.0 (ADR-053): units of materials beyond the first five
    NEWTON_PER_MM = "N/mm"
    GRAM_FORCE = "gf"
    KILOVOLT_PER_MM = "kV/mm"
    MILLIPASCAL_SECOND = "mPa*s"
    KILOJOULE_PER_M2 = "kJ/m2"
    WATT_PER_METER_KELVIN = "W/(m*K)"
    PPM_PER_DEGC = "ppm/degC"
    TEX = "tex"  # linear density, g/km
    GRAM_PER_EQUIVALENT = "g/eq"  # epoxy equivalent weight
    OHM_GRAM_PER_M2 = "ohm*g/m2"  # mass resistivity
    GRAM_PER_10MIN = "g/10min"  # melt flow rate
    GRAM_PER_100G = "g/100g"  # oil absorption
    SECOND_PER_100ML = "s/100mL"  # air permeability (Gurley)
    DIMENSIONLESS = "1"


class ValueKind(StrEnum):
    MIN = "MIN"
    MAX = "MAX"
    RANGE = "RANGE"
    NOMINAL_TOL = "NOMINAL_TOL"
    TYPICAL = "TYPICAL"
    CATEGORICAL = "CATEGORICAL"
    BIN = "BIN"


NUMERIC_KINDS = frozenset({ValueKind.MIN, ValueKind.MAX, ValueKind.RANGE, ValueKind.NOMINAL_TOL})
SET_KINDS = frozenset({ValueKind.CATEGORICAL, ValueKind.BIN})


class RequirementStatus(StrEnum):
    """Only APPROVED requirements are authoritative rule inputs (§5.1 step 4)."""

    DRAFT = "DRAFT"
    REVIEWED = "REVIEWED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RETIRED = "RETIRED"


class Limits(ContractModel):
    """Resolved numeric acceptance interval in a requirement's unit."""

    lower: Decimal | None = None
    upper: Decimal | None = None
    lower_inclusive: bool = True
    upper_inclusive: bool = True

    @model_validator(mode="after")
    def _check(self) -> Self:
        for v in (self.lower, self.upper):
            if v is not None and not v.is_finite():
                raise ValueError("limits must be finite")
        if self.lower is None and self.upper is None:
            raise ValueError("limits need at least one bound")
        if self.lower is not None and self.upper is not None:
            empty = self.lower > self.upper or (
                self.lower == self.upper and not (self.lower_inclusive and self.upper_inclusive)
            )
            if empty:
                raise ValueError("limits describe an empty interval")
        return self


class SpecRequirement(Record):
    """One structured requirement of a specification version (a row of the spec table)."""

    requirement_id: EntityId
    spec_id: EntityId
    spec_version: str = Field(min_length=1)
    family: MaterialCode
    parameter: EntityId  # canonical parameter id, e.g. "glass.thickness"
    value_kind: ValueKind
    unit: MeasureUnit | None = None
    lower: Decimal | None = None
    upper: Decimal | None = None
    lower_inclusive: bool = True
    upper_inclusive: bool = True
    nominal: Decimal | None = None
    tol_minus: Decimal | None = Field(default=None, ge=0)
    tol_plus: Decimal | None = Field(default=None, ge=0)
    allowed_values: tuple[str, ...] = ()
    is_critical: bool = False
    clause_ref: str = Field(min_length=1)  # e.g. "SPEC-GL-001 v2 §4.1"
    test_method: str | None = None
    status: RequirementStatus = RequirementStatus.DRAFT

    @model_validator(mode="after")
    def _check_shape(self) -> Self:
        k = self.value_kind
        numbers = {
            "lower": self.lower,
            "upper": self.upper,
            "nominal": self.nominal,
            "tol_minus": self.tol_minus,
            "tol_plus": self.tol_plus,
        }
        needed: dict[ValueKind, set[str]] = {
            ValueKind.MIN: {"lower"},
            ValueKind.MAX: {"upper"},
            ValueKind.RANGE: {"lower", "upper"},
            ValueKind.NOMINAL_TOL: {"nominal", "tol_minus", "tol_plus"},
            ValueKind.TYPICAL: {"nominal"},
            ValueKind.CATEGORICAL: set(),
            ValueKind.BIN: set(),
        }
        present = {name for name, v in numbers.items() if v is not None}
        if present != needed[k]:
            raise ValueError(
                f"{k} requirement needs exactly {sorted(needed[k])}, got {sorted(present)}"
            )
        for name in present:
            if not numbers[name].is_finite():  # type: ignore[union-attr]
                raise ValueError(f"{name} must be finite")
        if k in SET_KINDS:
            if not self.allowed_values or self.unit is not None:
                raise ValueError(f"{k} requirement needs allowed_values and no unit")
        else:
            if self.allowed_values:
                raise ValueError(f"{k} requirement must not have allowed_values")
            if self.unit is None:
                raise ValueError(f"{k} requirement needs a unit")
        if k in NUMERIC_KINDS:
            self.limits()  # raises on an empty interval
        return self

    def limits(self) -> Limits:
        """The acceptance interval. TYPICAL / set kinds have none (raises ValueError)."""
        k = self.value_kind
        if k is ValueKind.NOMINAL_TOL:
            assert self.nominal is not None and self.tol_minus is not None
            assert self.tol_plus is not None
            return Limits(lower=self.nominal - self.tol_minus, upper=self.nominal + self.tol_plus)
        if k in (ValueKind.MIN, ValueKind.MAX, ValueKind.RANGE):
            return Limits(
                lower=self.lower,
                upper=self.upper,
                lower_inclusive=self.lower_inclusive,
                upper_inclusive=self.upper_inclusive,
            )
        raise ValueError(f"{k} requirement has no acceptance limits")


class ExceptionClause(Record):
    """An approved deviation that replaces a requirement's acceptance criterion for a scope.

    It applies only while APPROVED, inside its validity window, and to the supplier / plant
    it names (None = any). It must carry a reason and a human approver.
    """

    exception_id: EntityId
    requirement_id: EntityId
    supplier_id: EntityId | None = None
    plant_id: EntityId | None = None
    valid_from: AwareDatetime
    valid_to: AwareDatetime | None = None
    limits: Limits | None = None
    allowed_values: tuple[str, ...] = ()
    reason: str = Field(min_length=5)
    approved_by: EntityId
    status: Literal["APPROVED", "REVOKED"] = "APPROVED"

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.limits is None) == (not self.allowed_values):
            raise ValueError("exception needs exactly one of limits / allowed_values")
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be after valid_from")
        return self


class ExtractionMethod(StrEnum):
    DETERMINISTIC_PARSER = "DETERMINISTIC_PARSER"
    LLM_PROPOSAL = "LLM_PROPOSAL"  # never authoritative without review
    MANUAL = "MANUAL"


class EvidenceRef(ContractModel):
    """Where a value was read. At least one locator besides the document is required.

    ``section`` (0.6.0) is the heading path above the value, outermost first. It helps a
    reviewer find the passage but is not a locator on its own: headings repeat in a document.
    """

    document_id: EntityId
    page: int | None = Field(default=None, ge=1)
    sheet: str | None = None
    cell: str | None = None
    text_span: str | None = Field(default=None, max_length=500)
    section: tuple[Annotated[str, Field(min_length=1, max_length=300)], ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.page is None and self.cell is None and self.text_span is None:
            raise ValueError("evidence needs page, cell or text_span")
        return self


class SpecMeasurement(Record):
    """A measured / declared value for one parameter, read from a document (e.g. a COA)."""

    measurement_id: EntityId
    document_id: EntityId
    material_id: EntityId
    supplier_id: EntityId
    lot_id: EntityId | None = None
    parameter: EntityId
    value: Decimal | None = None
    text_value: str | None = None
    unit_text: str | None = None  # as written in the document; normalised by the module
    raw_text: str = Field(min_length=1)
    evidence: EvidenceRef
    extraction_method: ExtractionMethod

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.value is not None and not self.value.is_finite():
            raise ValueError("value must be finite")
        if self.value is not None and self.text_value is not None:
            raise ValueError("a measurement is numeric or textual, not both")
        return self


class ComplianceOutcome(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    UNKNOWN = "UNKNOWN"
    INFORMATIONAL = "INFORMATIONAL"  # TYPICAL values: shown, never judged


class ReasonCode(StrEnum):
    WITHIN_LIMITS = "WITHIN_LIMITS"
    BELOW_LOWER = "BELOW_LOWER"
    ABOVE_UPPER = "ABOVE_UPPER"
    NOT_ALLOWED = "NOT_ALLOWED"
    ALLOWED = "ALLOWED"
    MISSING_VALUE = "MISSING_VALUE"
    CONFLICTING_EXCEPTIONS = "CONFLICTING_EXCEPTIONS"
    PARTIAL_OVERLAP = "PARTIAL_OVERLAP"  # e.g. "<0.5" against a limit inside that range
    AMBIGUOUS_NUMBER = "AMBIGUOUS_NUMBER"
    UNIT_MISSING = "UNIT_MISSING"
    UNIT_UNRECOGNISED = "UNIT_UNRECOGNISED"
    UNIT_INCOMPATIBLE = "UNIT_INCOMPATIBLE"
    NON_NUMERIC_VALUE = "NON_NUMERIC_VALUE"
    UNVERIFIED_SOURCE = "UNVERIFIED_SOURCE"
    TYPICAL_ONLY = "TYPICAL_ONLY"


class ComplianceCheck(Record):
    """Deterministic result of one requirement against the evidence for one lot / document."""

    check_id: EntityId
    requirement_id: EntityId
    spec_id: EntityId
    spec_version: str
    parameter: EntityId
    is_critical: bool
    outcome: ComplianceOutcome
    reason: ReasonCode
    measured_value: Decimal | None = None  # normalised to the requirement's unit
    unit: MeasureUnit | None = None
    measured_text: str | None = None
    applied_limits: Limits | None = None
    applied_allowed_values: tuple[str, ...] = ()
    exception_id: EntityId | None = None
    measurement_ids: tuple[EntityId, ...] = ()
    evidence: tuple[EvidenceRef, ...] = ()
    rule_engine_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.outcome is ComplianceOutcome.PASS and not self.evidence:
            raise ValueError("PASS requires evidence")
        return self


class ComplianceVerdict(Record):
    """Aggregate over all applicable requirements. QA retains final authority (§5.3)."""

    verdict_id: EntityId
    material_id: EntityId
    supplier_id: EntityId
    lot_id: EntityId | None = None
    document_ids: tuple[EntityId, ...]
    spec_id: EntityId
    spec_version: str
    outcome: ComplianceOutcome
    check_ids: tuple[EntityId, ...]
    counts: dict[ComplianceOutcome, int]
    critical_not_passed: tuple[EntityId, ...] = ()
    final_authority: Literal["QA"] = "QA"
    evaluated_at: AwareDatetime
    rule_engine_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.outcome is ComplianceOutcome.PASS and self.critical_not_passed:
            raise ValueError("a verdict with critical requirements not passed cannot be PASS")
        if self.outcome is ComplianceOutcome.INFORMATIONAL:
            raise ValueError("a verdict cannot be INFORMATIONAL")
        return self


class ActorKind(StrEnum):
    HUMAN = "HUMAN"
    AGENT = "AGENT"
    SYSTEM = "SYSTEM"


class AuditAction(StrEnum):
    CREATE = "CREATE"
    EDIT = "EDIT"
    TRANSITION = "TRANSITION"


class RequirementAudit(Record):
    """Append-only audit entry for a requirement (§5.1 step 7)."""

    audit_id: EntityId
    requirement_id: EntityId
    action: AuditAction
    actor_id: EntityId
    actor_kind: ActorKind
    at: AwareDatetime
    from_status: RequirementStatus | None = None
    to_status: RequirementStatus | None = None
    changed_fields: tuple[str, ...] = ()
    reason: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.action is AuditAction.EDIT:
            if not self.changed_fields:
                raise ValueError("EDIT needs changed_fields")
            if self.actor_kind is ActorKind.HUMAN and not (self.reason or "").strip():
                raise ValueError("a human edit requires a reason")
        if self.action is AuditAction.TRANSITION and (
            self.from_status is None or self.to_status is None
        ):
            raise ValueError("TRANSITION needs from_status and to_status")
        if self.to_status is RequirementStatus.APPROVED and self.actor_kind is not ActorKind.HUMAN:
            raise ValueError("only a human can approve a requirement")
        return self
