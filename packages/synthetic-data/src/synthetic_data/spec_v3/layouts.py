"""Layout families per genre (v3.1, Owner decision 2026-12-20).

v3.0 gave every genre a single layout, so documents of a genre differed only in wording,
values and nuisances. v3.1 registers two to five **layout families** per genre in ``LAYOUTS``;
each genre's v3.0 builder in ``genres`` is its first family. Families listed in
``HOLDOUT_LAYOUTS`` (about 20 %) are used only in the holdout split, to measure how an
extractor generalises to formats it was not developed against.

Every builder has the signature ``(world, fam, sup, idx, tier, max_pages) -> Doc``; ``sup`` is
``None`` for buyer and standard genres. Truth always comes from the world model.

Long layouts disperse CTQs on purpose: values in notes under a table, in annex tables reached
by cross-reference, superseded by a later annex, or split between a requirement table and a
test-method table. Non-CTQ clauses carry distractor numbers (see ``clauses``).
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from synthetic_data.rng import rng_for
from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.bom import bom_annex, bom_sections
from synthetic_data.spec_v3.ctq import Ctq, Family
from synthetic_data.spec_v3.genres import (
    DISCLAIMER,
    STANDARDS,
    Ctx,
    _buyer_ctx,
    _cond,
    _decoy,
    _fid,
    _filler,
    _label,
    _new_doc,
    _shift,
    _state,
    _style,
    _unit_cell,
    _wreq,
    build_amendment,
    build_catalogue,
    build_coa,
    build_datasheet,
    build_drawing,
    build_iqc,
    build_purchase_spec,
    build_quality_spec,
    build_standard,
    emit_scatter,
    plan_scatter,
    scatter_statement,
)
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.phrasing import Written, display_unit
from synthetic_data.spec_v3.sections import (
    CLASS_CODE,
    CLAUSES_PER_PAGE,
    _dots,
    cover,
    fill,
    group_of,
    groups,
    pages_for,
)
from synthetic_data.spec_v3.world import BUYER, Product, Supplier, World

Builder = Callable[[World, Family, Supplier | None, int, str, int], Doc]
# ================================================================ supplier helpers


def _supplier_ctx(
    world: World,
    fam: Family,
    sup: Supplier,
    idx: int,
    tier: str,
    *,
    genre: str,
    code: str,
    title: str,
    number: str,
    revision: str,
    days: int,
    zh: bool,
) -> tuple[Ctx, Product]:
    product = sup.products[idx % len(sup.products)]
    ctx = _new_doc(
        world,
        doc_id=f"V3-{fam.prefix}-{code}-{idx + 1:02d}-{sup.supplier_id[-3:]}",
        genre=genre,
        family=fam,
        title=title.format(grade=product.grade),
        issuer=sup.name,
        role="SUPPLIER",
        number=number,
        revision=revision,
        issued=world.base_date + timedelta(days=days),
        product=product,
        variant=product.variant,
        tier=tier,
        style_key=sup.style,
        zh=zh,
        purpose=f"{code}-layout",
    )
    return ctx, product


def _listed(
    ctx: Ctx, fam: Family, product: Product, omit: float, numeric: bool = True
) -> list[Ctq]:
    """CTQs a supplier document lists; non-critical ones are sometimes left out (NOT_STATED)."""
    out = []
    for c in fam.ctqs:
        if c.ctq_id not in product.values:
            continue
        if numeric and c.kind == "ATTESTATION":
            continue
        if c.criticality != "CRITICAL" and ctx.rng.random() < omit:
            continue
        out.append(c)
    return out


def _guar(
    ctx: Ctx, c: Ctq, product: Product, extra: list[str], *, unit_in_text: bool = True
) -> Written:
    req = product.values[c.ctq_id].guaranteed
    w = _wreq(ctx, c, req, unit_in_text=unit_in_text)
    _state(ctx, c, req, ir.GUARANTEED, w, extra)
    return w


Column = tuple[str, Product | None, dict[str, str] | None]


def _grade_columns(
    world: World, sup: Supplier, product: Product, n_decoys: int, mark: str
) -> list[Column]:
    """The supplier's real grades plus decoy grades with nearby (wrong) values."""
    cols: list[Column] = [(p.grade, p, None) for p in sup.products]
    for k in range(n_decoys):
        cols.append((f"{product.grade[:-1]}{mark}{k + 1}", None, _decoy(product, k, world.seed)))
    return sorted(cols, key=lambda t: t[0])


def _cell(ctx: Ctx, c: Ctq, col: Column) -> tuple[str, Written | None]:
    _g, p, d = col
    if p is not None and c.ctq_id in p.values:
        w = _wreq(ctx, c, p.values[c.ctq_id].guaranteed, unit_in_text=False)
        return w.text, w
    if d is not None and c.ctq_id in d:
        return d[c.ctq_id], None
    return "-", None


def _unit_cells(cells: list[str], written: list[Written | None], unit_cell: str) -> list[str]:
    """Add the unit to a product cell written in a unit other than the row's unit cell (v3.2 fix:
    an alternative-unit value under a canonical unit cell misstated the value)."""
    return [
        f"{t} {w.unit_as_written}"
        if w is not None and w.unit_as_written and w.unit_as_written != unit_cell
        else t
        for t, w in zip(cells, written, strict=True)
    ]


def _is_target(col: Column, product: Product) -> bool:
    return col[1] is not None and col[1].product_id == product.product_id


# ================================================================ supplier datasheet


