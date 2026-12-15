from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from conftest import CTX, PROV, T0, VERSION, meas, req
from domain_contracts.master import SpecificationVersion, SpecVersionStatus
from domain_contracts.spec import (
    ComplianceCheck,
    ComplianceOutcome,
    ExceptionClause,
    ExtractionMethod,
    Limits,
    MeasureUnit,
    ReasonCode,
    RequirementStatus,
    SpecMeasurement,
    SpecRequirement,
    ValueKind,
)
from spec_compliance.rules import SpecVersionError, check_requirement, evaluate, select_version

OC, RC, D = ComplianceOutcome, ReasonCode, Decimal


def check(
    r: SpecRequirement, *ms: SpecMeasurement, exceptions: Sequence[ExceptionClause] = ()
) -> ComplianceCheck:
    return check_requirement(r, list(ms), list(exceptions), CTX)


class TestBoundaries:
    """A8: unit and boundary tests must be 100%. Nominal 3.2 (+0.2 / -0.1) mm -> [3.1, 3.4]."""

    @pytest.mark.parametrize(
        ("value", "unit", "outcome", "reason"),
        [
            ("3.1", "mm", OC.PASS, RC.WITHIN_LIMITS),
            ("3.4", "mm", OC.PASS, RC.WITHIN_LIMITS),
            ("3.0999", "mm", OC.FAIL, RC.BELOW_LOWER),
            ("3.4001", "mm", OC.FAIL, RC.ABOVE_UPPER),
            ("3400", "µm", OC.PASS, RC.WITHIN_LIMITS),
            ("3401", "um", OC.FAIL, RC.ABOVE_UPPER),
            ("0.34", "cm", OC.PASS, RC.WITHIN_LIMITS),
            ("0.00309", "m", OC.FAIL, RC.BELOW_LOWER),
        ],
    )
    def test_nominal_tolerance(
        self, value: str, unit: str, outcome: ComplianceOutcome, reason: ReasonCode
    ) -> None:
        c = check(req(), meas(f"{value} {unit}", value=value, unit=unit))
        assert (c.outcome, c.reason) == (outcome, reason)
        if outcome is OC.PASS:
            assert c.measured_value is not None and c.unit is MeasureUnit.MILLIMETER

    @pytest.mark.parametrize(
        ("inclusive", "value", "outcome"),
        [
            (True, "91.5", OC.PASS),
            (False, "91.5", OC.FAIL),
            (True, "91.49", OC.FAIL),
            (False, "91.51", OC.PASS),
        ],
    )
    def test_min_inclusivity(self, inclusive: bool, value: str, outcome: ComplianceOutcome) -> None:
        r = req(
            "glass.transmittance",
            ValueKind.MIN,
            unit=MeasureUnit.PERCENT,
            lower=D("91.5"),
            lower_inclusive=inclusive,
        )
        assert check(r, meas(value, "glass.transmittance", value=value, unit="%")).outcome is (
            outcome
        )

    @pytest.mark.parametrize(
        ("inclusive", "value", "outcome"),
        [
            (True, "3", OC.PASS),
            (False, "3", OC.FAIL),
            (True, "3.0001", OC.FAIL),
            (True, "0.003 Ω", OC.PASS),
            (True, "3000 µΩ", OC.NEEDS_REVIEW),  # µΩ is not a known unit
        ],
    )
    def test_max_inclusivity_and_units(
        self, inclusive: bool, value: str, outcome: ComplianceOutcome
    ) -> None:
        r = req(
            "jbox.contact_resistance",
            ValueKind.MAX,
            unit=MeasureUnit.MILLIOHM,
            upper=D("3"),
            upper_inclusive=inclusive,
        )
        num, _, unit = value.partition(" ")
        m = meas(value, "jbox.contact_resistance", value=num, unit=unit or "mΩ")
        assert check(r, m).outcome is outcome

    @pytest.mark.parametrize(
        ("raw", "outcome"),
        [
            ("85 °C", OC.PASS),
            ("358.15 K", OC.PASS),
            ("358.16 K", OC.FAIL),
            ("-40 °C", OC.PASS),
            ("-40.01 °C", OC.FAIL),
            ("185 °F", OC.NEEDS_REVIEW),
        ],
    )
    def test_temperature_range_with_offset(self, raw: str, outcome: ComplianceOutcome) -> None:
        r = req(
            "jbox.operating_temp_max",
            ValueKind.RANGE,
            unit=MeasureUnit.DEGREE_CELSIUS,
            lower=D("-40"),
            upper=D("85"),
        )
        assert check(r, meas(raw, "jbox.operating_temp_max")).outcome is outcome

    @pytest.mark.parametrize(
        ("raw", "outcome", "reason"),
        [
            ("<0.5 ppm", OC.NEEDS_REVIEW, RC.PARTIAL_OVERLAP),  # could be 0.4 or 0.2
            ("<0.2 ppm", OC.PASS, RC.WITHIN_LIMITS),
            ("<0.3 ppm", OC.PASS, RC.WITHIN_LIMITS),
            (">0.3 ppm", OC.FAIL, RC.ABOVE_UPPER),
            ("0.2-0.25 ppm", OC.PASS, RC.WITHIN_LIMITS),
        ],
    )
    def test_censored_and_range_measurements(
        self, raw: str, outcome: ComplianceOutcome, reason: ReasonCode
    ) -> None:
        r = req("glass.iron_content", ValueKind.MAX, unit=MeasureUnit.PPM, upper=D("0.3"))
        c = check(r, meas(raw, "glass.iron_content"))
        assert (c.outcome, c.reason) == (outcome, reason)

    def test_scientific_resistivity(self) -> None:
        r = req(
            "encapsulant.volume_resistivity",
            ValueKind.MIN,
            unit=MeasureUnit.OHM_CM,
            lower=D("1E15"),
        )
        assert check(r, meas("1.2×10¹⁵ Ω·cm", "encapsulant.volume_resistivity")).outcome is OC.PASS
        assert check(r, meas("9.9E14 ohm*cm", "encapsulant.volume_resistivity")).outcome is OC.FAIL


