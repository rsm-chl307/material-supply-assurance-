"""SYNTHETIC end-to-end benchmark: v2 SPEC drafts + linked lot COAs (``msa-synthetic coa-v2``).

Three modes share the same parsed COAs and differ only in where the requirements come from:

* ``truth_spec``: requirements from the generator's authored structure plus the SPEC JSON
  metadata (isolates COA parsing + evaluation);
* ``parsed_spec_xlsx`` / ``parsed_spec_pdf``: requirements read from the published SPEC files by
  ``read_spec_v2`` and the deterministic interpreter (end-to-end).

Numeric / categorical requirements are approved for the benchmark run only through
``RequirementWorkflow(four_eyes=False)`` (ADR-021 demo profile, as in the v1 benchmark). They
are SYNTHETIC drafts, not buyer-approved limits. The truth files are read only for scoring.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from domain_contracts.spec import (
    ActorKind,
    ComplianceOutcome,
    MeasureUnit,
    RequirementStatus,
    SpecRequirement,
)
from domain_contracts.spec import ValueKind as VK
from spec_compliance.v2 import V2_ENGINE_VERSION
from spec_compliance.v2.evaluate import draft_requirement, evaluate_coa
from spec_compliance.v2.model import ControlRow, Kind, Locator, SpecV2, StructuredRequirement
from spec_compliance.v2.readers import V2ReadError, read_coa_v2, read_spec_v2
from spec_compliance.workflow import Actor, RequirementWorkflow

MODES = ("truth_spec", "parsed_spec_xlsx", "parsed_spec_pdf")
FIELDS = (
    "kind",
    "criticality",
    "method",
    "requires_drawing",
    "drawing_relative",
    "value_kind",
    "unit",
    "lower",
    "upper",
    "nominal",
    "tol_minus",
    "tol_plus",
    "allowed_values",
)
AGENT = Actor("spec-v2-benchmark-parser", ActorKind.AGENT)
OPERATOR = Actor("spec-v2-benchmark-operator", ActorKind.HUMAN)
OC = ComplianceOutcome


class V2BenchmarkInputError(ValueError):
    pass


@dataclass
class ModeResult:
    mode: str
    rows: int = 0
    rows_exact: int = 0  # outcome and reason match
    rows_outcome: int = 0
    row_false_pass: int = 0
    row_confusion: Counter[tuple[str, str]] = field(default_factory=Counter)
    verdicts: int = 0
    verdicts_correct: int = 0
    verdict_false_pass: int = 0
    verdict_confusion: Counter[tuple[str, str]] = field(default_factory=Counter)
    missing_evidence_coas: int = 0
    missing_evidence_false_pass: int = 0
    critical_evidence_rows: int = 0
    critical_evidence_false_pass: int = 0
    by_defect: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    mismatches: list[str] = field(default_factory=list)


@dataclass
class V2BenchmarkResult:
    dataset: str
    manifest: dict[str, Any]
    coas_read: int = 0
    coa_formats: Counter[str] = field(default_factory=Counter)
    read_errors: list[str] = field(default_factory=list)
    spec_parse: dict[str, Counter[str]] = field(default_factory=dict)
    modes: dict[str, ModeResult] = field(default_factory=dict)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise V2BenchmarkInputError(f"missing {path}")
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _dec(value: object) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def _truth_requirement(row: dict[str, Any]) -> StructuredRequirement:
    return StructuredRequirement(
        key=row["key"],
        clause=row["clause"],
        parameter=row["parameter"],
        kind=Kind(row["kind"]),
        criticality=row["criticality"],
        method=row["method"],
        requires_drawing=bool(row["requires_drawing"]),
        drawing_relative=bool(row.get("drawing_relative", False)),
        value_kind=VK(row["value_kind"]) if row.get("value_kind") else None,
        unit=MeasureUnit(row["unit"]) if row.get("unit") else None,
        lower=_dec(row.get("lower")),
        upper=_dec(row.get("upper")),
        nominal=_dec(row.get("nominal")),
        tol_minus=_dec(row.get("tol_minus")),
        tol_plus=_dec(row.get("tol_plus")),
        allowed_values=tuple(row.get("allowed_values", ())),
        hold_reason=row.get("hold_reason"),
    )


def _truth_spec(dataset: Path, code: str, structure: dict[str, Any]) -> SpecV2:
    path = dataset / "specs" / f"SYN-SPEC2-{code}.json"
    doc = json.loads(path.read_text("utf-8"))
    rows = tuple(
        ControlRow(
            clause=c["clause"],
            section=c["section"],
            characteristic=c["characteristic"],
            requirement=c["requirement"],
            applicability=c["applicability"],
            method=c["method"],
            condition=c["condition"],
            sampling=c["sampling"],
            evidence=c["evidence"],
            criticality=c["criticality"],
            locator=Locator(path.name),
        )
        for c in doc["controls"]
    )
    return SpecV2(
        document_id=doc["document_id"],
        revision=doc["document_revision"],
        status=doc["status"],
        family=doc["family"],
        variant=doc["variant"],
        drawing=doc["controlled_drawing"],
        bom=doc["module_bom"],
        source_file=path.name,
        rows=rows,
        requirements=tuple(_truth_requirement(r) for r in structure["profiles"][code]),
    )


def _approve(spec: SpecV2, at: datetime) -> dict[str, SpecRequirement]:
    wf = RequirementWorkflow(four_eyes=False)  # ADR-021 demo profile, benchmark-scoped
    for req in spec.requirements:
        if req.kind in (Kind.NUMERIC, Kind.CATEGORICAL):
            draft = draft_requirement(req, spec, at)
            wf.propose(draft, AGENT, at)
            wf.transition(draft.requirement_id, RequirementStatus.REVIEWED, OPERATOR, at)
            wf.transition(draft.requirement_id, RequirementStatus.APPROVED, OPERATOR, at)
    return {r.parameter: r for r in wf.approved()}


def _field(req: StructuredRequirement, name: str) -> object:
    value = getattr(req, name)
    if isinstance(value, Decimal):
        return value.normalize()
    if hasattr(value, "value"):
        return value.value
    return value


def _score_spec(counter: Counter[str], parsed: SpecV2, truth: SpecV2) -> None:
    for name in ("document_id", "revision", "status", "family", "variant", "drawing", "bom"):
        counter["metadata_fields"] += 1
        counter["metadata_correct"] += getattr(parsed, name) == getattr(truth, name)
    got = {r.key: r for r in parsed.requirements}
    counter["requirements_expected"] += len(truth.requirements)
    counter["requirements_extra"] += len(set(got) - {r.key for r in truth.requirements})
    for t in truth.requirements:
        g = got.get(t.key)
        if g is None:
            counter["requirements_missing"] += 1
            counter["fields"] += len(FIELDS)
            continue
        exact = True
        for name in FIELDS:
            counter["fields"] += 1
            ok = _field(g, name) == _field(t, name)
            counter["fields_correct"] += ok
            exact = exact and ok
        counter["requirements_exact"] += exact


def run_v2_benchmark(dataset: Path) -> V2BenchmarkResult:
    dataset = Path(dataset)
    manifest_path = dataset / "manifest.json"
    if not manifest_path.is_file():
        raise V2BenchmarkInputError(f"missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text("utf-8"))
    if manifest.get("dataset_type") != "enterprise_synthetic_spec_v2_coa_benchmark":
        raise V2BenchmarkInputError("not a SPEC v2 COA benchmark set")
    structure = json.loads((dataset / "truth" / "spec_structure.json").read_text("utf-8"))
    expected = _jsonl(dataset / "truth" / "coa_expected.jsonl")
    codes = sorted(structure["profiles"])
    at = datetime.combine(date(2026, 3, 1), time(12, 0), tzinfo=UTC)
    res = V2BenchmarkResult(dataset=dataset.name, manifest=manifest)

    specs: dict[str, dict[str, SpecV2]] = {m: {} for m in MODES}
    for code in codes:
        truth = _truth_spec(dataset, code, structure)
        specs["truth_spec"][code] = truth
        for mode, suffix in (("parsed_spec_xlsx", "xlsx"), ("parsed_spec_pdf", "pdf")):
            path = dataset / "specs" / f"SYN-SPEC2-{code}.{suffix}"
            try:
                parsed = read_spec_v2(path)
            except V2ReadError as exc:
                res.read_errors.append(str(exc))
                continue
            specs[mode][code] = parsed
            _score_spec(res.spec_parse.setdefault(mode, Counter()), parsed, truth)
    approved = {m: {c: _approve(s, at) for c, s in by.items()} for m, by in specs.items()}

    coas = []
    for item in expected:
        try:
            coa = read_coa_v2(dataset / item["file"])
        except V2ReadError as exc:
            res.read_errors.append(str(exc))
            coa = None
        res.coas_read += coa is not None
        res.coa_formats[item["format"]] += 1
        coas.append((item, coa))

    for mode in MODES:
        mr = res.modes[mode] = ModeResult(mode)
        for item, coa in coas:
            code = item["evaluated_against"]
            spec = specs[mode].get(code)
            want = item["expected_verdict"]
            defect = item["defect"] or "CLEAN"
            if coa is None or spec is None:
                got_verdict = OC.NEEDS_REVIEW.value  # unreadable input is never a PASS
                rows: dict[str, tuple[str, str]] = {}
            else:
                ev = evaluate_coa(spec, coa, approved[mode][code], at)
                got_verdict = ev.verdict.value
                rows = {c.key: (c.outcome.value, str(c.reason)) for c in ev.rows}
            mr.verdicts += 1
            mr.verdicts_correct += got_verdict == want
            mr.verdict_confusion[(want, got_verdict)] += 1
            mr.verdict_false_pass += got_verdict == "PASS" and want != "PASS"
            mr.by_defect[defect]["n"] += 1
            mr.by_defect[defect]["correct"] += got_verdict == want
            if got_verdict != want:
                mr.mismatches.append(f"{item['coa_id']}: verdict {got_verdict} != {want}")
            if defect == "MISSING_CRITICAL_EVIDENCE":
                mr.missing_evidence_coas += 1
                mr.missing_evidence_false_pass += got_verdict == "PASS"
            for key, exp in item["expected_rows"].items():
                outcome, reason = rows.get(key, (OC.UNKNOWN.value, "NOT_EVALUATED"))
                mr.rows += 1
                mr.rows_outcome += outcome == exp["outcome"]
                mr.rows_exact += outcome == exp["outcome"] and reason == exp["reason"]
                mr.row_confusion[(exp["outcome"], outcome)] += 1
                mr.row_false_pass += outcome == "PASS" and exp["outcome"] != "PASS"
                if exp["reason"] == "EVIDENCE_MISSING":
                    mr.critical_evidence_rows += 1
                    mr.critical_evidence_false_pass += outcome == "PASS"
                if (outcome, reason) != (exp["outcome"], exp["reason"]) and len(mr.mismatches) < 50:
                    mr.mismatches.append(
                        f"{item['coa_id']} {key}: {outcome}/{reason} != "
                        f"{exp['outcome']}/{exp['reason']}"
                    )
    return res


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def to_json(res: V2BenchmarkResult) -> dict[str, Any]:
    return {
        "evidence_class": "SYNTHETIC",
        "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "engine_version": V2_ENGINE_VERSION,
        "dataset": res.dataset,
        "dataset_type": res.manifest.get("dataset_type"),
        "benchmark_version": res.manifest.get("benchmark_version"),
        "seed": res.manifest.get("seed"),
        "structure_sha256": res.manifest.get("structure_sha256"),
        "catalogue_sha256": res.manifest.get("catalogue_sha256"),
        "coas": len(res.coa_formats) and sum(res.coa_formats.values()),
        "coas_read": res.coas_read,
        "coa_formats": dict(sorted(res.coa_formats.items())),
        "read_errors": res.read_errors,
        "spec_parse": {
            mode: dict(sorted(c.items()))
            | {
                "field_accuracy": _rate(c["fields_correct"], c["fields"]),
                "requirement_exact_rate": _rate(
                    c["requirements_exact"], c["requirements_expected"]
                ),
            }
            for mode, c in sorted(res.spec_parse.items())
        },
        "modes": {
            mode: {
                "rows": m.rows,
                "row_exact_accuracy": _rate(m.rows_exact, m.rows),
                "row_outcome_accuracy": _rate(m.rows_outcome, m.rows),
                "row_false_pass": m.row_false_pass,
                "row_confusion": {f"{a}->{b}": n for (a, b), n in sorted(m.row_confusion.items())},
                "verdicts": m.verdicts,
                "verdict_accuracy": _rate(m.verdicts_correct, m.verdicts),
                "verdict_false_pass": m.verdict_false_pass,
                "verdict_confusion": {
                    f"{a}->{b}": n for (a, b), n in sorted(m.verdict_confusion.items())
                },
                "missing_critical_evidence_coas": m.missing_evidence_coas,
                "missing_critical_evidence_false_pass": m.missing_evidence_false_pass,
                "evidence_missing_rows": m.critical_evidence_rows,
                "evidence_missing_row_false_pass": m.critical_evidence_false_pass,
                "by_defect": {
                    d: {"n": c["n"], "verdict_correct": c["correct"]}
                    for d, c in sorted(m.by_defect.items())
                },
                "mismatches": m.mismatches[:50],
            }
            for mode, m in res.modes.items()
        },
    }


def false_pass_total(metrics: dict[str, Any]) -> int:
    return sum(
        m["verdict_false_pass"] + m["row_false_pass"] + m["missing_critical_evidence_false_pass"]
        for m in metrics["modes"].values()
    )


def to_markdown(res: V2BenchmarkResult, command: str) -> str:
    j = to_json(res)
    out = [
        "# SPEC v2 + linked COA benchmark (SYNTHETIC)",
        "",
        "> SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. Validates parsing and deterministic rules "
        "against known, injected defects; it is not real-world accuracy, not expert-reviewed and "
        "grants no buyer authority. Parser rules were developed against this fixture.",
        "",
        f"- Command: `{command}`",
        f"- Dataset: `{j['dataset']}` ({j['dataset_type']} {j['benchmark_version']}, seed "
        f"{j['seed']}); structure sha256 `{j['structure_sha256']}`",
        f"- Engine: `{j['engine_version']}`; COAs read {j['coas_read']}/{j['coas']} "
        f"({j['coa_formats']}); read errors {len(j['read_errors'])}",
        "",
        "## SPEC parsing",
        "",
        "| Mode | Requirements exact | Field accuracy | Missing | Extra | Metadata correct |",
        "|---|---|---|---|---|---|",
    ]
    for mode, c in j["spec_parse"].items():
        out.append(
            f"| {mode} | {c.get('requirements_exact', 0)}/{c.get('requirements_expected', 0)} | "
            f"{c['field_accuracy']} | {c.get('requirements_missing', 0)} | "
            f"{c.get('requirements_extra', 0)} | "
            f"{c.get('metadata_correct', 0)}/{c.get('metadata_fields', 0)} |"
        )
    out += [
        "",
        "## Evaluation",
        "",
        "| Mode | Row exact | Row outcome | Row false PASS | Verdict accuracy | Verdict false "
        "PASS | Missing-evidence false PASS |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode, m in j["modes"].items():
        out.append(
            f"| {mode} | {m['row_exact_accuracy']} | {m['row_outcome_accuracy']} | "
            f"{m['row_false_pass']} | {m['verdict_accuracy']} | {m['verdict_false_pass']} | "
            f"{m['missing_critical_evidence_false_pass']} "
            f"(of {m['missing_critical_evidence_coas']} COAs) |"
        )
    first = next(iter(j["modes"].values()))
    out += [
        "",
        "## Verdict by injected defect (truth_spec)",
        "",
        "| Defect | n | correct |",
        "|---|---|---|",
    ]
    out += [f"| {d} | {v['n']} | {v['verdict_correct']} |" for d, v in first["by_defect"].items()]
    out += ["", "## Verdict confusion (expected->got)", ""]
    for mode, m in j["modes"].items():
        out.append(f"- {mode}: {m['verdict_confusion']}")
    mismatches = [x for m in j["modes"].values() for x in m["mismatches"]]
    out += ["", f"## Mismatches ({len(mismatches)} listed, capped)", ""]
    out += [f"- {x}" for x in mismatches] or ["- none"]
    return "\n".join(out) + "\n"
