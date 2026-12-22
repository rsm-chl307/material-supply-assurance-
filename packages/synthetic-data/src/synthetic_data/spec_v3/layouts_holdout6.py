# ruff: noqa: RUF001  (deliberate dash glyphs)
"""Sixth generation of holdout layouts (split ``holdout6``, ADR-039, blind round 1).

Written by an author who did not read the extractor, for one blind measurement. The families are
kept apart from the earlier registries, so all earlier splits stay byte-identical.

* ``DS-FOOTMARKS``: sheet for several types; a numbered note changes a value of the table, either
  for the type on offer or for goods that are not on offer;
* ``DS-BOUNDLISTS``: the heading of each list says minimum or maximum, its rows hold bare numbers
  (no competitor);
* ``CAT-REGIONS``: one table per type; each cell holds one line per delivery region, and the
  catalogue says to which region Taiwan belongs;
* ``CAT-ROADMAP``: run-in lists per type with today's value and the one announced for later;
* ``QS-COMMENTARY``: annotated specification, binding text beside a commentary that quotes the
  general standard and worked examples;
* ``QS-QUESTIONS``: release checklist, every value stands inside a question (no competitor);
* ``COA-BANDS``: a band row per characteristic with the limit, below it one row per test place;
  only the certifying laboratory counts;
* ``COA-SUPPLEMENT``: a certificate and its supplement, which replaces some printed results and
  adds figures of a sister lot.

``COMPETING`` names the families in which each numeric characteristic also shows another number
of the same kind and unit. The document always says in words which one counts, in one of several
places. Such numbers are recorded as references of the fact, with the role ``SUPERSEDED``
(replaced by the stated value) or ``COMPETING`` (never valid for this product, order or lot).
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

from synthetic_data.spec_v3.ctq import Ctq, Family, Requirement
from synthetic_data.spec_v3.genres import DISCLAIMER, Ctx, _cond, _fid
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import LAYOUTS, Builder, _guar, _listed, _supplier_ctx
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import LAYOUTS_3
from synthetic_data.spec_v3.layouts_holdout4 import (
    LAYOUTS_4,
    CertItem,
    _certificate,
    _disposition,
    _mid,
    _with_unit,
    _wreq_as,
    conforms,
)
from synthetic_data.spec_v3.layouts_holdout5 import (
    LAYOUTS_5,
    _guaranteed,
    _name,
    _other_reading,
    _other_requirement,
    _reading_text,
    _stricter,
    _tidy,
    _type_names,
)
from synthetic_data.spec_v3.phrasing import Written, display_unit, measured_text_as
from synthetic_data.spec_v3.sections import fill, groups, pages_for
from synthetic_data.spec_v3.world import BUYER_NAME, Product, Supplier, World

SPLIT = "holdout6"
COMPETING = frozenset(
    {
        "DS-FOOTMARKS",
        "CAT-REGIONS",
        "CAT-ROADMAP",
        "QS-COMMENTARY",
        "COA-BANDS",
        "COA-SUPPLEMENT",
    }
)
Refs = dict[int, list[tuple[str, str]]]
# Ratings that exist only in fixed sizes.
_SIZES = {
    "JB.RATED_VOLTAGE": ("1000", "1500", "2000"),
    "JB.CABLE_CSA": ("2.5", "4", "6", "10"),
}


def _further_types(sup: Supplier, product: Product, n: int) -> list[str]:
    """Names of types that the supplier's world model does not use for a real product."""
    real = {p.grade for p in sup.products}
    return [g for g in _type_names(product.grade, 8) if g not in real][:n]


def _other_text(ctx: Ctx, c: Ctq, other: Requirement, like: Written) -> str:
    return _wreq_as(ctx, c, other, like, unit_in_text=True).text


def _number(req: Requirement) -> Decimal:
    return Decimal(req.lower or req.upper or "0")


def _towards(c: Ctq, req: Requirement, rng: random.Random, *, stricter: bool) -> Requirement:
    """Another requirement on the stricter or the looser side; either side if none is found."""
    if c.ctq_id in _SIZES:
        sizes = [Requirement(lower=x) for x in _SIZES[c.ctq_id] if Decimal(x) != _number(req)]
        fitting = [x for x in sizes if _stricter(c, x, req) == stricter]
        return rng.choice(fitting or sizes)
    other = _other_requirement(c, req, rng)
    for _ in range(40):
        if _stricter(c, other, req) == stricter:
            break
        other = _other_requirement(c, req, rng)
    return other


