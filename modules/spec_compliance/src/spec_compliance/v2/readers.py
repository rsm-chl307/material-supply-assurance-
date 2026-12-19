"""Readers for v2 SPEC control plans and v2 lot certificates (digital PDF and XLSX).

They read the published layout only (metadata block, then one ruled table); they never read
the generator's JSON or truth files. Every row keeps a locator (page or cell) as evidence.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pdfplumber
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from spec_compliance.v2.interpret import interpret
from spec_compliance.v2.model import (
    CoaRow,
    CoaV2,
    ControlRow,
    Locator,
    SpecV2,
    StructuredRequirement,
)

DRAFT_STATUS = "DRAFT_SYNTHETIC_NOT_APPROVED"
SPEC_COLUMNS = (
    "clause",
    "section",
    "characteristic",
    "requirement",
    "applicability",
    "method",
    "condition",
    "sampling",
    "evidence",
    "criticality",
)
COA_COLUMNS = ("key", "characteristic", "method", "result", "unit", "evidence")
_PDF_SPEC_HEADER = {
    "clause / area": "clause_area",
    "characteristic": "characteristic",
    "synthetic requirement": "requirement",
    "applicability": "applicability",
    "method / rev": "method",
    "condition": "condition",
    "sampling": "sampling",
    "evidence": "evidence",
    "class": "criticality",
}
_COA_HEADER = {
    "key": "key",
    "characteristic": "characteristic",
    "method / rev": "method",
    "result": "result",
    "unit": "unit",
    "evidence ref": "evidence",
}


class V2ReadError(ValueError):
    """The document is not a readable v2 SPEC / COA layout."""


def _clean(value: Any) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def _pdf_lines_and_tables(path: Path) -> tuple[list[str], list[tuple[int, list[str]]]]:
    lines: list[str] = []
    rows: list[tuple[int, list[str]]] = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            lines.extend((page.extract_text() or "").splitlines())
            for table in page.extract_tables():
                rows.extend((number, [_clean(c) for c in row]) for row in table)
    return lines, rows


def _meta_from_lines(lines: list[str]) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in lines:
        match = re.match(r"^([A-Za-z][A-Za-z /]+?):\s+(.+)$", line.strip())
        if match and match[1] not in meta:
            meta[match[1]] = match[2].strip()
    return meta


# ------------------------------------------------------------------------------ SPEC


def _spec_from(
    meta: dict[str, str], rows: list[ControlRow], source: str, issues: list[str]
) -> SpecV2:
    document_id = meta.get("document_id", "")
    if not document_id.startswith("SYN-SPEC2-"):
        raise V2ReadError(f"{source}: not a v2 SPEC document")
    if not rows:
        raise V2ReadError(f"{source}: no control rows")
    profile = document_id.removeprefix("SYN-SPEC2-")
    requirements: list[StructuredRequirement] = []
    for row in rows:
        requirements.extend(interpret(row, profile))
    if len({r.clause for r in rows}) != len(rows):
        issues.append("duplicate clause")
    return SpecV2(
        document_id=document_id,
        revision=meta.get("revision", ""),
        status=meta.get("status", ""),
        family=meta.get("family", ""),
        variant=meta.get("variant", ""),
        drawing=meta.get("drawing", ""),
        bom=meta.get("bom", ""),
        source_file=source,
        rows=tuple(rows),
        requirements=tuple(requirements),
        issues=tuple(issues),
    )


def _read_spec_xlsx(path: Path) -> SpecV2:
    ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
    values = [[_clean(c) for c in row] for row in ws.iter_rows(values_only=True)]
    meta_raw: dict[str, str] = {}
    header_at = next((i for i, r in enumerate(values) if r and r[0] == "Clause"), None)
    if header_at is None:
        raise V2ReadError(f"{path.name}: control-plan header not found")
    for row in values[:header_at]:
        if row and row[0]:
            meta_raw[row[0]] = row[1] if len(row) > 1 else ""
    header = [h.lower().replace(" ", "_") for h in values[header_at]]
    missing = [c for c in SPEC_COLUMNS if c not in header]
    if missing:
        raise V2ReadError(f"{path.name}: control-plan columns missing {missing}")
    rows: list[ControlRow] = []
    for offset, row in enumerate(values[header_at + 1 :], start=header_at + 2):
        if not any(row):
            continue
        cells = {name: row[header.index(name)] for name in SPEC_COLUMNS}
        locator = Locator(
            path.name, cell=f"{get_column_letter(header.index('requirement') + 1)}{offset}"
        )
        rows.append(ControlRow(**cells, locator=locator))
    meta = {
        "document_id": meta_raw.get("Document Id", ""),
        "revision": meta_raw.get("Document Revision", ""),
        "status": meta_raw.get("Status", ""),
        "family": meta_raw.get("Family", ""),
        "variant": meta_raw.get("Variant", ""),
        "drawing": meta_raw.get("Controlled Drawing", ""),
        "bom": meta_raw.get("Module Bom", ""),
    }
    return _spec_from(meta, rows, path.name, [])


def _read_spec_pdf(path: Path) -> SpecV2:
    lines, table_rows = _pdf_lines_and_tables(path)
    found = _meta_from_lines(lines)
    family, _, variant = found.get("Family / variant", "").partition(" / ")
    status = DRAFT_STATUS if any("SYNTHETIC DRAFT" in line for line in lines) else ""
    rows: list[ControlRow] = []
    header: list[str] | None = None
    for page, cells in table_rows:
        keys = [_PDF_SPEC_HEADER.get(c.lower()) for c in cells]
        if all(keys):
            header = [k for k in keys if k]
            continue
        if header is None or len(cells) != len(header):
            continue
        data = dict(zip(header, cells, strict=True))
        clause, _, section = data.pop("clause_area").partition(" ")
        rows.append(
            ControlRow(
                clause=clause, section=section, **data, locator=Locator(path.name, page=page)
            )
        )
    meta = {
        "document_id": found.get("Document", ""),
        "revision": found.get("Revision", ""),
        "status": status,
        "family": family,
        "variant": variant,
        "drawing": found.get("Drawing", ""),
        "bom": found.get("Module BOM", ""),
    }
    return _spec_from(meta, rows, path.name, [])


def read_spec_v2(path: Path) -> SpecV2:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return _read_spec_xlsx(path)
    if path.suffix.lower() == ".pdf":
        return _read_spec_pdf(path)
    raise V2ReadError(f"{path.name}: unsupported format")


# ------------------------------------------------------------------------------ COA


def _coa_from(meta: dict[str, str], rows: list[CoaRow], source: str) -> CoaV2:
    coa_id = meta.get("COA", "")
    if not coa_id.startswith("SYN-COA2-"):
        raise V2ReadError(f"{source}: not a v2 COA document")
    keys = [r.key for r in rows]
    issues = ["duplicate row key"] if len(set(keys)) != len(keys) else []
    return CoaV2(
        coa_id=coa_id,
        spec_reference=meta.get("Specification", ""),
        variant=meta.get("Variant", ""),
        drawing=meta.get("Drawing", ""),
        bom=meta.get("Module BOM", ""),
        supplier=meta.get("Supplier", ""),
        lot=meta.get("Lot", ""),
        issued=meta.get("Issued", ""),
        status=meta.get("Status", ""),
        source_file=source,
        rows=tuple(rows),
        issues=tuple(issues),
    )


def _read_coa_xlsx(path: Path) -> CoaV2:
    ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
    values = [[_clean(c) for c in row] for row in ws.iter_rows(values_only=True)]
    header_at = next((i for i, r in enumerate(values) if r and r[0] == "Key"), None)
    if header_at is None:
        raise V2ReadError(f"{path.name}: COA table header not found")
    meta = {r[0]: (r[1] if len(r) > 1 else "") for r in values[:header_at] if r and r[0]}
    header = [_COA_HEADER.get(h.lower()) for h in values[header_at]]
    if any(c not in header for c in COA_COLUMNS):
        raise V2ReadError(f"{path.name}: COA columns missing")
    rows: list[CoaRow] = []
    for offset, row in enumerate(values[header_at + 1 :], start=header_at + 2):
        if not any(row):
            continue
        padded = row + [""] * (len(header) - len(row))
        cells = {name: padded[header.index(name)] for name in COA_COLUMNS}
        locator = Locator(
            path.name, cell=f"{get_column_letter(header.index('result') + 1)}{offset}"
        )
        rows.append(CoaRow(**cells, locator=locator))
    return _coa_from(meta, rows, path.name)


def _read_coa_pdf(path: Path) -> CoaV2:
    lines, table_rows = _pdf_lines_and_tables(path)
    meta = _meta_from_lines(lines)
    rows: list[CoaRow] = []
    header: list[str] | None = None
    for page, cells in table_rows:
        keys = [_COA_HEADER.get(c.lower()) for c in cells]
        if all(keys):
            header = [k for k in keys if k]
            continue
        if header is None or len(cells) != len(header):
            continue
        rows.append(
            CoaRow(**dict(zip(header, cells, strict=True)), locator=Locator(path.name, page=page))
        )
    return _coa_from(meta, rows, path.name)


def read_coa_v2(path: Path) -> CoaV2:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return _read_coa_xlsx(path)
    if path.suffix.lower() == ".pdf":
        return _read_coa_pdf(path)
    raise V2ReadError(f"{path.name}: unsupported format")
