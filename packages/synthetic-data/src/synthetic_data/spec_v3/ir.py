"""Intermediate representation of a v3 document and its ground-truth facts.

A genre builder produces a ``Doc`` (ordered blocks) plus ``Fact`` records. Blocks that state a
fact carry its id, so the renderer can record the page (PDF) or cell (XLSX) where it landed.
Truth therefore describes the rendered document, not an intention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Truth status of one CTQ in one document.
STATED = "STATED"
NOT_STATED = "NOT_STATED"
DELEGATED = "DELEGATED"
CONFLICT = "CONFLICT"
PLACEHOLDER = "PLACEHOLDER"

# Authority of a stated value.
TYPICAL = "TYPICAL"
GUARANTEED = "GUARANTEED"
REQUIREMENT = "REQUIREMENT"
OPTION_SELECTED = "OPTION_SELECTED"
MEASURED = "MEASURED"
AMENDED_REQUIREMENT = "AMENDED_REQUIREMENT"
REFERENCE = "REFERENCE"


@dataclass(slots=True)
class Fact:
    """Truth for one CTQ in one document (exactly one per applicable CTQ)."""

    fact_id: str
    ctq_id: str
    status: str
    authority: str | None = None
    comparator: str | None = None
    lower: str | None = None
    upper: str | None = None
    nominal: str | None = None
    tol_plus: str | None = None
    tol_minus: str | None = None
    lower_inclusive: bool = True
    upper_inclusive: bool = True
    allowed: tuple[str, ...] = ()
    value: str | None = None  # single stated value: typical (TYPICAL) or result (MEASURED)
    typical: str | None = None  # typical value stated next to a guaranteed limit
    text: str | None = None
    unit: str | None = None  # canonical register unit of the values above
    unit_as_written: str | None = None
    context: dict[str, str] = field(default_factory=dict)
    delegated_to: str | None = None
    conflict_values: tuple[str, ...] = ()
    effective: str | None = None
    nuisances: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)
    cells: list[str] = field(default_factory=list)
    # v3.2 (ADR-032): where the value sits (section path + anchor) and every location that points
    # to it or holds a superseded value. Filled by ``anchors.annotate`` after rendering.
    locations: list[dict[str, Any]] = field(default_factory=list)
    references: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "fact_id": self.fact_id,
            "ctq_id": self.ctq_id,
            "status": self.status,
        }
        for key in (
            "authority",
            "comparator",
            "lower",
            "upper",
            "nominal",
            "tol_plus",
            "tol_minus",
            "value",
            "typical",
            "text",
            "unit",
            "unit_as_written",
            "delegated_to",
            "effective",
        ):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.comparator in ("MIN", "RANGE"):
            out["lower_inclusive"] = self.lower_inclusive
        if self.comparator in ("MAX", "RANGE"):
            out["upper_inclusive"] = self.upper_inclusive
        if self.allowed:
            out["allowed"] = list(self.allowed)
        if self.context:
            out["context"] = dict(sorted(self.context.items()))
        if self.conflict_values:
            out["conflict_values"] = list(self.conflict_values)
        out["nuisances"] = sorted(set(self.nuisances))
        out["pages"] = sorted(set(self.pages))
        if self.cells:
            out["cells"] = sorted(set(self.cells))
        if self.locations:
            out["locations"] = self.locations
        if self.references:
            out["references"] = self.references
        return out


@dataclass(slots=True)
class Block:
    kind: (
        str  # heading | para | table | checklist | chart | pagebreak | spacer | footnote | columns
    )
    text: str = ""
    level: int = 1
    rows: list[list[str]] = field(default_factory=list)
    header_rows: int = 0
    col_widths: list[float] | None = None
    facts: list[str] = field(default_factory=list)
    row_facts: dict[int, list[str]] = field(default_factory=dict)  # table row -> fact ids
    options: list[tuple[str, list[tuple[str, bool]]]] = field(default_factory=list)
    spans: list[tuple[int, int, int, int]] = field(default_factory=list)  # (c0, r0, c1, r1)
    small: bool = False
    children: list[Block] = field(default_factory=list)  # for "columns": [left, right]
    # v3.2: (role, fact id) for text that points to a fact stated elsewhere (POINTER), holds a
    # value a later section supersedes (SUPERSEDED), carries its conditions (CONTEXT)
    # or shows another number that does not count here (COMPETING).
    refs: list[tuple[str, str]] = field(default_factory=list)
    row_refs: dict[int, list[tuple[str, str]]] = field(default_factory=dict)


@dataclass(slots=True)
class Doc:
    doc_id: str
    genre: str
    family: str
    title: str
    issuer: str
    issuer_role: str  # SUPPLIER | BUYER | STANDARD_BODY
    doc_number: str
    revision: str
    issued: str
    target_product: str | None  # grade the reader is looking for (None for buyer-wide docs)
    target_variant: str | None
    tier: str
    fmt: str = "pdf"  # pdf | xlsx
    layout: str = "portrait"  # portrait | landscape | two_column
    header_footer: tuple[str, str, str] | None = None  # (left, right, footer)
    blocks: list[Block] = field(default_factory=list)
    facts: dict[str, Fact] = field(default_factory=dict)
    doc_nuisances: list[str] = field(default_factory=list)
    language: str = "en"
    supersedes: str | None = None
    amends: str | None = None
    drawing: dict[str, Any] | None = None  # drawing sheet content (rendered on one canvas page)
    pages: int = 0
    layout_name: str = ""  # layout family (v3.1), see ``layouts.LAYOUTS``
    families: list[str] = field(default_factory=list)  # multi-material documents (v3.1)
    target_variants: dict[str, str] = field(default_factory=dict)
    # (id(block), table row or -1) -> pages (PDF) or cell ranges (XLSX); filled by the renderer.
    block_locs: dict[tuple[int, int], set[Any]] = field(default_factory=dict)

    def add(self, block: Block) -> Block:
        self.blocks.append(block)
        return block

    def fact(self, fact: Fact) -> Fact:
        if fact.fact_id in self.facts:
            raise ValueError(f"duplicate fact {fact.fact_id}")
        self.facts[fact.fact_id] = fact
        return fact
