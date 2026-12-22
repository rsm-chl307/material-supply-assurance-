"""Run the Phase D extractor over a SPEC corpus v3 directory and score it against truth.

Documents can be restricted to a pinned split set (``docs/data/spec_v3_benchmark_splits.json``,
ADR-033): entries are matched by corpus key, doc id and file SHA-256, and the source manifest
SHA-256 recorded in the splits file must match the corpus on disk. The report breaks results
down by genre, layout, seen / unseen layout, tier, format, input kind (digital, OCR text layer,
image only), scan profile, truth status and nuisance.
"""

from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.extract import Extractor, Query
from spec_compliance.v3.read_cache import read_for_benchmark
from spec_compliance.v3.register import load_register
from spec_compliance.v3.score import Tally, expected_status

STATUS = "DRAFT_SYNTHETIC_NOT_APPROVED"


class BenchmarkError(ValueError):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def select(corpus: Path, splits: Path, set_name: str, corpus_key: str) -> set[str]:
    data = json.loads(splits.read_text("utf-8"))
    src = data["sources"].get(corpus_key)
    if src is None:
        raise BenchmarkError(f"{corpus_key!r} is not a source of {splits}")
    if _sha(corpus / "manifest.json") != src["manifest_sha256"]:
        raise BenchmarkError(f"{corpus} manifest does not match the pinned {corpus_key} source")
    entries = [e for e in data[set_name] if e["corpus"] == corpus_key]
    files = json.loads((corpus / "manifest.json").read_text("utf-8"))["files"]
    for e in entries:
        if files.get(e["file"]) != e["sha256"]:
            raise BenchmarkError(f"{e['doc_id']}: file hash differs from the pinned split")
    return {e["doc_id"] for e in entries}


def _query(rec: dict[str, Any]) -> Query:
    return Query(dict(rec["target_variants"]), rec.get("target_product"), rec.get("genre"))


def _one(args: tuple[str, str, dict[str, Any]]) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    corpus, register, rec = args
    doc = read_for_benchmark(Path(corpus) / rec["file"])
    exts = Extractor(load_register(register)).extract(doc, _query(rec))
    info = {
        "text_layer": doc.text_layer,
        "ocr_layer": doc.ocr_layer,
        "rows": len(doc.rows),
        "errors": doc.errors,
    }
    return rec["doc_id"], [e.as_dict() for e in exts], info


def input_kind(rec: dict[str, Any]) -> str:
    layer = rec.get("text_layer")
    if layer == "NONE":
        return "image_only"
    if layer == "OCR":
        return "ocr_text"
    return "digital"


def run(
    corpus: Path,
    register: Path,
    *,
    only: set[str] | None = None,
    workers: int | None = None,
) -> dict[str, Any]:
    records = [
        json.loads(line) for line in (corpus / "truth/documents.jsonl").open(encoding="utf-8")
    ]
    if only is not None:
        missing = only - {r["doc_id"] for r in records}
        if missing:
            raise BenchmarkError(f"selected documents not in corpus: {sorted(missing)[:5]}")
        records = [r for r in records if r["doc_id"] in only]
    jobs = [(str(corpus), str(register), r) for r in records]
    n = workers or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(n) as pool:
        results = {doc_id: (exts, info) for doc_id, exts, info in pool.map(_one, jobs, chunksize=2)}
    groups: dict[str, dict[str, Tally]] = {}

    def add(axis: str, key: str, want: str, fact: dict[str, Any], ext: dict[str, Any]) -> None:
        groups.setdefault(axis, {}).setdefault(key, Tally()).add(want, fact, ext)

    per_doc = []
    for rec in records:
        exts, info = results[rec["doc_id"]]
        by_ctq = {e["ctq_id"]: e for e in exts}
        kind = input_kind(rec)
        doc_ok = 0
        for fact in rec["facts"]:
            ext = by_ctq.get(fact["ctq_id"]) or {"status": "NOT_STATED", "chain": []}
            want = expected_status(rec, fact)
            doc_ok += int(ext["status"] == want)
            add("overall", "all", want, fact, ext)
            add("genre", rec["genre"], want, fact, ext)
            add("layout", rec["layout"], want, fact, ext)
            add("layout_seen", "unseen" if rec.get("layout_holdout") else "seen", want, fact, ext)
            add("tier", rec["tier"], want, fact, ext)
            add("format", rec["format"], want, fact, ext)
            add("input", kind, want, fact, ext)
            if rec.get("scan_profile"):
                add("scan_profile", rec["scan_profile"], want, fact, ext)
            add("truth_status", want, want, fact, ext)
            for nz in sorted(set(fact.get("nuisances", [])) | set(rec.get("nuisances", []))):
                add("nuisance", nz, want, fact, ext)
        per_doc.append(
            {
                "doc_id": rec["doc_id"],
                "layout": rec["layout"],
                "input": kind,
                "status_ok": doc_ok,
                "facts": len(rec["facts"]),
                **info,
            }
        )
    report = {
        "extractor_version": V3_EXTRACTOR_VERSION,
        "status": STATUS,
        "evidence_class": "SYNTHETIC",
        "corpus": corpus.name,
        "corpus_manifest_sha256": _sha(corpus / "manifest.json"),
        "register_sha256": _sha(register),
        "documents": len(records),
        "results": {
            axis: {k: t.summary() for k, t in sorted(g.items())} for axis, g in groups.items()
        },
        "per_document": per_doc,
    }
    return report


