"""Assess one supplier document: extraction -> measurement -> rule engine -> findings.

Meaning of a comparison:

* a certificate (MEASURED) reports results: each result must lie inside the buyer's limits;
* a data sheet, catalogue or supplier quality spec (GUARANTEED) promises a range: the whole
  promised range must lie inside the buyer's limits. A promise that only overlaps them is
  NEEDS_REVIEW (``PARTIAL_OVERLAP``), because conforming *and* non-conforming parts fit it.

Buyer specifications, drawings, amendments and standards are not supplier evidence and are
refused. Values are withheld from the engine (and so can never PASS) when the extraction is not
``STATED``, the value is implausible or belongs to another product, or it cannot be expressed
exactly.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from domain_contracts.master import SpecificationVersion
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    ComplianceCheck,
    ComplianceOutcome,
    EvidenceRef,
    ExceptionClause,
    ExtractionMethod,
    SpecMeasurement,
    SpecRequirement,
)
from spec_compliance import MODULE_NAME
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.plausibility import (
    PlausibleRange,
    from_condition,
    implausible,
    other_product,
)
from spec_compliance.assessment.requirements import RegisterSpec
from spec_compliance.rules import Context, Evaluation, evaluate
from spec_compliance.v3.extract import Citation, Extraction
from spec_compliance.values import Interval, ValueParseError, normalise_text, parse_value

OC = ComplianceOutcome
SUPPLIER_GENRES = frozenset(
    {"COA_OR_CERT", "SUPPLIER_DATASHEET", "SUPPLIER_CATALOGUE", "SUPPLIER_QUALITY_SPEC"}
)


class NotSupplierEvidence(ValueError):
    """The document states requirements, not supplier results or guarantees."""


@dataclass(frozen=True, slots=True)
class Finding:
    """What a reviewer sees for one CTQ."""

    ctq_id: str
    critical: bool
    outcome: ComplianceOutcome
    reason: str
    extraction: Extraction | None
    check: ComplianceCheck | None  # None: the CTQ has no requirement record

    def as_dict(self) -> dict[str, Any]:
        return {
            "ctq_id": self.ctq_id,
            "critical": self.critical,
            "outcome": self.outcome.value,
            "reason": self.reason,
            "extraction": self.extraction.as_dict() if self.extraction else None,
            "check": self.check.model_dump(mode="json") if self.check else None,
        }


@dataclass(frozen=True, slots=True)
class Assessment:
    document_id: str
    outcome: ComplianceOutcome
    findings: tuple[Finding, ...]
    evaluation: Evaluation

    def as_dict(self) -> dict[str, Any]:
        return {
            "assessment_version": ASSESSMENT_VERSION,
            "document_id": self.document_id,
            "outcome": self.outcome.value,
            "final_authority": "QA",
            "findings": [f.as_dict() for f in self.findings],
            "verdict": self.evaluation.verdict.model_dump(mode="json"),
        }


class _Withheld(Exception):
    pass


def evidence_ref(document_id: str, cit: Citation) -> EvidenceRef:
    page = sheet = cell = None
    if cit.where.get("pages"):
        page = cit.where["pages"][0]
    elif cit.where.get("cells"):
        ref = str(cit.where["cells"][0])
        sheet, _, cell = ref.rpartition("!")
    return EvidenceRef(
        document_id=document_id,
        page=page,
        sheet=sheet or None,
        cell=cell,
        text_span=cit.quote.strip() or None,
        section=tuple(s.strip()[:300] for s in cit.section if s.strip()),
    )


def _text(value: Mapping[str, Any], unit: str | None, typical: bool) -> tuple[str, Interval]:
    """Canonical text of a limit in the register unit, and the interval it must mean."""

    def dec(key: str) -> Decimal | None:
        return None if value.get(key) is None else Decimal(str(value[key]))

    suffix = f" {unit}" if unit and unit != "1" else ""
    comp = value["comparator"]
    if typical:
        v = dec("value")
        if comp != "POINT" or v is None:
            raise _Withheld("TYPICAL_ONLY")  # "≥ 91 %" in a sheet of typical values
        return f"typ. {v}{suffix}", Interval(None, None)
    if comp == "MIN":
        inc = bool(value.get("lower_inclusive", True))
        return f"{'≥' if inc else '>'} {dec('lower')}{suffix}", Interval(dec("lower"), None, inc)
    if comp == "MAX":
        inc = bool(value.get("upper_inclusive", True))
        return (
            f"{'≤' if inc else '<'} {dec('upper')}{suffix}",
            Interval(None, dec("upper"), True, inc),
        )
    if comp == "RANGE":
        return f"{dec('lower')} ~ {dec('upper')}{suffix}", Interval(dec("lower"), dec("upper"))
    if comp == "NOMINAL_TOL":
        nom, plus, minus = dec("nominal"), dec("tol_plus"), dec("tol_minus")
        if nom is not None and plus is not None and minus is not None:
            text = f"{nom} +{plus:f}/-{minus:f}{suffix}"
            return text, Interval(nom - minus, nom + plus)
    raise _Withheld(f"VALUE_NOT_EXPRESSIBLE: {comp}")


def _payloads(
    ext: Extraction,
    req: SpecRequirement,
    attestation: bool,
    rng: PlausibleRange | None,
    form: re.Pattern[str] | None,
    target_product: str | None,
) -> list[dict[str, Any]]:
    """Measurement value fields for one extraction; raises ``_Withheld`` with the reason."""
    if ext.status != "STATED":
        raise _Withheld(ext.reason or ext.status)
    if ext.value is None or ext.citation is None:
        raise _Withheld("NO_VALUE_OR_CITATION")
    if sibling := other_product(ext.citation.section, target_product):
        raise _Withheld(f"OTHER_PRODUCT_SECTION: {sibling}")
    if ext.authority == "UNDECLARED":  # nobody has said yet that the supplier stands by it
        raise _Withheld("BASIS_NOT_DECLARED")
    value, typical = ext.value, ext.authority == "TYPICAL"
    if req.unit is None:
        if typical:
            raise _Withheld("TYPICAL_ONLY")
        stated = [str(a) for a in value.get("allowed", [])]
        if not stated and value.get("text"):
            stated = [str(value["text"])]
        if not stated:
            raise _Withheld("NOT_A_CATEGORY")
        known = {normalise_text(a) for a in req.allowed_values}
        hits = [normalise_text(s) in known for s in stated]
        if attestation and not all(hits):
            raise _Withheld("ATTESTATION_NEEDS_HUMAN")  # wording differs: never a FAIL
        if any(hits) and not all(hits):
            raise _Withheld("CATEGORY_PARTLY_ALLOWED: " + " / ".join(stated))
        if not all(hits) and not all(form and form.fullmatch(normalise_text(s)) for s in stated):
            raise _Withheld("CATEGORY_NOT_RECOGNISED: " + " / ".join(stated))
        return [{"text_value": s} for s in stated]
    if value.get("comparator") in ("CATEGORICAL", "TEXT", "TOL_ONLY"):
        raise _Withheld(f"VALUE_NOT_EXPRESSIBLE: {value.get('comparator')}")
    if rng is not None and (why := implausible(value, rng)):
        raise _Withheld(f"IMPLAUSIBLE_VALUE: {why}")
    if ext.authority == "MEASURED" and value.get("comparator") != "POINT":
        raise _Withheld("LIMIT_IS_NOT_A_RESULT")  # second barrier behind the extractor
    if why := from_condition(value, ext.citation.quote, ext.context):
        raise _Withheld(f"VALUE_FROM_CONDITION: {why}")
    if value["comparator"] == "POINT" and not typical:
        if ext.authority != "MEASURED":
            raise _Withheld("POINT_IS_NOT_A_GUARANTEE")
        return [{"value": Decimal(str(value["value"])), "unit_text": req.unit.value}]
    text, want = _text(value, req.unit.value, typical)
    try:  # the engine re-parses the text: it must read back exactly what was extracted
        got = parse_value(text).interval()
    except ValueParseError as exc:
        raise _Withheld(f"VALUE_NOT_EXPRESSIBLE: {exc.code}") from None
    if not typical and got != want:
        raise _Withheld("VALUE_NOT_EXPRESSIBLE: round trip")
    return [{"text_value": text, "unit_text": req.unit.value}]


def written_value(ext: Extraction, unit: str | None) -> str | None:
    """A checked extraction as the text a reviewer would type, or None if it has no such form."""
    if ext.status != "STATED" or ext.value is None or ext.authority == "TYPICAL":
        return None
    value = ext.value
    stated = [str(a) for a in value.get("allowed", [])] or [str(value.get("text") or "")]
    if unit is None:
        return stated[0] if len(stated) == 1 and stated[0] else None
    if value.get("comparator") == "POINT":
        return f"{value['value']}{f' {unit}' if unit != '1' else ''}"
    try:
        return _text(value, unit, False)[0]
    except (_Withheld, KeyError):
        return None


def assess(
    document_id: str,
    genre: str,
    extractions: Iterable[Extraction],
    spec: RegisterSpec,
    versions: Sequence[SpecificationVersion],
    approved: Sequence[SpecRequirement],
    ctx: Context,
    *,
    ranges: Mapping[str, PlausibleRange],
    category_forms: Mapping[str, re.Pattern[str]],
    data_origin: DataOrigin,
    recorded_at: datetime,
    target_product: str | None = None,
    manual: Mapping[str, SpecMeasurement] | None = None,
    exceptions: Sequence[ExceptionClause] = (),
    confirmed: Collection[str] = (),
) -> Assessment:
    """``approved`` are the human-approved requirements of ``spec``; drafts are never judged.

    ``manual`` holds values a reviewer read from the document (ctq_id -> measurement). They
    replace the extracted value and go through the same rule engine.

    ``confirmed`` are the items whose reading a person confirmed. They matter only for a material
    in trial mode: there every other reading stays with a person, whatever the rules say.
    """
    if genre not in SUPPLIER_GENRES:
        raise NotSupplierEvidence(f"{genre} is not supplier evidence")
    by_ctq: dict[str, Extraction] = {}
    for e in extractions:
        if e.ctq_id in by_ctq:
            raise ValueError(f"two extractions for {e.ctq_id}")
        by_ctq[e.ctq_id] = e
    reqs = {r.parameter: r for r in approved if r.spec_id == spec.spec_id}
    withheld: dict[str, str] = {}
    measurements: list[SpecMeasurement] = []
    manual = manual or {}
    for ctq_id, req in reqs.items():
        if ctq_id in manual:
            m = manual[ctq_id]
            if m.parameter != ctq_id or m.extraction_method is not ExtractionMethod.MANUAL:
                raise ValueError(f"{ctq_id}: not a manual measurement of this CTQ")
            measurements.append(m)
            continue
        ext = by_ctq.get(ctq_id)
        if ext is None:
            withheld[ctq_id] = "NOT_EXTRACTED"
            continue
        try:
            payloads = _payloads(
                ext,
                req,
                ctq_id in spec.attestations,
                ranges.get(ctq_id),
                category_forms.get(ctq_id),
                target_product,
            )
        except _Withheld as why:
            withheld[ctq_id] = str(why)
            continue
        assert ext.citation is not None
        for i, fields in enumerate(payloads):
            key = f"{document_id}|{ctq_id}|{ctx.lot_id}|{i}"
            measurements.append(
                SpecMeasurement(
                    measurement_id=f"MEA-{hashlib.sha256(key.encode()).hexdigest()[:20]}",
                    document_id=document_id,
                    material_id=ctx.material_id,
                    supplier_id=ctx.supplier_id,
                    lot_id=ctx.lot_id,
                    parameter=ctq_id,
                    raw_text=ext.citation.quote.strip() or "(no text)",
                    evidence=evidence_ref(document_id, ext.citation),
                    extraction_method=ExtractionMethod.DETERMINISTIC_PARSER,
                    provenance=Provenance(
                        data_origin=data_origin,
                        generated_by=MODULE_NAME,
                        generator_version=ASSESSMENT_VERSION,
                        source_reference=f"document:{document_id}",
                        recorded_at=recorded_at,
                    ),
                    **fields,
                )
            )
    ev = evaluate(spec.spec_id, versions, approved, measurements, exceptions, ctx)
    checks = {c.parameter: c for c in ev.checks}
    singles = [
        m.model_copy(update={"measurement_id": f"{m.measurement_id}-{k}", "value": Decimal(v)})
        for m in measurements
        if m.parameter not in manual and m.value is not None
        for k, v in enumerate(by_ctq[m.parameter].singles)
    ]
    tested_singly = {m.parameter for m in singles}
    single_checks = {
        x.parameter: x.outcome
        for x in evaluate(spec.spec_id, versions, approved, singles, exceptions, ctx).checks
        if x.parameter in tested_singly
    }
    untried = set(spec.ctq_ids) - set(confirmed) - set(manual) if spec.trial else set()
    if untried:  # the verdict record must not say more than the findings
        seen = [m for m in measurements if m.parameter not in untried]
        verdict = evaluate(spec.spec_id, versions, approved, seen, exceptions, ctx)
    else:
        verdict = ev
    findings = []
    for ctq_id in spec.ctq_ids:
        ext, check = by_ctq.get(ctq_id), checks.get(ctq_id)
        if check is None:
            outcome = OC.NEEDS_REVIEW
            reason = spec.unsupported.get(ctq_id, "REQUIREMENT_NOT_APPROVED")
        elif ctq_id in withheld:
            reason = withheld[ctq_id]
            absent = re.match(r"NOT_STATED|NOT_EXTRACTED|TOLERANCE_ONLY", reason)
            outcome = OC.UNKNOWN if absent else OC.NEEDS_REVIEW
        else:
            outcome, reason = check.outcome, check.reason.value
            single = single_checks.get(ctq_id, OC.PASS)
            if outcome is OC.PASS and single is not OC.PASS:  # the mean passes, one piece fails
                outcome, reason = OC.NEEDS_REVIEW, "SPECIMEN_OUTSIDE_LIMIT"
            elif ctq_id in untried and outcome in (OC.PASS, OC.FAIL):
                outcome, reason = OC.NEEDS_REVIEW, "TRIAL_NOT_CONFIRMED"
        findings.append(Finding(ctq_id, ctq_id in spec.critical, outcome, reason, ext, check))
    return Assessment(document_id, overall(findings), tuple(findings), verdict)


def overall(findings: Iterable[Finding]) -> ComplianceOutcome:
    outcomes = {f.outcome for f in findings}
    if OC.FAIL in outcomes:
        return OC.FAIL
    return OC.PASS if outcomes == {OC.PASS} else OC.NEEDS_REVIEW