class TestNeverFalsePass:
    def test_missing_value_is_unknown(self) -> None:
        c = check(req())
        assert (c.outcome, c.reason) == (OC.UNKNOWN, RC.MISSING_VALUE) and c.measured_value is None

    @pytest.mark.parametrize(
        ("m_kwargs", "reason"),
        [
            ({"raw": "3.2", "value": "3.2", "unit": None}, RC.UNIT_MISSING),
            ({"raw": "3.2 furlong", "value": "3.2", "unit": "furlong"}, RC.UNIT_UNRECOGNISED),
            ({"raw": "3.2 %", "value": "3.2", "unit": "%"}, RC.UNIT_INCOMPATIBLE),
            ({"raw": "3,2 mm"}, RC.AMBIGUOUS_NUMBER),
            ({"raw": "conforms"}, RC.NON_NUMERIC_VALUE),
            ({"raw": "typ. 3.2 mm"}, RC.TYPICAL_ONLY),
        ],
    )
    def test_unusable_values_need_review(
        self, m_kwargs: dict[str, str | None], reason: ReasonCode
    ) -> None:
        raw = m_kwargs.pop("raw")
        assert raw is not None
        c = check(req(), meas(raw, **m_kwargs))  # type: ignore[arg-type]
        assert (c.outcome, c.reason) == (OC.NEEDS_REVIEW, reason)

    def test_llm_proposal_never_passes(self) -> None:
        for raw in ("3.2 mm", "9.9 mm"):
            c = check(req(), meas(raw, method=ExtractionMethod.LLM_PROPOSAL))
            assert (c.outcome, c.reason) == (OC.NEEDS_REVIEW, RC.UNVERIFIED_SOURCE)

    def test_typical_requirement_is_informational(self) -> None:
        r = req(
            "glass.transmittance", ValueKind.TYPICAL, unit=MeasureUnit.PERCENT, nominal=D("93.5")
        )
        c = check(r, meas("80 %", "glass.transmittance"))
        assert (c.outcome, c.reason) == (OC.INFORMATIONAL, RC.TYPICAL_ONLY)
        assert c.applied_limits is None

    def test_samples_worst_outcome(self) -> None:
        ok, bad = meas("3.2 mm"), meas("3.5 mm")
        assert check(req(), ok, meas("3.3 mm")).outcome is OC.PASS
        assert check(req(), ok, bad).outcome is OC.FAIL
        c = check(req(), ok, meas("x mm"))
        assert c.outcome is OC.NEEDS_REVIEW and len(c.evidence) == 2

    def test_unapproved_requirement_refused(self) -> None:
        with pytest.raises(ValueError, match="not APPROVED"):
            check(req(status=RequirementStatus.REVIEWED), meas("3.2 mm"))


