"""Read a digital PDF, an OCR-text-layer PDF or an XLSX file into rows in reading order.

A row is a table row (ruled cells from pdfplumber, or spreadsheet cells), a text line (split
into cells at wide gaps) or a heading. Every row keeps its page or cell range and the heading
path above it, so any value found in it can be cited by page, section and quoted text.

Headings come from font size and weight in digital files. An OCR text layer has no reliable
fonts, so there numbered or labelled heading patterns are used instead. A PDF without any text
layer yields no rows and ``text_layer=False``: the extractor then reports NEEDS_REVIEW and never
guesses (ADR-032 option 1: this module calls no OCR engine).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pdfplumber
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

HEADING_SIZES = ((14.0, 1), (11.0, 2), (9.6, 3))
_GAP = 14.0  # points between words that separate two cells of a text line
_HEADING_PATTERN = re.compile(
    r"^(?:(?:Section|Part|Annex|Appendix|Chapter|Schedule)\s+[A-Z0-9]{1,3}\b"
    r"|[A-Z]?\d{1,2}(?:\.\d{1,3}){0,2}\s+[A-Z][A-Za-z ,/&()-]{2,60}$"
    r"|Table\s+[A-Z0-9][A-Z0-9.]*\s+-\s)"
)


@dataclass(slots=True)
class Row:
    index: int
    cells: list[str]
    kind: str  # "table" | "text" | "heading"
    page: int | None = None
    ref: str | None = None  # XLSX range, e.g. "Spec!A12:E12"
    table: int | None = None
    header: list[str] | None = None
    is_header: bool = False
    section: tuple[str, ...] = ()
    caption: str | None = None
    level: int = 0

    @property
    def text(self) -> str:
        return " ".join(c for c in self.cells if c)

    def where(self) -> dict[str, Any]:
        return {"cells": [self.ref]} if self.ref else {"pages": [self.page]}


@dataclass(slots=True)
class Document:
    path: str
    format: str  # "pdf" | "xlsx"
    rows: list[Row] = field(default_factory=list)
    pages: int = 0
    text_layer: bool = True
    ocr_layer: bool = False
    errors: list[str] = field(default_factory=list)


_TICKS = str.maketrans({"☒": "■", "☑": "■", "☐": "□"})  # Word checkbox glyphs
# "x 10¹⁵": NFKC would fold the exponent into "1015" (0.6.0).
_EXPONENT = re.compile(r"([x×*·]\s*10)([⁺⁻]?[⁰¹²³⁴-⁹]+)", re.I)  # noqa: RUF001
_SPLIT_MICRO = re.compile(r"(?<![^\W\d_])μ m(?!\w)")


def clean(text: object) -> str:
    raw = _EXPONENT.sub(r"\1^\2", str(text or ""))
    out = " ".join(unicodedata.normalize("NFKC", raw).translate(_TICKS).split())
    return _SPLIT_MICRO.sub("μm", out)


def _level_for(size: float) -> int:
    for limit, level in HEADING_SIZES:
        if size >= limit:
            return level
    return 0


def _pattern_level(text: str) -> int:
    if not _HEADING_PATTERN.match(text) or len(text) > 80:
        return 0
    if text.startswith("Table "):
        return 0  # a caption, handled separately
    m = re.match(r"^[A-Z]?(\d{1,2}(?:\.\d{1,3}){0,2})\s", text)
    if m:
        return 2 + m.group(1).count(".")
    return 2


def _assign_sections(doc: Document) -> None:
    path: list[tuple[int, str]] = []
    caption: str | None = None
    header: list[str] | None = None
    last_table: int | None = None
    for row in doc.rows:
        if row.kind == "heading":
            while path and path[-1][0] >= row.level:
                path.pop()
            path.append((row.level, row.text))
            m = re.match(r"^(Table\s+[A-Z0-9][A-Z0-9.]*)", row.text)
            caption = m.group(1) if m else None
        elif row.kind == "text":
            m = re.match(
                r"^(Table\s+[A-Z0-9][A-Z0-9.]*?)\.?(?:\s+[-–:]|\s*\(continued\)|$)",  # noqa: RUF001
                row.text,
            )
            if m:
                caption = m.group(1)
        row.section = tuple(t for _, t in path)
        if row.kind == "table":
            if row.table != last_table:
                # A table continued on the next page without its header keeps the last header
                # when the column count matches (page-spanning tables).
                cont = header is not None and not row.is_header and len(header) == len(row.cells)
                header = header if cont else None
                last_table = row.table
            if row.is_header:
                header = row.cells
            row.header = header
            row.caption = caption


def read_pdf(path: Path) -> Document:
    doc = Document(str(path), "pdf")
    rows: list[tuple[int, float, Row]] = []
    any_words = False
    table_no = 0
    with pdfplumber.open(path) as pdf:
        doc.pages = len(pdf.pages)
        for pno, page in enumerate(pdf.pages, start=1):
            _mark_exponents(page)
            words = page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False)
            words = [w for w in words if w["text"]]
            if words:
                any_words = True
            if words and (
                all("GlyphLess" in w["fontname"] for w in words)
                or (_page_image(page) and not _printed_text(path, pno, page))
            ):
                doc.ocr_layer = True  # text over a page-sized scan image: an OCR text layer
            boxes = []
            for t in page.find_tables() if not doc.ocr_layer else []:
                table_no += 1
                boxes.append(t.bbox)
                data = _with_open_cells(t, words)
                weights = [_row_bold(page, r.bbox) for r in t.rows]
                all_bold = len(weights) >= 4 and sum(weights) > len(weights) / 2
                for k, (cells, prow) in enumerate(zip(data, t.rows, strict=False)):
                    texts = [clean(c) for c in cells]
                    if not any(texts):
                        continue
                    # In a table set in bold throughout, weight does not tell a header (0.6.0).
                    bold = weights[k] and not (all_bold and _holds_value(texts))
                    row = Row(0, texts, "table", page=pno, table=table_no, is_header=bold)
                    rows.append((pno, float(prow.bbox[1]) + k * 1e-3, row))
            free = [
                w for w in words if w.get("upright", True) and not any(_inside(w, b) for b in boxes)
            ]
            for top, text in _vertical_runs(page):
                rows.append((pno, top, Row(0, [text], "text", page=pno)))
            for top, line in _lines(free):
                text = clean(" ".join(w["text"] for w in line))
                if not text:
                    continue
                bold = all("Bold" in w["fontname"] for w in line)
                size = max(float(w["size"]) for w in line)
                level = _level_for(size) if bold and not doc.ocr_layer else 0
                if doc.ocr_layer:
                    level = _pattern_level(text)
                if level:
                    rows.append((pno, top, Row(0, [text], "heading", page=pno, level=level)))
                else:
                    line_cells = _split_cells(line)
                    rows.append((pno, top, Row(0, line_cells, "text", page=pno)))
    doc.text_layer = any_words
    rows.sort(key=lambda r: (r[0], r[1]))
    doc.rows = _merge_paragraphs([r for _, _, r in rows])
    if doc.ocr_layer:
        doc.rows = _merge_ocr_records(doc.rows)
    for i, r in enumerate(doc.rows):
        r.index = i
    _assign_sections(doc)
    return doc


def _mark_exponents(page: Any) -> None:
    """Write a raised exponent as "10^15": the plain text of the page would read "1015" (0.6.0).

    Only after "x 10", with two smaller digits set higher: a footnote mark looks different."""
    chars = page.chars
    for i in range(2, len(chars) - 2):
        zero = chars[i]
        if zero["text"] != "0" or chars[i - 1]["text"] != "1":
            continue
        before = "".join(c["text"] for c in chars[max(0, i - 5) : i - 1]).rstrip()
        if not before.endswith(("x", "X", "×", "*", "·")):  # noqa: RUF001
            continue
        raised = []
        for c in chars[i + 1 : i + 6]:
            if c["text"].isspace():
                continue
            higher = c["bottom"] < zero["bottom"] - 0.15 * zero["size"]
            if not (c["text"].isdigit() and c["size"] < 0.85 * zero["size"] and higher):
                break
            raised.append(c)
        if len(raised) == 2:
            zero["text"] = "0^" + "".join(c["text"] for c in raised)
            for c in raised:
                c["text"] = ""


_OCR_FONT = re.compile(r"(?:[A-Z]{6}\+)?Fd\d|.*GlyphLess")  # fonts that OCR software builds
_SUBSET_FONT = re.compile(r"[A-Z]{6}\+")


def _printed_text(path: Path, pno: int, page: Any) -> bool:
    """The page has a picture as its background and real text on top of it (0.6.0).

    An OCR layer is invisible, lies under the scan, or uses only fonts that are not embedded. If any
    of this holds, or cannot be found out, the page stays a scan."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    # One embedded font is enough, also if it only holds the spaces: Word leaves Arial and Times out
    # of the file (0.13.0).
    fonts = {c["fontname"] for c in page.chars}
    if not any(_SUBSET_FONT.match(x) for x in fonts) or any(_OCR_FONT.match(x) for x in fonts):
        return False
    area = 0.9 * float(page.width * page.height)
    pdf = pdfium.PdfDocument(path)
    try:
        sheet = pdf[pno - 1]
        text_page = sheet.get_textpage()
        seen_text = False
        for obj in sheet.get_objects(max_depth=5):
            if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
                left, bottom, right, top = obj.get_bounds()
                if seen_text and (right - left) * (top - bottom) >= area:
                    return False  # the picture covers text
            elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
                if raw.FPDFTextObj_GetTextRenderMode(obj.raw) not in (0, 1, 2):
                    return False
                size = raw.FPDFTextObj_GetText(obj.raw, text_page.raw, None, 0)
                buffer = (raw.FPDF_WCHAR * size)()
                raw.FPDFTextObj_GetText(obj.raw, text_page.raw, buffer, size)
                seen_text |= bool("".join(map(chr, buffer)).strip("\0 \r\n\t"))
        return seen_text
    except pdfium.PdfiumError:
        return False
    finally:
        pdf.close()