def ds_key_value(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Key-value lines with leader dots, grouped under property headings."""
    assert sup is not None
    zh = sup.style == "CN_BILINGUAL" and tier != "clean"
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title="{grade} product information", number=f"PI-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{idx + 1}.0", days=-150 + 20 * (idx % 5), zh=zh,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{product.grade} - {fam.label}", level=1))
    doc.add(Block("para", fam.variants[product.variant]))
    for group, cs in groups(_listed(ctx, fam, product, 0.3)):
        doc.add(Block("heading", group, level=2))
        for c in cs:
            label, tags = _label(ctx, c, bilingual=zh)
            w = _guar(ctx, c, product, [*tags, "KEY_VALUE_LIST"])
            cond = f"  [{_cond(c)}]" if c.context and tier != "clean" else ""
            line = _dots(label.replace("\n", " / "), w.text) + cond
            doc.add(Block("para", line, facts=[_fid(ctx, c)]))
    doc.doc_nuisances.append("KEY_VALUE_LIST")
    if tier != "clean":
        doc.add(Block("heading", "Processing and storage", level=2))
        fill(ctx, "Processing", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", f"Values are guaranteed limits. {DISCLAIMER}"))
    return doc


def ds_grouped(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One table with merged group-header rows."""
    assert sup is not None
    zh = sup.style == "CN_BILINGUAL" and tier != "clean"
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title="Technical specification {grade}", number=f"TS-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"R{idx}", days=-140 + 15 * (idx % 5), zh=zh,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", doc.title, level=1))
    rows = [["Characteristic", "Value", "Unit", "Method"]]
    spans: list[tuple[int, int, int, int]] = []
    row_facts: dict[int, list[str]] = {}
    for group, cs in groups(_listed(ctx, fam, product, 0.25)):
        rows.append([group, "", "", ""])
        spans.append((0, len(rows) - 1, 3, len(rows) - 1))
        for k, c in enumerate(cs):
            label, tags = _label(ctx, c, bilingual=zh)
            w = _guar(ctx, c, product, [*tags, "GROUPED_TABLE"], unit_in_text=False)
            method = _cond(c) or STANDARDS[fam.code][k % 4]
            rows.append([label, w.text, _unit_cell(w, c, zh), method])
            row_facts[len(rows) - 1] = [_fid(ctx, c)]
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, spans=spans))
    doc.doc_nuisances.extend(["GROUPED_TABLE", "MERGED_CELLS"])
    if tier != "clean":
        doc.add(Block("heading", "Storage and handling", level=2))
        fill(ctx, "Handling", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def ds_product_columns(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Series sheet: one column per grade, including decoy grades."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} series data sheet", number=f"SDS-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"V{idx + 2}", days=-160 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc = ctx.doc
    n_decoys = {"clean": 1, "realistic": 2, "hard": 3}[tier]
    cols = _grade_columns(world, sup, product, n_decoys, "S")
    doc.add(Block("heading", f"{fam.label} series", level=1))
    names = ", ".join(g for g, _, _ in cols)
    doc.add(Block("para", f"Grades listed: {names}. Select the column of the ordered grade."))
    rows = [["Property", "Unit", *[g for g, _, _ in cols]]]
    row_facts: dict[int, list[str]] = {}
    for c in _listed(ctx, fam, product, 0.2):
        label, tags = _label(ctx, c)
        cells, target = [], None
        written: list[Written | None] = []
        for col in cols:
            text, w = _cell(ctx, c, col)
            cells.append(text)
            written.append(w)
            if _is_target(col, product):
                target = w
        if target is None:
            continue
        cells = _unit_cells(cells, written, _unit_cell(target, c, False))
        req = product.values[c.ctq_id].guaranteed
        _state(
            ctx, c, req, ir.GUARANTEED, target, [*tags, "PRODUCT_COLUMNS", "DISTRACTOR_PRODUCTS"]
        )
        rows.append([label, _unit_cell(target, c, False), *cells])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, small=True))
    doc.doc_nuisances.extend(["PRODUCT_COLUMNS", "DISTRACTOR_PRODUCTS"])
    if tier == "hard":
        doc.add(Block("heading", "Notes", level=2))
        fill(ctx, "Note", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def ds_prose(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Holdout: brochure prose in two columns, several values per paragraph."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} product brochure", number=f"BR-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-170 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{product.grade}: performance you can rely on", level=1))
    children: list[Block] = []
    for group, cs in groups(_listed(ctx, fam, product, 0.35)):
        children.append(Block("heading", group))
        sentences, facts = [], []
        for c in cs:
            w = _guar(ctx, c, product, ["PROSE_VALUE", "TWO_COLUMN"])
            cond = f" ({_cond(c)})" if c.context and ctx.rng.random() < 0.6 else ""
            name = c.aliases_en[0]
            sentences.append(f"{name[:1].upper()}{name[1:]}: {w.text}{cond}.")
            facts.append(_fid(ctx, c))
        children.append(Block("para", " ".join(sentences), facts=facts))
    children.append(
        Block(
            "para",
            "Backed by long-term reliability testing, a 12-year product warranty and "
            "support for 30-year module performance warranties.",
        )
    )
    doc.add(Block("columns", children=children))
    doc.doc_nuisances.extend(["TWO_COLUMN", "PROSE_VALUE", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier catalogue


def cat_matrix(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Selection guide: grade-comparison tables split across pages, plus long guidelines."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} selection guide", number=f"SG-{sup.supplier_id}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-100, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{fam.label} selection guide", level=1))
    fill(ctx, "About us", pages_for(tier, idx, (3, 5, 9), 2, max_pages // 3))
    n_decoys = {"clean": 3, "realistic": 6, "hard": 10}[tier]
    cols = _grade_columns(world, sup, product, n_decoys, "M")
    listed = _listed(ctx, fam, product, 0.15)
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Comparison of grades", level=2))
    per = 4
    for start in range(0, len(cols), per):
        chunk = cols[start : start + per]
        rows = [["Property", "Unit", *[g for g, _, _ in chunk]]]
        row_facts: dict[int, list[str]] = {}
        for c in listed:
            label, tags = _label(ctx, c)
            cells, target = [], None
            written: list[Written | None] = []
            for col in chunk:
                text, w = _cell(ctx, c, col)
                cells.append(text)
                written.append(w)
                if _is_target(col, product):
                    target = w
            cells = _unit_cells(cells, written, display_unit(c.unit) or "-")
            rows.append([label, display_unit(c.unit) or "-", *cells])
            if target is not None:
                req = product.values[c.ctq_id].guaranteed
                extra = [*tags, "PRODUCT_COLUMNS", "DISTRACTOR_PRODUCTS"]
                _state(ctx, c, req, ir.GUARANTEED, target, extra)
                row_facts[len(rows) - 1] = [_fid(ctx, c)]
        doc.add(Block("para", f"Table {start // per + 1}" + (" (continued)" if start else "")))
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, small=True))
    doc.doc_nuisances.extend(["PRODUCT_COLUMNS", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Processing guidelines", level=2))
    fill(ctx, "Guideline", pages_for(tier, idx, (2, 6, 12), 3, max_pages // 2))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def cat_cards(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Holdout: one key-value card per grade, many decoy grades."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} product cards", number=f"PC-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-95, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{fam.label} product cards", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 4, 8), 2, max_pages // 3))
    n_decoys = {"clean": 4, "realistic": 8, "hard": 14}[tier]
    cols = _grade_columns(world, sup, product, n_decoys, "C")
    listed = _listed(ctx, fam, product, 0.2)
    for grade, p, decoy in cols:
        doc.add(Block("heading", f"Card: {grade}", level=2))
        for c in listed:
            facts: list[str] = []
            if p is not None and c.ctq_id in p.values:
                req = p.values[c.ctq_id].guaranteed
                w = _wreq(ctx, c, req)  # unit inside the value text, as cards print it
                text = w.text
                if p.product_id == product.product_id:
                    _state(ctx, c, req, ir.GUARANTEED, w, ["PRODUCT_CARDS", "DISTRACTOR_PRODUCTS"])
                    facts = [_fid(ctx, c)]
            elif decoy is not None and c.ctq_id in decoy:
                text = f"{decoy[c.ctq_id]} {display_unit(c.unit) or ''}".strip()
            else:
                continue
            doc.add(Block("para", _dots(c.aliases_en[-1], text, 40), facts=facts))
    doc.doc_nuisances.extend(["PRODUCT_CARDS", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier quality spec


def qs_clauses(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Enterprise product standard: numbered requirement clauses, long inspection rules."""
    assert sup is not None
    zh = sup.style == "CN_BILINGUAL"
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title="Enterprise product standard {grade}",
        number=f"Q/{fam.prefix}{sup.supplier_id[-2:]}-{2024 + idx % 2}", revision=f"B{idx}",
        days=-300 + 30 * (idx % 5), zh=zh,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{doc.title} ({doc.doc_number})", level=1))
    doc.add(Block("heading", "1 Scope", level=2))
    doc.add(Block("para", f"1.1 Applies to {product.grade} ({fam.variants[product.variant]})."))
    doc.add(Block("heading", "3 Terms and general", level=2))
    fill(ctx, "3", pages_for(tier, idx, (2, 3, 5), 1, max_pages // 4))
    doc.add(Block("heading", "4 Requirements", level=2))
    for k, c in enumerate(_listed(ctx, fam, product, 0.1, numeric=False), start=1):
        label, tags = _label(ctx, c, bilingual=zh)
        w = _guar(ctx, c, product, [*tags, "CLAUSE_LIST"])
        method = _cond(c) or STANDARDS[fam.code][k % 4]
        tail = "" if c.kind == "ATTESTATION" else f"; test per {method}"
        text = f"4.{k} {label.replace(chr(10), ' ')}: {w.text}{tail}."
        doc.add(Block("para", text, facts=[_fid(ctx, c)]))
    doc.doc_nuisances.extend(["CLAUSE_LIST", "DISTRACTOR_NUMBERS"])
    doc.add(Block("heading", "5 Inspection rules", level=2))
    fill(ctx, "5", pages_for(tier, idx, (2, 6, 10), 2, max_pages // 3))
    doc.add(Block("heading", "6 Marking, packing, transport and storage", level=2))
    fill(ctx, "6", pages_for(tier, idx, (1, 2, 5), 1, max_pages // 4))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def qs_split(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Holdout: requirement table and test-method table joined only by item number."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title="Specification and test methods {grade}",
        number=f"STM-{sup.supplier_id[-3:]}-{idx + 1}", revision=f"{idx + 1}",
        days=-280 + 25 * (idx % 5), zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", doc.title, level=1))
    listed = _listed(ctx, fam, product, 0.1)
    rows = [["Item No.", "Characteristic", "Requirement"]]
    row_facts: dict[int, list[str]] = {}
    for k, c in enumerate(listed, start=1):
        label, tags = _label(ctx, c)
        w = _guar(ctx, c, product, [*tags, "SPLIT_TABLES"])
        rows.append([f"{fam.prefix}-{k:02d}", label, w.text])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
    doc.add(Block("heading", "Table 1 - Requirements", level=2))
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.add(Block("heading", "General conditions", level=2))
    fill(ctx, "2", pages_for(tier, idx, (1, 4, 8), 2, max_pages // 3))
    methods = [["Item No.", "Test method", "Conditions", "Frequency"]]
    method_refs: dict[int, list[tuple[str, str]]] = {}
    for k, c in enumerate(listed, start=1):
        freq = "each lot" if "COA" in c.evidence else "yearly"
        methods.append([f"{fam.prefix}-{k:02d}", STANDARDS[fam.code][k % 4], _cond(c) or "-", freq])
        if doc.facts[_fid(ctx, c)].status != ir.NOT_STATED:
            method_refs[len(methods) - 1] = [("CONTEXT", _fid(ctx, c))]
    doc.add(Block("heading", "Table 2 - Test methods", level=2))
    doc.add(Block("table", rows=methods, header_rows=1, row_refs=method_refs))
    doc.doc_nuisances.extend(["SPLIT_TABLES", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ buyer purchase spec


def _ps_ctx(world: World, fam: Family, idx: int, tier: str, title: str) -> tuple[Ctx, date]:
    issued = world.base_date - timedelta(days=60) + timedelta(days=7 * idx)
    ctx = _buyer_ctx(
        world, fam, "BUYER_PURCHASE_SPEC", "PS", idx, tier, title, issued, f"{idx + 1:02d}"
    )
    doc = ctx.doc
    doc.header_footer = (
        f"{BUYER} {doc.doc_number}",
        f"Rev {doc.revision}",
        "CONFIDENTIAL - " + DISCLAIMER,
    )
    doc.doc_nuisances.append("HEADER_FOOTER")
    return ctx, issued


def ps_annex(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Body clauses refer to annex tables; a later annex supersedes one table value."""
    ctx, issued = _ps_ctx(world, fam, idx, tier, f"Technical purchase specification - {fam.label}")
    doc = ctx.doc
    variant = doc.target_variant or ""
    cover(ctx, fam.variants[variant], issued)
    applicable = [c for c in fam.ctqs if c.applies_to(variant)]
    numeric = [c for c in applicable if c.kind != "ATTESTATION"]
    candidates = [c for c in numeric if c.comparator in ("MIN", "MAX")]
    override = None
    if candidates and tier != "clean":
        override = candidates[ctx.rng.randrange(len(candidates))]
    pool = [c for c in numeric if c is not override and c.kind == "NUMERIC"]
    picked = ctx.rng.sample(pool, min({"clean": 1, "realistic": 2, "hard": 3}[tier], len(pool)))
    pages = pages_for(tier, idx, (5, 10, 26), 4, max_pages - 32)
    plan = plan_scatter(ctx.rng, "1", pages * CLAUSES_PER_PAGE, len(picked))
    scattered = {c.ctq_id: plan.number(j) for j, c in enumerate(picked)}
    doc.add(Block("heading", "Part 1 - General, quality and commercial conditions", level=2))
    reqs = [world.requirement(c, variant, issued) for c in picked]
    emit_scatter(
        doc, plan, [scatter_statement(ctx, c, r) for c, r in zip(picked, reqs, strict=True)]
    )
    doc.doc_nuisances.extend(["COMMERCIAL_PREAMBLE", "DISTRACTOR_NUMBERS"])
    grouped = groups(numeric)
    table_no = {g: f"A.{n}" for n, (g, _) in enumerate(grouped, start=1)}
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Part 3 - Technical requirements", level=2))
    for k, c in enumerate(applicable, start=1):
        if c.kind == "ATTESTATION":
            req = world.requirement(c, variant, issued)
            w = _wreq(ctx, c, req)
            doc.add(Block("para", f"3.{k} {c.name}: {w.text}.", facts=[_fid(ctx, c)]))
            _state(ctx, c, req, ir.REQUIREMENT, w, [])
        else:
            ref = table_no[group_of(c)]
            doc.add(
                Block(
                    "para",
                    f"3.{k} {c.name} shall comply with Table {ref} of Annex A.",
                    refs=[("POINTER", _fid(ctx, c))],
                )
            )
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Annex A - Characteristic values", level=2))
    for g, cs in grouped:
        rows = [["Characteristic", "Requirement", "Condition", "Class"]]
        row_facts: dict[int, list[str]] = {}
        row_refs: dict[int, list[tuple[str, str]]] = {}
        for c in cs:
            req = world.requirement(c, variant, issued)
            label, tags = _label(ctx, c)
            if c.ctq_id in scattered:
                cond = _cond(c) or "-"
                rows.append(
                    [label, f"see clause {scattered[c.ctq_id]}", cond, CLASS_CODE[c.criticality]]
                )
                row_refs[len(rows) - 1] = [("POINTER", _fid(ctx, c))]
                continue
            shown = _wreq(ctx, c, _shift(c, req, -1) if c is override else req)
            rows.append([label, shown.text, _cond(c) or "-", CLASS_CODE[c.criticality]])
            if c is override:
                row_refs[len(rows) - 1] = [("SUPERSEDED", _fid(ctx, c))]
            else:
                row_facts[len(rows) - 1] = [_fid(ctx, c)]
                _state(ctx, c, req, ir.REQUIREMENT, shown, [*tags, "CROSS_REFERENCE"])
        doc.add(Block("para", f"Table {table_no[g]} - {g}"))
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, row_refs=row_refs))
    doc.doc_nuisances.append("CROSS_REFERENCE")
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Annex B - Documentation and records", level=2))
    fill(ctx, "B", pages_for(tier, idx, (1, 3, 6), 2, 8))
    doc.add(Block("heading", "Annex C - Packing and logistics", level=2))
    fill(ctx, "C", pages_for(tier, idx, (1, 2, 4), 1, 5))
    if override is not None:
        req = world.requirement(override, variant, issued)
        w = _wreq(ctx, override, req)
        doc.add(Block("heading", "Annex D - Supersessions", level=2))
        text = (
            f"D.1 In Table {table_no[group_of(override)]}, the requirement for "
            f"{override.name.lower()} is replaced by: {w.text}. This annex takes precedence "
            "over Annex A."
        )
        doc.add(Block("para", text, facts=[_fid(ctx, override)]))
        _state(ctx, override, req, ir.REQUIREMENT, w, ["ANNEX_OVERRIDE", "CROSS_REFERENCE"])
        doc.doc_nuisances.append("ANNEX_OVERRIDE")
    return doc


def ps_gtp(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Holdout: tender whose requirements appear only in a technical-particulars schedule."""
    ctx, issued = _ps_ctx(world, fam, idx, tier, f"Tender specification - {fam.label}")
    doc = ctx.doc
    variant = doc.target_variant or ""
    cover(ctx, fam.variants[variant], issued)
    doc.add(Block("heading", "Section 1 - Instructions to bidders", level=2))
    fill(ctx, "1", pages_for(tier, idx, (5, 10, 18), 3, max_pages - 16))
    doc.doc_nuisances.extend(["COMMERCIAL_PREAMBLE", "DISTRACTOR_NUMBERS"])
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Schedule 5 - Guaranteed technical particulars", level=2))
    doc.add(Block("para", "Bidders complete the last column. The purchaser's column is binding."))
    rows = [["S. No.", "Particular", "Unit", "Purchaser's requirement", "Bidder's value"]]
    row_facts: dict[int, list[str]] = {}
    for k, c in enumerate([x for x in fam.ctqs if x.applies_to(variant)], start=1):
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        if c.criticality == "MINOR" and c.kind == "NUMERIC" and ctx.rng.random() < 0.5:
            rows.append([str(k), label, display_unit(c.unit) or "-", "Bidder to specify", ""])
            f = doc.facts[_fid(ctx, c)]
            f.status, f.text = ir.PLACEHOLDER, "Bidder to specify"
            f.nuisances.append("BIDDER_FILL_IN")
        else:
            w = _wreq(ctx, c, req, unit_in_text=False)
            rows.append([str(k), label, _unit_cell(w, c, False), w.text, ""])
            _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "GTP_SCHEDULE"])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.doc_nuisances.extend(["GTP_SCHEDULE", "BIDDER_FILL_IN"])
    doc.add(Block("heading", "Schedule 6 - Deviations and commercial schedule", level=2))
    fill(ctx, "6", pages_for(tier, idx, (1, 3, 6), 2, max_pages // 4))
    return doc


# ================================================================ buyer IQC standard


def _iqc_ctx(world: World, fam: Family, idx: int, tier: str, title: str) -> tuple[Ctx, date]:
    issued = world.base_date + timedelta(days=10 * idx)
    ctx = _buyer_ctx(
        world, fam, "BUYER_IQC_STANDARD", "IQC", idx, tier, title, issued, f"{idx + 1}.0"
    )
    return ctx, issued


def iqc_form(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Work instruction: one small form per inspection item."""
    ctx, issued = _iqc_ctx(world, fam, idx, tier, f"Inspection work instruction - {fam.label}")
    doc = ctx.doc
    variant = doc.target_variant or ""
    doc.add(Block("heading", f"Inspection work instruction {doc.doc_number}", level=1))
    doc.add(Block("heading", "1 Purpose, scope and sampling", level=2))
    fill(ctx, "1", pages_for(tier, idx, (1, 2, 4), 1, max_pages // 4))
    doc.add(Block("heading", "2 Inspection items", level=2))
    items = [c for c in fam.ctqs if c.applies_to(variant) and "IQC" in c.evidence]
    for k, c in enumerate(items, start=1):
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        w = _wreq(ctx, c, req)
        doc.add(Block("heading", f"2.{k} {label}", level=3))
        rows = [
            ["Requirement", w.text],
            ["Method", _cond(c) or "per drawing"],
            ["Sample", "per sampling plan"],
            ["Class", CLASS_CODE[c.criticality]],
            ["Record", "IQC report"],
        ]
        doc.add(Block("table", rows=rows, row_facts={0: [_fid(ctx, c)]}, col_widths=[1, 3]))
        _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "FORM_LAYOUT"])
    doc.doc_nuisances.extend(["FORM_LAYOUT", "DISTRACTOR_NUMBERS"])
    doc.add(Block("heading", "3 Records and escalation", level=2))
    fill(ctx, "3", pages_for(tier, idx, (2, 5, 7), 2, max_pages // 3))
    return doc


def iqc_matrix(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Control plan: each requirement sits in the column of its inspection stage."""
    ctx, issued = _iqc_ctx(world, fam, idx, tier, f"Control plan - {fam.label}")
    doc = ctx.doc
    doc.fmt = "xlsx" if idx % 2 == 1 else "pdf"
    variant = doc.target_variant or ""
    doc.add(Block("heading", f"Control plan {doc.doc_number}", level=1))
    rows = [["Characteristic", "Incoming (each lot)", "Periodic (quarterly)", "Type test (yearly)"]]
    row_facts: dict[int, list[str]] = {}
    for c in [x for x in fam.ctqs if x.applies_to(variant)]:
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        w = _wreq(ctx, c, req)
        col = 0 if "IQC" in c.evidence else (2 if "TYPE_TEST" in c.evidence else 1)
        cells = ["-", "-", "-"]
        cells[col] = w.text
        rows.append([label, *cells])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
        _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "STAGE_MATRIX"])
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.doc_nuisances.extend(["STAGE_MATRIX", "DISTRACTOR_NUMBERS"])
    doc.add(Block("heading", "Reaction plan", level=2))
    fill(ctx, "4", pages_for(tier, idx, (1, 2, 5), 1, max_pages // 3))
    return doc


# ================================================================ standard-like reference


def _std_ctx(world: World, fam: Family, idx: int, tier: str) -> tuple[Ctx, date]:
    issued = date(2022 + idx % 4, 5, 1)
    title = f"Specification for {fam.label} (synthetic standard)"
    rev = chr(65 + idx % 26)
    ctx = _buyer_ctx(world, fam, "STANDARD_REFERENCE", "STD", idx, tier, title, issued, rev)
    ctx.doc.issuer, ctx.doc.issuer_role = "Synthetic Standards Committee", "STANDARD_BODY"
    return ctx, issued


def std_per_class(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One table per grade; the default grade is stated only in a clause."""
    ctx, issued = _std_ctx(world, fam, idx, tier)
    doc = ctx.doc
    variant = doc.target_variant or ""
    doc.add(Block("heading", f"{doc.doc_number}:{doc.revision} {doc.title}", level=1))
    doc.add(Block("heading", "Introduction", level=2))
    fill(ctx, "0", pages_for(tier, idx, (4, 6, 10), 2, max_pages // 3))
    doc.add(
        Block(
            "para",
            "5.1 Grades. Three grades are specified in Tables 2 to 4. Where the order does "
            "not name a grade, grade 2 applies.",
        )
    )
    listed = [c for c in fam.ctqs if c.applies_to(variant) and c.kind == "NUMERIC"]
    for grade in (1, 2, 3):
        rows = [["Characteristic", "Requirement", "Test"]]
        row_facts: dict[int, list[str]] = {}
        for k, c in enumerate(listed, start=1):
            req = world.requirement(c, variant, issued)
            label, tags = _label(ctx, c)
            if grade == 2:
                w = _wreq(ctx, c, req)
                _state(ctx, c, req, ir.REFERENCE, w, [*tags, "CLASS_TABLES"])
                row_facts[len(rows)] = [_fid(ctx, c)]
                rows.append([label, w.text, f"6.{k}"])
            else:
                rows.append([label, _wreq(ctx, c, _shift(c, req, grade - 2)).text, f"6.{k}"])
        doc.add(Block("heading", f"Table {grade + 1} - Grade {grade}", level=3))
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.doc_nuisances.extend(["CLASS_TABLES", "PURCHASER_OPTION", "DISTRACTOR_NUMBERS"])
    doc.add(Block("heading", "6 Test methods", level=2))
    fill(ctx, "6", pages_for(tier, idx, (2, 6, 14), 3, max_pages // 2))
    return doc


def std_clauses(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Class requirements as deep-numbered sub-clauses, no table."""
    ctx, issued = _std_ctx(world, fam, idx, tier)
    doc = ctx.doc
    variant = doc.target_variant or ""
    doc.add(Block("heading", f"{doc.doc_number}{doc.revision} {doc.title}", level=1))
    doc.add(Block("heading", "1 Scope and general", level=2))
    fill(ctx, "1", pages_for(tier, idx, (4, 6, 10), 2, max_pages // 3))
    doc.add(
        Block(
            "para",
            "4.1 Classes. Requirements differ by class A, B and C. Unless the purchaser "
            "specifies otherwise, class B applies.",
        )
    )
    numeric = [x for x in fam.ctqs if x.applies_to(variant) and x.kind == "NUMERIC"]
    for k, c in enumerate(numeric, start=2):
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        doc.add(Block("para", f"4.{k} {label}."))
        for j, cls in enumerate("ABC", start=1):
            if cls == "B":
                w = _wreq(ctx, c, req)
                doc.add(Block("para", f"4.{k}.{j} Class {cls}: {w.text}.", facts=[_fid(ctx, c)]))
                _state(ctx, c, req, ir.REFERENCE, w, [*tags, "CLASS_CLAUSES", "DEEP_NUMBERING"])
            else:
                other = _wreq(ctx, c, _shift(c, req, j - 2)).text
                doc.add(Block("para", f"4.{k}.{j} Class {cls}: {other}."))
    doc.doc_nuisances.extend(
        ["CLASS_CLAUSES", "DEEP_NUMBERING", "PURCHASER_OPTION", "DISTRACTOR_NUMBERS"]
    )
    doc.add(Block("heading", "Annex A (informative)", level=2))
    fill(ctx, "A", pages_for(tier, idx, (2, 6, 14), 3, max_pages // 2))
    return doc


# ================================================================ drawing sheet


def dwg_table(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Dimensions shown as letters on the part, values in a dimension table."""
    doc = build_drawing(world, fam, idx, tier)
    assert doc.drawing is not None
    table = [("DIM", "DESCRIPTION", "VALUE")]
    callouts = []
    for k, d in enumerate(doc.drawing["dims"]):
        name, _, value = str(d["text"]).partition(": ")
        table.append((chr(65 + k), name, value))
        callouts.append({"text": chr(65 + k), "rotate": False, "row": k})
    doc.drawing["dims"] = callouts
    doc.drawing["dim_table"] = table
    doc.doc_nuisances = [n for n in doc.doc_nuisances if n != "ROTATED_TEXT"]
    doc.doc_nuisances.append("DIMENSION_TABLE")
    for f in doc.facts.values():
        f.nuisances = [n for n in f.nuisances if n != "ROTATED_TEXT"]
        if f.status != ir.NOT_STATED and f.comparator == "NOMINAL_TOL":
            f.nuisances.append("DIMENSION_TABLE")
    return doc


# ================================================================ amendment notice

_PATCH = re.compile(r'^Clause (\S+) \((.+)\): delete "(.*)" and substitute "(.*)"\.$')


def _patch(doc: Doc) -> tuple[Block, re.Match[str]] | None:
    block = next((b for b in doc.blocks if b.facts), None)
    if block is None:
        return None
    m = _PATCH.match(block.text)
    if m is None:  # pragma: no cover - guards a change in build_amendment wording
        raise ValueError(f"unexpected amendment wording: {block.text}")
    return block, m


def amd_ecn(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Engineering change notice: a was / is table."""
    doc = build_amendment(world, fam, idx, tier)
    rng = rng_for(world.seed, "v3-amd-ecn", doc.doc_id)
    rows = [["Item", "Document / clause", "Was", "Is", "Effective", "Reason"]]
    row_facts: dict[int, list[str]] = {}
    found = _patch(doc)
    if found is not None:
        block, m = found
        f = doc.facts[block.facts[0]]
        reason = rng.choice(["Field returns", "Supplier capability", "Customer request"])
        where = f"{doc.amends} cl. {m.group(1)} ({m.group(2)})"
        rows.append(["1", where, m.group(3), m.group(4), f.effective or "", reason])
        row_facts[1] = list(block.facts)
        f.nuisances.append("CHANGE_NOTICE_FORM")
    rows.append(
        [
            str(len(rows)),
            f"{doc.amends} Annex A",
            "Retention 5 years",
            "10 years",
            "on issue",
            "Audit",
        ]
    )
    blocks = [*doc.blocks[:2], Block("heading", "Engineering change notice", level=2)]
    blocks.append(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    n = {"clean": 14, "realistic": 22, "hard": 34}[tier]
    blocks += [Block("para", p) for p in _filler(random.Random(rng.random()), "2", n)]
    blocks.append(Block("footnote", DISCLAIMER))
    doc.blocks = blocks
    doc.doc_nuisances.append("CHANGE_NOTICE_FORM")
    return doc


def amd_revised_table(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """The requirement table is reissued in full; changed rows are marked."""
    doc = build_amendment(world, fam, idx, tier)
    variant = doc.target_variant or ""
    found = _patch(doc)
    amended_id = found[0].facts[0] if found else None
    effective = world.base_date + timedelta(days=200)
    if amended_id is not None:
        effective = date.fromisoformat(doc.facts[amended_id].effective or "")
    rng = rng_for(world.seed, "v3-amd-rev", doc.doc_id)
    ctx = Ctx(doc, rng, _style(tier, "EN_INTL", rng, doc.language.startswith("zh")), tier)
    rows = [["Clause", "Characteristic", "Requirement"]]
    row_facts: dict[int, list[str]] = {}
    for k, c in enumerate(fam.ctqs, start=1):
        if not c.applies_to(variant) or c.kind == "ATTESTATION":
            continue
        fid = _fid(ctx, c)
        if found is not None and fid == amended_id:
            rows.append([f"4.2.{k}", c.name, f"{found[1].group(4)} (revised)"])
            doc.facts[fid].nuisances.append("REVISED_TABLE")
        else:
            req = world.requirement(c, variant, effective)
            w = _wreq(ctx, c, req)
            rows.append([f"4.2.{k}", c.name, w.text])
            _state(ctx, c, req, ir.REQUIREMENT, w, ["REVISED_TABLE"])
        row_facts[len(rows) - 1] = [fid]
    intro = (
        f"Table 4.3 of {doc.amends} is withdrawn and replaced by the following table. "
        "Changed rows are marked (revised)."
    )
    doc.blocks = [
        *doc.blocks[:3],
        Block("para", intro),
        Block("table", rows=rows, header_rows=1, row_facts=row_facts),
        Block("heading", "Reason for change and implementation", level=2),
    ]
    n = {"clean": 14, "realistic": 22, "hard": 34}[tier]
    doc.blocks += [Block("para", p) for p in _filler(rng, "3", n)]
    doc.blocks.append(Block("footnote", DISCLAIMER))
    doc.doc_nuisances = [n for n in doc.doc_nuisances if n != "EDITORIAL_ONLY"]
    doc.doc_nuisances.append("REVISED_TABLE")
    return doc


# ================================================================ COA / certificate


def _results_table(doc: Doc) -> Block:
    return next(b for b in doc.blocks if b.kind == "table" and b.header_rows == 1)


def coa_transposed(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Results transposed: one column per test item, four items per table."""
    assert sup is not None
    doc = build_coa(world, fam, sup, idx, tier)
    doc.fmt = "pdf"
    table = _results_table(doc)
    items = table.rows[1:]
    blocks: list[Block] = []
    for start in range(0, len(items), 4):
        chunk = items[start : start + 4]
        rows = [
            ["Item", *[r[0].replace("\n", " ") for r in chunk]],
            ["Unit", *[r[1] for r in chunk]],
            ["Specification", *[r[2] for r in chunk]],
            ["Result", *[r[3] for r in chunk]],
            ["Judgement", *[r[4] for r in chunk]],
        ]
        facts = [
            fid for k in range(start, start + len(chunk)) for fid in table.row_facts.get(k + 1, [])
        ]
        blocks.append(Block("table", rows=rows, header_rows=1, facts=facts, small=True))
    i = doc.blocks.index(table)
    doc.blocks[i : i + 1] = blocks
    doc.doc_nuisances.append("TRANSPOSED_TABLE")
    for f in doc.facts.values():
        if f.status != ir.NOT_STATED:
            f.nuisances.append("TRANSPOSED_TABLE")
    return doc


def _nudge(value: str, rng: random.Random) -> str:
    comma = "," in value and "." not in value
    try:
        d = Decimal(value.replace(",", ".") if comma else value)
    except InvalidOperation:
        return value
    exp = d.as_tuple().exponent
    step = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
    out = str(d + step * rng.choice([-3, -2, -1, 1, 2, 3]))
    return out.replace(".", ",") if comma else out


def coa_multilot(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Holdout: one certificate for three lots; truth is the lot named as delivered."""
    assert sup is not None
    doc = build_coa(world, fam, sup, idx, tier)
    doc.fmt = "pdf"
    rng = rng_for(world.seed, "v3-multilot", doc.doc_id)
    table = _results_table(doc)
    lot = doc.doc_number.split("-", 1)[1]
    lots = [f"{lot}-{s}" for s in "ABC"]
    target = rng.randrange(3)
    rows = [["Item", "Unit", "Specification", *[f"Lot {x}" for x in lots]]]
    for r in table.rows[1:]:
        results = [r[3] if k == target else _nudge(r[3], rng) for k in range(3)]
        rows.append([r[0], r[1], r[2], *results])
    table.rows = rows
    info = next(b for b in doc.blocks if b.kind == "table" and b.header_rows == 0)
    info.rows.append(["Lot delivered", lots[target]])
    doc.doc_nuisances.append("MULTI_LOT")
    for f in doc.facts.values():
        if f.status != ir.NOT_STATED:
            f.nuisances.append("MULTI_LOT")
    return doc


# ================================================================ registry


def _supplier(fn: Callable[[World, Family, Supplier, int, str], Doc]) -> Builder:
    def run(
        world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
    ) -> Doc:
        assert sup is not None
        return fn(world, fam, sup, idx, tier)

    return run


def _buyer(fn: Callable[[World, Family, int, str], Doc]) -> Builder:
    def run(
        world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
    ) -> Doc:
        return fn(world, fam, idx, tier)

    return run


def _ps_body(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    return build_purchase_spec(world, fam, idx, tier, max_pages)


def _registry() -> dict[str, dict[str, Builder]]:
    return {
        "SUPPLIER_DATASHEET": {
            "DS-TABLE": _supplier(build_datasheet),
            "DS-KV": ds_key_value,
            "DS-GROUPED": ds_grouped,
            "DS-COLUMNS": ds_product_columns,
            "DS-PROSE": ds_prose,
        },
        "SUPPLIER_CATALOGUE": {
            "CAT-PAGES": _supplier(build_catalogue),
            "CAT-MATRIX": cat_matrix,
            "CAT-CARDS": cat_cards,
        },
        "SUPPLIER_QUALITY_SPEC": {
            "QS-TABLE": _supplier(build_quality_spec),
            "QS-CLAUSES": qs_clauses,
            "QS-SPLIT": qs_split,
        },
        "BUYER_PURCHASE_SPEC": {"PS-BODY": _ps_body, "PS-ANNEX": ps_annex, "PS-GTP": ps_gtp},
        "BUYER_IQC_STANDARD": {
            "IQC-TABLE": _buyer(build_iqc),
            "IQC-FORM": iqc_form,
            "IQC-MATRIX": iqc_matrix,
        },
        "STANDARD_REFERENCE": {
            "STD-MATRIX": _buyer(build_standard),
            "STD-TABLES": std_per_class,
            "STD-CLAUSES": std_clauses,
        },
        "DRAWING_SHEET": {"DWG-DIMS": _buyer(build_drawing), "DWG-TABLE": dwg_table},
        "AMENDMENT_NOTICE": {
            "AMD-PATCH": _buyer(build_amendment),
            "AMD-ECN": amd_ecn,
            "AMD-REVTABLE": amd_revised_table,
        },
        "COA_OR_CERT": {
            "COA-TABLE": _supplier(build_coa),
            "COA-TRANSPOSED": coa_transposed,
            "COA-MULTILOT": coa_multilot,
        },
        "BUYER_MODULE_SPEC": {"BOM-SECTIONS": bom_sections, "BOM-ANNEX": bom_annex},
    }


LAYOUTS: dict[str, dict[str, Builder]] = _registry()
# About 20 % of layout families (6 of 30); never used in the development split (decision 2a).
HOLDOUT_LAYOUTS = frozenset(
    {"DS-PROSE", "CAT-CARDS", "QS-SPLIT", "PS-GTP", "COA-MULTILOT", "BOM-ANNEX"}
)
SPLITS = ("dev", "holdout")


def dev_layouts(genre: str) -> list[str]:
    return [n for n in LAYOUTS[genre] if n not in HOLDOUT_LAYOUTS]


def pick_layout(genre: str, split: str, i: int, offset: int) -> str:
    # ``offset`` is the family index.
    """Deterministic rotation. The holdout split uses an unseen family for every other doc."""
    if split == "holdout":
        unseen = [n for n in LAYOUTS[genre] if n in HOLDOUT_LAYOUTS]
        if unseen and i % 2 == 0:
            return unseen[(i // 2) % len(unseen)]
    seen = dev_layouts(genre)
    # Tier rotates with (i + family + genre) mod 3; a factor 2 on the family offset keeps
    # three-family rotations from locking each layout to one tier.
    k = 2 if len(seen) % 3 == 0 else 1
    return seen[(i + k * offset) % len(seen)]