class TestCategorical:
    def test_ip_rating(self) -> None:
        r = req("jbox.ip_rating", ValueKind.CATEGORICAL, unit=None, allowed_values=("IP68",))
        assert check(r, meas(" ip68 ", "jbox.ip_rating")).outcome is OC.PASS
        c = check(r, meas("IP67", "jbox.ip_rating"))
        assert (c.outcome, c.reason) == (OC.FAIL, RC.NOT_ALLOWED)

    def test_bin(self) -> None:
        r = req(
            "cell.efficiency_bin",
            ValueKind.BIN,
            unit=None,
            allowed_values=("25.0-25.2", "25.2-25.4"),
        )
        assert check(r, meas("25.2-25.4", "cell.efficiency_bin")).outcome is OC.PASS
        assert check(r, meas("24.8-25.0", "cell.efficiency_bin")).outcome is OC.FAIL


def exception(**kw: Any) -> ExceptionClause:
    base = {
        "exception_id": "EX-1",
        "requirement_id": "REQ-glass.thickness",
        "valid_from": T0 - timedelta(days=1),
        "reason": "approved temporary deviation",
        "approved_by": "QA-01",
        "provenance": PROV,
        "limits": Limits(lower=D("3.0"), upper=D("3.5")),
    }
    return ExceptionClause(**(base | kw))


class TestExceptions:
    def test_applicable_exception_replaces_limits(self) -> None:
        c = check(req(), meas("3.45 mm"), exceptions=[exception()])
        assert c.outcome is OC.PASS and c.exception_id == "EX-1"
        assert c.applied_limits == Limits(lower=D("3.0"), upper=D("3.5"))

    @pytest.mark.parametrize(
        "kw",
        [
            {"supplier_id": "SUP-OTHER"},
            {"plant_id": "P99"},
            {"status": "REVOKED"},
            {"valid_from": T0 + timedelta(days=1)},
            {"valid_from": T0 - timedelta(days=9), "valid_to": T0},  # valid_to is exclusive
        ],
    )
    def test_inapplicable_exception_ignored(self, kw: dict[str, object]) -> None:
        c = check(req(), meas("3.45 mm"), exceptions=[exception(**kw)])
        assert c.outcome is OC.FAIL and c.exception_id is None

    def test_two_exceptions_need_review(self) -> None:
        c = check(req(), meas("3.2 mm"), exceptions=[exception(), exception(exception_id="EX-2")])
        assert (c.outcome, c.reason) == (OC.NEEDS_REVIEW, RC.CONFLICTING_EXCEPTIONS)

    def test_exception_of_wrong_form_needs_review(self) -> None:
        c = check(req(), meas("3.2 mm"), exceptions=[exception(limits=None, allowed_values=("A",))])
        assert (c.outcome, c.reason) == (OC.NEEDS_REVIEW, RC.CONFLICTING_EXCEPTIONS)


