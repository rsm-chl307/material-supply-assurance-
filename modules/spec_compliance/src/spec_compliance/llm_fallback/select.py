"""Which items may go to the model, and the document as the rules see it.

Only items the rules did not find or could not read are open. Everything else, including any
status or reason this module does not know, stays where it is (fail closed).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from spec_compliance.assessment.bridge import SUPPLIER_GENRES
from spec_compliance.assessment.products import own_columns
from spec_compliance.v3.extract import Extraction, Extractor, Query
from spec_compliance.v3.lots import LotScan
from spec_compliance.v3.reader import Document
from spec_compliance.v3.register import CtqSpec, FamilySpec, load_register

# Unreadable for a reason of wording. PRODUCT_GRID_AMBIGUOUS and OCR_COLUMN_AMBIGUOUS are left
# out on purpose: there the text does not say whose value it is, so no check could confirm it.
OPEN_UNREADABLE = frozenset(
    {
        "UNPARSEABLE",
        "LIMIT_FORM_MISSING",
        "UNIT_MISSING_SCALE_AMBIGUOUS",
        "POINTER_UNRESOLVED",
        "ANNEX_WITHOUT_VALUE",
        "OCR_CATEGORY_SHAPE",
    }
)


@dataclass(frozen=True, slots=True)
class RulesView:
    """The document after the rules' own preparation: columns of other products removed, wrapped
    lines joined, and the rows of other products, lots and classes known.

    It is taken from a real ``Extractor`` run, so both readers always agree on it."""

    doc: Document
    query: Query
    genre: str
    product: str
    family: FamilySpec
    excluded: frozenset[int]  # rows of another product, lot or class
    ambiguous: frozenset[int]  # rows whose product is not certain
    lots: LotScan | None
    decimal_comma: bool
    alias_skeletons: frozenset[str]


def rules_view(doc: Document, register: Path, query: Query) -> RulesView | str:
    """The view, or the reason why nothing of this document may be sent."""
    if query.genre not in SUPPLIER_GENRES:
        return "NOT_SUPPLIER_EVIDENCE"
    if not doc.text_layer:
        return "NO_TEXT_LAYER"
    if doc.ocr_layer:
        # The OCR text has lost signs ("≥" reads "="), and no check can see that. A person reads
        # scans until the model gets the page image (Owner decision of 2026-12-23).
        return "SCANNED_DOCUMENT"
    if len(query.families) != 1:
        return "SEVERAL_MATERIALS"  # the checks do not follow component sections
    if not (query.target_product or "").strip():
        return "NO_TARGET_PRODUCT"  # a sibling product could not be told apart
    families = load_register(register)
    rules = Extractor(families)
    rules.extract(own_columns(doc, query.target_product), query)
    lots = rules.lots
    if lots is not None:
        if lots.mismatch:
            return "LOT_MISMATCH"
        if lots.multi and lots.selected is None:
            return "MULTI_LOT"
        if query.lot and lots.selected is None:
            return "LOT_NOT_FOUND"  # stricter than the rules: the delivered lot is not named
    return RulesView(
        rules.doc,
        query,
        query.genre,
        query.target_product or "",
        families[next(iter(query.families))],
        frozenset(i for i, out in enumerate(rules.excluded) if out),
        frozenset(rules.ambiguous),
        lots,
        rules.decimal_comma,
        frozenset(rules.alias_skeletons),
    )


def _closed(ext: Extraction, ctq: CtqSpec | None, variant: str | None) -> str | None:
    """Why this item is not sent, or None if it is open."""
    if ctq is None or not ctq.applies_to(variant):
        return "NOT_AN_ITEM_OF_THIS_MATERIAL"
    if ctq.kind not in ("NUMERIC", "CATEGORICAL"):
        return "ATTESTATION"  # a person decides these whatever the wording is
    if ext.status == "NOT_STATED" and not ext.reason:
        return None
    if ext.status == "NEEDS_REVIEW":
        m = re.fullmatch(r"VALUE_UNREADABLE: (\w+)", ext.reason)
        if m and m[1] in OPEN_UNREADABLE:
            return None
    return f"{ext.status}: {ext.reason}" if ext.reason else ext.status


def select(
    view: RulesView, extractions: Sequence[Extraction]
) -> tuple[tuple[CtqSpec, ...], dict[str, str]]:
    """(open items, item id -> reason for the items that are not sent)."""
    ctqs = {c.ctq_id: c for c in view.family.ctqs}
    variant = view.query.families[view.family.code]
    count = Counter(e.ctq_id for e in extractions)
    open_items: list[CtqSpec] = []
    closed: dict[str, str] = {}
    for e in extractions:
        ctq = ctqs.get(e.ctq_id)
        why = "DUPLICATE_EXTRACTION" if count[e.ctq_id] > 1 else _closed(e, ctq, variant)
        if why is None and ctq is not None:
            open_items.append(ctq)
        else:
            closed[e.ctq_id] = why or "UNKNOWN"
    return tuple(open_items), closed
