"""Section helpers shared by the v3.1 layout builders and the module BOM genre.

Kept apart from ``layouts`` so ``bom`` can use them without a circular import.
"""

from __future__ import annotations

from datetime import date

from synthetic_data.spec_v3.clauses import structured
from synthetic_data.spec_v3.ctq import Ctq
from synthetic_data.spec_v3.genres import Ctx, _filler, emit_structured, roc
from synthetic_data.spec_v3.ir import Block
from synthetic_data.spec_v3.world import BUYER_NAME

CLASS_CODE = {"CRITICAL": "CR", "MAJOR": "MA", "MINOR": "MI"}
CLAUSES_PER_PAGE = 26  # calibrated on rendered output (body 9 pt, A4, v3.1 clause bank)


def pages_for(tier: str, idx: int, base: tuple[int, int, int], step: int, cap: int) -> int:
    """Target filler pages: tier base plus an instance-dependent step, capped."""
    clean, realistic, hard = base
    pages = {"clean": clean, "realistic": realistic, "hard": hard}[tier] + (idx % 4) * step
    return max(0, min(pages, cap))


def fill(ctx: Ctx, section: str, pages: int) -> None:
    """Add ``pages`` worth of non-CTQ clauses (at least one clause).

    A numbered section (``"1"``, ``"B"``) is written as topic subsections with headings;
    any other name gives unnumbered prose paragraphs.
    """
    n = max(1, pages * CLAUSES_PER_PAGE)
    if section.isdigit() or (len(section) == 1 and section.isalpha()):
        emit_structured(ctx.doc, structured(ctx.rng, section, n))
        return
    for para in _filler(ctx.rng, section, n):
        ctx.doc.add(Block("para", para))


def group_of(c: Ctq) -> str:
    """Property group used by grouped tables and annex tables."""
    cid = c.ctq_id
    if c.kind != "NUMERIC":
        return "Material, construction and compliance"
    if c.unit in ("V", "A", "W", "ohm", "mohm", "ohm*cm", "%/degC") or cid.startswith("CE."):
        return "Electrical"
    if "TRANSM" in cid or cid.endswith(("YI", "UV", "DH", "AGEING", "ABRASION")):
        return "Optical and ageing"
    if c.unit in ("mm", "um", "deg", "g/m2", "kg/m3", "g/cm3"):
        return "Dimensional"
    return "Mechanical, thermal and other"


def groups(cs: list[Ctq]) -> list[tuple[str, list[Ctq]]]:
    out: dict[str, list[Ctq]] = {}
    for c in cs:
        out.setdefault(group_of(c), []).append(c)
    return list(out.items())


def _dots(label: str, value: str, width: int = 46) -> str:
    return f"{label} {'.' * max(3, width - len(label))} {value}"


def cover(ctx: Ctx, applies_to: str, issued: date) -> None:
    """Buyer cover block: name, title and a document-control table."""
    doc = ctx.doc
    doc.add(Block("heading", BUYER_NAME, level=1))
    doc.add(Block("heading", doc.title, level=2))
    shown = f"{doc.issued} ({roc(issued)})" if ctx.style.zh else doc.issued
    if ctx.style.zh:
        doc.doc_nuisances.append("ROC_DATE")
    rows = [
        ["Spec No.", doc.doc_number],
        ["Revision", doc.revision],
        ["Issued", shown],
        ["Applies to", applies_to],
    ]
    doc.add(Block("table", rows=rows))
