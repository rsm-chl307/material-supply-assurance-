"""Section paths, anchors and reference chains for v3.2 truth (ADR-032 items 2 and 3).

Runs after rendering, over the IR in document order. For every fact it records where the value
sits (``locations``: heading path plus an anchor such as clause ``1.4.2``, ``Note 2`` or a table
row) and every other location involved (``references``):

* ``POINTER``: text that sends the reader to the value ("see clause 1.4.2", "see Note 2",
  "shall comply with Table A.3 of Annex A");
* ``SUPERSEDED``: a stale value that a later section replaces (annex override);
* ``CONTEXT``: a row that carries the value's conditions elsewhere (split method table);
* ``COMPETING``: another number for the same characteristic that never counts for this product,
  lot or contract (holdout5: sister type, enquiry, lot history, void test).

References carry their own pages (PDF) or cells (XLSX) from the renderer. Nothing here changes
the rendered document. Cross-document links stay at document level (``amends``, ``delegated_to``).
"""

from __future__ import annotations

import re
from typing import Any

from synthetic_data.spec_v3.ir import AMENDED_REQUIREMENT, NOT_STATED, Block, Doc

_CLAUSE = re.compile(r"^(?:Clause\s+)?((?:[A-Z]\.)?\d+(?:\.\d+)+|[A-Z]\.\d+)\b")
_NOTE = re.compile(r"^(Note\s+\d+)\b")
_TABLE = re.compile(r"^(Table\s+[A-Z0-9][A-Z0-9.]*)")
_POINTS = re.compile(r"see clause (\S+?)\.?$|see (Note \d+)|(Table [A-Z0-9.]+?) of")


def points_to(text: str) -> str | None:
    """The label a pointer sends the reader to: a clause number, ``Note n`` or ``Table X``."""
    m = _POINTS.search(text)
    return next((g for g in m.groups() if g), None) if m else None


def _anchor(b: Block, row: int, caption: str | None) -> dict[str, Any]:
    if b.kind in ("table", "table_chart") and row >= 0:
        first = next((c.strip() for c in b.rows[row] if c.strip()), "")
        return {"kind": "table_row", "table": caption, "row": first[:40]}
    if b.kind == "checklist":
        return {"kind": "checklist"}
    text = b.text.strip()
    if m := _NOTE.match(text):
        return {"kind": "note", "label": m.group(1)}
    if m := _CLAUSE.match(text):
        return {"kind": "clause", "label": m.group(1)}
    return {"kind": "paragraph"}


def _snippet(b: Block, row: int) -> str:
    if row >= 0:
        cells = b.rows[row]
        hit = next((c for c in cells if re.search(r"\bsee\b|\bNote\b|Annex|Table", c)), "")
        # Otherwise the requirement (or test method) cell, the second column of these tables.
        return (hit or (cells[1] if len(cells) > 1 else cells[0]))[:80]
    return b.text[:80]


def annotate(doc: Doc) -> None:
    """Fill ``Fact.locations`` and ``Fact.references`` for a rendered document."""

    path: list[tuple[int, str]] = []
    caption: str | None = None
    seen_loc: dict[str, list[tuple[Any, ...]]] = {}

    def place(fid: str, b: Block, row: int) -> None:
        f = doc.facts.get(fid)
        if f is None or f.status == NOT_STATED:
            return
        anchor = _anchor(b, row, caption)
        entry: dict[str, Any] = {"section": [t for _, t in path], "anchor": anchor}
        key = (tuple(entry["section"]), tuple(sorted(anchor.items(), key=str)))
        if key not in seen_loc.setdefault(fid, []):
            seen_loc[fid].append(key)
            f.locations.append(entry)

    def point(role: str, fid: str, b: Block, row: int) -> None:
        f = doc.facts.get(fid)
        if f is None:
            return
        where = sorted(doc.block_locs.get((id(b), row), set()), key=str)
        ref: dict[str, Any] = {
            "role": role,
            "section": [t for _, t in path],
            "anchor": _anchor(b, row, caption),
            "text": _snippet(b, row),
        }
        ref["pages" if doc.fmt == "pdf" else "cells"] = where
        if role == "POINTER":
            ref["points_to"] = points_to(ref["text"])
        f.references.append(ref)

    def walk(blocks: list[Block]) -> None:
        nonlocal caption
        for b in blocks:
            if b.kind == "heading":
                while path and path[-1][0] >= b.level:
                    path.pop()
                path.append((b.level, b.text.strip()))
                m = _TABLE.match(b.text.strip())
                caption = m.group(1) if m else None
            elif b.kind == "para" and (m := _TABLE.match(b.text.strip())) and not b.facts:
                caption = m.group(1)
            for fid in b.facts:
                place(fid, b, -1)
            for row, fids in sorted(b.row_facts.items()):
                for fid in fids:
                    place(fid, b, row)
            for role, fid in b.refs:
                point(role, fid, b, -1)
            for row, refs in sorted(b.row_refs.items()):
                for role, fid in refs:
                    point(role, fid, b, row)
            if b.children:
                walk(b.children)

    walk(doc.blocks)
    if doc.amends:
        # The superseded value lives in another document; record the link, not a page.
        for f in doc.facts.values():
            if f.authority == AMENDED_REQUIREMENT and f.locations:
                f.references.append(
                    {
                        "role": "AMENDS",
                        "document": doc.amends,
                        "anchor": f.locations[0]["anchor"],
                        "text": "superseded value in the amended document",
                    }
                )
    for f in doc.facts.values():
        if f.status != NOT_STATED and not f.locations:
            kind = "drawing" if doc.genre == "DRAWING_SHEET" else "unplaced"
            f.locations.append({"section": [], "anchor": {"kind": kind}})