def _with_open_cells(table: Any, words: list[dict[str, Any]]) -> list[list[str | None]]:
    """The cells of a table, with the text that stands in a row but in no ruled cell (0.6.0).

    A table without outer lines loses its first and last columns: names and values. Each piece of
    text goes to the column it stands in; one across several columns to the first of them."""
    data: list[list[str | None]] = [list(r) for r in table.extract()]
    x0, _, x1, _ = table.bbox
    # A cell merged over several rows owns its text, whichever row the text stands beside.
    free = [
        w for w in words if w.get("upright", True) and not any(_within(w, c) for c in table.cells)
    ]
    columns: list[tuple[float, float] | None] = []
    for i in range(max((len(r.cells) for r in table.rows), default=0)):
        known = [r.cells[i] for r in table.rows if i < len(r.cells) and r.cells[i]]
        # The narrowest cell: a merged one covers its neighbours too.
        spans = sorted(((c[0], c[2]) for c in known), key=lambda s: s[1] - s[0])
        columns.append(spans[0] if spans else None)
    for cells, row in zip(data, table.rows, strict=True):
        ruled = [c for c in row.cells if c]
        if not ruled:
            continue
        top, bottom = min(c[1] for c in ruled), max(c[3] for c in ruled)
        band = (x0, top, x1, bottom)
        loose = [w for w in free if _within(w, band)]
        runs: list[list[dict[str, Any]]] = []
        for w in sorted(loose, key=lambda w: (round(w["top"]), w["x0"])):
            last = runs[-1][-1] if runs else None
            if last and abs(last["top"] - w["top"]) <= 2.5 and w["x0"] - last["x1"] <= _GAP:
                runs[-1].append(w)
            else:
                runs.append([w])
        for run in runs:
            left, right = run[0]["x0"], run[-1]["x1"]
            text = " ".join(w["text"] for w in run)
            for i, span in enumerate(columns):
                open_cell = span and i < len(cells) and row.cells[i] is None
                if open_cell and span and min(right, span[1]) > max(left, span[0]):
                    cells[i] = f"{cells[i]} {text}" if cells[i] else text
                    break
            else:
                if left >= max(c[2] for c in ruled):
                    cells.append(text)  # right of the last line of the table
    width = max((len(r) for r in data), default=0)
    return [r + [None] * (width - len(r)) for r in data]


