"""Validate, render and write a document set atomically, with ground truth and a manifest.

Layout (brief §5)::

    <out>/manifest.json
    <out>/documents/spec/<document_id>.pdf|.xlsx
    <out>/documents/coa/<document_id>.pdf|.xlsx
    <out>/truth/documents.jsonl
    <out>/truth/spec_versions.jsonl
    <out>/truth/spec_requirements.jsonl
    <out>/truth/spec_rows.jsonl          (addition: where each SPEC requirement was written)
    <out>/truth/coa_rows.jsonl
    <out>/truth/defects.jsonl
    <out>/truth/expected_outcomes.jsonl
    <out>/truth/expected_verdicts.jsonl
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

import openpyxl
import reportlab
from pydantic import BaseModel

from domain_contracts.base import SCHEMA_VERSION
from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.documents.build import DocumentSet
from synthetic_data.documents.catalogue import GRADES, TEMPLATE_BASIS, TEMPLATE_NOTE
from synthetic_data.documents.config import DefectType, DocFormat, DocType
from synthetic_data.documents.model import (
    SHEET_NAME,
    CoaRowTruth,
    Document,
    DocumentTruth,
    SpecRowTruth,
)
from synthetic_data.documents.render_pdf import RenderError, render_pdf
from synthetic_data.documents.render_xlsx import XlsxRenderError, render_xlsx
from synthetic_data.documents.validation import ORACLE, validate_document_set

MANIFEST = "manifest.json"
DATASET_KIND = "spec_coa_documents"
FORMAT_BRIEF = "docs/data/SYNTHETIC_SPEC_DOCUMENTS.md (v1)"
DISCLAIMER = (
    "SYNTHETIC specification and COA documents. Specification limits are generator-defined "
    "assumptions, not any supplier's or customer's specification. The documents validate "
    "parsers and rule engines against injected, known defects; they do not establish "
    "real-world extraction accuracy."
)


class DocumentsInvalidError(RuntimeError):
    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__(f"{len(problems)} problem(s); first: {list(problems[:5])}")
        self.problems = list(problems)


def _write_jsonl(path: Path, rows: Iterable[BaseModel]) -> dict[str, Any]:
    digest = hashlib.sha256()
    count = 0
    with path.open("wb") as fh:
        for row in rows:
            line = row.model_dump_json().encode("utf-8") + b"\n"
            fh.write(line)
            digest.update(line)
            count += 1
    return {"records": count, "sha256": digest.hexdigest()}


def document_truth(doc: Document) -> DocumentTruth:
    return DocumentTruth(
        document_id=doc.document_id,
        doc_type=doc.doc_type,
        format=doc.fmt,
        path=doc.relpath,
        supplier_id=doc.supplier_id,
        material_id=doc.material_id,
        family=doc.family,
        lot_id=doc.lot_id,
        spec_id=doc.spec_id,
        spec_version=doc.spec_version,
        pages=doc.pages,
        sheet=SHEET_NAME[doc.doc_type] if doc.fmt is DocFormat.XLSX else None,
        table_rows=len(doc.rows),
        column_headers=tuple(c.header for c in doc.columns),
    )


def _locate(doc: Document, i: int, key: str) -> tuple[int | None, str | None, str | None]:
    if doc.fmt is DocFormat.PDF:
        return doc.page_of(i), None, None
    return None, SHEET_NAME[doc.doc_type], doc.xlsx_cell(i, key)


def coa_rows(doc: Document) -> list[CoaRowTruth]:
    out = []
    for i, row in enumerate(doc.rows):
        page, sheet, cell = _locate(doc, i, "result")
        out.append(
            CoaRowTruth(
                document_id=doc.document_id,
                row_index=i,
                parameter=row.parameter,
                label_used=row.label,
                result_text=row.text("result"),
                unit_text=row.text("unit") or None,
                judgement_text=row.text("judgement") or None,
                page=page,
                sheet=sheet,
                cell=cell,
                is_sample=row.is_sample,
                row_text=doc.row_text(row),
            )
        )
    return out


def spec_rows(doc: Document) -> list[SpecRowTruth]:
    out = []
    for i, row in enumerate(doc.rows):
        page, sheet, cell = _locate(doc, i, "requirement")
        assert row.requirement_id is not None
        out.append(
            SpecRowTruth(
                document_id=doc.document_id,
                row_index=i,
                requirement_id=row.requirement_id,
                parameter=row.parameter,
                label_used=row.label,
                requirement_text=row.text("requirement"),
                unit_text=row.text("unit") or None,
                clause_text=row.text("clause"),
                critical_text=row.text("critical"),
                page=page,
                sheet=sheet,
                cell=cell,
                row_text=doc.row_text(row),
            )
        )
    return out


def render(doc: Document, stamp: datetime) -> bytes:
    return render_pdf(doc) if doc.fmt is DocFormat.PDF else render_xlsx(doc, stamp)


def build_manifest(ds: DocumentSet, files: dict[str, Any]) -> dict[str, Any]:
    cfg = ds.config
    docs = ds.documents
    by_type_fmt = Counter((d.doc_type.value, d.fmt.value) for d in docs)
    coa_defects = Counter(d.document_id for d in ds.defects)
    coas = [d for d in docs if d.doc_type is DocType.COA]
    return {
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "dataset": DATASET_KIND,
        "format_brief": FORMAT_BRIEF,
        "domain_contracts_schema_version": SCHEMA_VERSION,
        "libraries": {"reportlab": reportlab.Version, "openpyxl": openpyxl.__version__},
        "data_origin": "SYNTHETIC",
        "disclaimer": DISCLAIMER,
        "seed": cfg.seed,
        "config_sha256": cfg.sha256(),
        "config": json.loads(cfg.canonical_json()),
        "counts": {
            "documents": {
                t.value: {f.value: by_type_fmt.get((t.value, f.value), 0) for f in DocFormat}
                for t in DocType
            },
            "spec_versions": len(ds.specs),
            "spec_requirements": len(ds.requirements),
            "coa_rows": sum(len(d.rows) for d in coas),
            "defects": ds.defect_counts(),
            "coas_by_defect_count": {
                str(k): v
                for k, v in sorted(Counter(coa_defects.get(d.document_id, 0) for d in coas).items())
            },
            "expected_outcomes": dict(
                sorted(Counter(o.expected_outcome.value for o in ds.expected_outcomes).items())
            ),
            "expected_verdicts": dict(
                sorted(Counter(v.expected_outcome.value for v in ds.expected_verdicts).items())
            ),
            "multipage_pdfs": sum(1 for d in docs if (d.pages or 1) > 1),
            "multipage_pdfs_forced": len(ds.multipage_forced),
            "multi_sample_coas": sum(1 for d in coas if any(r.is_sample for r in d.rows)),
        },
        "defect_rates_per_coa": {k: round(v / len(coas), 6) for k, v in ds.defect_counts().items()},
        "expected_outcome_rules": {
            d.value: {
                "outcome": ORACLE[d][0].value,
                "reasons": sorted(r.value for r in ORACLE[d][1]),
            }
            for d in DefectType
        },
        "assumptions": {
            "basis": TEMPLATE_BASIS,
            "note": TEMPLATE_NOTE,
            "grades": [
                {
                    "grade": g.code,
                    "family": g.family.value,
                    "title": g.title,
                    "rationale": g.rationale,
                    "requirements": [
                        {
                            k: v
                            for k, v in {
                                "parameter": t.parameter,
                                "kind": t.kind.value,
                                "lower": t.lower,
                                "upper": t.upper,
                                "nominal": t.nominal,
                                "tol_minus": t.tol_minus,
                                "tol_plus": t.tol_plus,
                                "allowed": list(t.allowed) or None,
                                "critical": t.critical,
                            }.items()
                            if v is not None
                        }
                        for t in g.requirements
                    ],
                }
                for g in GRADES
            ],
        },
        "files": files,
    }


def write_documents(ds: DocumentSet, out_dir: Path, *, overwrite: bool = False) -> dict[str, Any]:
    """Validate, render to a staging directory, then rename into place (fail closed).

    Refuses to replace a directory that is not a document set written by this generator."""
    problems = validate_document_set(ds)
    if problems:
        raise DocumentsInvalidError(problems)
    if out_dir.exists():
        if not overwrite:
            raise FileExistsError(f"{out_dir} exists (use overwrite)")
        manifest = out_dir / MANIFEST
        owned = False
        if manifest.is_file():
            data = json.loads(manifest.read_text("utf-8"))
            owned = data.get("generator") == GENERATOR_NAME and data.get("dataset") == DATASET_KIND
        if not owned:
            raise FileExistsError(
                f"{out_dir} was not created by {GENERATOR_NAME} documents; not replacing"
            )
    staging = out_dir.with_name(f".{out_dir.name}.partial")
    if staging.exists():
        shutil.rmtree(staging)
    try:
        files = _write_all(ds, staging)
        manifest_data = build_manifest(ds, files)
        (staging / MANIFEST).write_text(
            json.dumps(manifest_data, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except (RenderError, XlsxRenderError, ValueError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise DocumentsInvalidError([str(exc)]) from exc
    if out_dir.exists():
        shutil.rmtree(out_dir)
    staging.rename(out_dir)
    return manifest_data


def _write_all(ds: DocumentSet, staging: Path) -> dict[str, Any]:
    for sub in ("documents/spec", "documents/coa", "truth"):
        (staging / sub).mkdir(parents=True)
    stamp = datetime.combine(ds.config.base_date, time(0, 0), tzinfo=UTC).replace(tzinfo=None)
    files: dict[str, Any] = {}
    for doc in ds.documents:
        data = render(doc, stamp)
        (staging / doc.relpath).write_bytes(data)
        files[doc.relpath] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    coas = [d for d in ds.documents if d.doc_type is DocType.COA]
    specs = [d for d in ds.documents if d.doc_type is DocType.SPEC]
    truth: dict[str, Iterable[BaseModel]] = {
        "documents": [document_truth(d) for d in ds.documents],
        "spec_versions": ds.spec_versions,
        "spec_requirements": ds.requirements,
        "spec_rows": [r for d in specs for r in spec_rows(d)],
        "coa_rows": [r for d in coas for r in coa_rows(d)],
        "defects": ds.defects,
        "expected_outcomes": ds.expected_outcomes,
        "expected_verdicts": ds.expected_verdicts,
    }
    for name, rows in truth.items():
        files[f"truth/{name}.jsonl"] = _write_jsonl(staging / "truth" / f"{name}.jsonl", rows)
    return files
