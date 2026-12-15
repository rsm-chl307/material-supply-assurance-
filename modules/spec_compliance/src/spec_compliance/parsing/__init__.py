"""Deterministic parsing of digital SPEC and COA documents (P3-WP2; ADR-005: digital PDF and
Excel only, no OCR). Interface: ``docs/data/SYNTHETIC_SPEC_DOCUMENTS.md``.

``parse_document`` reads a PDF (pdfplumber) or XLSX (openpyxl) file and returns:

* COA → ``SpecMeasurement`` records (``DETERMINISTIC_PARSER``) for the rule engine;
* SPEC → ``SpecRequirement`` **drafts** (status DRAFT; approval is the human workflow);
* structure-aware chunks (header block, table rows, free text) for later retrieval;
* a ``ParseReport``. Problems (unmapped / ambiguous labels, empty results, unparseable rows,
  ignored columns) are reported, never guessed around. No network, no LLM.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin
from spec_compliance.parsing.build import PARSER_NAME, build
from spec_compliance.parsing.labels import Resolution, SynonymTable, normalise_label
from spec_compliance.parsing.layout import RawDocument
from spec_compliance.parsing.model import (
    ChunkKind,
    DocFormat,
    DocType,
    DocumentChunk,
    DocumentMetadata,
    IgnoredColumn,
    Issue,
    IssueCode,
    Locator,
    ParseReport,
    ParseResult,
    Role,
)
from spec_compliance.parsing.pdf import read_pdf
from spec_compliance.parsing.xlsx import read_xlsx

__all__ = [
    "PARSER_NAME",
    "ChunkKind",
    "DocFormat",
    "DocType",
    "DocumentChunk",
    "DocumentMetadata",
    "IgnoredColumn",
    "Issue",
    "IssueCode",
    "Locator",
    "ParseReport",
    "ParseResult",
    "Resolution",
    "Role",
    "SynonymTable",
    "normalise_label",
    "parse_document",
]

_READERS = {".pdf": read_pdf, ".xlsx": read_xlsx}


def parse_document(
    path: Path | str,
    *,
    data_origin: DataOrigin,
    recorded_at: datetime,
    family: MaterialFamily | None = None,
    source_reference: str | None = None,
    synonyms: SynonymTable | None = None,
) -> ParseResult:
    """Parse one SPEC or COA file.

    ``data_origin`` labels the evidence class of the document (AGENTS.md §4); the caller knows
    it, the parser cannot. ``recorded_at`` is injected (no wall clock here). ``family`` is
    needed for a COA whose labels do not identify the family (COAs carry no family header).
    """
    p = Path(path)
    reader = _READERS.get(p.suffix.lower())
    if reader is None:
        raw = RawDocument(format=DocFormat.PDF)
        raw.errors.append(f"unsupported file type {p.suffix!r} (only .pdf and .xlsx)")
    else:
        try:
            raw = reader(p)
        except Exception as exc:  # unreadable / corrupt file: report, do not raise
            fmt = DocFormat.PDF if p.suffix.lower() == ".pdf" else DocFormat.XLSX
            raw = RawDocument(format=fmt)
            raw.errors.append(f"cannot read {p.name}: {type(exc).__name__}: {exc}")
    return build(
        raw,
        source_name=p.name,
        data_origin=data_origin,
        recorded_at=recorded_at,
        family=family,
        source_reference=source_reference,
        synonyms=synonyms or SynonymTable.default(),
    )
