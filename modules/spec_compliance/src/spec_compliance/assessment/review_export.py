"""Export assessed SYNTHETIC documents for the local review page (``apps/frontend/spec-review``).

Writes ``data.js`` (opens from ``file://`` without a server) and page images. Everything shown
is real pipeline output on synthetic documents; the structure is a draft for the backend API
(MVP step 8), not a contract.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pdfplumber

from domain_contracts.provenance import DataOrigin
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.benchmark import AT, approve
from spec_compliance.assessment.bridge import SUPPLIER_GENRES, assess
from spec_compliance.assessment.plausibility import load_category_forms, load_ranges
from spec_compliance.assessment.requirements import register_spec, specification_version
from spec_compliance.rules import Context
from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.benchmark import _query
from spec_compliance.v3.extract import Extractor
from spec_compliance.v3.material import detect_material
from spec_compliance.v3.reader import read_document
from spec_compliance.v3.register import load_register

DPI = 110


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).lower())


def locate(words: Sequence[dict[str, Any]], quote: str) -> list[float] | None:
    """Bounding box (x0, top, x1, bottom) of the text lines that best match ``quote``."""
    want = set(_tokens(quote))
    if not want:
        return None
    lines: list[list[dict[str, Any]]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) < 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    scored = []
    for i, line in enumerate(lines):
        got = [t for w in line for t in _tokens(w["text"])]
        hits = sum(t in want for t in got)
        scored.append((hits * hits / len(got) if got else 0.0, i))
    best, at = max(scored, default=(0.0, 0))
    if best <= 0:
        return None
    keep = [at]
    for step in (-1, 1):  # neighbouring lines of the same row or sentence
        j = at + step
        while 0 <= j < len(lines) and scored[j][0] >= 0.5 * len(lines[j]) and abs(j - at) < 4:
            keep.append(j)
            j += step
    chosen = [w for i in keep for w in lines[i]]
    return [
        round(min(w["x0"] for w in chosen), 1),
        round(min(w["top"] for w in chosen), 1),
        round(max(w["x1"] for w in chosen), 1),
        round(max(w["bottom"] for w in chosen), 1),
    ]


def _document(corpus: Path, register: Path, rec: dict[str, Any], out: Path) -> dict[str, Any]:
    if rec["genre"] not in SUPPLIER_GENRES:
        raise ValueError(f"{rec['doc_id']} is not a supplier document")
    path = corpus / rec["file"]
    query, families = _query(rec), load_register(register)
    ((family, variant),) = query.families.items()
    if variant is None:
        raise ValueError(f"{rec['doc_id']} has no variant")
    doc = read_document(path)
    spec = register_spec(register, family, variant, AT)
    result = assess(
        rec["doc_id"],
        rec["genre"],
        Extractor(families).extract(doc, query),
        spec,
        [specification_version(spec, date(2025, 1, 1), AT)],
        approve(spec),
        Context(f"MAT-{family}", "SUP-SYNTHETIC", "PLANT-SYNTHETIC", AT),
        ranges=load_ranges(),
        category_forms=load_category_forms(),
        data_origin=DataOrigin.SYNTHETIC,
        recorded_at=AT,
        target_product=query.target_product,
    )
    raw = json.loads(register.read_text("utf-8"))["families"][family]
    ctqs = {c["ctq_id"]: c for c in raw["ctqs"]}
    findings = []
    pages: set[int] = set()
    for f in result.findings:
        c = ctqs[f.ctq_id]
        item = f.as_dict()
        item.pop("check")
        zh = c.get("aliases", {}).get("zh") or [""]
        requirement = {**c["requirement"], **(c.get("variant_requirements", {}).get(variant) or {})}
        item |= {
            "name": c["name"],
            "name_zh": zh[0],
            "kind": c["kind"],
            "comparator": c["comparator"],
            "unit": "" if c["unit"] == "1" else c["unit"],
            "requirement": requirement,
        }
        cited = (item["extraction"] or {}).get("citation") or {}
        pages.update(cited.get("pages", []))
        findings.append(item)
    images: dict[str, Any] = {}
    if path.suffix.lower() == ".pdf":
        with pdfplumber.open(path) as pdf:
            for number in sorted(pages) or [1]:
                page = pdf.pages[number - 1]
                name = f"{rec['doc_id']}-p{number}.png"
                page.to_image(resolution=DPI).original.convert("P").save(out / name, optimize=True)
                images[str(number)] = {
                    "src": name,
                    "width": float(page.width),
                    "height": float(page.height),
                }
                words = page.extract_words()
                for item in findings:
                    cit = (item["extraction"] or {}).get("citation")
                    if cit and cit.get("pages", [None])[0] == number:
                        cit["box"] = locate(words, cit["quote"])
    return {
        "doc_id": rec["doc_id"],
        "file": path.name,
        "genre": rec["genre"],
        "pages": doc.pages,
        "family": family,
        "variant": variant,
        "variants": raw["variants"],
        "product": query.target_product,
        "material_guess": detect_material(doc, families).as_dict(),
        "outcome": result.outcome.value,
        "findings": findings,
        "images": images,
    }


def export(corpus: Path, register: Path, doc_ids: Sequence[str], out: Path) -> dict[str, Any]:
    records = {
        r["doc_id"]: r
        for r in map(json.loads, (corpus / "truth/documents.jsonl").open(encoding="utf-8"))
    }
    if missing := [d for d in doc_ids if d not in records]:
        raise ValueError(f"unknown documents: {missing}")
    out.mkdir(parents=True, exist_ok=True)
    raw = json.loads(register.read_text("utf-8"))
    payload = {
        "evidence_class": "SYNTHETIC",
        "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "assessment_version": ASSESSMENT_VERSION,
        "extractor_version": V3_EXTRACTOR_VERSION,
        "corpus": corpus.name,
        "families": {
            k: {"label": f["label"], "label_zh": f["label_zh"]} for k, f in raw["families"].items()
        },
        "documents": [_document(corpus, register, records[d], out) for d in doc_ids],
    }
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (out / "data.js").write_text(f"window.SPEC_REVIEW={text};\n", "utf-8")
    return payload
