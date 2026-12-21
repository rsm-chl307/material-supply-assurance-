"""Word (DOCX) and CSV twins of a SPEC corpus v3 (CA-061, Owner request 2026-12-21).

Real users upload SPECs as PDF, Word, Excel and CSV. The base corpus renders PDF and XLSX; this
module rebuilds the same documents from the world model and writes them as DOCX and CSV, so a
reader can be scored on new formats against identical truth.

* The source corpus is never modified. Its manifest seed / preset / split rebuild the IR, and
  every twin's source document is first re-rendered and compared with the source SHA-256: a
  twin exists only if its IR is the one that produced the source file.
* DOCX: Word built-in heading styles, Word tables (merged spans), checkboxes as ☒ / ☐, the
  document header / footer in the section header. Locators: ``P12`` (12th body paragraph) and
  ``T3.R5`` (5th row of the 3rd table).
* CSV: one record per paragraph, table row or checklist question, an empty record after each
  table. Encoding by tier: hard documents in cp950 (Big5, as Taiwanese Excel exports) when every
  character is encodable, realistic in UTF-8 with BOM, clean in UTF-8. Locator ``R7`` = 7th
  record as read by ``csv.reader``.
* Truth (including v3.2 section paths, anchors and references) is recomputed for the twin by
  the same annotation pass.

Drawings are not twinned (a drawing is not a Word document). Everything is SYNTHETIC.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document as new_docx
from docx.shared import Pt

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.documents.render_xlsx import normalise_zip
from synthetic_data.spec_v3 import CORPUS_VERSION, STATUS, ir
from synthetic_data.spec_v3.anchors import annotate
from synthetic_data.spec_v3.build import PRESETS, _doc_record, _docs_for, _jsonl, _render
from synthetic_data.spec_v3.ctq import REGISTER_PATH, load_register
from synthetic_data.spec_v3.genres import GENRES
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.world import build_world

FORMATS_VERSION = "1.0.0"
DATASET_TYPE = "spec_corpus_v3_formats"
CSV_GENRES = ("COA_OR_CERT", "SUPPLIER_DATASHEET", "SUPPLIER_CATALOGUE", "BUYER_IQC_STANDARD")
TICK = {True: "☒", False: "☐"}


class FormatsError(RuntimeError):
    pass


def targets(record: dict[str, Any]) -> list[str]:
    """Twin formats for one source document (pure function of its truth record)."""
    out = []
    if record["format"] == "pdf" and record["genre"] != "DRAWING_SHEET":
        out.append("docx")
    if record["genre"] in CSV_GENRES or record["format"] == "xlsx":
        out.append("csv")
    return out


def _flat(blocks: list[Block]) -> list[Block]:
    out: list[Block] = []
    for b in blocks:
        if b.kind == "columns":
            out.extend(c for c in b.children if c.kind != "chart")
        else:
            out.append(b)
    return out


def render_docx(doc: Doc) -> bytes:
    d = new_docx()
    cells: dict[str, set[str]] = {}
    paragraphs = 0
    tables = 0

    def mark(block: Block, row: int, fids: list[str], ref: str) -> None:
        doc.block_locs.setdefault((id(block), row), set()).add(ref)
        for fid in fids:
            cells.setdefault(fid, set()).add(ref)

    def para(text: str, *, size: float | None = None, bold: bool = False) -> str:
        nonlocal paragraphs
        p = d.add_paragraph()
        run = p.add_run(text)
        run.bold = bold or None
        if size:
            run.font.size = Pt(size)
        paragraphs += 1
        return f"P{paragraphs}"

    for b in _flat(doc.blocks):
        if b.kind == "heading":
            d.add_heading(b.text, level=min(max(b.level, 1), 3))
            paragraphs += 1
            mark(b, -1, b.facts, f"P{paragraphs}")
        elif b.kind in ("para", "footnote"):
            mark(b, -1, b.facts, para(b.text, size=8 if b.kind == "footnote" or b.small else None))
        elif b.kind in ("table", "table_chart"):
            if not b.rows:
                continue
            tables += 1
            ncols = max(len(r) for r in b.rows)
            t = d.add_table(rows=len(b.rows), cols=ncols)
            t.style = "Table Grid"
            covered = {
                (r, c)
                for c0, r0, c1, r1 in b.spans
                for r in range(r0, r1 + 1)
                for c in range(c0, c1 + 1)
                if (r, c) != (r0, c0)
            }
            for ri, r in enumerate(b.rows):
                for ci in range(ncols):
                    text = r[ci] if ci < len(r) and (ri, ci) not in covered else ""
                    cell = t.cell(ri, ci)
                    run = cell.paragraphs[0].add_run(text)
                    if ri < b.header_rows:
                        run.bold = True
                mark(b, ri, b.row_facts.get(ri, []) + b.facts, f"T{tables}.R{ri + 1}")
            for c0, r0, c1, r1 in b.spans:
                t.cell(r0, c0).merge(t.cell(r1, c1))
        elif b.kind == "checklist":
            for question, opts in b.options:
                line = question + "  " + "  ".join(f"{TICK[on]} {label}" for label, on in opts)
                mark(b, -1, b.facts, para(line))
        elif b.kind in ("pagebreak", "blankpage"):
            d.add_page_break()  # type: ignore[no-untyped-call]
            paragraphs += 1
    if doc.header_footer:
        left, right, foot = doc.header_footer
        section = d.sections[0]
        section.header.paragraphs[0].text = f"{left}\t{right}"
        section.footer.paragraphs[0].text = foot
    props = d.core_properties
    props.author = "msa-synthetic-data (SYNTHETIC)"
    props.last_modified_by = "msa-synthetic-data"
    props.title = doc.title
    props.created = props.modified = props.last_printed = datetime(2020, 1, 1)
    props.revision = 1
    buf = io.BytesIO()
    d.save(buf)
    _assign(doc, cells)
    return normalise_zip(buf.getvalue())


def render_csv(doc: Doc) -> tuple[bytes, str]:
    """CSV bytes and the encoding used."""
    records: list[list[str]] = []
    cells: dict[str, set[str]] = {}

    def add(block: Block, row: int, fids: list[str], values: list[str]) -> None:
        records.append(values)
        ref = f"R{len(records)}"
        doc.block_locs.setdefault((id(block), row), set()).add(ref)
        for fid in fids:
            cells.setdefault(fid, set()).add(ref)

    for b in _flat(doc.blocks):
        if b.kind in ("heading", "para", "footnote"):
            add(b, -1, b.facts, [b.text])
        elif b.kind in ("table", "table_chart"):
            for ri, r in enumerate(b.rows):
                add(b, ri, b.row_facts.get(ri, []) + b.facts, list(r))
            records.append([])
        elif b.kind == "checklist":
            for question, opts in b.options:
                add(b, -1, b.facts, [question] + [f"{TICK[on]} {label}" for label, on in opts])
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerows(records)
    text = buf.getvalue()
    encoding = {"hard": "cp950", "realistic": "utf-8-sig"}.get(doc.tier, "utf-8")
    try:
        data = text.encode(encoding)
    except UnicodeEncodeError:
        encoding = "utf-8-sig"
        data = text.encode(encoding)
    _assign(doc, cells)
    return data, encoding


def _assign(doc: Doc, cells: dict[str, set[str]]) -> None:
    for fid, refs in cells.items():
        if fid in doc.facts:
            doc.facts[fid].cells = sorted(refs)
    doc.pages = 0


def _check_source(source: Path) -> dict[str, Any]:
    path = source / "manifest.json"
    if not path.is_file():
        raise FormatsError(f"{source} is not a corpus v3 directory (no manifest.json)")
    manifest: dict[str, Any] = json.loads(path.read_text("utf-8"))
    if manifest.get("dataset_type") != "spec_corpus_v3":
        raise FormatsError("source is not a spec_corpus_v3 corpus (challenge or scan sets are not)")
    if manifest.get("corpus_version") != CORPUS_VERSION:
        raise FormatsError(
            f"source corpus {manifest.get('corpus_version')} differs from "
            f"generator {CORPUS_VERSION}"
        )
    for rel, sha in manifest["files"].items():
        if hashlib.sha256((source / rel).read_bytes()).hexdigest() != sha:
            raise FormatsError(f"source file changed since generation: {rel}")
    return manifest


def build_format_twins(source: Path, out: Path) -> dict[str, Any]:
    manifest = _check_source(source)
    if out.exists():
        raise FormatsError(f"{out} already exists; choose a new directory")
    src = {
        r["doc_id"]: r
        for r in (
            json.loads(x)
            for x in (source / "truth/documents.jsonl").read_text("utf-8").splitlines()
        )
    }
    cfg = PRESETS[manifest["preset"]]
    register = load_register()
    world = build_world(
        register, seed=manifest["seed"], suppliers_per_family=cfg.suppliers_per_family
    )
    genres = tuple(g for g in GENRES if g in manifest["by_genre"])
    # Same order as build_corpus: every document is built before any is rendered, because a
    # later builder (for example an amendment) can change state an earlier document renders.
    docs = [
        doc
        for fam in register.families.values()
        for genre in genres
        for doc in _docs_for(world, fam, genre, cfg, manifest["split"])
    ]
    out.mkdir(parents=True)
    try:
        return _write(out, docs, src, manifest, source)
    except BaseException:
        import shutil

        shutil.rmtree(out, ignore_errors=True)  # never leave a half-written corpus
        raise


def _write(
    out: Path,
    docs: list[Doc],
    src: dict[str, dict[str, Any]],
    manifest: dict[str, Any],
    source: Path,
) -> dict[str, Any]:
    (out / "truth").mkdir()
    files: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    problems: list[str] = []
    encodings: Counter[str] = Counter()
    sources = 0
    for doc in docs:
        rec = src.get(doc.doc_id)
        if rec is None:
            raise FormatsError(f"rebuilt document {doc.doc_id} is not in the source")
        wanted = targets(rec)
        twins = {fmt: copy.deepcopy(doc) for fmt in wanted}
        # Render every source document in build order (rendering is not stateless across
        # documents) and require the exact source bytes.
        if hashlib.sha256(_render(doc)).hexdigest() != rec["sha256"]:
            raise FormatsError(f"{doc.doc_id}: rebuilt document differs from the source")
        annotate(doc)
        if not wanted:
            continue
        sources += 1
        for fmt, twin in twins.items():
            twin.fmt = fmt
            twin.doc_id = f"{doc.doc_id}-{fmt.upper()}"
            encoding = None
            if fmt == "docx":
                data = render_docx(twin)
            else:
                data, encoding = render_csv(twin)
                encodings[encoding] += 1
            annotate(twin)
            for f in twin.facts.values():
                if f.status != ir.NOT_STATED and not f.cells:
                    problems.append(f"{twin.doc_id}: {f.fact_id} has no {fmt} locator")
            rel = f"docs/{twin.family.lower()}/{twin.doc_id}.{fmt}"
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_bytes(data)
            sha = hashlib.sha256(data).hexdigest()
            files[rel] = sha
            record = _doc_record(twin, rel, sha)
            record.update(twin_of=doc.doc_id, source_sha256=rec["sha256"])
            if encoding:
                record["encoding"] = encoding
            records.append(record)
    if problems:
        raise FormatsError("format twin validation failed:\n" + "\n".join(problems[:50]))
    files["truth/documents.jsonl"] = hashlib.sha256(
        _jsonl(out / "truth" / "documents.jsonl", records)
    ).hexdigest()
    reg_bytes = REGISTER_PATH.read_bytes()
    (out / "truth" / "ctq_register.json").write_bytes(reg_bytes)
    files["truth/ctq_register.json"] = hashlib.sha256(reg_bytes).hexdigest()
    status = Counter(f["status"] for r in records for f in r["facts"])
    result: dict[str, Any] = {
        "dataset_type": DATASET_TYPE,
        "formats_version": FORMATS_VERSION,
        "corpus_version": CORPUS_VERSION,
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "evidence_class": "SYNTHETIC",
        "status": STATUS,
        "source_corpus": {
            "preset": manifest["preset"],
            "seed": manifest["seed"],
            "split": manifest["split"],
            "manifest_sha256": hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest(),
        },
        "selection": {
            "docx": "every PDF document except drawing sheets",
            "csv": f"genres {list(CSV_GENRES)} and every XLSX document",
        },
        "source_documents": sources,
        "documents": len(records),
        "by_format": dict(sorted(Counter(r["format"] for r in records).items())),
        "by_genre": dict(sorted(Counter(r["genre"] for r in records).items())),
        "csv_encodings": dict(sorted(encodings.items())),
        "fact_status": dict(sorted(status.items())),
        "facts": sum(status.values()),
        "reference_roles": dict(
            sorted(
                Counter(
                    x["role"] for r in records for f in r["facts"] for x in f.get("references", [])
                ).items()
            )
        ),
        "files": dict(sorted(files.items())),
        "limitations": [
            "SYNTHETIC: same truth as the source corpus; limits are assumptions.",
            "Generated by python-docx and the csv module; real Word files carry more styling, "
            "text boxes, tracked changes and embedded objects.",
            "Two-column prose and charts are written as plain paragraphs.",
        ],
    }
    (out / "manifest.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return result
