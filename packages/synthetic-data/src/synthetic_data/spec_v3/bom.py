"""Module bill-of-materials specification (v3.1): one buyer document, five materials.

A PV-module purchase or design specification names every component and its requirements in
one long document. The reader must attribute each value to the right material: glass,
encapsulant and frame all state thicknesses in mm; module-level data (module size, system
voltage, fuse rating, mechanical load) look like component limits but are not CTQs.

The document's ``family`` is its primary material, which receives the full requirement table;
the other four materials state their critical CTQs and delegate the rest to their purchase
specification. ``Doc.families`` and ``Doc.target_variants`` list every material covered, and
there is one fact per applicable CTQ of every covered material.
"""

from __future__ import annotations

from datetime import date, timedelta

from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.ctq import Ctq, Family
from synthetic_data.spec_v3.genres import (
    DISCLAIMER,
    Ctx,
    _buyer_ctx,
    _cond,
    _fid,
    _label,
    _state,
    _wreq,
    emit_scatter,
    plan_scatter,
    scatter_statement,
)
from synthetic_data.spec_v3.ir import Block, Doc, Fact
from synthetic_data.spec_v3.sections import CLASS_CODE, CLAUSES_PER_PAGE, cover, fill, pages_for
from synthetic_data.spec_v3.world import BUYER, Supplier, World

MODULE_DATA = (
    ("Module dimensions (L x W x H)", "2382 x 1134 x 30 mm"),
    ("Module weight", "32.5 kg"),
    ("Rated power class", "580 to 600 W"),
    ("Maximum system voltage", "1500 V DC"),
    ("Maximum series fuse rating", "30 A"),
    ("Operating temperature", "-40 to +85 °C"),
    ("Design load (front / rear)", "5400 Pa / 2400 Pa"),
    ("Glass-glass laminate thickness", "2.0 + 2.0 mm"),
    ("Cell layout", "144 half-cells (6 x 24)"),
    ("Cable length (+ / -)", "300 mm / 300 mm"),
)


def spec_number(fam: Family, variant: str) -> str:
    return f"SYN-PS-{fam.prefix}-{list(fam.variants).index(variant) + 1:03d}"


def _ctx(world: World, fam: Family, idx: int, tier: str) -> tuple[Ctx, date, list[Family]]:
    issued = world.base_date - timedelta(days=90) + timedelta(days=11 * idx)
    title = "Module bill of materials and component specification"
    ctx = _buyer_ctx(
        world, fam, "BUYER_MODULE_SPEC", "BOM", idx, tier, title, issued, f"{idx + 1}.0"
    )
    doc = ctx.doc
    fams = list(world.register.families.values())
    doc.families = [f.code for f in fams]
    doc.target_variants = {fam.code: doc.target_variant or ""}
    for k, other in enumerate(fams):
        if other.code == fam.code:
            continue
        variant = list(other.variants)[(idx + k) % len(other.variants)]
        doc.target_variants[other.code] = variant
        for c in other.ctqs:
            if c.applies_to(variant):
                fid = f"{doc.doc_id}:{c.ctq_id}"
                doc.fact(Fact(fid, c.ctq_id, ir.NOT_STATED, unit=c.unit, context=dict(c.context)))
    doc.header_footer = (f"{BUYER} {doc.doc_number}", f"Rev {doc.revision}", DISCLAIMER)
    doc.doc_nuisances.extend(["HEADER_FOOTER", "MULTI_MATERIAL"])
    return ctx, issued, fams


def _module_part(ctx: Ctx, fams: list[Family]) -> None:
    doc = ctx.doc
    doc.add(Block("heading", "Part 2 - Module data", level=2))
    doc.add(Block("para", "2.1 The following module-level data apply to the complete module."))
    rows = [["Characteristic", "Value"], *[list(r) for r in MODULE_DATA]]
    doc.add(Block("table", rows=rows, header_rows=1))
    doc.doc_nuisances.append("MODULE_LEVEL_DISTRACTORS")


def _bom_table(
    ctx: Ctx,
    fams: list[Family],
    *,
    key_column: dict[str, list[Ctq]] | None,
    issued: date,
    world: World,
) -> None:
    doc = ctx.doc
    header = ["No.", "Component", "Specification", "Approved sources"]
    if key_column is not None:
        header.insert(3, "Key requirements")
    rows = [header]
    row_facts: dict[int, list[str]] = {}
    for k, f in enumerate(fams, start=1):
        variant = doc.target_variants[f.code]
        row = [f"{k}", f"{f.label} ({f.variants[variant].split(',')[0]})", spec_number(f, variant)]
        if key_column is not None:
            parts, fids = [], []
            for c in key_column.get(f.code, []):
                req = world.requirement(c, variant, issued)
                w = _wreq(ctx, c, req)
                parts.append(f"{c.aliases_en[-1]} {w.text}")
                _state(ctx, c, req, ir.REQUIREMENT, w, ["MULTI_VALUE_CELL", "MULTI_MATERIAL"])
                fids.append(_fid(ctx, c))
            row.append("; ".join(parts) or "-")
            if fids:
                row_facts[len(rows)] = fids
        row.append(f"{2 + k % 3} approved; see AVL")
        rows.append(row)
    doc.add(Block("heading", "Part 3 - Bill of materials", level=2))
    widths = [0.5, 2.4, 1.5, 4.6, 1.3] if key_column is not None else [0.5, 3.5, 1.6, 1.6]
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            small=True,
            col_widths=widths,
        )
    )
    if key_column is not None:
        doc.doc_nuisances.append("MULTI_VALUE_CELL")