class TestEvaluate:
    def reqs(self) -> list[SpecRequirement]:
        return [
            req(is_critical=True),
            req(
                "glass.transmittance",
                ValueKind.MIN,
                unit=MeasureUnit.PERCENT,
                lower=D("91.5"),
                is_critical=True,
            ),
            req("glass.iron_content", ValueKind.MAX, unit=MeasureUnit.PPM, upper=D("150")),
            req("glass.length", ValueKind.TYPICAL, nominal=D("2278"), is_critical=True),
        ]

    def test_pass(self) -> None:
        ms = [
            meas("3.2 mm"),
            meas("91.8 %", "glass.transmittance"),
            meas("120 ppm", "glass.iron_content"),
        ]
        ev = evaluate("SPEC-GL", [VERSION], self.reqs(), ms, [], CTX)
        assert ev.verdict.outcome is OC.PASS and not ev.verdict.critical_not_passed
        assert ev.verdict.counts[OC.INFORMATIONAL] == 1 and ev.verdict.final_authority == "QA"

    def test_missing_critical_never_passes(self) -> None:
        ms = [meas("3.2 mm"), meas("120 ppm", "glass.iron_content")]
        ev = evaluate("SPEC-GL", [VERSION], self.reqs(), ms, [], CTX)
        assert ev.verdict.outcome is OC.NEEDS_REVIEW
        assert ev.verdict.critical_not_passed == ("REQ-glass.transmittance",)

    def test_fail_dominates(self) -> None:
        ms = [meas("3.9 mm"), meas("80 ppm", "glass.iron_content")]
        assert evaluate("SPEC-GL", [VERSION], self.reqs(), ms, [], CTX).verdict.outcome is OC.FAIL

    def test_filters_and_reports(self) -> None:
        reqs = [
            *self.reqs(),
            req("glass.width", ValueKind.MAX, upper=D("1200"), status=RequirementStatus.DRAFT),
        ]
        other = meas("9 mm", material_id="MAT-OTHER")
        wrong_lot = meas("9 mm", lot_id="LOT-2")
        stray = meas("1 mm", "glass.width")
        ev = evaluate(
            "SPEC-GL", [VERSION], reqs, [meas("3.2 mm"), other, wrong_lot, stray], [], CTX
        )
        thickness = next(c for c in ev.checks if c.parameter == "glass.thickness")
        assert thickness.outcome is OC.PASS and len(thickness.measurement_ids) == 1
        assert ev.excluded_requirements == [("REQ-glass.width", "status DRAFT")]
        assert ev.unmatched_measurements == [stray.measurement_id]

    def test_deterministic_ids(self) -> None:
        ms = [meas("3.2 mm")]
        a = evaluate("SPEC-GL", [VERSION], self.reqs(), ms, [], CTX)
        b = evaluate("SPEC-GL", [VERSION], self.reqs(), ms, [], CTX)
        assert a.verdict == b.verdict and a.checks == b.checks

    def test_duplicate_approved_parameter_rejected(self) -> None:
        dup = req(requirement_id="REQ-dup")
        with pytest.raises(ValueError, match="two approved"):
            evaluate("SPEC-GL", [VERSION], [req(), dup], [], [], CTX)


class TestVersions:
    def v(
        self,
        version: str,
        start: date,
        end: date | None = None,
        plants: tuple[str, ...] = (),
        status: SpecVersionStatus = SpecVersionStatus.APPROVED,
    ) -> SpecificationVersion:
        return SpecificationVersion(
            spec_id="SPEC-GL",
            version=version,
            status=status,
            effective_from=start,
            effective_to=end,
            plant_ids=plants,
            provenance=PROV,
        )

    def test_select(self) -> None:
        vs = [
            self.v("1", date(2025, 1, 1), date(2026, 6, 1)),
            self.v("2", date(2026, 6, 1)),
            self.v("3", date(2026, 6, 1), plants=("P99",)),
            self.v("4", date(2026, 1, 1), status=SpecVersionStatus.DRAFT),
        ]
        assert select_version(vs, "SPEC-GL", "P01", date(2026, 5, 31)).version == "1"
        assert select_version(vs, "SPEC-GL", "P01", date(2026, 6, 1)).version == "2"

    def test_none_or_ambiguous(self) -> None:
        with pytest.raises(SpecVersionError):
            select_version([], "SPEC-GL", "P01", date(2026, 6, 1))
        both = [self.v("2", date(2026, 1, 1)), self.v("3", date(2026, 1, 1))]
        with pytest.raises(SpecVersionError, match="2 versions"):
            select_version(both, "SPEC-GL", "P01", date(2026, 6, 1))


def test_randomised_no_false_pass_with_missing_critical() -> None:
    """A8 gate: 'missing critical data falsely marked Pass' must be 0. 2,000 random cases."""
    rng = random.Random(20261215)
    params = ["glass.thickness", "glass.transmittance", "glass.iron_content", "glass.width"]
    false_pass = 0
    for i in range(2000):
        reqs = [
            req(
                p,
                ValueKind.RANGE,
                unit=MeasureUnit.MILLIMETER,
                lower=D("1"),
                upper=D("5"),
                is_critical=rng.random() < 0.5,
                requirement_id=f"R-{i}-{p}",
            )
            for p in params
        ]
        present = [p for p in params if rng.random() < 0.7]
        ms = [
            meas(f"{rng.uniform(0.5, 5.5):.3f} mm", p)
            for p in present
            for _ in range(rng.randint(1, 2))
        ]
        ctx = replace(CTX, lot_id=None)
        ev = evaluate("SPEC-GL", [VERSION], reqs, ms, [], ctx)
        missing_critical = any(r.is_critical and r.parameter not in present for r in reqs)
        if missing_critical and ev.verdict.outcome is OC.PASS:
            false_pass += 1
    assert false_pass == 0
