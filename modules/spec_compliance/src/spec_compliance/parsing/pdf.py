"""Digital PDF reader (pdfplumber; ADR-005: no OCR, PyMuPDF is not used).

Per page, two layout-aware strategies, in this order:

1. **ruled**: ``page.find_tables()`` finds tables drawn with grid lines; a table counts when
   one of its rows is a table header row (``layout.is_table_header``).
2. **words**: for pages without a ruled table, words are grouped into lines by position; a
   header line is found by the column synonyms and its cells' left edges define the columns.
   Data lines follow until a vertical gap clearly larger than the row pitch. This assumes
   **left-aligned** cells, as in the brief's documents.

A table that continues on the next page repeats its header row (brief §4); each page is a
segment and ``build.py`` joins segments with the same columns into one table.

On page 1, lines above the first table are the header block (``Key: value`` or ``Key value``)
and the title. All other lines outside tables are free text.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

import pdfplumber

from spec_compliance.parsing.layout import (
    COLUMN_SYNONYMS,
    MAX_SYNONYM_WORDS,
    TITLES,
    Column,
    RawDocument,
    RawRow,
    Segment,
    TextBlock,
    column_role,
    is_table_header,
    norm_text,
    split_header_line,
)
from spec_compliance.parsing.model import DocFormat, Locator, Role

LINE_TOLERANCE = 3.0  # pt: words whose tops differ by less are on one line
CELL_GAP = 4.5  # pt: a wider horizontal gap between words starts a new header cell
COLUMN_TOLERANCE = 3.0  # pt: a word may start this much left of its column's header


@dataclass(frozen=True, slots=True)
class _Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass(frozen=True, slots=True)
class _Line:
    words: tuple[_Word, ...]

    @property
    def top(self) -> float:
        return min(w.top for w in self.words)

    @property
    def bottom(self) -> float:
        return max(w.bottom for w in self.words)

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


def read_pdf(path: Path) -> RawDocument:
    doc = RawDocument(format=DocFormat.PDF)
    with pdfplumber.open(path) as pdf:
        doc.page_count = len(pdf.pages)
        for page_no, page in enumerate(pdf.pages, start=1):
            lines = _lines(page.extract_words(keep_blank_chars=False, use_text_flow=False))
            regions: list[tuple[float, float]] = []
            for segment, top, bottom in _ruled_segments(page, page_no):
                doc.segments.append(segment)
                regions.append((top, bottom))
            if not regions:
                for segment, top, bottom in _word_segments(lines, page_no):
                    doc.segments.append(segment)
                    regions.append((top, bottom))
            outside = [ln for ln in lines if not _inside(ln, regions)]
            first_top = min((r[0] for r in regions), default=None)
            if page_no == 1:
                before = [ln for ln in outside if first_top is None or ln.bottom <= first_top]
                after = [ln for ln in outside if ln not in before]
                _header_block(doc, before, page_no)
                doc.free_text.extend(_blocks(after, page_no))
            else:
                doc.free_text.extend(_blocks(outside, page_no))
    if not doc.segments:
        doc.errors.append("no table header row found")
    return doc


# --------------------------------------------------------------------------- page layout


def _lines(words: list[dict[str, Any]]) -> list[_Line]:
    items = sorted(
        (
            _Word(
                str(w["text"]), float(w["x0"]), float(w["x1"]), float(w["top"]), float(w["bottom"])
            )
            for w in words
        ),
        key=lambda w: (w.top, w.x0),
    )
    lines: list[list[_Word]] = []
    for w in items:
        if lines and abs(w.top - lines[-1][0].top) <= LINE_TOLERANCE:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [_Line(tuple(sorted(ws, key=lambda w: w.x0))) for ws in lines]


def _inside(line: _Line, regions: list[tuple[float, float]]) -> bool:
    mid = (line.top + line.bottom) / 2
    return any(top - 1 <= mid <= bottom + 1 for top, bottom in regions)


def _header_block(doc: RawDocument, lines: list[_Line], page_no: int) -> None:
    rest: list[_Line] = []
    for ln in lines:
        text = norm_text(ln.text)
        if text.upper() in TITLES and doc.title is None:
            doc.title = text
            continue
        pairs = split_header_line(text)
        if pairs:
            for key, value in pairs:
                doc.header.append((key, value, Locator(page=page_no)))
        else:
            rest.append(ln)
    doc.free_text.extend(_blocks(rest, page_no))


def _blocks(lines: list[_Line], page_no: int) -> list[TextBlock]:
    """Consecutive lines without a paragraph-sized gap form one free-text block."""
    blocks: list[list[_Line]] = []
    for ln in sorted(lines, key=lambda x: x.top):
        if blocks and ln.top - blocks[-1][-1].bottom <= 1.2 * max(ln.height, 1.0):
            blocks[-1].append(ln)
        else:
            blocks.append([ln])
    return [
        TextBlock("\n".join(norm_text(x.text) for x in b), Locator(page=page_no)) for b in blocks
    ]


# ------------------------------------------------------------------------- ruled strategy


def _ruled_segments(page: Any, page_no: int) -> list[tuple[Segment, float, float]]:
    out: list[tuple[Segment, float, float]] = []
    for table in page.find_tables():
        rows: list[list[str | None]] = [[_cell(c) for c in row] for row in table.extract()]
        header_at = next(
            (i for i, r in enumerate(rows) if is_table_header([_role(c) for c in r])), None
        )
        if header_at is None:
            continue
        header = rows[header_at]
        columns = tuple(Column(c or "", _role(c)) for c in header)
        segment = Segment(columns=columns, locator=Locator(page=page_no), strategy="ruled")
        for r in rows[header_at + 1 :]:
            if not any(r) or r == header:
                continue
            segment.rows.append(
                RawRow(cells=tuple(r), locator=Locator(page=page_no), text=_row_text(r))
            )
        # The region starts at the header row: ruled rows above it (e.g. a gridded header block
        # touching the table) stay outside and are read as header lines / free text.
        top = float(table.rows[header_at].bbox[1])
        out.append((segment, top, float(table.bbox[3])))
    return out


def _cell(value: str | None) -> str | None:
    if value is None:
        return None
    text = " ".join(part.strip() for part in value.splitlines() if part.strip())
    return text or None


def _role(text: str | None) -> Role | None:
    return column_role(text) if text else None


def _row_text(cells: list[str | None] | tuple[str | None, ...]) -> str:
    return " | ".join(c for c in cells if c)


# ------------------------------------------------------------------------- words strategy


def _header_cells(line: _Line) -> list[tuple[str, float]] | None:
    """Group a line into header cells; None unless it is a table header line."""
    groups: list[list[_Word]] = []
    for w in line.words:
        if groups and w.x0 - groups[-1][-1].x1 <= CELL_GAP:
            groups[-1].append(w)
        else:
            groups.append([w])
    cells: list[tuple[str, float]] = []
    for g in groups:
        text = " ".join(w.text for w in g)
        if column_role(text) is not None:
            cells.append((text, g[0].x0))
        else:
            cells.extend(_split_synonyms(g))
    if not is_table_header([column_role(t) for t, _ in cells]):
        return None
    return cells


def _split_synonyms(words: list[_Word]) -> list[tuple[str, float]]:
    """Split adjacent header names that are closer than CELL_GAP ("Test Item Result")."""
    out: list[tuple[str, float]] = []
    i = 0
    while i < len(words):
        for n in range(min(MAX_SYNONYM_WORDS, len(words) - i), 0, -1):
            text = " ".join(w.text for w in words[i : i + n])
            if text.lower().rstrip(":. ") in COLUMN_SYNONYMS:
                out.append((text, words[i].x0))
                i += n
                break
        else:
            return [(" ".join(w.text for w in words), words[0].x0)]  # not splittable
    return out


def _word_segments(lines: list[_Line], page_no: int) -> list[tuple[Segment, float, float]]:
    out: list[tuple[Segment, float, float]] = []
    i = 0
    while i < len(lines):
        cells = _header_cells(lines[i])
        if cells is None:
            i += 1
            continue
        columns = tuple(Column(t, column_role(t)) for t, _ in cells)
        starts = [x for _, x in cells]
        segment = Segment(columns=columns, locator=Locator(page=page_no), strategy="words")
        top, bottom = lines[i].top, lines[i].bottom
        gaps: list[float] = []
        j = i + 1
        while j < len(lines):
            ln = lines[j]
            if _header_cells(ln) is not None:
                break
            gap = ln.top - bottom
            limit = 2.0 * median(gaps) if gaps else 3.0 * max(ln.height, 1.0)
            if gap > max(limit, 0.8 * ln.height):
                break
            gaps.append(max(gap, 0.0))
            values: list[list[str]] = [[] for _ in starts]
            for w in ln.words:
                col = max(
                    (k for k, s in enumerate(starts) if s <= w.x0 + COLUMN_TOLERANCE), default=0
                )
                values[col].append(w.text)
            row = tuple(" ".join(v) or None for v in values)
            segment.rows.append(
                RawRow(cells=row, locator=Locator(page=page_no), text=_row_text(row))
            )
            bottom = ln.bottom
            j += 1
        out.append((segment, top, bottom))
        i = j
    return out


def _column(starts: list[float], x0: float) -> int:
    """The last column whose header starts at or left of the word (left-aligned cells)."""
    return max((k for k, s in enumerate(starts) if s <= x0 + COLUMN_TOLERANCE), default=0)