def _within(w: dict[str, Any], box: tuple[float, float, float, float]) -> bool:
    cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
    return bool(box[0] <= cx <= box[2] and box[1] <= cy <= box[3])


_LIMIT_CELL = re.compile(r"^(?:[≥≤<>±]|(?:MD|TD|min|max|up to)\b\.?)?\s*\d[\d.,]*(?!\w)", re.I)


def _holds_value(cells: list[str]) -> bool:
    return any(_LIMIT_CELL.match(c) for c in cells[1:]) or any("≥" in c or "≤" in c for c in cells)


_NEW_PARA = re.compile(
    r"^(?:[A-Z]?\d+(?:\.\d+)+\s|\d+\s+[A-Z]|Note\s+\d+|Table\s+[A-Z0-9]|Clause\s"
    r"|[A-Z][\w ]{0,40}\.{4,}"
    r"|SYNTHETIC DOCUMENT|[■□]|Page\s\d)"
)


def _merge_paragraphs(rows: list[Row]) -> list[Row]:
    """Join a wrapped paragraph line to the line above it (same page, single-cell text)."""
    out: list[Row] = []
    for row in rows:
        prev = out[-1] if out else None
        if (
            prev is not None
            and row.kind == "text"
            and prev.kind == "text"
            and len(row.cells) == 1
            and len(prev.cells) == 1
            and row.page == prev.page
            and len(prev.cells[0]) >= 70
            and not prev.cells[0].rstrip().endswith((".", ":"))
            and "...." not in row.cells[0]
            and not _NEW_PARA.match(row.cells[0])
        ):
            prev.cells[0] = f"{prev.cells[0]} {row.cells[0]}"
            continue
        out.append(row)
    return out


