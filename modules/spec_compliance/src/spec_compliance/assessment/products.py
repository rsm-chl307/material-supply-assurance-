"""Hide table columns of other products before extraction.

A supplier table may print a sibling product next to the target ("Typical value | EF-211P").
The extractor prefers a limit over a typical value and would take the sibling's limit. When a
header names a sibling but no column names the target, the sibling's columns are removed from a
copy of the document. Tables that name the target are left to the extractor, which already
selects the target's column.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from spec_compliance.assessment.plausibility import other_product
from spec_compliance.v3.extract import Extraction, Extractor, Query
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import load_register, skeleton


def _foreign_columns(header: list[str], target: str) -> set[int]:
    if any(skeleton(target) in skeleton(cell) for cell in header):
        return set()
    return {i for i, cell in enumerate(header) if other_product([cell], target)}


def own_columns(doc: Document, target: str | None) -> Document:
    """The document without sibling-product columns; the same object if there are none."""
    if not target:
        return doc
    rows: list[Row] = []
    changed = False
    for row in doc.rows:
        drop = _foreign_columns(row.header, target) if row.kind == "table" and row.header else set()
        if not drop or row.header is None or len(row.cells) != len(row.header):
            rows.append(row)
            continue
        changed = True

        def keep(cells: list[str], drop: set[int] = drop) -> list[str]:
            return [c for i, c in enumerate(cells) if i not in drop]

        rows.append(replace(row, cells=keep(row.cells), header=keep(row.header)))
    return replace(doc, rows=rows) if changed else doc


def extract_own(doc: Document, register: Path, query: Query) -> list[Extraction]:
    """Extraction as the assessment uses it: for the target product's columns only."""
    view = own_columns(doc, query.target_product)
    return list(Extractor(load_register(register)).extract(view, query))
