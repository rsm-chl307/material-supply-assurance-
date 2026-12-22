"""Spec-compliance contracts. All data is SYNTHETIC and exists only to exercise validation."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import T0
from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import Provenance
from domain_contracts.spec import (
    ActorKind,
    AuditAction,
    ComplianceCheck,
    ComplianceOutcome,
    ComplianceVerdict,
    EvidenceRef,
    ExceptionClause,
    ExtractionMethod,
    Limits,
    MeasureUnit,
    ReasonCode,
    RequirementAudit,
    RequirementStatus,
    SpecMeasurement,
    SpecRequirement,
    ValueKind,
)
from domain_contracts.transitions import (
    REQUIREMENT_TRANSITIONS,
    InvalidTransitionError,
    check_transition,
)

D = Decimal


def req(prov: Provenance, kind: ValueKind, **kw: Any) -> SpecRequirement:
    base: dict[str, Any] = {
        "requirement_id": "REQ-1",
        "spec_id": "SPEC-GL",
        "spec_version": "1",
        "family": MaterialFamily.SOLAR_GLASS,
        "parameter": "glass.thickness",
        "value_kind": kind,
        "unit": MeasureUnit.MILLIMETER,
        "clause_ref": "SPEC-GL v1 §4.1",
        "provenance": prov,
    }
    return SpecRequirement(**(base | kw))


class TestRequirementShape:
    def test_min_max_range_limits(self, prov: Provenance) -> None:
        assert req(prov, ValueKind.MIN, lower=D("3.0")).limits() == Limits(lower=D("3.0"))
        r = req(prov, ValueKind.MAX, upper=D("5"), upper_inclusive=False)
        assert r.limits() == Limits(upper=D("5"), upper_inclusive=False)
        rng = req(prov, ValueKind.RANGE, lower=D("1"), upper=D("2"))
        assert (rng.limits().lower, rng.limits().upper) == (D("1"), D("2"))

    def test_nominal_tolerance(self, prov: Provenance) -> None:
        r = req(
            prov, ValueKind.NOMINAL_TOL, nominal=D("3.2"), tol_minus=D("0.1"), tol_plus=D("0.2")
        )
        assert r.limits() == Limits(lower=D("3.1"), upper=D("3.4"))

    def test_typical_is_never_a_limit(self, prov: Provenance) -> None:
        r = req(prov, ValueKind.TYPICAL, nominal=D("93.5"), unit=MeasureUnit.PERCENT)
        with pytest.raises(ValueError, match="no acceptance limits"):
            r.limits()
        with pytest.raises(ValidationError):  # a typical value cannot smuggle in a bound
            req(prov, ValueKind.TYPICAL, nominal=D("93.5"), lower=D("90"))

    @pytest.mark.parametrize(
        "kw",
        [
            {"value_kind": ValueKind.MIN},  # missing lower
            {"value_kind": ValueKind.MIN, "lower": D("1"), "upper": D("2")},  # extra bound
            {"value_kind": ValueKind.RANGE, "lower": D("2"), "upper": D("1")},  # empty
            {
                "value_kind": ValueKind.RANGE,
                "lower": D("1"),
                "upper": D("1"),
                "upper_inclusive": False,
            },  # empty single point
            {"value_kind": ValueKind.MIN, "lower": D("NaN")},
            {"value_kind": ValueKind.MIN, "lower": D("1"), "unit": None},
            {"value_kind": ValueKind.CATEGORICAL},  # no allowed values
            {"value_kind": ValueKind.CATEGORICAL, "allowed_values": ("IP68",)},  # unit set
            {
                "value_kind": ValueKind.NOMINAL_TOL,
                "nominal": D("3"),
                "tol_minus": D("-1"),
                "tol_plus": D("1"),
            },
        ],
    )
    def test_invalid_shapes_rejected(self, prov: Provenance, kw: dict[str, Any]) -> None:
        kind = kw.pop("value_kind")
        with pytest.raises(ValidationError):
            req(prov, kind, **kw)

    def test_categorical(self, prov: Provenance) -> None:
        r = req(prov, ValueKind.CATEGORICAL, unit=None, allowed_values=("IP67", "IP68"))
        with pytest.raises(ValueError):
            r.limits()

    def test_default_status_is_draft(self, prov: Provenance) -> None:
        assert req(prov, ValueKind.MIN, lower=D("1")).status is RequirementStatus.DRAFT


class TestExceptionAndEvidence:
    def test_exception_needs_one_criterion_and_reason(self, prov: Provenance) -> None:
        base: dict[str, Any] = {
            "exception_id": "EX-1",
            "requirement_id": "REQ-1",
            "valid_from": T0,
            "reason": "temporary deviation approved",
            "approved_by": "QA-01",
            "provenance": prov,
        }
        ExceptionClause(**base, limits=Limits(lower=D("2.9")))
        with pytest.raises(ValidationError):
            ExceptionClause(**base)
        with pytest.raises(ValidationError):
            ExceptionClause(**base, limits=Limits(lower=D("1")), allowed_values=("A",))
        with pytest.raises(ValidationError):
            ExceptionClause(**(base | {"reason": ""}), limits=Limits(lower=D("1")))
        with pytest.raises(ValidationError):
            ExceptionClause(**base, limits=Limits(lower=D("1")), valid_to=T0)

    def test_evidence_needs_locator(self) -> None:
        EvidenceRef(document_id="DOC-1", page=2)
        assert EvidenceRef(document_id="DOC-1", page=2).section == ()
        ref = EvidenceRef(document_id="DOC-1", page=2, section=("4 Requirements", "4.2 Optical"))
        assert EvidenceRef.model_validate_json(ref.model_dump_json()) == ref
        with pytest.raises(ValidationError):  # a heading path alone is not a locator
            EvidenceRef(document_id="DOC-1", section=("4 Requirements",))
        with pytest.raises(ValidationError):
            EvidenceRef(document_id="DOC-1", page=2, section=("",))
        with pytest.raises(ValidationError):
            EvidenceRef(document_id="DOC-1")

    def test_measurement_numeric_or_text(self, prov: Provenance) -> None:
        base: dict[str, Any] = {
            "measurement_id": "M-1",
            "document_id": "DOC-1",
            "material_id": "MAT-1",
            "supplier_id": "SUP-1",
            "parameter": "glass.thickness",
            "raw_text": "3.2 mm",
            "evidence": EvidenceRef(document_id="DOC-1", page=1),
            "extraction_method": ExtractionMethod.DETERMINISTIC_PARSER,
            "provenance": prov,
        }
        SpecMeasurement(**base, value=D("3.2"), unit_text="mm")
        with pytest.raises(ValidationError):
            SpecMeasurement(**base, value=D("3.2"), text_value="3.2")
        with pytest.raises(ValidationError):
            SpecMeasurement(**base, value=D("Infinity"))


class TestResults:
    def test_pass_requires_evidence(self, prov: Provenance) -> None:
        base: dict[str, Any] = {
            "check_id": "C-1",
            "requirement_id": "REQ-1",
            "spec_id": "SPEC-GL",
            "spec_version": "1",
            "parameter": "glass.thickness",
            "is_critical": True,
            "outcome": ComplianceOutcome.PASS,
            "reason": ReasonCode.WITHIN_LIMITS,
            "rule_engine_version": "t",
            "provenance": prov,
        }
        with pytest.raises(ValidationError):
            ComplianceCheck(**base)
        ComplianceCheck(**base, evidence=(EvidenceRef(document_id="D", page=1),))

    def test_verdict_cannot_pass_with_critical_gaps(self, prov: Provenance) -> None:
        base: dict[str, Any] = {
            "verdict_id": "V-1",
            "material_id": "MAT-1",
            "supplier_id": "SUP-1",
            "document_ids": ("DOC-1",),
            "spec_id": "SPEC-GL",
            "spec_version": "1",
            "check_ids": ("C-1",),
            "counts": {ComplianceOutcome.PASS: 1},
            "evaluated_at": T0,
            "rule_engine_version": "t",
            "provenance": prov,
        }
        v = ComplianceVerdict(**base, outcome=ComplianceOutcome.PASS)
        assert v.final_authority == "QA"
        with pytest.raises(ValidationError):
            ComplianceVerdict(
                **base, outcome=ComplianceOutcome.PASS, critical_not_passed=("REQ-2",)
            )


class TestAudit:
    def base(self, prov: Provenance, **kw: Any) -> dict[str, Any]:
        return {
            "audit_id": "A-1",
            "requirement_id": "REQ-1",
            "actor_id": "u1",
            "at": T0 + timedelta(hours=1),
            "provenance": prov,
        } | kw

    def test_human_edit_requires_reason(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError):
            RequirementAudit(
                **self.base(
                    prov,
                    action=AuditAction.EDIT,
                    actor_kind=ActorKind.HUMAN,
                    changed_fields=("lower",),
                )
            )
        RequirementAudit(
            **self.base(
                prov,
                action=AuditAction.EDIT,
                actor_kind=ActorKind.HUMAN,
                changed_fields=("lower",),
                reason="typo in clause",
            )
        )

    def test_only_humans_approve(self, prov: Provenance) -> None:
        kw = {
            "action": AuditAction.TRANSITION,
            "from_status": RequirementStatus.REVIEWED,
            "to_status": RequirementStatus.APPROVED,
        }
        RequirementAudit(**self.base(prov, actor_kind=ActorKind.HUMAN, **kw))
        for kind in (ActorKind.AGENT, ActorKind.SYSTEM):
            with pytest.raises(ValidationError):
                RequirementAudit(**self.base(prov, actor_kind=kind, **kw))

    def test_transition_table(self) -> None:
        s = RequirementStatus
        check_transition("requirement", REQUIREMENT_TRANSITIONS, s.DRAFT, s.REVIEWED)
        check_transition("requirement", REQUIREMENT_TRANSITIONS, s.REVIEWED, s.APPROVED)
        for cur, tgt in [(s.DRAFT, s.APPROVED), (s.APPROVED, s.DRAFT), (s.REJECTED, s.DRAFT)]:
            with pytest.raises(InvalidTransitionError):
                check_transition("requirement", REQUIREMENT_TRANSITIONS, cur, tgt)
