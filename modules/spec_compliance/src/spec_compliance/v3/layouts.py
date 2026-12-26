"""Product cards and side-by-side product grids (extractor 0.2.0).

Catalogues often print one *card* per product: a short line with the product code, then
"Label: value" lines. Several cards may stand side by side, so one printed line carries the
same characteristic for two or three products. Both forms hide which product a value belongs
to from a row-by-row reader. This module gives the extractor a *view* of the document:

* rows of a card for another product are marked excluded;
* a line of a product grid is reduced to the cells of the ordered product's column; a line
  whose cells cannot be assigned to columns is marked *ambiguous*: the extractor reports a
  value found there as NEEDS_REVIEW, never as STATED.

On an OCR text layer, cell splits follow word gaps, not columns, and a misread product code
would exclude the right card. There nothing is narrowed or excluded: every row a card or grid
would drop is marked ambiguous instead, so a value read there is reported for review.

Headings that start with a product code are already handled by section scoping in
``extract._excluded``; tables with product columns by ``extract._value_columns``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace

from spec_compliance.v3.reader import Document, Row

PRODUCT = re.compile(
    r"^(?:Model|Type|Product|Art\.?|Item|Card|Grade)?\s*:?\s*([A-Z]{1,5}-?[A-Z0-9]*\d[A-Z0-9-]*)$"
)


_STANDARD = re.compile(r"(?:ISO|IEC|EN|DIN|ASTM|JIS|GB|UL|SEMI|OHSAS)-?\d")  # "ISO14001"


def _code(text: str) -> str | None:
    m = PRODUCT.match(text.strip())
    return m.group(1) if m and not _STANDARD.match(m.group(1)) else None


def _card_code(row: Row) -> str | None:
    """A short one-cell line naming a product: "HG-320AR" or "HG-320AR  Front glass 3.2"."""
    if row.kind != "text" or len(row.cells) != 1:
        return None
    words = row.cells[0].split()
    if not words or len(words) > 5 or _SENTENCE.search(row.cells[0]):
        return None
    if _VERSION.fullmatch(row.cells[0].strip()):
        return None
    if _POSTCODE.search(row.cells[0]) or len(_CJK_TEXT.findall(row.cells[0])) > 20:
        return None
    return _code(words[0]) or (_code(" ".join(words[:2])) if len(words) > 1 else None)


# "AA-5052 is typically used in:" speaks of a product and is not the title of its card (0.10.0).
_SENTENCE = re.compile(r"\s(?:is|are|has|have|was|were|can|may|will|shall|offers|provides)\s")


# "FTP-305 系列锡膏采用球形度好,粒度均匀": Chinese has no gaps, so a sentence looks like few words.
_CJK_TEXT = re.compile(r"[\u4e00-\u9fff]")
# "V5 (11/24)", "Rev2 (03/2021)": the version of the sheet with its date, not a product (0.12.0).
_VERSION = re.compile(
    r"(?:V|VER|REV)\.?\s?\d{1,2}(?:\.\d+)?\s*\((?:\d{1,2}[/.-]){1,2}\d{2,4}\)", re.I
)
_POSTCODE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}\b")  # "TS22 5FD, UK"


def _squeezed(text: str) -> str:
    return re.sub(r"[\s®™]+", "", text).upper()


def _series_title(doc: Document, product: str) -> int | None:
    """The row "T1200 Series" above everything about our product: its family, not another one.

    Not so with two such titles, or if our product is named before it: then it may be a card."""
    titles = [
        r.index
        for r in doc.rows
        if r.kind == "text" and len(r.cells) == 1 and _SERIES.fullmatch(r.cells[0].strip())
    ]
    named = [r.index for r in doc.rows if _squeezed(product) in _squeezed(r.text)]
    return titles[0] if len(titles) == 1 and named and titles[0] < named[0] else None


_SERIES = re.compile(r"\S+\s*(?:series|系列)", re.I)


def _names_us(row: Row, product: str) -> bool:
    """The title is our product, a part of its name, or its name with more words. Whole words:
    "HG-32" is neither "HG-320" nor "HG-32-A"."""
    ours, title = (" ".join(re.sub("[®™]", " ", x).split()) for x in (product, row.text))
    return any(
        re.search(rf"(?<![\w-]){re.escape(x)}(?![\w-])", y, re.I)
        for x, y in ((ours, title), (title, ours))
    )


# Common names of materials: a plastic with its filler (ISO 1043), a lead-free solder alloy.
_MATERIAL = re.compile(
    r"(?:PA\d{0,3}|PP|PE|PC|PBT|PET|POM|ABS|PPS|PPA|PEEK|PVC|TPU)-?(?:GF|GB|CF|MF|MD|T)\d{1,2}|SAC\d{3}"
)


def _own_other_name(doc: Document, product: str) -> str | None:
    """The one code above all data that names the material or the series of our own sheet:
    "PA66-GF30" under "BADAMID A70 GF30", "NC-998" above "SAC305 solder paste".

    Only if the sheet names our product as a title above the first table too (after the code,
    unless that is a common name of a material), no other code has a card anywhere, and the code
    is no sibling ("HG-330" for "HG-320"): a sheet about HG-330 that
    mentions HG-320 stays excluded."""
    first = next((r.index for r in doc.rows if r.kind == "table"), None)
    codes = {c for r in doc.rows if (c := _card_code(r)) and not _names_us(r, product)}
    if first is None or len(codes) != 1:
        return None
    code = codes.pop()
    above = [r for r in doc.rows if r.index < first and len(r.text.split()) <= 8]
    titled = [r.index for r in above if _squeezed(product) in _squeezed(r.text)]
    cards = [r.index for r in above if _card_code(r) == code]
    if not titled or not cards:
        return None
    if titled[0] < cards[0] and not _MATERIAL.fullmatch(code):
        return None  # our own sheet may end there and the one of the other product begin
    ours, theirs = _CODE.match(product.upper()), _CODE.match(code)
    return None if ours and theirs and ours[1] == theirs[1] else code


def _sibling_columns(doc: Document, product: str) -> set[int]:
    """Rows with a value in the column of another product, below a row that names both.

    Only names with a space ("POE - T12F"): the others are found as codes."""
    out: set[int] = set()
    if " " not in product.strip():
        return out
    ours, first = _squeezed(product), product.split()[0].upper()
    table: int | None = None
    others: list[int] = []
    for row in doc.rows:
        if row.kind != "table" or row.table != table:
            table, others = (row.table if row.kind == "table" else None), []
        cells = [_squeezed(c) for c in row.cells]
        if ours in cells:
            others = [i for i, c in enumerate(cells) if c != ours and c.startswith(first)]
        elif any(i < len(cells) and cells[i] for i in others):
            out.add(row.index)
    return out


def product_view(doc: Document, product: str | None) -> tuple[Document, set[int], set[int]]:
    """The document as seen for ``product``: grid rows narrowed, other cards excluded.

    Returns (view, excluded row indexes, ambiguous row indexes)."""
    if not product:
        return doc, set(), set()
    rows: list[Row] = []
    excluded: set[int] = set()
    ambiguous: set[int] = set()
    card: str | None = None
    grid: list[str] | None = None
    family = _series_title(doc, product)
    other_name = _own_other_name(doc, product)
    for row in doc.rows:
        if row.kind == "heading":
            card = None
            grid = None
            rows.append(row)
            continue
        codes = [_code(c) for c in row.cells]
        if len(row.cells) >= 2 and all(codes):
            grid = [c for c in codes if c]
            card = None
            rows.append(row)
            continue
        code = _card_code(row)
        if code is not None and row.index != family:
            mine = code == other_name or _names_us(row, product)
            card = product if mine else code
            grid = None
            rows.append(row)
            continue
        if grid is not None:
            if product not in grid or row.is_header:
                excluded.add(row.index)
                rows.append(row)
                continue
            col, n = grid.index(product), len(grid)
            if len(row.cells) % n == 0:
                k = len(row.cells) // n
                cells = row.cells[col * k : (col + 1) * k]
                rows.append(replace(row, cells=cells, kind="text", header=None))
            else:
                ambiguous.add(row.index)
                rows.append(row)
            continue
        if card is not None and card != product:
            excluded.add(row.index)
        rows.append(row)
    if doc.ocr_layer:
        narrowed = {r.index for r, o in zip(rows, doc.rows, strict=True) if r is not o}
        flagged = ambiguous | excluded | narrowed
        if any(_names_siblings(r, product) for r in doc.rows):
            # A misread card title or table column no longer says whose value a line holds.
            # With other products in the document, no text line of a scan is certain.
            flagged |= {r.index for r in doc.rows if r.kind == "text"}
        return doc, set(), flagged
    view = replace(doc, rows=rows)
    excluded |= _other_entries(doc, product) | _sibling_columns(doc, product)
    return view, excluded, ambiguous


def _other_entries(doc: Document, product: str) -> set[int]:
    """Rows of other entries in a catalogue whose products have names, not codes (0.6.0).

    There every entry repeats the same subheading: "<name> / Description / Specification". The
    entry of the ordered product ends at the title above the next first subheading. Sentences
    without a number stay visible: one of them may be a remark on all products."""
    # A drawn line ("______") is a heading for the reader, but no title of anything (0.12.0).
    heads = [r for r in doc.rows if r.kind == "heading" and re.search(r"[^\W_]", r.text)]
    want = " ".join(product.split()).lower()
    if _CODE.fullmatch(product.strip().upper()):
        return set()
    mine = [i for i, r in enumerate(heads) if r.text.lower() == want]
    if len(mine) != 1 or mine[0] + 1 >= len(heads):
        return set()
    at = mine[0]
    first = heads[at + 1].text.lower()
    again = [i for i in range(len(heads)) if heads[i].text.lower() == first and i != at + 1]
    if not again:
        return set()
    later = [i for i in again if i > at + 1]
    end = heads[later[0] - 1].index if later else len(doc.rows)
    begin = heads[at].index
    return {
        r.index
        for r in doc.rows
        if not begin <= r.index < end
        and (r.kind != "text" or len(r.cells) > 1 or re.search(r"\d", r.text))
    }


def _names_siblings(row: Row, product: str) -> bool:
    """The title of another product's card, or a line listing several products (a header)."""
    code = _card_code(row)
    if code is not None:
        return other_product([code], product) is not None
    prefix = _CODE.match(product.upper())
    if prefix is None:
        return False
    found = {m[0] for m in _CODE.finditer(row.text.upper()) if m[1] == prefix[1]}
    return len(found) > 1


_CODE = re.compile(r"\b([A-Z]{1,5})-?\d[A-Z0-9]*(?:[-/][A-Z0-9]+)*")


def other_product(section: Sequence[str], target: str | None) -> str | None:
    """A sibling product code named by the heading path instead of the target product.

    Siblings share the letter prefix of the target ("SG-211AR" for "SG-221AR"). The innermost
    heading that names a sibling or the target decides, so a series title above the target's
    own card does no harm. Standards such as "IEC 62790" have another prefix and are ignored.
    """
    if not target:
        return None
    want = unicodedata.normalize("NFKC", target).upper()
    prefix = _CODE.match(want)
    if prefix is None:
        return None
    for heading in reversed(section):
        text = unicodedata.normalize("NFKC", heading).upper()
        if want in text:
            return None
        for m in _CODE.finditer(text):
            if m.group(1) == prefix.group(1):
                return m.group(0)
    return None
