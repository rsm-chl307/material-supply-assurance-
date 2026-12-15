"""Fail-closed consistency checks run before anything is written.

The oracle table below restates brief §6 independently of ``build.construct``; every expected
outcome must agree with it, and every constructed value must stand in the stated relation to
its acceptance limits (checked with ``Decimal`` arithmetic on the constructed numbers, not by
re-parsing the written text).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal

from domain_contracts.master import SpecificationVersion, SpecVersionStatus
from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import (
    NUMERIC_KINDS,
    ComplianceOutcome,
    ReasonCode,
    RequirementStatus,
    SpecRequirement,
    ValueKind,
)
from synthetic_data.documents.build import JUDGEMENT_WORDS, DocumentSet
from synthetic_data.documents.config import DefectType, DocType
from synthetic_data.documents.model import Row, expected_verdict

OC = ComplianceOutcome
RC = ReasonCode
D = DefectType
PASS_WORDS = frozenset(w[0] for w in JUDGEMENT_WORDS)
_FAIL_SIDE = frozenset({RC.BELOW_LOWER, RC.ABOVE_UPPER})

# brief §6: defect -> (expected outcome, allowed reasons)
ORACLE: dict[DefectType, tuple[ComplianceOutcome, frozenset[ReasonCode]]] = {
    D.BOUNDARY_VALUE: (OC.PASS, frozenset({RC.WITHIN_LIMITS})),
    D.OUT_OF_SPEC_LOW: (OC.FAIL, frozenset({RC.BELOW_LOWER})),
    D.OUT_OF_SPEC_HIGH: (OC.FAIL, frozenset({RC.ABOVE_UPPER})),
    D.MISSING_PARAMETER: (OC.UNKNOWN, frozenset({RC.MISSING_VALUE})),
    D.EMPTY_RESULT: (OC.UNKNOWN, frozenset({RC.MISSING_VALUE})),
    D.ALT_UNIT: (OC.PASS, frozenset({RC.WITHIN_LIMITS})),
    D.WRONG_DIMENSION_UNIT: (OC.NEEDS_REVIEW, frozenset({RC.UNIT_INCOMPATIBLE})),
    D.UNKNOWN_UNIT: (OC.NEEDS_REVIEW, frozenset({RC.UNIT_UNRECOGNISED})),
    D.MISSING_UNIT: (OC.NEEDS_REVIEW, frozenset({RC.UNIT_MISSING})),
    D.TYPICAL_REPORTED: (OC.NEEDS_REVIEW, frozenset({RC.TYPICAL_ONLY})),
    D.DECIMAL_COMMA: (OC.NEEDS_REVIEW, frozenset({RC.AMBIGUOUS_NUMBER})),
    D.CENSORED_WITHIN: (OC.PASS, frozenset({RC.WITHIN_LIMITS})),
    D.CENSORED_STRADDLE: (OC.NEEDS_REVIEW, frozenset({RC.PARTIAL_OVERLAP})),
    D.CATEGORICAL_MISMATCH: (OC.FAIL, frozenset({RC.NOT_ALLOWED})),
    D.SUPPLIER_JUDGEMENT_WRONG: (OC.FAIL, _FAIL_SIDE),
    D.MULTI_SAMPLE_ONE_FAIL: (OC.FAIL, _FAIL_SIDE),
}
CLEAN_ORACLE: dict[ValueKind, tuple[ComplianceOutcome, ReasonCode]] = {
    ValueKind.TYPICAL: (OC.INFORMATIONAL, RC.TYPICAL_ONLY),
    ValueKind.CATEGORICAL: (OC.PASS, RC.ALLOWED),
    ValueKind.BIN: (OC.PASS, RC.ALLOWED),
    **dict.fromkeys(NUMERIC_KINDS, (OC.PASS, RC.WITHIN_LIMITS)),
}
_INSIDE_DEFECTS = frozenset(
    {
        D.ALT_UNIT,
        D.WRONG_DIMENSION_UNIT,
        D.UNKNOWN_UNIT,
        D.MISSING_UNIT,
        D.TYPICAL_REPORTED,
        D.DECIMAL_COMMA,
    }
)


def _inside(v: Decimal, lo: Decimal | None, hi: Decimal | None) -> bool:
    return (lo is None or v > lo) and (hi is None or v < hi)


def _outside(v: Decimal, lo: Decimal | None, hi: Decimal | None) -> bool:
    return (lo is not None and v < lo) or (hi is not None and v > hi)


def _check_rows(
    req: SpecRequirement, defect: DefectType | None, rows: list[Row], reason: ReasonCode
) -> list[str]:
    where = f"{req.requirement_id}"
    kind = req.value_kind
    if defect is D.MISSING_PARAMETER:
        return [] if not rows else [f"{where}: MISSING_PARAMETER but {len(rows)} rows"]
    if not rows:
        return [f"{where}: no rows"]
    if defect is D.EMPTY_RESULT:
        ok = len(rows) == 1 and rows[0].text("result") == ""
        return [] if ok else [f"{where}: EMPTY_RESULT row is not a single empty result"]
    if any(r.text("result") == "" for r in rows):
        return [f"{where}: unexpected empty result"]
    if kind in (ValueKind.CATEGORICAL, ValueKind.BIN):
        allowed = set(req.allowed_values)
        texts = [r.text("result") for r in rows]
        if defect is D.CATEGORICAL_MISMATCH:
            return [] if all(t not in allowed for t in texts) else [f"{where}: mismatch allowed"]
        return [] if all(t in allowed for t in texts) else [f"{where}: clean value not allowed"]
    if kind is ValueKind.TYPICAL:
        return [] if defect is None else [f"{where}: defect on a TYPICAL requirement"]
    lo, hi = req.limits().lower, req.limits().upper
    values = [r.value for r in rows]
    if any(v is None for v in values):
        return [f"{where}: numeric row without a constructed value"]
    vals = [v for v in values if v is not None]
    problems: list[str] = []
    if defect is None or defect in _INSIDE_DEFECTS:
        if not all(_inside(v, lo, hi) for v in vals):
            problems.append(f"{where}: clean-constructed value not strictly inside limits")
    elif defect is D.BOUNDARY_VALUE:
        if not (len(vals) == 1 and vals[0] in (lo, hi)):
            problems.append(f"{where}: boundary value is not on a bound")
    elif defect in (D.OUT_OF_SPEC_LOW, D.OUT_OF_SPEC_HIGH, D.SUPPLIER_JUDGEMENT_WRONG):
        v = vals[0]
        if len(vals) != 1 or not _outside(v, lo, hi):
            problems.append(f"{where}: out-of-spec value is inside limits")
        elif (reason is RC.BELOW_LOWER) != (lo is not None and v < lo):
            problems.append(f"{where}: reason {reason} does not match the failing side")
        if defect is D.SUPPLIER_JUDGEMENT_WRONG and rows[0].text("judgement") not in PASS_WORDS:
            problems.append(f"{where}: supplier judgement does not claim a pass")
    elif defect is D.MULTI_SAMPLE_ONE_FAIL:
        bad = [v for v in vals if _outside(v, lo, hi)]
        good = [v for v in vals if _inside(v, lo, hi)]
        if len(vals) < 2 or len(bad) != 1 or len(good) != len(vals) - 1:
            problems.append(f"{where}: multi-sample does not have exactly one failing sample")
    elif defect in (D.CENSORED_WITHIN, D.CENSORED_STRADDLE):
        if kind is not ValueKind.MAX or hi is None or len(vals) != 1:
            problems.append(f"{where}: censored defect needs a MAX requirement")
        elif (vals[0] <= hi) != (defect is D.CENSORED_WITHIN):
            problems.append(f"{where}: censored bound on the wrong side of the limit")
    return problems


def validate_document_set(ds: DocumentSet) -> list[str]:
    cfg = ds.config
    problems: list[str] = []

    # contracts ------------------------------------------------------------------------
    for v in ds.spec_versions:
        SpecificationVersion.model_validate(v.model_dump())
        if v.status is not SpecVersionStatus.APPROVED:
            problems.append(f"{v.spec_id}: version not APPROVED")
        if v.provenance.data_origin is not DataOrigin.SYNTHETIC:
            problems.append(f"{v.spec_id}: provenance not SYNTHETIC")
    req_by_id: dict[str, SpecRequirement] = {}
    for q in ds.requirements:
        SpecRequirement.model_validate(q.model_dump())
        if q.status is not RequirementStatus.APPROVED:
            problems.append(f"{q.requirement_id}: not APPROVED")
        if q.provenance.data_origin is not DataOrigin.SYNTHETIC:
            problems.append(f"{q.requirement_id}: provenance not SYNTHETIC")
        if q.requirement_id in req_by_id:
            problems.append(f"duplicate requirement id {q.requirement_id}")
        req_by_id[q.requirement_id] = q
    for spec in ds.specs:
        kinds = {q.value_kind for q in spec.requirements}
        if ValueKind.TYPICAL not in kinds:
            problems.append(f"{spec.spec_id}: no TYPICAL requirement")

    # documents ------------------------------------------------------------------------
    ids = [d.document_id for d in ds.documents]
    if len(ids) != len(set(ids)):
        problems.append("duplicate document ids")
    coas = [d for d in ds.documents if d.doc_type is DocType.COA]
    if len(coas) != cfg.n_coas:
        problems.append(f"{len(coas)} COAs, expected {cfg.n_coas}")
    for doc in ds.documents:
        if not doc.rows:
            problems.append(f"{doc.document_id}: empty table")
        for row in doc.rows:
            for text in row.cells.values():
                if text.startswith("=") or text != text.strip():
                    problems.append(f"{doc.document_id}: unsafe cell text {text!r}")
    for doc_id in ds.multipage_forced:
        forced = next(d for d in ds.documents if d.document_id == doc_id)
        if (forced.pages or 1) < 2:
            problems.append(f"{doc_id}: forced multi-page PDF has one page")

    # defects --------------------------------------------------------------------------
    counts = Counter(d.defect_type for d in ds.defects)
    for defect in DefectType:
        if counts.get(defect, 0) != cfg.defect_counts[defect]:
            problems.append(
                f"{defect.value}: {counts.get(defect, 0)} placed, {cfg.defect_counts[defect]} "
                "configured"
            )
    per_doc: dict[str, list[str | None]] = defaultdict(list)
    for d in ds.defects:
        per_doc[d.document_id].append(d.parameter)
    for doc_id, params in per_doc.items():
        if len(params) > cfg.max_defects_per_coa:
            problems.append(f"{doc_id}: {len(params)} defects > max {cfg.max_defects_per_coa}")
        if len(params) != len(set(params)):
            problems.append(f"{doc_id}: two defects on one parameter")

    # outcomes, constructions and verdicts --------------------------------------------
    outcomes_by_doc: dict[str, list[ComplianceOutcome]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    seen_by_doc: dict[str, set[str]] = defaultdict(set)
    docs = {d.document_id: d for d in coas}
    for o in ds.expected_outcomes:
        key = (o.document_id, o.requirement_id)
        if key in seen:
            problems.append(f"duplicate expected outcome {key}")
        seen.add(key)
        seen_by_doc[o.document_id].add(o.requirement_id)
        req = req_by_id.get(o.requirement_id)
        coa = docs.get(o.document_id)
        if req is None or coa is None or req.spec_id != coa.spec_id:
            problems.append(f"{key}: outcome refers to an unknown document / requirement")
            continue
        if o.defect_type is None:
            want_outcome, want_reason = CLEAN_ORACLE[req.value_kind]
            ok = (o.expected_outcome, o.expected_reason) == (want_outcome, want_reason)
        else:
            want_outcome, reasons = ORACLE[o.defect_type]
            ok = o.expected_outcome is want_outcome and o.expected_reason in reasons
        if not ok:
            problems.append(f"{key}: expected outcome disagrees with brief §6")
        rows = [r for r in coa.rows if r.requirement_id == o.requirement_id]
        problems += _check_rows(req, o.defect_type, rows, o.expected_reason)
        outcomes_by_doc[o.document_id].append(o.expected_outcome)
    reqs_by_spec: dict[str, set[str]] = defaultdict(set)
    for q in req_by_id.values():
        reqs_by_spec[q.spec_id].add(q.requirement_id)
    for doc in coas:
        if seen_by_doc[doc.document_id] != reqs_by_spec[doc.spec_id]:
            problems.append(f"{doc.document_id}: expected outcomes do not cover the spec")
    verdict_ids = [v.document_id for v in ds.expected_verdicts]
    if sorted(verdict_ids) != sorted(docs):
        problems.append("expected verdicts do not cover every COA exactly once")
    for verdict in ds.expected_verdicts:
        if verdict.expected_outcome is not expected_verdict(outcomes_by_doc[verdict.document_id]):
            problems.append(f"{verdict.document_id}: verdict disagrees with the verdict rule")
    return problems