def _component(
    ctx: Ctx,
    world: World,
    f: Family,
    issued: date,
    *,
    primary: bool,
    skip: set[str],
    section: str,
    scattered: dict[str, str],
) -> None:
    """One component section: full table (primary) or critical CTQs plus a delegation."""
    doc = ctx.doc
    variant = doc.target_variants[f.code]
    applicable = [c for c in f.ctqs if c.applies_to(variant) and c.ctq_id not in skip]
    doc.add(Block("heading", f"{section} {f.label}", level=3))
    stated = applicable if primary else [c for c in applicable if c.criticality == "CRITICAL"]
    attest = [c for c in stated if c.kind == "ATTESTATION"]
    rows = [["Characteristic", "Requirement", "Condition", "Class"]]
    row_facts: dict[int, list[str]] = {}
    row_refs: dict[int, list[tuple[str, str]]] = {}
    for c in [x for x in stated if x.kind != "ATTESTATION"]:
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        if c.ctq_id in scattered:
            ref = f"see clause {scattered[c.ctq_id]}"
            rows.append([label, ref, _cond(c) or "-", CLASS_CODE[c.criticality]])
            row_refs[len(rows) - 1] = [("POINTER", _fid(ctx, c))]
            continue
        w = _wreq(ctx, c, req)
        rows.append([label, w.text, _cond(c) or "-", CLASS_CODE[c.criticality]])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
        _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "MULTI_MATERIAL"])
    if len(rows) > 1:
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, row_refs=row_refs))
    for c in attest:
        req = world.requirement(c, variant, issued)
        w = _wreq(ctx, c, req)
        doc.add(Block("para", f"{c.name}: {w.text}.", facts=[_fid(ctx, c)]))
        _state(ctx, c, req, ir.REQUIREMENT, w, ["MULTI_MATERIAL"])
    if primary:
        return
    rest = [c for c in applicable if c not in stated]
    if not rest:
        return
    target = spec_number(f, variant)
    fids = [_fid(ctx, c) for c in rest]
    doc.add(
        Block(
            "para",
            f"All other requirements for the {f.label.lower()}: as per {target}, latest revision.",
            facts=fids,
        )
    )
    for c in rest:
        fact = doc.facts[_fid(ctx, c)]
        fact.status, fact.delegated_to = ir.DELEGATED, target
        fact.nuisances.extend(["DELEGATED_VALUE", "MULTI_MATERIAL"])
    doc.doc_nuisances.append("DELEGATED_VALUE")


def _build(world: World, fam: Family, idx: int, tier: str, max_pages: int, annex: bool) -> Doc:
    ctx, issued, fams = _ctx(world, fam, idx, tier)
    doc = ctx.doc
    cover(ctx, "Bifacial glass-glass TOPCon module, 144 half-cells", issued)
    doc.add(Block("heading", "Part 1 - General, commercial and quality conditions", level=2))
    variant = doc.target_variant or ""
    pool = [c for c in fam.ctqs if c.applies_to(variant) and c.kind == "NUMERIC"]
    picked = ctx.rng.sample(pool, min({"clean": 1, "realistic": 2, "hard": 3}[tier], len(pool)))
    pages = pages_for(tier, idx, (8, 16, 30), 5, max_pages - 26)
    plan = plan_scatter(ctx.rng, "1", pages * CLAUSES_PER_PAGE, len(picked))
    scattered = {c.ctq_id: plan.number(j) for j, c in enumerate(picked)}
    reqs = [world.requirement(c, variant, issued) for c in picked]
    statements = [scatter_statement(ctx, c, r) for c, r in zip(picked, reqs, strict=True)]
    emit_scatter(doc, plan, statements)
    doc.doc_nuisances.extend(["COMMERCIAL_PREAMBLE", "DISTRACTOR_NUMBERS"])
    doc.add(Block("pagebreak"))
    _module_part(ctx, fams)
    key: dict[str, list[Ctq]] | None = None
    if annex:
        key = {}
        for f in fams:
            variant = doc.target_variants[f.code]
            crit = [
                c
                for c in f.ctqs
                if c.applies_to(variant) and c.criticality == "CRITICAL" and c.kind == "NUMERIC"
            ]
            key[f.code] = crit[:2]
    _bom_table(ctx, fams, key_column=key, issued=issued, world=world)
    doc.add(Block("pagebreak"))
    heading = "Annex A - Component requirements" if annex else "Part 4 - Component requirements"
    doc.add(Block("heading", heading, level=2))
    if annex:
        doc.add(Block("para", "Key requirements in Part 3 are not repeated here."))
    for k, f in enumerate(fams, start=1):
        skip = {c.ctq_id for c in (key or {}).get(f.code, [])}
        section = f"A.{k}" if annex else f"4.{k}"
        primary = f.code == fam.code
        _component(
            ctx,
            world,
            f,
            issued,
            primary=primary,
            skip=skip,
            section=section,
            scattered=scattered if primary else {},
        )
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Part 5 - Approval, change control and records", level=2))
    fill(ctx, "5", pages_for(tier, idx, (2, 4, 8), 2, 8))
    return doc


def bom_sections(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """BOM table, then one requirement section per component."""
    return _build(world, fam, idx, tier, max_pages, annex=False)


def bom_annex(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Holdout: key requirements packed into a BOM-table cell, the rest in annexes."""
    return _build(world, fam, idx, tier, max_pages, annex=True)