_RECORD_NO = re.compile(r"^[|\[_ ]*[A-Z]?\d{1,2}(?:\.\d{1,3}){0,2}[|\] ]*$")
_LATIN = re.compile(r"[A-Za-z]")


def _merge_ocr_records(rows: list[Row]) -> list[Row]:
    """OCR of a bilingual table row: line 1 holds the item number, the (often garbled)
    Chinese label and the values, line 2 the English label. Prefix the English label to the
    label cell of line 1 so the record reads as one row. Only applied to OCR text layers."""
    out: list[Row] = []
    lead: Row | None = None
    taken = 0
    for row in rows:
        first = row.cells[0] if row.cells else ""
        if row.kind == "text" and len(row.cells) >= 3 and _RECORD_NO.match(first):
            out.append(row)
            lead, taken = row, 0
            continue
        if (
            lead is not None
            and taken < 2
            and row.kind == "text"
            and row.page == lead.page
            and not _RECORD_NO.match(first)
            and not _NEW_PARA.match(first)
            and len(row.cells) <= 3
        ):
            label = max(row.cells[:2], key=lambda c: len(_LATIN.findall(c)))
            label = label.strip(" |[]_«»")
            if len(_LATIN.findall(label)) >= 3:
                lead.cells[1] = f"{label} {lead.cells[1]}"
                taken += 1
                continue
        lead = None if row.kind != "text" or len(row.cells) >= 3 else lead
        out.append(row)
    return out


def _page_image(page: Any) -> bool:
    area = float(page.width * page.height)
    return any(
        (float(i["x1"]) - float(i["x0"])) * (float(i["bottom"]) - float(i["top"])) >= 0.9 * area
        for i in page.images
    )


def _vertical_runs(page: Any) -> list[tuple[float, str]]:
    """Text rotated by 90 degrees (drawing dimensions): one run per column, read bottom-up."""
    cols: dict[int, list[dict[str, Any]]] = {}
    for ch in page.chars:
        if not ch.get("upright", True):
            cols.setdefault(round(ch["x0"] / 3), []).append(ch)
    out = []
    for chars in cols.values():
        chars.sort(key=lambda c: -c["top"])
        text = clean("".join(c["text"] for c in chars))
        if text:
            out.append((min(c["top"] for c in chars), text))
    return out


