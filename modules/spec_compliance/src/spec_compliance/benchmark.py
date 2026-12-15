"""End-to-end Synthetic Benchmark: documents -> parser -> rule engine vs generator ground truth.

The input is a document set written by ``msa-synthetic documents``
(``docs/data/SYNTHETIC_SPEC_DOCUMENTS.md``): rendered SPEC / COA files plus independent truth
files. This module reads those files only; it does not import the generator.

Two modes are measured separately so errors can be attributed:

* ``truth_spec``: approved requirements are taken from ``truth/spec_requirements.jsonl``.
  This isolates COA parsing + the rule engine.
* ``parsed_spec``: requirements are parsed from the SPEC documents (DRAFT), approved through
  ``RequirementWorkflow(four_eyes=False)``, the single-operator demo profile (ADR-021), then
  used. This is the full pipeline. Spec versions still come from the truth file, because
  the parser does not produce ``SpecificationVersion`` records.

Everything here is SYNTHETIC (AGENTS.md §4): it validates the pipeline and the detection of
injected defects, not real-world extraction accuracy. It is a Synthetic Benchmark and is
reported separately from any Public Document Benchmark (A8).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from domain_contracts.master import MaterialFamily, SpecificationVersion
from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import (
    ActorKind,
    ComplianceOutcome,
    RequirementStatus,
    SpecRequirement,
)
from spec_compliance.parsing import parse_document
from spec_compliance.rules import Context, evaluate
from spec_compliance.workflow import Actor, RequirementWorkflow

MODES = ("truth_spec", "parsed_spec")
PLANT_ID = "SYN-PLANT-ANY"  # synthetic spec versions apply to all plants
AGENT = Actor("spec-parser", ActorKind.AGENT)
OPERATOR = Actor("demo-operator", ActorKind.HUMAN)

# Spec fields compared when checking parsed SPEC drafts against truth.
SPEC_FIELDS = (
    "value_kind",
    "unit",
    "lower",
    "upper",
    "lower_inclusive",
    "upper_inclusive",
    "nominal",
    "tol_minus",
    "tol_plus",
    "allowed_values",
    "is_critical",
)


class BenchmarkInputError(ValueError):
    """The document set is missing files or is internally inconsistent."""


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise BenchmarkInputError(f"missing truth file: {path}")
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _norm(value: Any) -> Any:
    """Compare Decimals numerically and sequences as tuples."""
    if isinstance(value, Decimal):
        return value.normalize()
    if isinstance(value, str):
        try:
            return Decimal(value).normalize()
        except ArithmeticError:
            return value
    if isinstance(value, list | tuple):
        return tuple(sorted(str(v) for v in value))
    if hasattr(value, "value"):  # enums
        return value.value
    return value


@dataclass
class OutcomeTally:
    total: int = 0
    outcome_match: int = 0
    reason_match: int = 0
    false_pass: int = 0
    unmapped: int = 0  # expected check had no measurement because the label was unmapped
    confusion: Counter[tuple[str, str]] = field(default_factory=Counter)


@dataclass
class ModeResult:
    mode: str
    by_defect: dict[str, OutcomeTally] = field(default_factory=dict)
    verdict_total: int = 0
    verdict_match: int = 0
    verdict_false_pass: int = 0
    verdict_confusion: Counter[tuple[str, str]] = field(default_factory=Counter)
    missing_checks: int = 0  # expected (document, parameter) with no check produced
    capped_incomplete_spec: int = 0  # PASS verdicts capped to NEEDS_REVIEW (incomplete SPEC)
    mismatches: list[dict[str, str]] = field(default_factory=list)


@dataclass
class SpecParseResult:
    requirements_expected: int = 0
    requirements_parsed: int = 0
    field_errors: Counter[str] = field(default_factory=Counter)
    exact_requirements: int = 0
    missing: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)


@dataclass
class BenchmarkResult:
    dataset: str
    manifest: dict[str, Any]
    documents: Counter[str] = field(default_factory=Counter)
    parse_errors: list[str] = field(default_factory=list)
    unmapped_labels: Counter[str] = field(default_factory=Counter)
    label_rows_total: int = 0
    label_rows_mapped: int = 0
    spec_parse: SpecParseResult = field(default_factory=SpecParseResult)
    modes: dict[str, ModeResult] = field(default_factory=dict)


def _at(day: date | None, fallback: date) -> datetime:
    return datetime.combine(day or fallback, time(12, 0), tzinfo=UTC)


def _approve_drafts(drafts: list[SpecRequirement], at: datetime) -> list[SpecRequirement]:
    wf = RequirementWorkflow(four_eyes=False)  # ADR-021 demo profile
    for d in drafts:
        wf.propose(d, AGENT, at)
        wf.transition(d.requirement_id, RequirementStatus.REVIEWED, OPERATOR, at)
        wf.transition(d.requirement_id, RequirementStatus.APPROVED, OPERATOR, at)
    return wf.approved()


def run_benchmark(dataset: Path) -> BenchmarkResult:
    dataset = Path(dataset)
    manifest_path = dataset / "manifest.json"
    if not manifest_path.is_file():
        raise BenchmarkInputError(f"missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text("utf-8"))
    truth = dataset / "truth"
    documents = _jsonl(truth / "documents.jsonl")
    versions = [
        SpecificationVersion.model_validate(r) for r in _jsonl(truth / "spec_versions.jsonl")
    ]
    truth_reqs = [
        SpecRequirement.model_validate(r) for r in _jsonl(truth / "spec_requirements.jsonl")
    ]
    expected = _jsonl(truth / "expected_outcomes.jsonl")
    verdicts = {r["document_id"]: r for r in _jsonl(truth / "expected_verdicts.jsonl")}

    res = BenchmarkResult(dataset=dataset.name, manifest=manifest)
    truth_by_spec: dict[str, list[SpecRequirement]] = defaultdict(list)
    for r in truth_reqs:
        truth_by_spec[r.spec_id].append(r)
    truth_by_key = {(r.spec_id, r.parameter): r for r in truth_reqs}
    eff = {v.spec_id: v.effective_from for v in versions}

    # ---------------------------------------------------------------- SPEC documents
    parsed_by_spec: dict[str, list[SpecRequirement]] = defaultdict(list)
    incomplete_specs: set[str] = set()
    seen_spec_docs: set[str] = set()
    for doc in documents:
        if doc["doc_type"] != "SPEC":
            continue
        res.documents[f"SPEC/{doc['format']}"] += 1
        pr = parse_document(
            dataset / doc["path"],
            data_origin=DataOrigin.SYNTHETIC,
            recorded_at=_at(None, eff[doc["spec_id"]]),
            family=MaterialFamily(doc["family"]),
        )
        _count_labels(res, pr.report)
        if not pr.report.ok:
            res.parse_errors.append(f"{doc['document_id']}: {'; '.join(pr.report.errors)}")
            continue
        # SPEC documents may exist in both formats; score each, use the first for evaluation.
        _score_spec(res.spec_parse, doc["spec_id"], pr.requirements, truth_by_key, truth_by_spec)
        if doc["spec_id"] not in seen_spec_docs:
            seen_spec_docs.add(doc["spec_id"])
            if pr.report.unresolved_rows:
                incomplete_specs.add(doc["spec_id"])
            parsed_by_spec[doc["spec_id"]] = _approve_drafts(
                pr.requirements, _at(None, eff[doc["spec_id"]])
            )

    # ---------------------------------------------------------------- COA documents
    exp_by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in expected:
        exp_by_doc[e["document_id"]].append(e)
    for mode in MODES:
        res.modes[mode] = ModeResult(mode)

    for doc in documents:
        if doc["doc_type"] != "COA":
            continue
        res.documents[f"COA/{doc['format']}"] += 1
        pr = parse_document(
            dataset / doc["path"],
            data_origin=DataOrigin.SYNTHETIC,
            recorded_at=_at(None, eff[doc["spec_id"]]),
            family=MaterialFamily(doc["family"]),
        )
        _count_labels(res, pr.report)
        if not pr.report.ok:
            res.parse_errors.append(f"{doc['document_id']}: {'; '.join(pr.report.errors)}")
        meta = pr.report.metadata
        ctx = Context(
            material_id=doc["material_id"],
            supplier_id=doc["supplier_id"],
            plant_id=PLANT_ID,
            at=_at(meta.issue_date or meta.production_date, eff[doc["spec_id"]]),
            lot_id=doc.get("lot_id"),
        )
        unmapped_params = {
            i.candidates[0] for i in pr.report.unmapped_labels if len(i.candidates) == 1
        }
        unmapped_any = bool(pr.report.unmapped_labels)
        for mode in MODES:
            reqs = (
                truth_by_spec[doc["spec_id"]]
                if mode == "truth_spec"
                else parsed_by_spec.get(doc["spec_id"], [])
            )
            ev = evaluate(doc["spec_id"], versions, reqs, pr.measurements, [], ctx)
            _score_coa(
                res.modes[mode],
                doc,
                ev,
                exp_by_doc[doc["document_id"]],
                verdicts[doc["document_id"]],
                unmapped_any,
                unmapped_params,
                spec_incomplete=mode == "parsed_spec" and doc["spec_id"] in incomplete_specs,
            )
    return res


def verdict_outcome(ev: Any, spec_incomplete: bool) -> str:
    """Pipeline policy: a requirement set parsed from a SPEC document with unresolved rows is
    incomplete, so a missing requirement could hide a failure. Such a set can never support a
    PASS verdict; the result is capped at NEEDS_REVIEW and the SPEC goes back to a human."""
    got = str(ev.verdict.outcome.value)
    if spec_incomplete and got == ComplianceOutcome.PASS.value:
        return ComplianceOutcome.NEEDS_REVIEW.value
    return got


def _count_labels(res: BenchmarkResult, report: Any) -> None:
    res.label_rows_total += report.data_rows
    res.label_rows_mapped += (
        report.data_rows - len(report.unmapped_labels) - len(report.ambiguous_labels)
    )
    for issue in report.unmapped_labels:
        res.unmapped_labels[issue.text or "?"] += 1


def _score_spec(
    sp: SpecParseResult,
    spec_id: str,
    drafts: list[SpecRequirement],
    truth_by_key: dict[tuple[str, str], SpecRequirement],
    truth_by_spec: dict[str, list[SpecRequirement]],
) -> None:
    sp.requirements_expected += len(truth_by_spec[spec_id])
    sp.requirements_parsed += len(drafts)
    got = {d.parameter: d for d in drafts}
    for t in truth_by_spec[spec_id]:
        d = got.get(t.parameter)
        if d is None:
            sp.missing.append(f"{spec_id}:{t.parameter}")
            continue
        errs = [f for f in SPEC_FIELDS if _norm(getattr(d, f)) != _norm(getattr(t, f))]
        sp.field_errors.update(errs)
        if not errs:
            sp.exact_requirements += 1
    for p in got:
        if (spec_id, p) not in truth_by_key:
            sp.unexpected.append(f"{spec_id}:{p}")


def _score_coa(
    mr: ModeResult,
    doc: dict[str, Any],
    ev: Any,
    expected: list[dict[str, Any]],
    exp_verdict: dict[str, Any],
    unmapped_any: bool,
    unmapped_params: set[str],
    *,
    spec_incomplete: bool = False,
) -> None:
    checks = {c.parameter: c for c in ev.checks}
    for e in expected:
        key = e["defect_type"] or "(clean)"
        t = mr.by_defect.setdefault(key, OutcomeTally())
        t.total += 1
        c = checks.get(e["parameter"])
        if c is None:
            mr.missing_checks += 1
            got_o, got_r = "NO_CHECK", "NO_CHECK"
        else:
            got_o, got_r = c.outcome.value, c.reason.value
        exp_o, exp_r = e["expected_outcome"], e["expected_reason"]
        t.confusion[(exp_o, got_o)] += 1
        if got_o == exp_o:
            t.outcome_match += 1
        if got_o == exp_o and got_r == exp_r:
            t.reason_match += 1
        else:
            if got_r == "MISSING_VALUE" and (e["parameter"] in unmapped_params or unmapped_any):
                t.unmapped += 1
            if len(mr.mismatches) < 200:
                mr.mismatches.append(
                    {
                        "document_id": doc["document_id"],
                        "parameter": e["parameter"],
                        "defect": key,
                        "expected": f"{exp_o}/{exp_r}",
                        "got": f"{got_o}/{got_r}",
                    }
                )
        if got_o == ComplianceOutcome.PASS.value and exp_o != ComplianceOutcome.PASS.value:
            t.false_pass += 1
    mr.verdict_total += 1
    exp_v, got_v = exp_verdict["expected_outcome"], verdict_outcome(ev, spec_incomplete)
    if spec_incomplete and ev.verdict.outcome is ComplianceOutcome.PASS:
        mr.capped_incomplete_spec += 1
    mr.verdict_confusion[(exp_v, got_v)] += 1
    if exp_v == got_v:
        mr.verdict_match += 1
    if got_v == ComplianceOutcome.PASS.value and exp_v != ComplianceOutcome.PASS.value:
        mr.verdict_false_pass += 1


# ------------------------------------------------------------------------ reporting
def _pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f}%" if b else "n/a"


def to_json(res: BenchmarkResult) -> dict[str, Any]:
    def tally(t: OutcomeTally) -> dict[str, Any]:
        return {
            "total": t.total,
            "outcome_match": t.outcome_match,
            "reason_match": t.reason_match,
            "false_pass": t.false_pass,
            "unmapped_label": t.unmapped,
            "confusion": {f"{a}->{b}": n for (a, b), n in sorted(t.confusion.items())},
        }

    return {
        "dataset": res.dataset,
        "data_origin": "SYNTHETIC",
        "seed": res.manifest.get("seed"),
        "generator_version": res.manifest.get("generator_version"),
        "documents": dict(sorted(res.documents.items())),
        "parse_errors": res.parse_errors,
        "label_rows_total": res.label_rows_total,
        "label_rows_mapped": res.label_rows_mapped,
        "unmapped_labels": dict(res.unmapped_labels.most_common()),
        "spec_parse": {
            "expected": res.spec_parse.requirements_expected,
            "parsed": res.spec_parse.requirements_parsed,
            "exact": res.spec_parse.exact_requirements,
            "field_errors": dict(res.spec_parse.field_errors),
            "missing": res.spec_parse.missing,
            "unexpected": res.spec_parse.unexpected,
        },
        "modes": {
            m: {
                "checks": {k: tally(v) for k, v in sorted(r.by_defect.items())},
                "verdict_total": r.verdict_total,
                "verdict_match": r.verdict_match,
                "verdict_false_pass": r.verdict_false_pass,
                "missing_checks": r.missing_checks,
                "capped_incomplete_spec": r.capped_incomplete_spec,
                "verdict_confusion": {
                    f"{a}->{b}": n for (a, b), n in sorted(r.verdict_confusion.items())
                },
            }
            for m, r in res.modes.items()
        },
    }


def to_markdown(res: BenchmarkResult, command: str) -> str:
    j = to_json(res)
    sp = res.spec_parse
    out = [
        "# Spec Compliance Synthetic Benchmark (documents → parser → rule engine)",
        "",
        "> **Dataset type: SYNTHETIC.** Generated SPEC/COA documents with injected defects and "
        "generator ground truth (`docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`). This validates the "
        "deterministic pipeline and the detection of known defects. It is **not** a measure of "
        "real-world extraction accuracy, and it is reported separately from any Public Document "
        "Benchmark (A8). No LLM is involved.",
        "",
        "## Run configuration",
        "",
        f"- Command: `{command}`",
        f"- Dataset: `{res.dataset}`, seed {j['seed']}, generator {j['generator_version']}",
        f"- Documents: {', '.join(f'{k} {v}' for k, v in j['documents'].items())}",
        "- Split: none (rule-based pipeline, no training).",
        "- `truth_spec`: approved requirements from the truth file (isolates COA parsing + rules).",
        "- `parsed_spec`: requirements parsed from SPEC documents and approved through "
        "`RequirementWorkflow(four_eyes=False)` (ADR-021 demo profile); spec versions from truth. "
        "A SPEC with unresolved rows is incomplete and cannot support PASS (`verdict_outcome`).",
        "- Metric definitions: *outcome match* = same `ComplianceOutcome`; *reason match* = same "
        "outcome and `ReasonCode`; *false PASS* = PASS where truth is not PASS (target 0).",
        "",
        "## Parsing",
        "",
        f"- Document-level parse errors: {len(res.parse_errors)}",
        f"- Table rows with a mapped parameter label: {res.label_rows_mapped} / "
        f"{res.label_rows_total} ({_pct(res.label_rows_mapped, res.label_rows_total)})",
        f"- SPEC requirements parsed exactly (all compared fields equal): {sp.exact_requirements} "
        f"/ {sp.requirements_expected} ({_pct(sp.exact_requirements, sp.requirements_expected)});"
        f" missing {len(sp.missing)}, unexpected {len(sp.unexpected)}",
    ]
    if sp.field_errors:
        out.append(
            "- SPEC field mismatches: "
            + ", ".join(f"{k} {v}" for k, v in sp.field_errors.most_common())
        )
    if res.unmapped_labels:
        out += ["", "Unmapped labels (count of rows):", ""]
        out += [f"- `{k}`: {v}" for k, v in res.unmapped_labels.most_common()]
    for mode, r in res.modes.items():
        tot = sum(t.total for t in r.by_defect.values())
        om = sum(t.outcome_match for t in r.by_defect.values())
        rm = sum(t.reason_match for t in r.by_defect.values())
        fp = sum(t.false_pass for t in r.by_defect.values())
        out += [
            "",
            f"## Mode `{mode}`",
            "",
            f"- Checks: outcome match {om}/{tot} ({_pct(om, tot)}), reason match {rm}/{tot} "
            f"({_pct(rm, tot)}), **false PASS {fp}**, no check produced {r.missing_checks}",
            f"- Document verdicts: match {r.verdict_match}/{r.verdict_total} "
            f"({_pct(r.verdict_match, r.verdict_total)}), **false PASS {r.verdict_false_pass}**"
            f" (PASS capped to NEEDS_REVIEW because the SPEC parse was incomplete: "
            f"{r.capped_incomplete_spec})",
            "",
            "| Defect type | Checks | Outcome match | Reason match | False PASS | "
            "Mismatch from unmapped label |",
            "|---|---|---|---|---|---|",
        ]
        for k, t in sorted(r.by_defect.items()):
            out.append(
                f"| {k} | {t.total} | {_pct(t.outcome_match, t.total)} | "
                f"{_pct(t.reason_match, t.total)} | {t.false_pass} | {t.unmapped} |"
            )
        out += [
            "",
            "Verdict confusion (expected → got): "
            + ", ".join(f"{a}→{b} {n}" for (a, b), n in sorted(r.verdict_confusion.items())),
        ]
    out += [
        "",
        "## Limitations",
        "",
        "- Synthetic documents follow one layout family; real supplier documents vary more "
        "(scans, merged cells, non-English labels are out of scope per ADR-005).",
        "- Label variants are generator assumptions; label coverage on real documents is unknown.",
        "- Spec versions come from truth in both modes; exceptions (deviations) are not exercised.",
        "- A8 numeric gates remain provisional; synthetic results do not calibrate them.",
        "",
    ]
    return "\n".join(out)