def extractions(corpus: Path, register: Path, doc_id: str) -> list[dict[str, Any]]:
    """Extraction output of one document (for inspection and tests)."""
    rec = next(
        json.loads(line)
        for line in (corpus / "truth/documents.jsonl").open(encoding="utf-8")
        if json.loads(line)["doc_id"] == doc_id
    )
    return _one((str(corpus), str(register), rec))[1]


_AXES = (
    "overall",
    "input",
    "layout_seen",
    "genre",
    "layout",
    "format",
    "tier",
    "scan_profile",
    "truth_status",
    "nuisance",
)


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{100 * v:.1f}%"


def to_markdown(report: dict[str, Any], command: str, selection: str | None = None) -> str:
    """A compact Markdown summary; the JSON report holds every number."""
    lines = [
        f"# SPEC corpus v3 extraction benchmark ({report['corpus']})",
        "",
        f"- Evidence class: **{report['evidence_class']}**; status `{report['status']}`. "
        "Synthetic documents and assumed limits: no claim about real-world accuracy.",
        f"- Extractor `{report['extractor_version']}`; corpus manifest "
        f"`{report['corpus_manifest_sha256'][:16]}…`; "
        f"register `{report['register_sha256'][:16]}…`.",
        f"- Documents: {report['documents']}" + (f"; selection: {selection}" if selection else ""),
        f"- Command: `{command}`",
        "",
        "Status: found / not stated / delegated / placeholder / conflict / needs review. Value: "
        "exact Decimal equality of the canonical limit on truth-STATED facts. Wrong value: a "
        "STATED prediction whose value is not the truth value (including facts that should have "
        "been NEEDS_REVIEW). Citations are scored only where the value is correct.",
        "",
    ]
    for axis in _AXES:
        groups = report["results"].get(axis)
        if not groups:
            continue
        lines += [
            f"## {axis}",
            "",
            "| group | facts | status | value acc. | value prec. | wrong | page | section | anchor "
            "| chain recall |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for key, s in groups.items():
            c = s["citation"]
            lines.append(
                f"| {key} | {s['facts']} | {_pct(s['status_accuracy'])} "
                f"| {_pct(s['value_accuracy'])} "
                f"| {_pct(s['value_precision'])} | {s['wrong_value']} | {_pct(c['page'])} "
                f"| {_pct(c['section'])} | {_pct(c['anchor'])} | {_pct(s['chain_recall'])} |"
            )
        lines.append("")
    conf = report["results"]["overall"]["all"]["confusion"]
    lines += ["## Status confusion (truth → predicted)", ""]
    lines += [
        f"- {k}: " + ", ".join(f"{g} {n}" for g, n in sorted(v.items())) for k, v in conf.items()
    ]
    return "\n".join(lines) + "\n"
