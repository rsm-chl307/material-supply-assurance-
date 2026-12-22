"""Export assessed SYNTHETIC documents for the local review page (``apps/frontend/spec-review``).

Writes ``data.js`` (opens from ``file://`` without a server) and page images. Everything shown
is real pipeline output on synthetic documents; the structure is a draft for the backend API
(MVP step 8), not a contract.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from domain_contracts.provenance import DataOrigin
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.benchmark import AT, approve
from spec_compliance.assessment.bridge import SUPPLIER_GENRES, assess
from spec_compliance.assessment.plausibility import load_category_forms, load_ranges
from spec_compliance.assessment.products import extract_own
from spec_compliance.assessment.requirements import register_spec, specification_version
from spec_compliance.assessment.view import add_page_boxes, finding_views, save_page_image
from spec_compliance.rules import Context
from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.benchmark import _query
from spec_compliance.v3.material import detect_material
from spec_compliance.v3.reader import read_document
from spec_compliance.v3.register import load_register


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
        extract_own(doc, register, query),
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
    findings = finding_views(result, register, variant)
    images = add_page_boxes(path, findings)
    for number, image in images.items():
        image["src"] = f"{rec['doc_id']}-p{number}.png"
        save_page_image(path, int(number), out / image["src"])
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
