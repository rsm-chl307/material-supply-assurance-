"""Deterministic rule engine (PROJECT_SCOPE.md §5.1 steps 5-7, §5.3).

Every requirement and every measurement is turned into an interval in the requirement's unit.

* measured interval inside the acceptance interval  -> PASS
* disjoint                                          -> FAIL (BELOW_LOWER / ABOVE_UPPER)
* partial overlap (e.g. "<0.5" vs max 0.3)          -> NEEDS_REVIEW

Guard rails:

* Only APPROVED requirements of exactly one applicable specification version are evaluated.
* TYPICAL requirements are INFORMATIONAL and never PASS / FAIL.
* No measurement -> UNKNOWN (MISSING_VALUE). A missing value can never PASS.
* Missing / unrecognised / incompatible unit, ambiguous or non-numeric values -> NEEDS_REVIEW.
* A value that was only *proposed* by an LLM (``LLM_PROPOSAL``) -> NEEDS_REVIEW (UNVERIFIED_SOURCE),
  whatever it says: an LLM is never the final authority for numeric compliance.
* Several measurements of one parameter (e.g. samples) must all pass; the worst outcome counts.
* An applicable approved exception replaces the acceptance criterion; two -> NEEDS_REVIEW.
* Verdict: any FAIL -> FAIL; else any UNKNOWN / NEEDS_REVIEW -> NEEDS_REVIEW; else PASS.
  QA keeps final authority (``final_authority = "QA"``).
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from domain_contracts.master import SpecificationVersion
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    NUMERIC_KINDS,
    SET_KINDS,
    ComplianceCheck,
    ComplianceOutcome,
    ComplianceVerdict,
    EvidenceRef,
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
from spec_compliance import MODULE_NAME, RULE_ENGINE_VERSION, __version__
from spec_compliance.units import UnitError, convert, parse_unit
from spec_compliance.values import Interval, Shape, ValueParseError, normalise_text, parse_value

OC = ComplianceOutcome
RC = ReasonCode
_SEVERITY = {OC.PASS: 0, OC.INFORMATIONAL: 0, OC.NEEDS_REVIEW: 1, OC.UNKNOWN: 2, OC.FAIL: 3}
_ORIGIN_RANK = {
    DataOrigin.REAL_OBSERVED: 0,
    DataOrigin.PUBLIC_PROXY: 1,
    DataOrigin.SYNTHETIC: 2,
    DataOrigin.UNVERIFIED: 3,
}


class SpecVersionError(ValueError):
    """No, or more than one, approved specification version applies."""


@dataclass(frozen=True, slots=True)
class Context:
    material_id: str
    supplier_id: str
    plant_id: str
    at: datetime  # evaluation time: selects spec version and exceptions
    lot_id: str | None = None


@dataclass(slots=True)
class Evaluation:
    checks: list[ComplianceCheck]
    verdict: ComplianceVerdict
    excluded_requirements: list[tuple[str, str]] = field(default_factory=list)  # (id, reason)
    unmatched_measurements: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _One:
    outcome: ComplianceOutcome
    reason: ReasonCode
    value: Decimal | None = None
    text: str | None = None


def select_version(
    versions: Iterable[SpecificationVersion], spec_id: str, plant_id: str, on: date
) -> SpecificationVersion:
    hits = [v for v in versions if v.spec_id == spec_id and v.applies_to(plant_id, on)]
    if len(hits) != 1:
        found = ", ".join(sorted(v.version for v in hits)) or "none"
        raise SpecVersionError(f"{spec_id} at {plant_id} on {on}: {len(hits)} versions ({found})")
    return hits[0]


def applicable_exceptions(
    exceptions: Iterable[ExceptionClause], requirement_id: str, ctx: Context
) -> list[ExceptionClause]:
    return [
        e
        for e in exceptions
        if e.requirement_id == requirement_id
        and e.status == "APPROVED"
        and e.valid_from <= ctx.at
        and (e.valid_to is None or ctx.at < e.valid_to)
        and e.supplier_id in (None, ctx.supplier_id)
        and e.plant_id in (None, ctx.plant_id)
    ]


# ---------------------------------------------------------------------------- interval logic


def _below(a: Interval, b: Interval) -> bool:
    """Every point of ``a`` is below every point of ``b``."""
    if a.upper is None or b.lower is None:
        return False
    return a.upper < b.lower or (
        a.upper == b.lower and not (a.upper_inclusive and b.lower_inclusive)
    )


def _inside(a: Interval, b: Interval) -> bool:
    """``a`` is a subset of ``b``."""
    if b.lower is not None:
        if a.lower is None or a.lower < b.lower:
            return False
        if a.lower == b.lower and a.lower_inclusive and not b.lower_inclusive:
            return False
    if b.upper is not None:
        if a.upper is None or a.upper > b.upper:
            return False
        if a.upper == b.upper and a.upper_inclusive and not b.upper_inclusive:
            return False
    return True


def compare(measured: Interval, accept: Interval) -> tuple[ComplianceOutcome, ReasonCode]:
    if _inside(measured, accept):
        return OC.PASS, RC.WITHIN_LIMITS
    if _below(measured, accept):
        return OC.FAIL, RC.BELOW_LOWER
    if _below(accept, measured):
        return OC.FAIL, RC.ABOVE_UPPER
    return OC.NEEDS_REVIEW, RC.PARTIAL_OVERLAP


def _limits_interval(limits: Limits) -> Interval:
    return Interval(limits.lower, limits.upper, limits.lower_inclusive, limits.upper_inclusive)


# ------------------------------------------------------------------- one measurement, one req


def _measured_interval(m: SpecMeasurement, unit: MeasureUnit) -> Interval | _One:
    if m.value is not None:
        lower = upper = m.value
        interval = Interval(lower, upper)
        unit_text = m.unit_text
    else:
        text = m.text_value if m.text_value is not None else m.raw_text
        try:
            parsed = parse_value(text)
        except ValueParseError as exc:
            code = RC.AMBIGUOUS_NUMBER if exc.code == "AMBIGUOUS_NUMBER" else RC.NON_NUMERIC_VALUE
            return _One(OC.NEEDS_REVIEW, code, text=text)
        if parsed.shape is Shape.TYPICAL:
            return _One(OC.NEEDS_REVIEW, RC.TYPICAL_ONLY, text=text)  # a typical is no result
        got = parsed.interval()
        assert got is not None
        interval = got
        unit_text = parsed.unit_text or m.unit_text
    if unit_text is None:
        if unit is not MeasureUnit.DIMENSIONLESS:
            return _One(OC.NEEDS_REVIEW, RC.UNIT_MISSING)
        source = MeasureUnit.DIMENSIONLESS
    else:
        try:
            source = parse_unit(unit_text)
        except UnitError:
            return _One(OC.NEEDS_REVIEW, RC.UNIT_UNRECOGNISED, text=unit_text)
    try:
        return Interval(
            None if interval.lower is None else convert(interval.lower, source, unit),
            None if interval.upper is None else convert(interval.upper, source, unit),
            interval.lower_inclusive,
            interval.upper_inclusive,
        )
    except UnitError:
        return _One(OC.NEEDS_REVIEW, RC.UNIT_INCOMPATIBLE, text=unit_text)


def _judge_numeric(m: SpecMeasurement, unit: MeasureUnit, accept: Interval) -> _One:
    got = _measured_interval(m, unit)
    if isinstance(got, _One):
        return got
    outcome, reason = compare(got, accept)
    value = got.lower if got.lower == got.upper else None
    return _One(
        outcome,
        reason,
        value=value,
        text=None if value is not None else (m.text_value or m.raw_text),
    )


def _judge_set(m: SpecMeasurement, allowed: Sequence[str]) -> _One:
    if m.text_value is not None:
        text = m.text_value
    elif m.value is not None:
        text = str(m.value)
    else:
        text = m.raw_text
    ok = normalise_text(text) in {normalise_text(a) for a in allowed}
    return _One(OC.PASS if ok else OC.FAIL, RC.ALLOWED if ok else RC.NOT_ALLOWED, text=text)


# ------------------------------------------------------------------------------- public API


def _id(prefix: str, *parts: str | None) -> str:
    digest = hashlib.sha256("|".join(p or "" for p in parts).encode()).hexdigest()[:20]
    return f"{prefix}-{digest}"


def _provenance(sources: Sequence[Provenance], at: datetime, ref: str) -> Provenance:
    origin = max(
        (p.data_origin for p in sources), key=_ORIGIN_RANK.__getitem__, default=DataOrigin.SYNTHETIC
    )
    return Provenance(
        data_origin=origin,
        generated_by=MODULE_NAME,
        generator_version=__version__,
        source_reference=ref,
        recorded_at=at,
    )


def check_requirement(
    req: SpecRequirement,
    measurements: Sequence[SpecMeasurement],
    exceptions: Iterable[ExceptionClause],
    ctx: Context,
) -> ComplianceCheck:
    if req.status is not RequirementStatus.APPROVED:
        raise ValueError(f"requirement {req.requirement_id} is {req.status}, not APPROVED")
    exc = applicable_exceptions(exceptions, req.requirement_id, ctx)
    applied_limits: Limits | None = None
    allowed: tuple[str, ...] = ()
    exception_id: str | None = None
    results: list[_One]
    if req.value_kind is ValueKind.TYPICAL:
        results = [_One(OC.INFORMATIONAL, RC.TYPICAL_ONLY)]
    elif len(exc) > 1:
        results = [_One(OC.NEEDS_REVIEW, RC.CONFLICTING_EXCEPTIONS)]
    elif not measurements:
        results = [_One(OC.UNKNOWN, RC.MISSING_VALUE)]
    else:
        if exc:
            exception_id = exc[0].exception_id
            applied_limits, allowed = exc[0].limits, exc[0].allowed_values
        elif req.value_kind in NUMERIC_KINDS:
            applied_limits = req.limits()
        else:
            allowed = req.allowed_values
        results = []
        mismatch = (req.value_kind in SET_KINDS) != bool(allowed)  # exception of wrong form
        for m in measurements:
            if mismatch or (applied_limits is not None and req.unit is None):
                one = _One(OC.NEEDS_REVIEW, RC.CONFLICTING_EXCEPTIONS)
            elif allowed:
                one = _judge_set(m, allowed)
            else:
                assert applied_limits is not None and req.unit is not None
                one = _judge_numeric(m, req.unit, _limits_interval(applied_limits))
            if m.extraction_method is ExtractionMethod.LLM_PROPOSAL:
                one = _One(OC.NEEDS_REVIEW, RC.UNVERIFIED_SOURCE, one.value, one.text)
            results.append(one)
    worst = max(results, key=lambda r: _SEVERITY[r.outcome])
    evidence: tuple[EvidenceRef, ...] = tuple(m.evidence for m in measurements)
    if worst.outcome is OC.PASS and not evidence:  # cannot happen; contract also forbids it
        worst = _One(OC.UNKNOWN, RC.MISSING_VALUE)
    return ComplianceCheck(
        check_id=_id(
            "CHK",
            req.requirement_id,
            ctx.material_id,
            ctx.supplier_id,
            ctx.lot_id,
            ctx.at.isoformat(),
            *sorted(m.measurement_id for m in measurements),
        ),
        requirement_id=req.requirement_id,
        spec_id=req.spec_id,
        spec_version=req.spec_version,
        parameter=req.parameter,
        is_critical=req.is_critical,
        outcome=worst.outcome,
        reason=worst.reason,
        measured_value=worst.value,
        unit=req.unit if worst.value is not None else None,
        measured_text=worst.text,
        applied_limits=applied_limits,
        applied_allowed_values=allowed,
        exception_id=exception_id,
        measurement_ids=tuple(m.measurement_id for m in measurements),
        evidence=evidence,
        rule_engine_version=RULE_ENGINE_VERSION,
        provenance=_provenance(
            [req.provenance, *(m.provenance for m in measurements)],
            ctx.at,
            f"requirement:{req.requirement_id}",
        ),
    )


def evaluate(
    spec_id: str,
    versions: Iterable[SpecificationVersion],
    requirements: Iterable[SpecRequirement],
    measurements: Iterable[SpecMeasurement],
    exceptions: Iterable[ExceptionClause],
    ctx: Context,
) -> Evaluation:
    """Evaluate one material lot / document set against the applicable specification version."""
    version = select_version(versions, spec_id, ctx.plant_id, ctx.at.date())
    excluded: list[tuple[str, str]] = []
    active: dict[str, SpecRequirement] = {}
    for r in requirements:
        if r.spec_id != spec_id or r.spec_version != version.version:
            continue
        if r.status is not RequirementStatus.APPROVED:
            excluded.append((r.requirement_id, f"status {r.status}"))
        elif r.parameter in active:
            raise ValueError(
                f"two approved requirements for {r.parameter} in {spec_id} v{version.version}"
            )
        else:
            active[r.parameter] = r
    by_param: dict[str, list[SpecMeasurement]] = defaultdict(list)
    unmatched: list[str] = []
    for m in measurements:
        if m.material_id != ctx.material_id or m.supplier_id != ctx.supplier_id:
            continue
        if ctx.lot_id is not None and m.lot_id not in (None, ctx.lot_id):
            continue
        if m.parameter in active:
            by_param[m.parameter].append(m)
        else:
            unmatched.append(m.measurement_id)
    exc = list(exceptions)
    checks = [check_requirement(active[p], by_param.get(p, []), exc, ctx) for p in sorted(active)]
    counts: dict[ComplianceOutcome, int] = defaultdict(int)
    for c in checks:
        counts[c.outcome] += 1
    judged = [c for c in checks if c.outcome is not OC.INFORMATIONAL]
    if any(c.outcome is OC.FAIL for c in judged):
        outcome = OC.FAIL
    elif any(c.outcome in (OC.UNKNOWN, OC.NEEDS_REVIEW) for c in judged) or not judged:
        outcome = OC.NEEDS_REVIEW
    else:
        outcome = OC.PASS
    docs = sorted({m.document_id for ms in by_param.values() for m in ms})
    verdict = ComplianceVerdict(
        verdict_id=_id(
            "VER",
            spec_id,
            version.version,
            ctx.material_id,
            ctx.supplier_id,
            ctx.lot_id,
            ctx.at.isoformat(),
            *docs,
        ),
        material_id=ctx.material_id,
        supplier_id=ctx.supplier_id,
        lot_id=ctx.lot_id,
        document_ids=tuple(docs),
        spec_id=spec_id,
        spec_version=version.version,
        outcome=outcome,
        check_ids=tuple(c.check_id for c in checks),
        counts=dict(counts),
        critical_not_passed=tuple(
            c.requirement_id
            for c in checks
            if c.is_critical and c.outcome not in (OC.PASS, OC.INFORMATIONAL)
        ),
        evaluated_at=ctx.at,
        rule_engine_version=RULE_ENGINE_VERSION,
        provenance=_provenance([c.provenance for c in checks], ctx.at, f"spec:{spec_id}"),
    )
    return Evaluation(checks, verdict, excluded, unmatched)
