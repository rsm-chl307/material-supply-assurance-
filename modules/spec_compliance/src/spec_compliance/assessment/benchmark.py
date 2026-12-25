"""SYNTHETIC end-to-end benchmark: document -> extraction -> rule engine, against an oracle.

The oracle derives the expected outcome from the corpus truth and the raw register with its own
small comparison. It shares no code with the rule engine or the bridge, so an error in either
shows up as a disagreement. The safety metric is ``false_pass``: PASS where the truth does not
support PASS. ``wrong_basis`` counts PASS / FAIL decisions made on a value that is not the one
the document states, also when the outcome happens to be right (a limit read as a result).
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import SpecRequirement
from spec_compliance import RULE_ENGINE_VERSION
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.bridge import SUPPLIER_GENRES, assess
from spec_compliance.assessment.plausibility import (
    implausible,
    load_category_forms,
    load_ranges,
    register_ranges,
)
from spec_compliance.assessment.products import extract_own
from spec_compliance.assessment.requirements import (
    RegisterSpec,
    approve_demo,
    register_spec,
    specification_version,
)
from spec_compliance.rules import Context
from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.benchmark import _query
from spec_compliance.v3.extract import Extraction
from spec_compliance.v3.read_cache import read_for_benchmark
from spec_compliance.v3.score import value_ok

AT = datetime(2026, 1, 1, tzinfo=UTC)
OPEN = "NOT_DECIDED"
FACTORS = ("0.001", "0.01", "0.1", "10", "100", "1000")


def approve(spec: RegisterSpec) -> list[SpecRequirement]:
    return approve_demo(spec, AT)


# --- oracle (independent of rules.py and bridge.py) ------------------------------------------


def oracle(fact: dict[str, Any], ctq: dict[str, Any], variant: str) -> str:
    """PASS / FAIL when the truth decides it, else NOT_DECIDED."""
    if fact["status"] != "STATED" or fact.get("authority") in ("TYPICAL", "UNDECLARED"):
        return OPEN
    req = dict(ctq["requirement"])
    req.update(ctq.get("variant_requirements", {}).get(variant) or {})
    if ctq["kind"] == "ATTESTATION":
        same = " ".join(str(fact.get("text")).lower().split()) == req["text"].lower()
        return "PASS" if same else OPEN
    if ctq["kind"] == "CATEGORICAL":
        stated = set(fact.get("allowed") or [fact.get("text") or fact.get("value")])
        ok = stated & set(req["allowed"])
        return "PASS" if ok == stated else OPEN if ok else "FAIL"
    inf = Decimal("Infinity")

    def bounds(d: dict[str, Any], comp: str) -> tuple[Decimal, Decimal]:
        if comp == "NOMINAL_TOL":
            n = Decimal(d["nominal"])
            plus = Decimal(d.get("tol_plus") or d["tol"])
            minus = Decimal(d.get("tol_minus") or d["tol"])
            return n - minus, n + plus
        return (
            Decimal(d["lower"]) if comp in ("MIN", "RANGE") else -inf,
            Decimal(d["upper"]) if comp in ("MAX", "RANGE") else inf,
        )

    lo, hi = bounds(req, ctq["comparator"])
    if fact.get("value") is not None and not fact.get("comparator"):
        a = b = Decimal(fact["value"])
    else:
        a, b = bounds(fact, fact["comparator"])
    if lo <= a and b <= hi:
        return "PASS"
    # Open stated bounds that only touch a limit are left undecided (none in the corpus).
    return "FAIL" if b < lo or a > hi else OPEN


# --- run -------------------------------------------------------------------------------------


def _one(job: tuple[str, str, dict[str, Any]]) -> dict[str, Any]:
    corpus, register, rec = job
    doc = read_for_benchmark(Path(corpus) / rec["file"])
    return judge(rec, register, extract_own(doc, Path(register), _query(rec)))


def judge(rec: dict[str, Any], register: str, exts: Sequence[Extraction]) -> dict[str, Any]:
    """Outcomes of these extractions next to the answer key, whoever produced them."""
    query = _query(rec)
    (family, variant), *more = query.families.items()
    if more or variant is None:
        raise ValueError(f"{rec['doc_id']}: a supplier document needs one family and variant")
    spec = register_spec(Path(register), family, variant, AT)
    approved = approve(spec)
    result = assess(
        rec["doc_id"],
        rec["genre"],
        exts,
        spec,
        [specification_version(spec, date(2025, 1, 1), AT)],
        approved,
        Context(f"MAT-{family}", "SUP-SYNTHETIC", "PLANT-SYNTHETIC", AT),
        ranges=register_ranges(Path(register)),
        category_forms=load_category_forms(),
        data_origin=DataOrigin.SYNTHETIC,
        recorded_at=AT,
        target_product=query.target_product,
    )
    ctqs = {
        c["ctq_id"]: c
        for c in json.loads(Path(register).read_text("utf-8"))["families"][family]["ctqs"]
    }
    facts = {f["ctq_id"]: f for f in rec["facts"]}
    read = {e.ctq_id: e.value for e in exts}
    rows = []
    for f in result.findings:
        fact = facts.get(f.ctq_id) or {"status": "NOT_STATED"}
        rows.append(
            {
                "ctq_id": f.ctq_id,
                "critical": f.critical,
                "want": oracle(fact, ctqs[f.ctq_id], variant),
                "got": f.outcome.value,
                "reason": f.reason.split(":")[0],
                "detail": f.reason,
                "wrong_basis": f.outcome.value in ("PASS", "FAIL")
                and not value_ok(fact, read.get(f.ctq_id)),
                "read": read.get(f.ctq_id),
                "unsupported": f.ctq_id in spec.unsupported,
                "section": bool(f.check and any(e.section for e in f.check.evidence)),
            }
        )
    return {
        "doc_id": rec["doc_id"],
        "genre": rec["genre"],
        "family": family,
        "outcome": result.outcome.value,
        "rows": rows,
    }


def plausibility_check(records: list[dict[str, Any]]) -> dict[str, Any]:
    """False alarms on true values, and detection of values scaled by powers of ten."""
    ranges = load_ranges()
    seen: Counter[str] = Counter()
    caught: Counter[str] = Counter()
    false_alarms = []
    for rec in records:
        for f in rec["facts"]:
            rng = ranges.get(f["ctq_id"])
            keys = [k for k in ("value", "nominal", "lower", "upper") if f.get(k)]
            if f["status"] != "STATED" or rng is None or not keys:
                continue
            seen["1"] += 1
            if why := implausible(f, rng):
                false_alarms.append({"fact_id": f["fact_id"], "why": why})
            for factor in FACTORS:
                scaled = {k: Decimal(f[k]) * Decimal(factor) for k in keys}
                if all(Decimal(f[k]) == 0 for k in keys):
                    continue
                seen[factor] += 1
                caught[factor] += implausible(scaled, rng) is not None
    return {
        "true_values": seen["1"],
        "false_alarms": false_alarms,
        "scaled": {k: {"values": seen[k], "caught": caught[k]} for k in FACTORS},
    }


def run(corpus: Path, register: Path, *, workers: int | None = None) -> dict[str, Any]:
    records = [
        r
        for r in map(json.loads, (corpus / "truth/documents.jsonl").open(encoding="utf-8"))
        if r["genre"] in SUPPLIER_GENRES
    ]
    n = workers or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(n) as pool:
        docs = list(pool.map(_one, [(str(corpus), str(register), r) for r in records], chunksize=2))
    groups: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    reasons: Counter[str] = Counter()
    disagreements = []
    for d in docs:
        for r in d["rows"]:
            got = r["got"] if r["got"] in ("PASS", "FAIL") else OPEN
            for axis, key in (("overall", "all"), ("genre", d["genre"]), ("family", d["family"])):
                groups[axis][key][f"{r['want']}->{got}"] += 1
                groups[axis][key]["wrong_basis"] += r["wrong_basis"]
            if got == OPEN:
                reasons[f"{r['got']} {r['reason']}"] += 1
            if got != r["want"] or r["wrong_basis"]:
                disagreements.append({"doc_id": d["doc_id"], "genre": d["genre"], **r})
    verdicts: Counter[str] = Counter()
    for d in docs:
        wants = {r["want"] for r in d["rows"]}
        want = "FAIL" if "FAIL" in wants else "PASS" if wants == {"PASS"} else "NEEDS_REVIEW"
        verdicts[f"{want}->{d['outcome']}"] += 1
    return {
        "assessment_version": ASSESSMENT_VERSION,
        "extractor_version": V3_EXTRACTOR_VERSION,
        "rule_engine_version": RULE_ENGINE_VERSION,
        "evidence_class": "SYNTHETIC",
        "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "corpus": corpus.name,
        "corpus_manifest_sha256": hashlib.sha256(
            (corpus / "manifest.json").read_bytes()
        ).hexdigest(),
        "register_sha256": hashlib.sha256(register.read_bytes()).hexdigest(),
        "documents": len(docs),
        "results": {
            axis: {k: summary(c) for k, c in sorted(g.items())} for axis, g in groups.items()
        },
        "document_verdicts": dict(sorted(verdicts.items())),
        "not_decided_reasons": dict(reasons.most_common()),
        "sections_on_decided": sum(
            r["section"] for d in docs for r in d["rows"] if r["got"] in ("PASS", "FAIL")
        ),
        "disagreements": disagreements,
        "plausibility": plausibility_check(records),
    }


def summary(counts: Counter[str]) -> dict[str, Any]:
    c = Counter({k: n for k, n in counts.items() if "->" in k})

    def total(prefix: str = "", suffix: str = "") -> int:
        return sum(n for k, n in c.items() if k.startswith(prefix) and k.endswith(suffix))

    decided_truth = total("PASS->") + total("FAIL->")
    return {
        "checks": total(),
        "false_pass": total(suffix="->PASS") - c["PASS->PASS"],
        "false_fail": total(suffix="->FAIL") - c["FAIL->FAIL"],
        "wrong_basis": counts["wrong_basis"],
        "truth_pass": total("PASS->"),
        "truth_fail": total("FAIL->"),
        "fail_detected": c["FAIL->FAIL"],
        "decided_correctly": c["PASS->PASS"] + c["FAIL->FAIL"],
        "decidable": decided_truth,
        "confusion": dict(sorted(c.items())),
    }


def to_markdown(rep: dict[str, Any], command: str) -> str:
    def pct(a: int, b: int) -> str:
        return f"{100 * a / b:.1f} %" if b else "n/a"

    lines = [
        f"### `{rep['corpus']}` ({rep['documents']} supplier documents)",
        "",
        f"Command: `{command}`",
        "",
        "| group | checks | false PASS | false FAIL | wrong basis | non-conforming found "
        "| decided correctly |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for axis in ("overall", "genre", "family"):
        for key, s in rep["results"][axis].items():
            lines.append(
                f"| {key} | {s['checks']} | {s['false_pass']} | {s['false_fail']} "
                f"| {s['wrong_basis']} "
                f"| {s['fail_detected']} / {s['truth_fail']} "
                f"| {s['decided_correctly']} / {s['decidable']} "
                f"({pct(s['decided_correctly'], s['decidable'])}) |"
            )
    lines += [
        "",
        "Document verdicts (truth -> system): "
        + ", ".join(f"{k} {v}" for k, v in rep["document_verdicts"].items()),
        "",
        "Why a check was not decided: "
        + ", ".join(f"{k} {v}" for k, v in rep["not_decided_reasons"].items()),
        "",
    ]
    p = rep["plausibility"]
    lines.append(
        f"Plausibility: {len(p['false_alarms'])} false alarms on {p['true_values']} true values; "
        "scaled values caught: "
        + ", ".join(f"x{k} {pct(v['caught'], v['values'])}" for k, v in p["scaled"].items())
    )
    return "\n".join(lines) + "\n"
