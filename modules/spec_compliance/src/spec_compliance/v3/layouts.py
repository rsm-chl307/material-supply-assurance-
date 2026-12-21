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
from dataclasses import replace

from spec_compliance.v3.reader import Document, Row

PRODUCT = re.compile(
    r"^(?:Model|Type|Product|Art\.?|Item)?\s*:?\s*([A-Z]{1,5}-?[A-Z0-9]*\d[A-Z0-9-]*)$"
)


def _code(text: str) -> str | None:
    m = PRODUCT.match(text.strip())
    return m.group(1) if m else None


def _card_code(row: Row) -> str | None:
    """A short one-cell line naming a product: "HG-320AR" or "HG-320AR  Front glass 3.2"."""
    if row.kind != "text" or len(row.cells) != 1:
        return None
    words = row.cells[0].split()
    if not words or len(words) > 5:
        return None
    return _code(words[0]) or (_code(" ".join(words[:2])) if len(words) > 1 else None)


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
        if code is not None:
            card = code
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
        return doc, set(), ambiguous | excluded | narrowed
    view = replace(doc, rows=rows)
    return view, excluded, ambiguous
