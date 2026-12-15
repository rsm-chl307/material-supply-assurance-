"""Format-independent layout: header keys, column synonyms and the raw document both readers
(PDF, XLSX) produce. Nothing here interprets values; that is ``build.py``."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field

from spec_compliance.parsing.model import DocFormat, DocType, Locator, Role

# Brief §3: key text → canonical key. Matching is case-insensitive; a trailing ":" is allowed.
HEADER_KEYS: dict[str, str] = {
    "Document No.": "document_no",
    "Document Type": "document_type",
    "Supplier ID": "supplier_id",
    "Supplier": "supplier",
    "Material Code": "material_code",
    "Material Family": "material_family",
    "Material": "material",
    "Specification": "specification",
    "Effective Date": "effective_date",
    "Lot No.": "lot_no",
    "Production Date": "production_date",
    "Issue Date": "issue_date",
}
_KEYS_LONGEST_FIRST = sorted(HEADER_KEYS, key=len, reverse=True)

TITLES: dict[str, DocType] = {
    "SPECIFICATION": DocType.SPEC,
    "CERTIFICATE OF ANALYSIS": DocType.COA,
}
DOCUMENT_TYPES: dict[str, DocType] = {
    "SPECIFICATION": DocType.SPEC,
    "CERTIFICATE OF ANALYSIS": DocType.COA,
}
SHEETS: dict[str, DocType] = {"SPEC": DocType.SPEC, "COA": DocType.COA}

# Brief §4. One header text has one role in both document types; which roles a document type
# uses is decided in build.py.
COLUMN_SYNONYMS: dict[str, Role] = {
    "clause": Role.CLAUSE,
    "section": Role.CLAUSE,
    "parameter": Role.PARAMETER,
    "item": Role.PARAMETER,
    "test item": Role.PARAMETER,
    "requirement": Role.REQUIREMENT,
    "specification": Role.REQUIREMENT,
    "limit": Role.REQUIREMENT,
    "standard": Role.REQUIREMENT,
    "result": Role.RESULT,
    "test result": Role.RESULT,
    "measured value": Role.RESULT,
    "unit": Role.UNIT,
    "units": Role.UNIT,
    "critical": Role.CRITICAL,
    "test method": Role.METHOD,
    "method": Role.METHOD,
    "judgement": Role.JUDGEMENT,
    "conclusion": Role.JUDGEMENT,
}
MAX_SYNONYM_WORDS = max(len(k.split()) for k in COLUMN_SYNONYMS)


def norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


def column_role(header: str) -> Role | None:
    return COLUMN_SYNONYMS.get(norm_text(header).lower().rstrip(":. "))


def is_table_header(roles: Sequence[Role | None]) -> bool:
    """A header row names the parameter column and a requirement or result column."""
    present = {r for r in roles if r is not None}
    return Role.PARAMETER in present and bool(present & {Role.REQUIREMENT, Role.RESULT})


def split_header_line(line: str) -> list[tuple[str, str]]:
    """``"Lot No.: L1   Issue Date: 2026-01-02"`` → ``[("Lot No.", "L1"), ...]``.

    The line must start with a known key. A further key splits the line only when it is
    followed by ``:`` (so a value containing a key word is not cut). Returns [] otherwise.
    """
    text = norm_text(line)
    key = _match_key(text)
    if key is None:
        return []
    pairs: list[tuple[str, str]] = []
    rest = text[len(key) :]
    alternatives = "|".join(re.escape(k) for k in _KEYS_LONGEST_FIRST)
    pattern = re.compile(rf"\s(?P<key>{alternatives})\s*:", re.IGNORECASE)
    while True:
        m = pattern.search(rest)
        value = (rest if m is None else rest[: m.start()]).strip()
        pairs.append((key, value.lstrip(":").strip()))
        if m is None:
            return pairs
        key = _canonical_key(m["key"])
        rest = rest[m.end() - 1 :]  # keep the ":" so lstrip handles it


def _canonical_key(text: str) -> str:
    return next(k for k in HEADER_KEYS if k.lower() == text.lower())


def _match_key(text: str) -> str | None:
    low = text.lower()
    for key in _KEYS_LONGEST_FIRST:
        k = key.lower()
        if low.startswith(k) and (len(low) == len(k) or not low[len(k)].isalnum()):
            return key
    return None


def header_key(cell: str) -> str | None:
    """Exact key cell (XLSX column A), case-insensitive, optional trailing ':'."""
    text = norm_text(cell).rstrip(":").strip().lower()
    return next((k for k in HEADER_KEYS if k.lower() == text), None)


@dataclass(frozen=True, slots=True)
class Column:
    header: str
    role: Role | None


@dataclass(frozen=True, slots=True)
class RawRow:
    cells: tuple[str | None, ...]  # aligned with the segment's columns; None = empty
    locator: Locator  # page (PDF) or sheet + row range (XLSX)
    cell_refs: tuple[str | None, ...] = ()  # XLSX cell coordinates, aligned with cells
    text: str = ""  # the row as written, for evidence text_span


@dataclass(slots=True)
class Segment:
    """One table header and the rows under it (a table, or one page of a multi-page table)."""

    columns: tuple[Column, ...]
    rows: list[RawRow] = field(default_factory=list)
    locator: Locator = field(default_factory=Locator)
    strategy: str = ""


@dataclass(frozen=True, slots=True)
class TextBlock:
    text: str
    locator: Locator


@dataclass(slots=True)
class RawDocument:
    format: DocFormat
    title: str | None = None
    sheet_type: DocType | None = None
    header: list[tuple[str, str, Locator]] = field(default_factory=list)  # key, value, where
    segments: list[Segment] = field(default_factory=list)
    free_text: list[TextBlock] = field(default_factory=list)
    page_count: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