# ================================================================ supplier datasheet

_MARKS = (("{k})", "{k}) "), ("[{k}]", "[{k}] "), ("(note {k})", "Note {k}: "))
_NOTE_RULES = (
    "The table applies to all types of this sheet. Where a numbered note gives another value for "
    "certain goods, the note takes the place of the table value for those goods and no others.",
    "Please observe the notes: a value in a note is guaranteed instead of the table value, but "
    "only for the goods that the note names.",
    "Table values are guaranteed unless a note sets a different value for the goods concerned.",
)
_OWN_NOTES = (
    "for {g} the guaranteed value is {v}.",
    "{g} differs from the table: {v}.",
    "changed to {v} for type {g}.",
)
_FOREIGN_NOTES = (
    "for {o} the guaranteed value is {v}.",
    "{o} differs from the table: {v}.",
    "changed to {v} for type {o}.",
    "second-choice goods: {v}.",
    "trial quantities before series production: {v}.",
)


def ds_footmarks(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One table for several types; numbered notes change values for the goods they name."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} product sheet", number=f"PS-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-120 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    others = _further_types(sup, product, {"clean": 1, "realistic": 2, "hard": 3}[tier])
    mark, lead = rng.choice(_MARKS)
    rule = Block("para", rng.choice(_NOTE_RULES))
    where = rng.choice(("before", "after", "last"))
    doc.add(Block("heading", f"{fam.label} {', '.join(sorted([product.grade, *others]))}", level=1))
    offer = (
        f"Product sheet {doc.doc_number} of {sup.name}, enclosed with our offer for series "
        f"deliveries of {product.grade}, first choice."
    )
    doc.add(Block("para", offer))
    if where == "before":
        doc.add(rule)
    rows = [["Property", "Guaranteed", "Condition"]]
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    notes: list[Block] = []
    for c in _listed(ctx, fam, product, 0.25):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "VALUE_NOTES"])
        fid, at, shown = _fid(ctx, c), len(rows), w.text
        if c.kind == "NUMERIC":
            k = len(notes) + 1
            other = _other_requirement(c, product.values[c.ctq_id].guaranteed, rng)
            text = _other_text(ctx, c, other, w)
            if rng.random() < 0.5:  # the note names the type on offer: its value counts
                line = rng.choice(_OWN_NOTES).format(g=product.grade, v=w.text)
                shown = text
                notes.append(Block("para", _note(lead, k, line), facts=[fid]))
                row_refs[at] = [("SUPERSEDED", fid)]
            else:
                line = rng.choice(_FOREIGN_NOTES).format(o=rng.choice(others), v=text)
                notes.append(Block("para", _note(lead, k, line), refs=[("COMPETING", fid)]))
                row_facts[at] = [fid]
            label = f"{label} {mark.format(k=k)}"
        else:
            row_facts[at] = [fid]
        rows.append([label, shown, _cond(c) or "-"])
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=[2.4, 2.4, 3.2],
            small=True,
        )
    )
    if where == "after":
        doc.add(rule)
    doc.add(Block("heading", "Notes", level=3))
    for b in notes:
        doc.add(b)
    if where == "last":
        doc.add(rule)
    doc.doc_nuisances.extend(["VALUE_NOTES", "DISTRACTOR_PRODUCTS"])
    if tier == "hard":
        doc.add(Block("heading", "Storage", level=2))
        fill(ctx, "Storage", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _note(lead: str, k: int, line: str) -> str:
    first = line[0].upper() + line[1:]
    return _tidy(f"{lead.format(k=k)}{first}")


# comparator -> list; the wording of one document
_BOUND_TITLES: tuple[dict[str, str], ...] = (
    {
        "MIN": "Guaranteed minimum values",
        "MAX": "Guaranteed maximum values",
        "RANGE": "Guaranteed ranges",
        "NOMINAL_TOL": "Nominal values with tolerance",
        "CATEGORICAL": "Execution",
    },
    {
        "MIN": "At least",
        "MAX": "At most",
        "RANGE": "Always between",
        "NOMINAL_TOL": "Target size and permitted deviation",
        "CATEGORICAL": "Material and design",
    },
    {
        "MIN": "Lower limits (never below)",
        "MAX": "Upper limits (never above)",
        "RANGE": "Lower and upper limit together",
        "NOMINAL_TOL": "Set value and tolerance",
        "CATEGORICAL": "Type features",
    },
)


def ds_boundlists(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Properties sorted by kind of limit; only the heading says minimum or maximum."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} limit values", number=f"LV-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-115 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    ctx.style.strict_share = 0.0  # the headings speak of inclusive limits
    doc, rng = ctx.doc, ctx.rng
    titles = rng.choice(_BOUND_TITLES)
    doc.add(Block("heading", f"Limit values of {product.grade}", level=1))
    doc.add(Block("para", f"{sup.name}, {fam.label}, sheet {doc.doc_number}"))
    intro = (
        f"We guarantee the following values for every delivery of {product.grade}. The properties "
        "are sorted by the kind of limit; the heading of a list applies to all its values."
    )
    doc.add(Block("para", intro))
    lists: dict[str, list[tuple[str, str, str, str]]] = {}
    for c in _listed(ctx, fam, product, 0.25):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "BOUND_IN_HEADING"])
        req, shown = product.values[c.ctq_id].guaranteed, w.text
        if c.comparator in ("MIN", "MAX"):
            number = req.lower or req.upper
            assert number is not None
            bare = measured_text_as(number, c.unit, w.unit_as_written, ctx.style).text
            shown = _with_unit(bare, w.unit_as_written)
        lists.setdefault(c.comparator, []).append((label, shown, _cond(c) or "-", _fid(ctx, c)))
    order = list(lists)
    rng.shuffle(order)
    for kind in order:
        doc.add(Block("heading", titles[kind], level=2))
        rows = [[label, shown, cond] for label, shown, cond, _ in lists[kind]]
        facts = {k: [fid] for k, (_, _, _, fid) in enumerate(lists[kind])}
        doc.add(Block("table", rows=rows, row_facts=facts, col_widths=[2.4, 1.9, 3.2], small=True))
    doc.doc_nuisances.append("BOUND_IN_HEADING")
    if tier == "hard":
        doc.add(Block("heading", "Transport and storage", level=2))
        fill(ctx, "Transport", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier catalogue

# (codes, code that covers Taiwan, explanation of the codes)
_REGIONS = (
    (
        ("EMEA", "APAC", "AMER"),
        "APAC",
        "EMEA stands for Europe, the Middle East and Africa, APAC for Taiwan, Japan, Korea and "
        "South-East Asia, AMER for North and South America.",
    ),
    (
        ("Zone N", "Zone E", "Zone W"),
        "Zone E",
        "Zone N covers Northern and Central Europe, Zone E covers East Asia including Taiwan, "
        "Zone W covers the Americas.",
    ),
    (
        ("Europe", "Taiwan", "India"),
        "Taiwan",
        "Each country group has its own values because our plants serve different markets.",
    ),
)
_REGION_RULES = (
    "Only the line of the region to which we deliver is guaranteed. For {b} this is {r}.",
    "This copy was prepared for {b}: the lines marked {r} apply, the other lines do not.",
    "The place of delivery decides. Goods for {b} are supplied to the values of {r}.",
)


def cat_regions(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One table per type; a cell lists the guaranteed value of each delivery region."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} export catalogue", number=f"XC-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-60, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    codes, ours, legend = rng.choice(_REGIONS)
    lines = rng.sample(codes, len(codes))
    where = rng.choice(("before", "after", "own page"))
    rule = Block("para", f"{legend} {rng.choice(_REGION_RULES).format(b=BUYER_NAME, r=ours)}")
    names = [product.grade, *_further_types(sup, product, 2 if tier == "hard" else 1)]
    rng.shuffle(names)
    doc.add(Block("heading", f"{fam.label} export catalogue", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    if where == "before":
        doc.add(Block("heading", "Delivery regions", level=2))
        doc.add(rule)
    listed = [(c, *_name(ctx, c)) for c in _listed(ctx, fam, product, 0.2)]
    for name in names:
        rows = [["Property", "Value by region", "Condition"]]
        row_facts: dict[int, list[str]] = {}
        row_refs: Refs = {}
        for c, label, tags in listed:
            fid, at, own = _fid(ctx, c), len(rows), name == product.grade
            if c.kind != "NUMERIC":
                if own:
                    text = _guar(ctx, c, product, [*tags, "REGION_LINES"]).text
                    row_facts[at] = [fid]
                else:
                    text = " / ".join(product.values[c.ctq_id].guaranteed.allowed)
                rows.append([label, f"All regions: {text}", _cond(c) or "-"])
                continue
            req = product.values[c.ctq_id].guaranteed
            if own:
                w = _guar(ctx, c, product, [*tags, "REGION_LINES", "DISTRACTOR_PRODUCTS"])
                row_facts[at] = [fid]
            else:
                w = _in_register_unit(c)
            cell = []
            for code in lines:
                if own and code == ours:
                    cell.append(f"{code}: {w.text}")
                    continue
                other = _other_requirement(c, req, rng)
                cell.append(f"{code}: {_other_text(ctx, c, other, w)}")
            row_refs[at] = [("COMPETING", fid)]
            rows.append([label, "\n".join(cell), _cond(c) or "-"])
        doc.add(Block("heading", f"Type {name}", level=2))
        doc.add(
            Block(
                "table",
                rows=rows,
                header_rows=1,
                row_facts=row_facts,
                row_refs=row_refs,
                col_widths=[2.2, 3.1, 2.7],
                small=True,
            )
        )
    if where != "before":
        if where == "own page":
            doc.add(Block("pagebreak"))
        doc.add(Block("heading", "Which values apply to your order", level=2))
        doc.add(rule)
    doc.doc_nuisances.extend(["REGION_LINES", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _in_register_unit(c: Ctq) -> Written:
    """Stands for a value written in the register unit, for types without a fact."""
    return Written("", unit_as_written=display_unit(c.unit) or None)


_ROADMAP_FORMS = (
    "{n}: {v} (from {d}: {r})",
    "{n}: {v} today, {r} planned from {d}",
    "{n}: {r} from {d}, until then {v}",
    "{n}: {v}; announced for {d}: {r}",
)
_ROADMAP_RULES = (
    "Values announced for {d} are a preview of the next catalogue. Every order placed under this "
    "catalogue is fulfilled with the present values, whatever its delivery date.",
    "What we guarantee under this catalogue is the present value. The figures dated {d} show our "
    "development plan; they cannot be ordered yet.",
    "Figures for {d} are plans, not promises. Orders under this edition receive the values that "
    "apply now.",
)


def cat_roadmap(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Run-in lists per type: today's guaranteed value and the one announced for later."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} range and outlook", number=f"RO-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-55, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    later = f"{rng.choice(('1 October', '1 July', '1 April'))} {int(doc.issued[:4]) + 2}"
    form = rng.choice(_ROADMAP_FORMS)
    where = rng.choice(("before", "after", "first page"))
    rule = Block("para", rng.choice(_ROADMAP_RULES).format(d=later))
    names = [
        product.grade,
        *_further_types(sup, product, {"clean": 1, "realistic": 2}.get(tier, 3)),
    ]
    rng.shuffle(names)
    doc.add(Block("heading", f"{fam.label}: range and outlook", level=1))
    doc.add(Block("para", f"Catalogue {doc.doc_number}, edition of {doc.issued}, {sup.name}"))
    if where == "first page":
        doc.add(rule)
    fill(ctx, "Overview", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "Our types", level=2))
    if where == "before":
        doc.add(rule)
    listed = [(c, *_name(ctx, c)) for c in _listed(ctx, fam, product, 0.2)]
    label_of = {c.ctq_id: (label, tags) for c, label, tags in listed}
    for name in names:
        own = name == product.grade
        doc.add(Block("heading", name, level=2))
        for group, cs in groups([c for c, _, _ in listed]):
            parts, facts, refs = [], [], []
            for c in cs:
                label, tags = label_of[c.ctq_id]
                fid, req = _fid(ctx, c), product.values[c.ctq_id].guaranteed
                title = f"{label} ({_cond(c)})" if c.context else label
                if own:
                    w = _guar(ctx, c, product, [*tags, "ANNOUNCED_VALUES", "DISTRACTOR_PRODUCTS"])
                    now, base = w.text, req
                    facts.append(fid)
                elif c.kind == "NUMERIC":
                    w = _in_register_unit(c)
                    base = _other_requirement(c, req, rng)
                    now = _other_text(ctx, c, base, w)
                else:
                    now, base = " / ".join(req.allowed), req
                if c.kind != "NUMERIC":
                    parts.append(f"{title}: {now}")
                    continue
                if not own:
                    refs.append(("COMPETING", fid))
                planned = _towards(c, base, rng, stricter=True)
                for _ in range(20):  # a plan for another type must not repeat the target's value
                    if own or planned != req:
                        break
                    planned = _towards(c, base, rng, stricter=True)
                # Nothing better to announce, or only the value that counts for the target.
                if not _stricter(c, planned, base) or (not own and planned == req):
                    parts.append(f"{title}: {now}")
                    continue
                then = _other_text(ctx, c, planned, w)
                parts.append(form.format(n=title, v=now, r=then, d=later))
                if own:
                    refs.append(("COMPETING", fid))
            text = f"{group} • " + " • ".join(parts)
            doc.add(Block("para", text, facts=facts, refs=refs))
    if where == "after":
        doc.add(Block("heading", "About the figures", level=2))
        doc.add(rule)
    doc.doc_nuisances.extend(["ANNOUNCED_VALUES", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier quality spec

_COMMENT_HEADS = (
    ("Binding text", "Commentary"),
    ("Specification", "Explanation"),
    ("Agreed requirement", "Remarks for the reader"),
)
_COMMENT_RULES = (
    'Contract content is the column "{a}" alone. The column "{b}" helps to understand it and '
    "creates no obligation.",
    'The column "{b}" was added for training. Limits and examples quoted there do not replace the '
    'values under "{a}".',
    'In case of doubt "{a}" prevails; "{b}" only gives background information.',
)
_REQUIREMENT_FORMS = ("{n} shall be {v}.", "{n}: {v}", "We deliver with {n} {v}.")
_STANDARD_REMARKS = (
    "The general product standard is content with {r}.",
    "For comparison, the industry standard sets {r}.",
    "Other customers often accept {r}.",
)
_EXAMPLE_REMARKS = (
    "Example: a reading of {x} {e}.",
    "If the laboratory finds {x}, the lot {e}.",
    "Worked example with an invented reading: {x} {e}.",
)


def qs_commentary(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Annotated specification: binding text beside a commentary with other figures."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Annotated quality specification {fam.label}",
        number=f"AQ-{sup.supplier_id}-{idx + 1}", revision=f"{idx + 1}", days=-85, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    text_head, note_head = rng.choice(_COMMENT_HEADS)
    text_first = rng.random() < 0.6
    where = rng.choice(("before", "after", "first page"))
    rule = Block("para", rng.choice(_COMMENT_RULES).format(a=text_head, b=note_head))
    form = rng.choice(_REQUIREMENT_FORMS)
    doc.add(Block("heading", f"Annotated quality specification for {product.grade}", level=1))
    if where == "first page":
        doc.add(rule)
    fill(ctx, "1", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "2 Characteristics", level=2))
    if where == "before":
        doc.add(rule)
    rows = [["Item", *([text_head, note_head] if text_first else [note_head, text_head])]]
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    for c in _listed(ctx, fam, product, 0.15):
        at = len(rows)
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "COMMENTARY_COLUMN"])
        fid, req = _fid(ctx, c), product.values[c.ctq_id].guaranteed
        name = label if form.startswith("{n}") else _mid(label)
        binding = _tidy(form.format(n=name, v=w.text))
        if c.context:
            binding += f"\n({_cond(c)})"
        remark = "No remarks."
        if c.kind == "NUMERIC":
            remarks = []
            kinds = rng.choice((("standard",), ("example",), ("standard", "example")))
            if "standard" in kinds:
                other = _towards(c, req, rng, stricter=False)
                line = rng.choice(_STANDARD_REMARKS).format(r=_other_text(ctx, c, other, w))
                remarks.append(_tidy(line))
            if "example" in kinds:
                remarks.append(_example(ctx, product, c, w))
            rng.shuffle(remarks)
            remark = " ".join(remarks)
            row_refs[at] = [("COMPETING", fid)]
        row_facts[at] = [fid]
        rows.append([f"2.{at}", *([binding, remark] if text_first else [remark, binding])])
    widths = [0.6, 3.6, 3.6]
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=widths,
        )
    )
    if where == "after":
        doc.add(Block("heading", "3 Status of the two columns", level=2))
        doc.add(rule)
    doc.doc_nuisances.extend(["COMMENTARY_COLUMN", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _example(ctx: Ctx, product: Product, c: Ctq, w: Written) -> str:
    """An invented reading and what the binding limit makes of it."""
    value = product.values[c.ctq_id]
    assert value.measured is not None
    like = CertItem(c, "", "", "", "", w.unit_as_written, value.measured, True)
    x = _other_reading(like, value.guaranteed, ctx.rng)
    if ctx.rng.random() < 0.4:  # sometimes an example that fails, taken from beyond the limit
        far = _towards(c, value.guaranteed, ctx.rng, stricter=False)
        beyond = far.lower or far.upper
        if beyond is not None and not conforms(c, value.guaranteed, beyond):
            x = beyond
    ok = conforms(c, value.guaranteed, x)
    verdict = "would be accepted" if ok else "would be rejected"
    return ctx.rng.choice(_EXAMPLE_REMARKS).format(x=_reading_text(ctx, like, x), e=verdict)


_QUESTIONS = (
    "Is the {n} {v}?",
    "Does the {n} keep to {v}?",
    "Has the {n} been confirmed as {v}?",
)


def qs_questions(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Release checklist: every guaranteed value stands inside a yes / no question."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Dispatch checklist {fam.label}", number=f"DC-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-80, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    form = rng.choice(_QUESTIONS)
    doc.add(Block("heading", f"Dispatch checklist for {product.grade}", level=1))
    intro = (
        "We answer the questions below for every lot before it leaves our plant. A lot is "
        "dispatched only if each answer is yes, so the values named in the questions are "
        "guaranteed to the customer."
    )
    doc.add(Block("para", intro))
    n = 0
    for group, cs in groups(_listed(ctx, fam, product, 0.15)):
        doc.add(Block("heading", group, level=2))
        rows = [["No.", "Question", "Basis of the answer", "Yes", "No"]]
        row_facts: dict[int, list[str]] = {}
        for c in cs:
            n += 1
            label, tags = _name(ctx, c)
            w = _guar(ctx, c, product, [*tags, "CHECK_QUESTION"])
            row_facts[len(rows)] = [_fid(ctx, c)]
            question = form.format(n=_mid(label), v=w.text)
            rows.append([str(n), question, _cond(c) or "supplier method", "dispatch", "block"])
        doc.add(
            Block(
                "table",
                rows=rows,
                header_rows=1,
                row_facts=row_facts,
                col_widths=[0.5, 3.8, 2.9, 0.9, 0.7],
                small=True,
            )
        )
    doc.doc_nuisances.append("CHECK_QUESTION")
    doc.add(Block("heading", "General rules", level=2))
    fill(ctx, "4", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ certificates

# (test place that certifies, two other places)
_PLACES = (
    ("Works laboratory", "Production line", "Partner laboratory"),
    ("Accredited laboratory", "Inline gauge", "Shift inspector"),
    ("Central laboratory", "Machine display", "Exchange laboratory"),
)
_PLACE_RULES = (
    "The lot is certified with the readings of the {a}. Readings from other places are printed "
    "for orientation only.",
    "Only what the {a} measured is a result of this certificate; the {b} and the {c} do not "
    "certify.",
    "Please compare the agreed limits with the {a} alone. The other readings show how the lot was "
    "followed in production and between partners.",
)
_BAND_VERDICTS = (("meets", "DOES NOT MEET"), ("passed", "NOT PASSED"), ("good", "REJECTED"))


def coa_bands(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """A band row with the limit per characteristic, then one row per test place."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Certificate of lot inspection", prefix="LI", tag="TEST_PLACES",
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    certifying, second, third = rng.choice(_PLACES)
    good, bad = rng.choice(_BAND_VERDICTS)
    where = rng.choice(("before", "after", "footnote"))
    rule_text = rng.choice(_PLACE_RULES).format(a=_mid(certifying), b=_mid(second), c=_mid(third))
    agreed = rng.choice(("agreed", "ordered", "limit"))
    doc.add(Block("heading", doc.title, level=1))
    about = f"Lot {lot} of {doc.target_product}, certificate {doc.doc_number} of {doc.issued}"
    doc.add(Block("para", f"{about}\n{sup.name} to {BUYER_NAME}"))
    if where == "before":
        doc.add(Block("para", rule_text))
    issued = date.fromisoformat(doc.issued)
    days = {second: 5, certifying: 3, third: 2}
    order = rng.sample([certifying, second, third], 3)
    rows = [["Test place", "Date", "Reading", "Assessment"]]
    spans: list[tuple[int, int, int, int]] = []
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    for n, i in enumerate(items, start=1):
        cond = f" ({_cond(i.ctq)})" if i.ctq.context else ""
        at = len(rows)
        spans.append((0, at, 3, at))
        row_refs[at] = [("CONTEXT", i.fact_id)]
        rows.append([f"{n}  {i.label}{cond} – {agreed}: {i.limit}", "", "", ""])
        used = {certifying}
        if i.ctq.kind == "NUMERIC":
            used |= set(rng.sample([second, third], rng.choice((1, 1, 2))))
        for place in order:
            if place not in used:
                continue
            at = len(rows)
            if place == certifying:
                reading, verdict = i.result_text, good if i.ok else bad
                row_facts[at] = [i.fact_id]
            else:
                other = _other_reading(i, _guaranteed(world, sup, doc, i.ctq), rng)
                reading, verdict = _reading_text(ctx, i, other), "-"
                row_refs[at] = [("COMPETING", i.fact_id)]
            taken = (issued - timedelta(days=days[place])).isoformat()
            rows.append([place, taken, reading, verdict])
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            spans=spans,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=[2.2, 1.4, 2.0, 1.8],
        )
    )
    if where == "after":
        doc.add(Block("para", rule_text))
    doc.add(Block("para", _disposition(items)))
    if where == "footnote":
        doc.add(Block("footnote", f"Note on the readings: {rule_text}"))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_REASONS = (
    "typing error in the first print",
    "repeat test of the same lot ordered by quality management",
    "test repeated on the same lot after a complaint about the method",
    "wrong evaluation file used for the first print",
)
_SUPPLEMENT_RULES = (
    "The results below take the place of those printed in the main part under the same item "
    "number. All other results of the main part remain valid.",
    "For the items listed here the main part is no longer correct; please use the results given "
    "in this supplement. Items not listed here are unchanged.",
    "This supplement prevails over the main part. It changes the following items only.",
)
_CORRECTIONS = (
    "Item {k}, {n}: read {v} instead of {o} ({why}). Finding: {f}.",
    "Item {k}, {n}: {o} is corrected to {v} ({why}). Finding: {f}.",
    "Item {k}, {n}: the result is {v}, not {o} ({why}). Finding: {f}.",
)


def coa_supplement(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """A certificate with a supplement that replaces some results and quotes a sister lot."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Inspection certificate with supplement", prefix="SC", tag="CORRECTED_RESULTS",
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    sister = f"{lot[:-2]}{int(lot[-2:]) + 1:02d}"
    as_table = rng.random() < 0.5
    supplement_first = rng.random() < 0.3
    numeric = [i for i in items if i.ctq.kind == "NUMERIC"]
    replaced = {i.fact_id for i in rng.sample(numeric, max(1, len(numeric) // 2))}
    issued = date.fromisoformat(doc.issued)
    number = {i.fact_id: k for k, i in enumerate(items, start=1)}

    def finding(i: CertItem) -> str:
        return "conforming" if i.ok else "NOT CONFORMING"

    def other(i: CertItem) -> str:
        return _reading_text(ctx, i, _other_reading(i, _guaranteed(world, sup, doc, i.ctq), rng))

    # Main part
    rows = [["Item", "Characteristic", "Limit", "Result", "Finding"]]
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    printed: dict[str, str] = {}
    for i in items:
        at = len(rows)
        result, note = i.result_text, finding(i)
        if i.fact_id in replaced:
            result, note = other(i), "see supplement"
            printed[i.fact_id] = result
            row_refs[at] = [("SUPERSEDED", i.fact_id), ("CONTEXT", i.fact_id)]
        else:
            row_facts[at] = [i.fact_id]
        cond = f"\n({_cond(i.ctq)})" if i.ctq.context else ""
        rows.append([str(at), f"{i.label}{cond}", i.limit, result, note])
    first_print = (issued - timedelta(days=6)).isoformat()
    main = [
        Block("heading", f"Main part, first printed {first_print}", level=2),
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=[0.6, 3.0, 2.2, 1.7, 1.6],
            small=True,
        ),
    ]
    # Supplement
    supplement = [
        Block("heading", f"Supplement of {doc.issued}", level=2),
        Block("para", rng.choice(_SUPPLEMENT_RULES)),
    ]
    changed = [i for i in items if i.fact_id in replaced]
    if as_table:
        corrected = [["Item", "Characteristic", "Valid result", "Reason", "Finding"]]
        facts: dict[int, list[str]] = {}
        for i in changed:
            facts[len(corrected)] = [i.fact_id]
            k = str(number[i.fact_id])
            corrected.append([k, i.label, i.result_text, rng.choice(_REASONS), finding(i)])
        widths = [0.6, 2.4, 1.7, 2.8, 1.6]
        supplement.append(
            Block(
                "table",
                rows=corrected,
                header_rows=1,
                row_facts=facts,
                col_widths=widths,
                small=True,
            )
        )
    else:
        form = rng.choice(_CORRECTIONS)
        for i in changed:
            line = form.format(
                k=number[i.fact_id],
                n=_mid(i.label),
                v=i.result_text,
                o=printed[i.fact_id],
                why=rng.choice(_REASONS),
                f=finding(i),
            )
            rival = [("SUPERSEDED", i.fact_id)]
            supplement.append(Block("para", line, facts=[i.fact_id], refs=rival))
    quoted = [i for i in numeric if i.fact_id not in replaced or rng.random() < 0.3]
    if quoted:
        supplement.append(Block("heading", f"Sister lot {sister}", level=3))
        about = (
            f"At your request we add the figures of lot {sister}. It is not part of this delivery "
            f"and says nothing about lot {lot}."
        )
        supplement.append(Block("para", about))
        for i in quoted:
            line = f"Item {number[i.fact_id]}, {_mid(i.label)}: {other(i)}"
            supplement.append(Block("para", line, refs=[("COMPETING", i.fact_id)]))
    doc.add(Block("heading", doc.title, level=1))
    info = f"Certificate {doc.doc_number} for lot {lot}, type {doc.target_product}"
    doc.add(Block("para", f"{info}\nIssued by {sup.name} for {BUYER_NAME}"))
    parts = [supplement, main] if supplement_first else [main, supplement]
    for b in parts[0]:
        doc.add(b)
    if rng.random() < 0.5:
        doc.add(Block("pagebreak"))
    for b in parts[1]:
        doc.add(b)
    doc.add(Block("heading", "Decision on the delivered lot", level=2))
    doc.add(Block("para", _disposition(items)))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


LAYOUTS_6: dict[str, dict[str, Builder]] = {
    "SUPPLIER_DATASHEET": {"DS-FOOTMARKS": ds_footmarks, "DS-BOUNDLISTS": ds_boundlists},
    "SUPPLIER_CATALOGUE": {"CAT-REGIONS": cat_regions, "CAT-ROADMAP": cat_roadmap},
    "SUPPLIER_QUALITY_SPEC": {"QS-COMMENTARY": qs_commentary, "QS-QUESTIONS": qs_questions},
    "COA_OR_CERT": {"COA-BANDS": coa_bands, "COA-SUPPLEMENT": coa_supplement},
}
HOLDOUT6_LAYOUTS = frozenset(n for v in LAYOUTS_6.values() for n in v)


def pick_layout6(genre: str, i: int, offset: int) -> tuple[str, Builder]:
    """Every other document uses a new family; the rest rotate through all earlier families."""
    new = LAYOUTS_6[genre]
    if i % 2 == 0:
        name = list(new)[(i // 2 + offset) % len(new)]
        return name, new[name]
    earlier: dict[str, Builder] = {}
    for registry in (LAYOUTS, LAYOUTS_2, LAYOUTS_3, LAYOUTS_4, LAYOUTS_5):
        earlier.update(registry[genre])
    name = list(earlier)[(i // 2 + offset) % len(earlier)]
    return name, earlier[name]