def _row_bold(page: Any, bbox: tuple[float, float, float, float]) -> bool:
    # CJK glyphs come from a font without a bold face: judge weight on Latin glyphs only.
    # A drawn table may reach beyond the page; only its part on the page has text (CA-117).
    inside = page.within_bbox(bbox, strict=False).chars
    chars = [c for c in inside if c["text"].strip() and ord(c["text"][0]) < 0x2E80]
    return bool(chars) and all("Bold" in c["fontname"] for c in chars)


def _inside(w: dict[str, Any], box: tuple[float, float, float, float]) -> bool:
    x0, top, x1, bottom = box
    cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
    return bool(x0 - 1 <= cx <= x1 + 1 and top - 1 <= cy <= bottom + 1)


def _lines(words: list[dict[str, Any]]) -> list[tuple[float, list[dict[str, Any]]]]:
    out: list[tuple[float, list[dict[str, Any]]]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if out and abs(out[-1][0] - w["top"]) <= 2.5:
            out[-1][1].append(w)
        else:
            out.append((float(w["top"]), [w]))
    for _, line in out:
        line.sort(key=lambda w: w["x0"])
    return out


def _split_cells(line: list[dict[str, Any]]) -> list[str]:
    cells: list[list[str]] = [[]]
    prev = None
    for w in line:
        if prev is not None and w["x0"] - prev["x1"] > _GAP:
            cells.append([])
        cells[-1].append(w["text"])
        prev = w
    return [clean(" ".join(c)) for c in cells if c]


def read_xlsx(path: Path) -> Document:
    doc = Document(str(path), "xlsx")
    wb = load_workbook(path, read_only=False, data_only=True)
    ws = wb.active
    assert ws is not None
    table_no = 0
    in_table = False
    for r in range(1, ws.max_row + 1):
        cells = [clean(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)]
        while cells and not cells[-1]:
            cells.pop()
        if not any(cells):
            in_table = False
            continue
        first = ws.cell(r, 1)
        bold = bool(first.font and first.font.bold)
        ref = f"{ws.title}!A{r}:{get_column_letter(max(len(cells), 1))}{r}"
        if len(cells) == 1 and bold and first.font.size and first.font.size >= 11:
            level = 1 if first.font.size >= 13 else 2
            doc.rows.append(Row(0, cells, "heading", ref=ref, level=level))
            in_table = False
        elif len(cells) >= 2:
            if not in_table:
                table_no += 1
                in_table = True
            row_bold = all(
                (ws.cell(r, c).font and ws.cell(r, c).font.bold) or not cells[c - 1]
                for c in range(1, len(cells) + 1)
            )
            doc.rows.append(Row(0, cells, "table", ref=ref, table=table_no, is_header=row_bold))
        else:
            in_table = False
            doc.rows.append(Row(0, cells, "text", ref=ref))
    for i, row in enumerate(doc.rows):
        row.index = i
    _assign_sections(doc)
    return doc


def read_docx(path: Path) -> Document:
    """Word body in order: headings from built-in heading styles (``Heading n``, ``Title``),
    paragraphs as text rows (``P<n>``), tables row by row (``T<t>.R<r>``; merged cells read
    once). Header rows: every run bold."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path), "docx")
    d = docx.Document(str(path))
    p_no = t_no = 0
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p_no += 1
            para = Paragraph(child, d)
            text = clean(para.text)
            if not text:
                continue
            style = para.style.name if para.style is not None else ""
            m = re.match(r"Heading (\d)", style)
            level = int(m.group(1)) if m else (1 if style == "Title" else 0)
            ref = f"P{p_no}"
            if level:
                doc.rows.append(Row(0, [text], "heading", ref=ref, level=min(level, 3)))
            else:
                doc.rows.append(Row(0, [text], "text", ref=ref))
        elif tag == "tbl":
            t_no += 1
            table = Table(child, d)
            for r_no, row in enumerate(table.rows, start=1):
                seen: set[int] = set()
                cells: list[str] = []
                bold = True
                for c in row.cells:
                    if id(c._tc) in seen:
                        continue
                    seen.add(id(c._tc))
                    cells.append(clean(c.text))
                    runs = [run for p in c.paragraphs for run in p.runs if run.text.strip()]
                    bold = bold and all(run.bold for run in runs)
                while cells and not cells[-1]:
                    cells.pop()
                if not any(cells):
                    continue
                doc.rows.append(
                    Row(0, cells, "table", ref=f"T{t_no}.R{r_no}", table=t_no, is_header=bold)
                )
    for i, row in enumerate(doc.rows):
        row.index = i
    _assign_sections(doc)
    return doc


_VALUE_CELL = re.compile(r"[≥≤<>±]|\d")
_CODE_CELL = re.compile(r"[A-Z][A-Za-z0-9]*(?:[-/][A-Za-z0-9]+)*")  # product codes: SG-111AR


_LOT_CELL = re.compile(r"^(?:lot|batch)\b", re.I)  # "Lot L2611-01": a lot column header


def _value_like(cell: str) -> bool:
    return (
        bool(_VALUE_CELL.search(cell))
        and not _CODE_CELL.fullmatch(cell)
        and not _LOT_CELL.match(cell)
    )


CSV_ENCODINGS = ("utf-8-sig", "cp950")


def read_csv(path: Path) -> Document:
    """CSV: tried as UTF-8 (with or without BOM), then cp950 / Big5 (Taiwanese Excel exports).
    Single-cell records are text (headings by numbering pattern, as on an OCR layer);
    multi-cell records are table rows, an empty record ends a table; the first row of a table
    is its header unless a cell looks like a value. Locator ``R<n>`` = n-th record."""
    import csv
    import io

    raw = path.read_bytes()
    text = None
    for enc in CSV_ENCODINGS:
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    doc = Document(str(path), "csv")
    if text is None:
        doc.text_layer = False
        doc.errors.append("undecodable CSV (tried UTF-8 and cp950)")
        return doc
    table_no = 0
    first = True
    for n, rec in enumerate(csv.reader(io.StringIO(text)), start=1):
        cells = [clean(c) for c in rec]
        while cells and not cells[-1]:
            cells.pop()
        if not any(cells):
            first = True
            continue
        ref = f"R{n}"
        if len(cells) == 1:
            level = _pattern_level(cells[0]) or _short_title(cells[0])
            doc.rows.append(Row(0, cells, "heading" if level else "text", ref=ref, level=level))
            first = True
            continue
        if first:
            table_no += 1
        # "Item | Tensile strength | Rp0.2": the corner cell says that this row holds labels.
        corner = cells[0].lower() in ("item", "items", "property", "characteristic", "parameter")
        header = first and (corner or not any(_value_like(c) for c in cells[1:] if c))
        doc.rows.append(Row(0, cells, "table", ref=ref, table=table_no, is_header=header))
        first = False
    for i, row in enumerate(doc.rows):
        row.index = i
    _assign_sections(doc)
    return doc


def _short_title(text: str) -> int:
    """CSV has no styling: a short single-cell line that starts with a capital letter and is
    not a sentence reads as a heading (product code, section name)."""
    if (
        len(text) <= 60
        and not re.search(r"\.{4,}", text)  # "Label ........ value" is content
        and text[0].isalpha()
        and text[0].isupper()
        and not text.endswith((".", ":"))
    ):
        return 2
    return 0


def read_document(path: Path | str) -> Document:
    p = Path(path)
    try:
        if p.suffix.lower() == ".xlsx":
            return read_xlsx(p)
        if p.suffix.lower() == ".docx":
            return read_docx(p)
        if p.suffix.lower() == ".csv":
            return read_csv(p)
        if p.suffix.lower() == ".pdf":
            return read_pdf(p)
    except Exception as exc:  # unreadable file: report, never raise into the benchmark
        doc = Document(str(p), p.suffix.lower().lstrip("."), text_layer=False)
        doc.errors.append(f"{type(exc).__name__}: {exc}")
        return doc
    doc = Document(str(p), p.suffix.lower().lstrip("."), text_layer=False)
    doc.errors.append(f"unsupported file type {p.suffix!r}")
    return doc
