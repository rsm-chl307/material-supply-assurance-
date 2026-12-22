# ruff: noqa: RUF001, RUF002  (deliberate full-width, dash and multiplication glyphs)
"""Genre builders: turn world-model truth into realistic document structures.

Nine genres, each modelled on forms observed in public documents (CA-052 §2, D1–D12):

========================  =================================================================
SUPPLIER_DATASHEET        1–2 p; typical vs guaranteed columns, disclaimers, sister-product
                          columns, chart beside table, two-column prose, ordering codes
SUPPLIER_CATALOGUE        6–20 p; several products, one per page, marketing claims that can
                          contradict the table, conditions in footnotes
SUPPLIER_QUALITY_SPEC     2–5 p; bilingual rows, standard delegation, defect tables, typos
BUYER_PURCHASE_SPEC       8–60 p; commercial preamble, per-page header/footer, deep
                          numbering, values in prose, variant columns, delegation to a
                          drawing, quality-plan placeholders, bidder fill-ins
BUYER_IQC_STANDARD        2–6 p; AQL checkbox matrices, option levels with one ticked
STANDARD_REFERENCE        3–8 p; class matrix, "unless otherwise specified" default class
DRAWING_SHEET             1 p landscape; dimensions (one rotated), notes, title block
AMENDMENT_NOTICE          1–3 p; "delete and substitute" patches with an effective date
COA_OR_CERT               1–2 p; measured results (COA, test report, 3.1-type mill cert)
========================  =================================================================

Page ranges grow with the instance index; the ``small`` preset spans 1-28 pages and
``standard`` reaches the upper ends. Builders never compute pass / fail; truth is copied
from the world model.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from synthetic_data.rng import rng_for
from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.clauses import Entry, clauses, structured
from synthetic_data.spec_v3.ctq import Ctq, Family, Requirement
from synthetic_data.spec_v3.ir import Block, Doc, Fact
from synthetic_data.spec_v3.phrasing import (
    Style,
    Written,
    display_unit,
    measured_text,
    measured_text_as,
    write,
)
from synthetic_data.spec_v3.world import BUYER, BUYER_NAME, Product, Supplier, World

GENRES = (
    "SUPPLIER_DATASHEET",
    "SUPPLIER_CATALOGUE",
    "SUPPLIER_QUALITY_SPEC",
    "BUYER_PURCHASE_SPEC",
    "BUYER_IQC_STANDARD",
    "STANDARD_REFERENCE",
    "DRAWING_SHEET",
    "AMENDMENT_NOTICE",
    "COA_OR_CERT",
    "BUYER_MODULE_SPEC",  # v3.1: one document covering all five materials (``bom``)
)
TIERS = ("clean", "realistic", "hard")
TIER_P = {"clean": 0.0, "realistic": 0.35, "hard": 0.75}
DIMENSIONAL = {
    "GL.THICKNESS",
    "GL.LENGTH",
    "AF.PROFILE_HEIGHT",
    "AF.CUT_LENGTH",
    "AF.CUT_ANGLE",
    "AF.WALL_THICKNESS",
    "CE.LENGTH",
    "CE.WIDTH",
    "JB.CABLE_LENGTH",
    "EN.THICKNESS",
}
STANDARDS = {
    "SOLAR_GLASS": ("GB/T 30984.1", "ISO 9050", "GB 15763.2", "JC/T 2170"),
    "ENCAPSULANT_FILM": ("T/CPIA 0006", "GB/T 29848", "GB/T 6672", "IEC 62788-1-4"),
    "ALUMINUM_FRAME": ("EN 755-2", "EN 573-3", "GB/T 5237.2", "ISO 2360"),
    "TOPCON_CELL": ("IEC 60904-1", "IEC 60904-3", "IEC 61215-2", "SEMI PV-35"),
    "JUNCTION_BOX": ("IEC 62790", "UL 3730", "EN 50618", "IEC 62852"),
}
DISCLAIMER = "SYNTHETIC DOCUMENT - generated test data, not a real specification."
TYPO = {"i": "l", "e": "c", "rn": "m", "o": "0"}


@dataclass(slots=True)
class Ctx:
    """Per-document randomness, style and nuisance switchboard."""

    doc: Doc
    rng: random.Random
    style: Style
    tier: str

    def on(self, name: str, scale: float = 1.0, *, record: bool = True) -> bool:
        hit = self.rng.random() < TIER_P[self.tier] * scale
        if hit and record:
            self.doc.doc_nuisances.append(name)
        return hit


def _style(tier: str, supplier_style: str, rng: random.Random, zh: bool) -> Style:
    p = TIER_P[tier]
    return Style(
        decimal_comma=supplier_style == "EN_LOCALE" and tier != "clean",
        full_width=zh and tier == "hard",
        sci=("E", "x10", "star10")[rng.randrange(3)] if tier != "clean" else "E",
        strict_share=0.15 * p,
        alt_unit_share=0.25 * p,
        zh=zh,
    )


def _new_doc(
    world: World,
    *,
    doc_id: str,
    genre: str,
    family: Family,
    title: str,
    issuer: str,
    role: str,
    number: str,
    revision: str,
    issued: date,
    product: Product | None,
    variant: str,
    tier: str,
    style_key: str,
    zh: bool,
    purpose: str,
) -> Ctx:
    doc = Doc(
        doc_id=doc_id,
        genre=genre,
        family=family.code,
        title=title,
        issuer=issuer,
        issuer_role=role,
        doc_number=number,
        revision=revision,
        issued=issued.isoformat(),
        target_product=product.grade if product else None,
        target_variant=variant,
        tier=tier,
        language="zh+en" if zh else "en",
    )
    rng = rng_for(world.seed, "v3-doc", purpose, doc_id)
    ctx = Ctx(doc, rng, _style(tier, style_key, rng, zh), tier)
    for c in family.ctqs:
        if c.applies_to(variant):
            doc.fact(
                Fact(
                    f"{doc_id}:{c.ctq_id}",
                    c.ctq_id,
                    ir.NOT_STATED,
                    unit=c.unit,
                    context=dict(c.context),
                )
            )
    return ctx


def _label(ctx: Ctx, c: Ctq, *, bilingual: bool = False) -> tuple[str, list[str]]:
    tags: list[str] = []
    en = c.aliases_en[ctx.rng.randrange(len(c.aliases_en))]
    if ctx.on("TYPO_LABEL", 0.25, record=False):
        for a, b in TYPO.items():
            if a in en[1:]:
                en = en[0] + en[1:].replace(a, b, 1)
                tags.append("TYPO_LABEL")
                break
    if bilingual:
        zh = c.aliases_zh[ctx.rng.randrange(len(c.aliases_zh))]
        tags.append("BILINGUAL")
        return f"{zh}\n{en}", tags
    return en, tags


def _fid(ctx: Ctx, c: Ctq) -> str:
    return f"{ctx.doc.doc_id}:{c.ctq_id}"


def _wreq(ctx: Ctx, c: Ctq, req: Requirement, *, unit_in_text: bool = True) -> Written:
    return write(
        c.comparator,
        lower=req.lower,
        upper=req.upper,
        nominal=req.nominal,
        tol=req.tol,
        allowed=req.allowed,
        text=req.text,
        unit=c.unit,
        style=ctx.style,
        rng=ctx.rng,
        unit_in_text=unit_in_text,
    )


def _state(
    ctx: Ctx,
    c: Ctq,
    req: Requirement,
    authority: str,
    w: Written,
    extra: list[str] | None = None,
    typical: str | None = None,
) -> Fact:
    f = ctx.doc.facts[_fid(ctx, c)]
    f.status = ir.STATED
    f.authority = authority
    f.comparator = c.comparator
    f.lower, f.upper, f.nominal = req.lower, req.upper, req.nominal
    f.tol_plus = f.tol_minus = req.tol
    f.allowed = req.allowed
    f.text = req.text
    f.lower_inclusive, f.upper_inclusive = w.lower_inclusive, w.upper_inclusive
    f.unit_as_written = w.unit_as_written
    f.typical = typical
    f.nuisances.extend(w.nuisances + (extra or []))
    return f


def _cond(c: Ctq) -> str:
    text = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in c.context.items())
    return text.replace("degC", "°C").replace(" deg", "°").replace("kWh/m2", "kWh/m²")


def _unit_cell(w: Written, c: Ctq, zh: bool) -> str:
    return w.unit_as_written or display_unit(c.unit, zh) or "-"


def _filler(rng: random.Random, topic: str, n: int) -> list[str]:
    """Non-CTQ clauses with distractor numbers (v3.1, see ``clauses``)."""
    section = topic.rstrip(". ")
    if section.replace(".", "").isdigit() or (len(section) == 1 and section.isalpha()):
        return clauses(rng, section, n)
    return [c.split(" ", 1)[1] for c in clauses(rng, "0", n)]  # unnumbered prose


@dataclass(slots=True)
class Scatter:
    """A structured filler section in which some clauses will hold CTQ statements (v3.1).

    Real tenders state a few technical requirements inside general, quality or commercial
    sections, and the requirement table only points there ("see clause 1.4.2").
    ``plan_scatter`` fixes the clause numbers first so a table can cite them;
    ``emit_scatter`` writes the section with the statements in their slots.
    """

    entries: list[Entry]
    slots: list[int]  # indices of paragraph entries that will carry a statement

    def number(self, j: int) -> str:
        return self.entries[self.slots[j]].number


def plan_scatter(rng: random.Random, section: str, n_clauses: int, k: int) -> Scatter:
    entries = structured(rng, section, max(n_clauses, k, 1))
    paras = [i for i, e in enumerate(entries) if e.kind == "para"]
    return Scatter(entries, sorted(rng.sample(paras, k)))


def emit_structured(doc: Doc, entries: list[Entry]) -> None:
    emit_scatter(doc, Scatter(entries, []), [])


def emit_scatter(doc: Doc, s: Scatter, statements: list[tuple[str, list[str]]]) -> None:
    by_slot = dict(zip(s.slots, statements, strict=False))
    for i, e in enumerate(s.entries):
        if e.kind == "heading":
            doc.add(Block("heading", e.render(), level=3))
        elif i in by_slot:
            text, fids = by_slot[i]
            doc.add(Block("para", f"{e.number} {text}", facts=fids))
        else:
            doc.add(Block("para", e.render()))


SCATTER_TOPICS = ("Quality assurance", "Reliability", "Qualification", "Performance warranty")


def scatter_statement(ctx: Ctx, c: Ctq, req: Requirement) -> tuple[str, list[str]]:
    """State one CTQ as a sentence inside a non-technical section; records the fact."""
    label, tags = _label(ctx, c)
    w = _wreq(ctx, c, req)
    _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "SCATTERED_CLAUSE"])
    ctx.doc.doc_nuisances.append("SCATTERED_CLAUSE")
    topic = SCATTER_TOPICS[ctx.rng.randrange(len(SCATTER_TOPICS))]
    if c.unit in ("mm", "um", "deg"):
        topic = "Acceptance"
    cond = f" ({_cond(c)})" if c.context else ""
    return f"{topic}. The {label.lower()} of delivered material shall be {w.text}{cond}.", [
        _fid(ctx, c)
    ]


# ---------------------------------------------------------------- supplier datasheet


def build_datasheet(world: World, fam: Family, sup: Supplier, idx: int, tier: str) -> Doc:
    product = sup.products[idx % len(sup.products)]
    zh = sup.style == "CN_BILINGUAL" and tier != "clean"
    doc_id = f"V3-{fam.prefix}-DS-{idx + 1:02d}-{sup.supplier_id[-3:]}"
    ctx = _new_doc(
        world,
        doc_id=doc_id,
        genre="SUPPLIER_DATASHEET",
        family=fam,
        title=f"{product.grade} {fam.label} - Technical Data Sheet",
        issuer=sup.name,
        role="SUPPLIER",
        number=f"TDS-{product.grade}",
        revision=f"V{2024 + idx % 3}.{idx + 3}",
        issued=world.base_date - timedelta(days=200 - 30 * (idx % 6)),
        product=product,
        variant=product.variant,
        tier=tier,
        style_key=sup.style,
        zh=zh,
        purpose="ds",
    )
    doc = ctx.doc
    mode = ("GUAR", "TYP", "BOTH")[ctx.rng.randrange(3)] if tier != "clean" else "GUAR"
    sister = next((p for p in sup.products if p.product_id != product.product_id), None)
    two_products = sister is not None and ctx.on("VARIANT_COLUMNS", 0.8)
    doc.add(Block("heading", f"{product.grade}", level=1))
    doc.add(Block("para", f"{fam.label} - {fam.variants[product.variant]}"))
    if fam.code == "JUNCTION_BOX" and ctx.on("TWO_COLUMN", 1.2):
        _jb_prose(ctx, fam, product)
    else:
        doc.add(
            Block(
                "para",
                f"{sup.name} supplies {fam.label.lower()} for crystalline silicon "
                "PV modules. Features: stable quality, high reliability, "
                "consistent lot-to-lot performance.",
            )
        )
    header = ["Property", "Unit"]
    if mode in ("GUAR", "BOTH"):
        header.append("Specification" if not two_products else f"{product.grade}")
    if mode in ("TYP", "BOTH"):
        header.append("Typical value")
    if two_products and sister is not None:
        header.append(f"{sister.grade}")
    header.append("Test method / condition")
    rows: list[list[str]] = [header]
    row_facts: dict[int, list[str]] = {}
    for c in fam.ctqs:
        if not c.applies_to(product.variant) or c.ctq_id not in product.values:
            continue
        if c.criticality != "CRITICAL" and ctx.rng.random() < (0.15 if tier == "clean" else 0.3):
            continue  # datasheets omit many characteristics: NOT_STATED
        v = product.values[c.ctq_id]
        label, tags = _label(ctx, c, bilingual=zh)
        if c.kind == "ATTESTATION":
            continue
        w = _wreq(ctx, c, v.guaranteed, unit_in_text=False)
        row = [label, _unit_cell(w, c, zh)]
        if mode in ("GUAR", "BOTH"):
            row.append(w.text)
        if mode in ("TYP", "BOTH"):
            if v.typical:
                tw = measured_text(v.typical, c.unit, ctx.style, ctx.rng)
                if tw.unit_as_written != w.unit_as_written:
                    # The row's unit cell shows w's unit: write the typical value in that unit
                    # (same RNG use as before, so unaffected documents keep their bytes).
                    tw = measured_text_as(v.typical, c.unit, w.unit_as_written, ctx.style)
                typ = tw.text
            else:
                typ = w.text
            row.append(typ)
        if two_products and sister is not None:
            sv = sister.values.get(c.ctq_id)
            row.append(_wreq(ctx, c, sv.guaranteed, unit_in_text=False).text if sv else "-")
        row.append(_cond(c) or ", ".join(STANDARDS[fam.code][:1]))
        if mode == "TYP" and v.typical and c.kind == "NUMERIC":
            f = doc.facts[_fid(ctx, c)]
            if f.status == ir.STATED:  # already guaranteed in the text above the table
                f.typical = v.typical
                f.nuisances.extend(tags)
            else:
                f.status, f.authority, f.value = ir.STATED, ir.TYPICAL, v.typical
                f.unit_as_written = w.unit_as_written
                f.nuisances.extend([*tags, "TYPICAL_ONLY"])
        elif mode == "TYP":
            _state(ctx, c, v.guaranteed, ir.GUARANTEED, w, tags)
        else:
            _state(
                ctx,
                c,
                v.guaranteed,
                ir.GUARANTEED,
                w,
                tags + (["VARIANT_COLUMNS"] if two_products else []),
                typical=v.typical if mode == "BOTH" else None,
            )
        row_facts[len(rows)] = [_fid(ctx, c)]
        rows.append(row)
    table = Block("table", rows=rows, header_rows=1, row_facts=row_facts)
    if fam.code == "TOPCON_CELL" and ctx.on("CHART_NEAR_TABLE", 1.3):
        doc.add(
            Block(
                "table_chart",
                rows=rows,
                header_rows=1,
                row_facts=row_facts,
                children=[Block("chart", "14|12|10|8|6|4|2|0|0.2|0.4|0.6|0.8")],
            )
        )
    else:
        doc.add(table)
    if fam.code == "JUNCTION_BOX":
        _ordering_code(ctx, fam, product)
    if mode in ("TYP", "BOTH") or ctx.on("TYPICAL_DISCLAIMER", 0.5):
        doc.doc_nuisances.append("TYPICAL_DISCLAIMER")
        doc.add(
            Block(
                "footnote",
                "* Typical values are for reference only and do not constitute "
                "a specification or warranty. Contact us for the binding "
                "specification.",
            )
        )
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _jb_prose(ctx: Ctx, fam: Family, product: Product) -> None:
    """Two-column marketing prose with values inside sentences (D6)."""
    children: list[Block] = [Block("heading", "Features")]
    for cid in ("JB.RATED_VOLTAGE", "JB.IP_RATING", "JB.RATED_CURRENT"):
        c = next(x for x in fam.ctqs if x.ctq_id == cid)
        v = product.values[cid]
        w = _wreq(ctx, c, v.guaranteed)
        cond = f" ({c.context['condition']})" if "condition" in c.context else ""
        text = f"{c.name}: {w.text}{cond}, certified to IEC 62790 and UL 3730."
        children.append(Block("para", text, facts=[_fid(ctx, c)]))
        _state(ctx, c, v.guaranteed, ir.GUARANTEED, w, ["TWO_COLUMN", "PROSE_VALUE"])
    children.append(
        Block(
            "para",
            "Split three-box design for half-cut and bifacial modules; "
            "potted diodes for heat dissipation; automatic soldering.",
        )
    )
    children.append(Block("heading", "Applications"))
    children.append(Block("para", "Utility-scale and C&I modules up to 1500 V system voltage."))
    ctx.doc.add(Block("columns", children=children))


def _ordering_code(ctx: Ctx, fam: Family, product: Product) -> None:
    c = next(x for x in fam.ctqs if x.ctq_id == "JB.CABLE_LENGTH")
    v = product.values.get(c.ctq_id)
    if v is None or not ctx.on("ORDERING_CODE", 1.2):
        return
    nominal = v.guaranteed.nominal or "300"
    code = f"{int(Decimal(nominal)) // 100:02d}"
    options = sorted({int(Decimal(nominal)), 500, 1000, 1200})
    ctx.doc.add(Block("heading", "Ordering information", level=2))
    ctx.doc.add(
        Block(
            "para",
            f"Part number {product.grade}-D4-MC-{code}: diode 40 A, MC4-type "
            f"connector, cable length code {code}. Cable length tolerance "
            f"±{v.guaranteed.tol} mm.",
        )
    )
    rows = [["Code", "Cable length (mm)"]] + [[f"{o // 100:02d}", str(o)] for o in options]
    idx = 1 + options.index(int(Decimal(nominal)))
    ctx.doc.add(Block("table", rows=rows, header_rows=1, row_facts={idx: [_fid(ctx, c)]}))
    w = Written(f"{nominal} ± {v.guaranteed.tol} mm", unit_as_written="mm")
    _state(ctx, c, v.guaranteed, ir.GUARANTEED, w, ["ORDERING_CODE"])


# ---------------------------------------------------------------- supplier catalogue


def _decoy(product: Product, k: int, seed: int) -> dict[str, str]:
    rng = rng_for(seed, "v3-decoy", product.product_id, str(k))
    out = {}
    for cid, v in product.values.items():
        g = v.guaranteed
        for key in ("lower", "upper", "nominal"):
            val = getattr(g, key)
            if val and "E" not in val.upper():
                d = Decimal(val)
                exp = d.as_tuple().exponent
                stepv = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
                out[cid] = str(d + stepv * rng.choice([-3, -2, 2, 3]))
                break
    return out


def build_catalogue(world: World, fam: Family, sup: Supplier, idx: int, tier: str) -> Doc:
    product = sup.products[idx % len(sup.products)]
    doc_id = f"V3-{fam.prefix}-CAT-{idx + 1:02d}-{sup.supplier_id[-3:]}"
    zh = sup.style == "CN_BILINGUAL"
    ctx = _new_doc(
        world,
        doc_id=doc_id,
        genre="SUPPLIER_CATALOGUE",
        family=fam,
        title=f"{sup.name} - {fam.label} Product Catalogue {2025 + idx % 2}",
        issuer=sup.name,
        role="SUPPLIER",
        number=f"CAT-{sup.supplier_id}-{2025 + idx % 2}-{idx + 1}",
        revision=f"{2025 + idx % 2}.{idx + 1}",
        issued=world.base_date - timedelta(days=90),
        product=product,
        variant=product.variant,
        tier=tier,
        style_key=sup.style,
        zh=zh,
        purpose="cat",
    )
    doc = ctx.doc
    doc.add(Block("heading", f"{sup.name}", level=1))
    doc.add(Block("para", f"{fam.label} product catalogue - {2025 + idx % 2} edition"))
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "About us", level=2))
    for para in _filler(ctx.rng, "Company profile", 4 + (idx % 4) * 6):
        doc.add(Block("para", para))
    # Marketing claim that may contradict the product table (D4).
    crit = [
        c
        for c in fam.ctqs
        if c.applies_to(product.variant)
        and c.comparator in ("MIN", "MAX")
        and c.ctq_id in product.values
        and "E"
        not in (
            product.values[c.ctq_id].guaranteed.lower
            or product.values[c.ctq_id].guaranteed.upper
            or "E"
        )
    ]
    conflict: Ctq | None = None
    if crit and ctx.on("CONTRADICTION", 0.9):
        conflict = crit[ctx.rng.randrange(len(crit))]
    n_decoys = 2 + (idx % 4) * 2 + (2 if tier == "hard" else 0)
    lineup: list[tuple[str, str, dict[str, str] | None]] = []
    for p in sup.products:
        lineup.append((p.grade, fam.variants[p.variant], None))
    for k in range(n_decoys):
        lineup.append(
            (
                f"{product.grade[:-2]}{k + 5}{product.grade[-1]}X",
                "legacy / regional grade",
                _decoy(product, k, world.seed),
            )
        )
    lineup = sorted(lineup, key=lambda t: t[0])
    doc.add(Block("heading", "Product index", level=2))
    doc.add(
        Block(
            "table", rows=[["Grade", "Description"]] + [[g, d] for g, d, _ in lineup], header_rows=1
        )
    )
    if n_decoys:
        doc.doc_nuisances.append("DISTRACTOR_PRODUCTS")
    for grade, desc, decoy in lineup:
        doc.add(Block("pagebreak"))
        doc.add(Block("heading", grade, level=2))
        doc.add(Block("para", desc))
        target = grade == product.grade
        prod = next((p for p in sup.products if p.grade == grade), None)
        if target and conflict is not None:
            v = product.values[conflict.ctq_id]
            g = v.guaranteed
            lim = Decimal(g.lower or g.upper or "0")
            step = Decimal(1).scaleb(lim.as_tuple().exponent)  # type: ignore[arg-type]
            claim = lim + (step * 10 if conflict.comparator == "MIN" else -step * 10)
            word = "above" if conflict.comparator == "MIN" else "below"
            text = (
                f"{grade} offers {conflict.name.lower()} {word} {claim} "
                f"{display_unit(conflict.unit)}, ensuring long-term reliability."
            )
            doc.add(Block("para", text, facts=[_fid(ctx, conflict)]))
        rows = [["Item", "Unit", "Reference standard", "Value"]]
        row_facts: dict[int, list[str]] = {}
        for c in fam.ctqs:
            if c.kind == "ATTESTATION" or (prod is None and decoy is None):
                continue
            if prod is not None:
                v2 = prod.values.get(c.ctq_id)
                if v2 is None or c.ctq_id == "EN.SHELF_LIFE":
                    continue
                w = _wreq(ctx, c, v2.guaranteed, unit_in_text=False)
                val = w.text
            else:
                assert decoy is not None
                if c.ctq_id not in decoy:
                    continue
                w = Written(decoy[c.ctq_id])
                val = write(
                    c.comparator,
                    lower=decoy[c.ctq_id],
                    upper=decoy[c.ctq_id],
                    nominal=decoy[c.ctq_id],
                    tol=c.requirement.tol or "1",
                    allowed=c.requirement.allowed,
                    unit=c.unit,
                    style=ctx.style,
                    rng=ctx.rng,
                    unit_in_text=False,
                ).text
            label, tags = _label(ctx, c, bilingual=zh and ctx.tier != "clean")
            std = STANDARDS[fam.code][ctx.rng.randrange(len(STANDARDS[fam.code]))]
            cond = _cond(c)
            if cond and ctx.tier != "clean":
                label = f"{label} ({cond})"
                tags.append("CONDITION_IN_LABEL")
            rows.append([label, _unit_cell(w, c, zh), std, val])
            if target and prod is not None:
                v2 = prod.values[c.ctq_id]
                f = _state(
                    ctx,
                    c,
                    v2.guaranteed,
                    ir.GUARANTEED,
                    w,
                    [*tags, "DISTRACTOR_PRODUCTS"] if n_decoys else tags,
                )
                if conflict is not None and c.ctq_id == conflict.ctq_id:
                    f.status = ir.CONFLICT
                    f.conflict_values = (val, f"{claim} (marketing claim)")
                    f.nuisances.append("CONTRADICTION")
                row_facts[len(rows) - 1] = [_fid(ctx, c)]
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
        if target:
            shelf = next((c for c in fam.ctqs if c.ctq_id == "EN.SHELF_LIFE"), None)
            if shelf is not None and prod is not None and shelf.ctq_id in prod.values:
                sv = prod.values[shelf.ctq_id].guaranteed
                text = (
                    f"注：保质期{sv.lower}个月（0-30℃，相对湿度10-60%，密封保存）。"
                    if zh
                    else f"Note: shelf life {sv.lower} months when stored sealed at "
                    "0-30 °C, 10-60 % RH."
                )
                doc.add(Block("footnote", text, facts=[_fid(ctx, shelf)]))
                _state(
                    ctx,
                    shelf,
                    sv,
                    ir.GUARANTEED,
                    Written(text, unit_as_written="个月" if zh else "months"),
                    ["FOOTNOTE_ONLY"],
                )
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Application notes", level=2))
    for para in _filler(ctx.rng, "Note", 2 + idx % 4):
        doc.add(Block("para", para))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ---------------------------------------------------------------- supplier quality spec


def build_quality_spec(world: World, fam: Family, sup: Supplier, idx: int, tier: str) -> Doc:
    product = sup.products[idx % len(sup.products)]
    zh = sup.style == "CN_BILINGUAL"
    year = 2023 + idx % 3
    doc_id = f"V3-{fam.prefix}-QS-{idx + 1:02d}-{sup.supplier_id[-3:]}"
    ctx = _new_doc(
        world,
        doc_id=doc_id,
        genre="SUPPLIER_QUALITY_SPEC",
        family=fam,
        title=f"Quality Specification - {product.grade}",
        issuer=sup.name,
        role="SUPPLIER",
        number=f"QS/{fam.prefix}{product.grade[-4:]}-{year}/A{idx}",
        revision=f"A{idx}",
        issued=date(year, 3 + idx % 9, 10),
        product=product,
        variant=product.variant,
        tier=tier,
        style_key=sup.style,
        zh=zh,
        purpose="qs",
    )
    doc = ctx.doc
    title = f"{fam.label_zh}质量标准 / Quality Specification" if zh else "Quality Specification"
    doc.add(Block("heading", title, level=1))
    doc.add(
        Block(
            "table",
            rows=[
                ["Document No.", doc.doc_number],
                ["Product", product.grade],
                ["Revision", doc.revision],
                ["Issued", doc.issued],
            ],
        )
    )
    doc.add(Block("heading", "1 Scope", level=2))
    doc.add(
        Block(
            "para",
            f"This specification applies to {product.grade}: {fam.variants[product.variant]}.",
        )
    )
    doc.add(Block("heading", "2 Normative references", level=2))
    for std in STANDARDS[fam.code]:
        doc.add(Block("para", f"{std}"))
    doc.add(Block("heading", "3 Technical requirements", level=2))
    head = [
        "No.",
        "项目 Item" if zh else "Item",
        "要求 Requirement" if zh else "Requirement",
        "检测方法 Test method" if zh else "Test method",
    ]
    rows = [head]
    row_facts: dict[int, list[str]] = {}
    delegated: list[Ctq] = []
    for k, c in enumerate(fam.ctqs):
        v = product.values.get(c.ctq_id)
        if v is None:
            continue
        label, tags = _label(ctx, c, bilingual=zh)
        std = STANDARDS[fam.code][k % len(STANDARDS[fam.code])]
        if c.criticality != "CRITICAL" and c.kind == "NUMERIC" and ctx.on("DELEGATED_VALUE", 0.35):
            text = f"符合 {std}" if zh else f"Per {std}"
            rows.append([f"3.{len(rows)}", label, text, std])
            f = doc.facts[_fid(ctx, c)]
            f.status, f.delegated_to = ir.DELEGATED, std
            f.nuisances.extend([*tags, "DELEGATED_VALUE"])
            delegated.append(c)
        elif c.kind == "ATTESTATION":
            req = Requirement(text=c.requirement.text)
            rows.append([f"3.{len(rows)}", label, c.requirement.text or "", "Visual / 目视"])
            _state(ctx, c, req, ir.GUARANTEED, Written(req.text or ""), tags)
        else:
            w = _wreq(ctx, c, v.guaranteed)
            rows.append([f"3.{len(rows)}", label, w.text, _cond(c) or std])
            _state(ctx, c, v.guaranteed, ir.GUARANTEED, w, tags)
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
    doc.add(
        Block(
            "table", rows=rows, header_rows=1, row_facts=row_facts, col_widths=[0.6, 2.2, 2.0, 2.0]
        )
    )
    if fam.code == "SOLAR_GLASS":
        doc.add(Block("heading", "4 Visual defects (per m²)", level=2))
        doc.add(
            Block(
                "table",
                rows=[
                    ["Defect", "Size", "Allowed"],
                    ["Bubble", "≤ 0.5 mm", "not counted"],
                    ["Bubble", "0.5–1.0 mm", "4*S"],
                    ["Bubble", "> 2 mm", "0"],
                    ["Scratch", "width ≤ 0.1 mm, length ≤ 30 mm", "3*S"],
                ],
                header_rows=1,
                spans=[(0, 1, 0, 3)],
            )
        )
        doc.doc_nuisances.extend(["AREA_SCALED_TABLE", "MERGED_CELLS"])
    doc.add(Block("heading", "6 Inspection rules", level=2))
    for para in _filler(ctx.rng, "6.", 6 + (idx % 4) * 4):
        doc.add(Block("para", para))
    doc.add(Block("heading", "7 Revision history", level=2))
    doc.add(
        Block(
            "table",
            rows=[["Rev", "Date", "Change"]]
            + [
                [f"A{r}", f"{year - idx % 3 + r}-03-10", "Initial" if r == 0 else "Values updated"]
                for r in range(idx % 3 + 1)
            ],
            header_rows=1,
        )
    )
    doc.add(Block("heading", "5 Packing, marking and storage", level=2))
    pack = (
        "Parking: wooden crates, desiccant, max. 6 months storage."
        if ctx.on("TYPO_TEXT", 0.6)
        else "Packing: wooden crates with desiccant; store dry."
    )
    doc.add(Block("para", pack))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ---------------------------------------------------------------- buyer purchase spec


def _buyer_ctx(
    world: World,
    fam: Family,
    genre: str,
    code: str,
    idx: int,
    tier: str,
    title: str,
    issued: date,
    revision: str,
) -> Ctx:
    variants = list(fam.variants)
    variant = variants[idx % len(variants)]
    doc_id = f"V3-{fam.prefix}-{code}-{idx + 1:02d}"
    # Taiwan buyer: about a third of documents are bilingual with Traditional Chinese.
    zh = rng_for(world.seed, "v3-lang", doc_id).random() < 1 / 3
    number = f"SYN-{code}-{fam.prefix}-{variants.index(variant) + 1:03d}"
    ctx = _new_doc(
        world,
        doc_id=doc_id,
        genre=genre,
        family=fam,
        title=title,
        issuer=BUYER_NAME,
        role="BUYER",
        number=number,
        revision=revision,
        issued=issued,
        product=None,
        variant=variant,
        tier=tier,
        style_key="EN_INTL",
        zh=zh,
        purpose=code,
    )
    ctx.doc.language = "zh-Hant+en" if zh else "en"
    return ctx


def drawing_number(fam: Family, variant: str) -> str:
    return f"SYN-DWG-{fam.prefix}-{list(fam.variants).index(variant) + 1:02d}"


def roc(d: date) -> str:
    return f"民國{d.year - 1911}年{d.month}月{d.day}日"


def build_purchase_spec(world: World, fam: Family, idx: int, tier: str, max_pages: int) -> Doc:
    issued = world.base_date - timedelta(days=60) + timedelta(days=7 * idx)
    ctx = _buyer_ctx(
        world,
        fam,
        "BUYER_PURCHASE_SPEC",
        "PS",
        idx,
        tier,
        f"Purchase Specification - {fam.label}",
        issued,
        f"{idx + 1:02d}",
    )
    doc = ctx.doc
    variant = doc.target_variant or ""
    doc.header_footer = (
        f"{BUYER} Purchase Specification {doc.doc_number}",
        f"Rev {doc.revision}",
        "CONFIDENTIAL - " + DISCLAIMER,
    )
    doc.doc_nuisances.append("HEADER_FOOTER")
    zh = ctx.style.zh
    doc.add(Block("heading", f"{BUYER_NAME}", level=1))
    doc.add(
        Block(
            "heading",
            f"Purchase Specification for {fam.label}"
            + (f" / {fam.label_zh}採購規範" if zh else ""),
            level=2,
        )
    )
    issued_txt = f"{doc.issued} ({roc(issued)})" if zh else doc.issued
    if zh:
        doc.doc_nuisances.append("ROC_DATE")
    doc.add(
        Block(
            "table",
            rows=[
                ["Spec No.", doc.doc_number],
                ["Revision", doc.revision],
                ["Issued", issued_txt],
                ["Applies to", fam.variants[variant]],
            ],
        )
    )
    # Commercial preamble: technical content is buried (D7).
    pre_pages = {"clean": 7, "realistic": 12, "hard": 20}[tier] + min(idx, 10) * 3
    pre_pages = max(1, min(pre_pages, max_pages - 16))
    doc.add(Block("heading", "Section 1 - Commercial terms and conditions", level=2))
    # v3.1: a few CTQs are stated inside the preamble; the table only points there.
    k_scatter = {"clean": 0, "realistic": 1, "hard": 2}[tier]
    pool = [
        c
        for c in fam.ctqs
        if c.applies_to(variant) and c.kind == "NUMERIC" and c.ctq_id not in DIMENSIONAL
    ]
    picked = ctx.rng.sample(pool, min(k_scatter, len(pool)))
    plan = plan_scatter(ctx.rng, "1", pre_pages * 10, len(picked))
    scattered = {c.ctq_id: plan.number(j) for j, c in enumerate(picked)}
    emit_scatter(
        doc,
        plan,
        [scatter_statement(ctx, c, world.requirement(c, variant, issued)) for c in picked],
    )
    if pre_pages >= 4:
        doc.doc_nuisances.append("COMMERCIAL_PREAMBLE")
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Section 4 - Technical requirements", level=2))
    doc.add(
        Block(
            "para",
            "4.1 General. Unless otherwise stated, values are limits measured on "
            "delivered material; typical values are not accepted as evidence.",
        )
    )
    variants = list(fam.variants)
    other = next((v for v in variants if v != variant), None)
    use_cols = other is not None and ctx.on("VARIANT_COLUMNS", 0.9)
    prose_ids: set[str] = set()
    table_rows = [
        ["Clause", "Characteristic", "Requirement"]
        + ([fam.variants[other].split(",")[0]] if use_cols and other else [])
        + ["Condition / method", "Class"]
    ]
    if use_cols and other:
        table_rows[0][2] = fam.variants[variant].split(",")[0]
    row_facts: dict[int, list[str]] = {}
    row_refs: dict[int, list[tuple[str, str]]] = {}  # v3.2 truth: rows that point elsewhere
    placeholder_ids: set[str] = set()
    table_notes: list[tuple[Ctq, Requirement, Written, list[str]]] = []
    for k, c in enumerate(fam.ctqs):
        if not c.applies_to(variant):
            continue
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        clause = f"4.2.{k + 1}"
        if c.ctq_id in scattered:
            row = [clause, label, f"see clause {scattered[c.ctq_id]}"]
            if use_cols and other:
                row.append(f"see clause {scattered[c.ctq_id]}")
            row += [
                _cond(c) or "-",
                {"CRITICAL": "CR", "MAJOR": "MA", "MINOR": "MI"}[c.criticality],
            ]
            table_rows.append(row)
            row_refs[len(table_rows) - 1] = [("POINTER", _fid(ctx, c))]
            continue
        if c.ctq_id in DIMENSIONAL and ctx.on("DELEGATED_VALUE", 0.9, record=False):
            dwg = drawing_number(fam, variant)
            doc.add(
                Block(
                    "para",
                    f"{clause} {c.name}: as per drawing {dwg}, latest revision.",
                    facts=[_fid(ctx, c)],
                )
            )
            f = doc.facts[_fid(ctx, c)]
            f.status, f.delegated_to = ir.DELEGATED, dwg
            f.nuisances.extend([*tags, "DELEGATED_VALUE"])
            doc.doc_nuisances.append("DELEGATED_VALUE")
            continue
        if (
            c.kind != "ATTESTATION"
            and c.criticality == "CRITICAL"
            and ctx.on("PLACEHOLDER", 0.2, record=False)
        ):
            placeholder_ids.add(c.ctq_id)
            continue
        w = _wreq(ctx, c, req)
        if c.kind == "NUMERIC" and ctx.on("PROSE_VALUE", 0.6, record=False):
            cond = f" ({_cond(c)})" if c.context else ""
            doc.add(
                Block(
                    "para",
                    f"{clause} The {c.name.lower()} shall be {w.text}{cond}.",
                    facts=[_fid(ctx, c)],
                )
            )
            _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "PROSE_VALUE"])
            prose_ids.add(c.ctq_id)
            continue
        if c.kind == "NUMERIC" and ctx.on("TABLE_NOTE", 0.5, record=False):
            # Value moved into a note under the table (dispersion, v3.1).
            table_notes.append((c, req, w, tags))
            row = [clause, label, f"see Note {len(table_notes)}"]
            if use_cols and other:
                row.append(f"see Note {len(table_notes)}")
            row += [
                _cond(c) or "-",
                {"CRITICAL": "CR", "MAJOR": "MA", "MINOR": "MI"}[c.criticality],
            ]
            table_rows.append(row)
            row_refs[len(table_rows) - 1] = [("POINTER", _fid(ctx, c))]
            continue
        row = [clause, label, w.text]
        if use_cols and other:
            row.append(
                _wreq(ctx, c, world.requirement(c, other, issued)).text
                if c.applies_to(other)
                else "N/A"
            )
        row += [_cond(c) or "-", {"CRITICAL": "CR", "MAJOR": "MA", "MINOR": "MI"}[c.criticality]]
        table_rows.append(row)
        row_facts[len(table_rows) - 1] = [_fid(ctx, c)]
        _state(ctx, c, req, ir.REQUIREMENT, w, tags + (["VARIANT_COLUMNS"] if use_cols else []))
    if prose_ids:
        doc.doc_nuisances.append("PROSE_VALUE")
    doc.add(Block("para", "4.3 Characteristics. The following table applies."))
    doc.add(Block("table", rows=table_rows, header_rows=1, row_facts=row_facts, row_refs=row_refs))
    for n, (c, req, w, tags) in enumerate(table_notes, start=1):
        cond = f" ({_cond(c)})" if c.context else ""
        text = f"Note {n}: {c.name} for {fam.variants[variant].split(',')[0]}: {w.text}{cond}."
        doc.add(Block("footnote", text, facts=[_fid(ctx, c)]))
        _state(ctx, c, req, ir.REQUIREMENT, w, [*tags, "TABLE_NOTE"])
    if table_notes:
        doc.doc_nuisances.append("TABLE_NOTE")
    if use_cols:
        doc.doc_nuisances.append("VARIANT_COLUMNS")
    # Quality plan annex with template placeholders (D7).
    doc.add(Block("pagebreak"))
    doc.add(Block("heading", "Annex A - Quality plan (to be completed by the supplier)", level=2))
    qp = [["Characteristic", "Requirement", "Frequency", "Record"]]
    qp_facts: dict[int, list[str]] = {}
    for c in fam.ctqs:
        if not c.applies_to(variant) or c.kind == "ATTESTATION":
            continue
        if c.ctq_id in placeholder_ids:
            qp.append([c.name, "??", "per lot", "xx.xx.xxxx"])
            qp_facts[len(qp) - 1] = [_fid(ctx, c)]
            f = doc.facts[_fid(ctx, c)]
            f.status, f.text = ir.PLACEHOLDER, "??"
            f.nuisances.append("PLACEHOLDER")
        elif ctx.rng.random() < 0.5:
            qp.append([c.name, "See clause 4", "per lot", "COA"])
    if placeholder_ids:
        doc.doc_nuisances.append("PLACEHOLDER")
    doc.add(Block("table", rows=qp, header_rows=1, row_facts=qp_facts))
    if ctx.on("BIDDER_FILL_IN", 0.8):
        doc.add(Block("heading", "Annex B - Guaranteed technical particulars", level=2))
        gtp = [["Item", "Buyer requirement", "Bidder's offer"]]
        for c in fam.ctqs[:5]:
            if c.applies_to(variant):
                gtp.append(
                    [
                        c.name,
                        "Bidder to specify" if ctx.rng.random() < 0.5 else "See 4.2",
                        "________",
                    ]
                )
        doc.add(Block("table", rows=gtp, header_rows=1))
    # Filler annexes to reach realistic length (drawings list, document requirements).
    extra = {"clean": 1, "realistic": 3, "hard": 7}[tier]
    for a in range(extra):
        doc.add(Block("pagebreak"))
        doc.add(Block("heading", f"Annex {chr(67 + a)} - Documentation requirements", level=2))
        for para in _filler(ctx.rng, f"{chr(67 + a)}.", 6):
            doc.add(Block("para", para))
    if tier == "hard":
        doc.add(Block("blankpage", "Intentionally left blank"))
        doc.doc_nuisances.append("NEAR_EMPTY_PAGE")
    return doc


# ---------------------------------------------------------------- buyer IQC standard


def build_iqc(world: World, fam: Family, idx: int, tier: str) -> Doc:
    issued = world.base_date + timedelta(days=10 * idx)
    ctx = _buyer_ctx(
        world,
        fam,
        "BUYER_IQC_STANDARD",
        "IQC",
        idx,
        tier,
        f"Incoming Quality Control Standard - {fam.label}",
        issued,
        f"{idx + 1}.0",
    )
    doc = ctx.doc
    doc.fmt = "xlsx" if idx % 3 == 1 else "pdf"
    variant = doc.target_variant or ""
    doc.add(Block("heading", f"Incoming Inspection Standard: {fam.label}", level=1))
    doc.add(
        Block(
            "para",
            f"Document {doc.doc_number}, version {doc.revision}, valid from "
            f"{doc.issued}. Applies to {fam.variants[variant]}.",
        )
    )
    doc.add(Block("heading", "1 Sampling", level=2))
    doc.add(
        Block(
            "checklist",
            options=[
                (
                    "Sampling plan per ISO 2859-1, general inspection level:",
                    [("I", False), ("II", True), ("III", False)],
                ),
                (
                    "Acceptance quality limit (AQL) for major characteristics:",
                    [("0,4", False), ("1,0", True), ("2,5", False)],
                ),
            ],
        )
    )
    doc.doc_nuisances.append("CHECKBOX_OPTION")
    doc.add(Block("heading", "2 Inspection items", level=2))
    rows = [["Characteristic", "Requirement", "Method", "Sample", "Class"]]
    row_facts: dict[int, list[str]] = {}
    for c in fam.ctqs:
        if not c.applies_to(variant) or "IQC" not in c.evidence:
            continue
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        if (
            c.comparator in ("MIN", "MAX")
            and "E" not in (req.lower or req.upper or "").upper()
            and ctx.on("CHECKBOX_OPTION", 0.8, record=False)
        ):
            lim = Decimal(req.lower or req.upper or "0")
            exp = lim.as_tuple().exponent
            step = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
            pick = ctx.rng.randrange(3)
            levels = [lim + (i - pick) * 2 * step for i in range(3)]
            sign = "≥" if c.comparator == "MIN" else "≤"
            unit = display_unit(c.unit)
            opts = [
                (f"{'abc'[i]}: {sign} {lv} {unit}".rstrip(), lv == lim)
                for i, lv in enumerate(levels)
            ]
            doc.add(
                Block(
                    "checklist", options=[(f"{label} - select level:", opts)], facts=[_fid(ctx, c)]
                )
            )
            w = Written(next(t for t, on in opts if on), unit_as_written=unit or None)
            f = _state(ctx, c, req, ir.OPTION_SELECTED, w, [*tags, "CHECKBOX_OPTION"])
            f.authority = ir.OPTION_SELECTED
            continue
        w = _wreq(ctx, c, req)
        rows.append(
            [
                label,
                w.text,
                _cond(c) or "per drawing",
                "n per AQL",
                {"CRITICAL": "CR", "MAJOR": "MA", "MINOR": "MI"}[c.criticality],
            ]
        )
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
        _state(ctx, c, req, ir.REQUIREMENT, w, tags)
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.add(Block("heading", "3 Sample size code letters (ISO 2859-1, level II)", level=2))
    lots = [
        (2, 8, "A", 2),
        (9, 15, "B", 3),
        (16, 25, "C", 5),
        (26, 50, "D", 8),
        (51, 90, "E", 13),
        (91, 150, "F", 20),
        (151, 280, "G", 32),
        (281, 500, "H", 50),
        (501, 1200, "J", 80),
        (1201, 3200, "K", 125),
        (3201, 10000, "L", 200),
        (10001, 35000, "M", 315),
        (35001, 150000, "N", 500),
    ]
    doc.add(
        Block(
            "table",
            rows=[["Lot size", "Code", "Sample size", "Ac (AQL 1,0)", "Re"]]
            + [
                [f"{a}-{b}", c, str(n), str(max(0, n // 50)), str(max(1, n // 50 + 1))]
                for a, b, c, n in lots
            ],
            header_rows=1,
            small=True,
        )
    )
    doc.doc_nuisances.append("SAMPLING_TABLE")
    doc.add(Block("heading", "4 Disposition and records", level=2))
    for para in _filler(ctx.rng, "4.", 10 + (idx % 4) * 6):
        doc.add(Block("para", para))
    return doc


# ---------------------------------------------------------------- standard-like reference


def build_standard(world: World, fam: Family, idx: int, tier: str) -> Doc:
    issued = date(2022 + idx % 4, 5, 1)
    ctx = _buyer_ctx(
        world,
        fam,
        "STANDARD_REFERENCE",
        "STD",
        idx,
        tier,
        f"Specification for {fam.label} for photovoltaic modules (synthetic standard)",
        issued,
        f"{chr(65 + idx % 26)}",
    )
    doc = ctx.doc
    doc.issuer, doc.issuer_role = "Synthetic Standards Committee", "STANDARD_BODY"
    variant = doc.target_variant or ""
    default_class = 2
    doc.add(Block("heading", f"{doc.doc_number}{doc.revision} - {doc.title}", level=1))
    doc.add(Block("heading", "Foreword", level=2))
    for para in _filler(ctx.rng, "Foreword", 4 + (idx % 4) * 3):
        doc.add(Block("para", para))
    doc.add(Block("heading", "1 Scope", level=2))
    doc.add(
        Block(
            "para",
            f"1.1 This specification covers {fam.label.lower()} "
            f"({fam.variants[variant]}). Three classes are defined (Table 1).",
        )
    )
    doc.add(
        Block(
            "para",
            f"1.2 Classification. Unless otherwise specified in the contract or "
            f"order (see 6.2), class {default_class} shall apply.",
        )
    )
    doc.doc_nuisances.extend(["CLASS_MATRIX", "PURCHASER_OPTION", "DEEP_NUMBERING"])
    doc.add(Block("heading", "2 Normative references", level=2))
    for std in STANDARDS[fam.code]:
        doc.add(Block("para", std))
    doc.add(Block("heading", "3 Requirements", level=2))
    doc.add(Block("para", "3.3.1 General. Material shall meet Table 1 for the class ordered."))
    rows = [["Characteristic", "Class 1", "Class 2", "Class 3", "Test (see 4.x)"]]
    row_facts: dict[int, list[str]] = {}
    for k, c in enumerate(fam.ctqs):
        if not c.applies_to(variant) or c.kind != "NUMERIC":
            continue
        req = world.requirement(c, variant, issued)
        label, tags = _label(ctx, c)
        cells = []
        w = _wreq(ctx, c, req)
        for cls in (1, 2, 3):
            shift = cls - default_class
            cells.append(w.text if shift == 0 else _wreq(ctx, c, _shift(c, req, shift)).text)
        rows.append([label, *cells, f"4.{k + 1}"])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
        _state(ctx, c, req, ir.REFERENCE, w, [*tags, "CLASS_MATRIX"])
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.add(Block("heading", "4 Test methods", level=2))
    for k, c in enumerate(fam.ctqs):
        if c.kind == "NUMERIC" and c.applies_to(variant):
            doc.add(
                Block(
                    "para",
                    f"4.{k + 1} {c.name}. Determine per "
                    f"{STANDARDS[fam.code][k % 4]}; {_cond(c) or 'as agreed'}.",
                )
            )
    doc.add(Block("heading", "5 Inspection and conformity", level=2))
    for para in _filler(ctx.rng, "5.", 8 + (idx % 4) * 4):
        doc.add(Block("para", para))
    doc.add(Block("heading", "6 Ordering data", level=2))
    doc.add(
        Block(
            "para",
            "6.1 Orders shall state: this specification and revision, the "
            "product variant, the class, the quantity and any agreed deviations.",
        )
    )
    doc.add(Block("para", "6.2 The purchaser shall state the class; if not stated, see 1.2."))
    doc.add(Block("heading", "Annex A (informative) - Guidance on use", level=2))
    for para in _filler(ctx.rng, "A.", 8 + (idx % 4) * 6):
        doc.add(Block("para", para))
    return doc


def _shift(c: Ctq, req: Requirement, shift: int) -> Requirement:
    if shift == 0:
        return req

    def mv(v: str | None, sign: int) -> str | None:
        if v is None or "E" in v.upper():
            return v
        d = Decimal(v)
        exp = d.as_tuple().exponent
        step = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
        return str(d + sign * shift * 2 * step)

    if c.comparator == "MIN":
        return Requirement(lower=mv(req.lower, 1))
    if c.comparator == "MAX":
        return Requirement(upper=mv(req.upper, -1))
    if c.comparator == "RANGE":
        return Requirement(lower=mv(req.lower, 1), upper=mv(req.upper, -1))
    if c.comparator == "NOMINAL_TOL":
        tol = mv(req.tol, -1)
        if tol is None or Decimal(tol) <= 0:
            tol = req.tol
        return Requirement(nominal=req.nominal, tol=tol)
    return req


# ---------------------------------------------------------------- drawing sheet


def build_drawing(world: World, fam: Family, idx: int, tier: str) -> Doc:
    issued = world.base_date - timedelta(days=120 - 20 * (idx % 5))
    rev = "ABC"[idx % 3]
    ctx = _buyer_ctx(
        world, fam, "DRAWING_SHEET", "DWG", idx, tier, f"{fam.label} drawing", issued, rev
    )
    doc = ctx.doc
    variant = doc.target_variant or ""
    doc.doc_number = drawing_number(fam, variant)
    doc.layout = "landscape"
    dims: list[dict[str, object]] = []
    notes: list[str] = []
    conflict_done = False
    for c in fam.ctqs:
        if not c.applies_to(variant):
            continue
        req = world.requirement(c, variant, issued)
        if c.ctq_id in DIMENSIONAL and c.comparator == "NOMINAL_TOL":
            nominal, tol = req.nominal or "", req.tol or ""
            text = f"{nominal}±{tol}"
            rotate = len(dims) == 1
            if ctx.style.decimal_comma or ctx.on("DECIMAL_COMMA", 0.3, record=False):
                text = text.replace(".", ",")
            dims.append({"text": f"{c.name}: {text}", "rotate": rotate, "row": len(dims)})
            w = Written(text, unit_as_written="mm" if c.unit != "deg" else "°")
            f = _state(
                ctx,
                c,
                req,
                ir.REQUIREMENT,
                w,
                (["ROTATED_TEXT"] if rotate else []) + (["DECIMAL_COMMA"] if "," in text else []),
            )
            if not conflict_done and tier == "hard":
                alt = str(Decimal(tol) * 2)
                notes.append(f"{len(notes) + 1}. {c.name} tolerance ±{alt} unless noted.")
                f.status = ir.CONFLICT
                f.conflict_values = (text, f"±{alt} (general note)")
                f.nuisances.append("CONTRADICTION")
                conflict_done = True
        elif c.ctq_id in ("AF.ANODIC_THICKNESS", "AF.ALLOY_TEMPER", "JB.CONNECTOR", "CE.BUSBARS"):
            w = _wreq(ctx, c, req)
            notes.append(f"{len(notes) + 1}. {c.name}: {w.text}")
            _state(ctx, c, req, ir.REQUIREMENT, w, ["DRAWING_NOTE"])
    notes.append(f"{len(notes) + 1}. General tolerances ISO 2768-m. Dimensions in mm.")
    doc.drawing = {
        "dims": dims,
        "notes": notes,
        "title_block": [
            ("TITLE", fam.label.upper()),
            ("DWG NO.", doc.doc_number),
            ("REV", rev),
            ("DATE", doc.issued),
            ("SCALE", "1:5"),
            ("OWNER", BUYER),
            ("STATUS", "SYNTHETIC - NOT FOR PRODUCTION"),
        ],
        "revisions": [
            f"{'ABC'[r]}  {(issued - timedelta(days=60 * (idx % 3 - r))).isoformat()}  "
            f"{'Initial release' if r == 0 else 'Tolerance update'}"
            for r in range(idx % 3 + 1)
        ],
    }
    doc.doc_nuisances.extend(["DRAWING_LAYOUT", "ROTATED_TEXT", "TITLE_BLOCK"])
    if any("," in d["text"] for d in dims):  # type: ignore[operator]
        doc.doc_nuisances.append("DECIMAL_COMMA")
    if conflict_done:
        doc.doc_nuisances.append("CONTRADICTION")
    return doc


# ---------------------------------------------------------------- amendment notice


def build_amendment(world: World, fam: Family, idx: int, tier: str) -> Doc:
    amds = world.amendments.get(fam.code, [])
    amd = amds[idx] if idx < len(amds) else None
    variants = list(fam.variants)
    variant = amd.variant if amd else variants[idx % len(variants)]
    vidx = variants.index(variant)
    effective = amd.effective if amd else world.base_date + timedelta(days=200)
    ctx = _buyer_ctx(
        world,
        fam,
        "AMENDMENT_NOTICE",
        "AMD",
        idx,
        tier,
        f"Amendment {idx + 1} to purchase specification",
        effective - timedelta(days=30),
        f"{idx + 1}",
    )
    doc = ctx.doc
    doc.target_variant = variant
    # Facts were created for the instance variant; rebuild for the amended variant.
    doc.facts.clear()
    for c in fam.ctqs:
        if c.applies_to(variant):
            doc.fact(
                Fact(
                    f"{doc.doc_id}:{c.ctq_id}",
                    c.ctq_id,
                    ir.NOT_STATED,
                    unit=c.unit,
                    context=dict(c.context),
                )
            )
    target = f"SYN-PS-{fam.prefix}-{vidx + 1:03d}"
    doc.amends = target
    zh = ctx.style.zh
    doc.add(Block("heading", f"AMENDMENT {idx + 1}", level=1))
    eff = f"{effective.isoformat()} ({roc(effective)}起生效)" if zh else effective.isoformat()
    if zh:
        doc.doc_nuisances.append("ROC_DATE")
    doc.add(
        Block(
            "table",
            rows=[
                ["Amends", f"{target} (all revisions)"],
                ["Amendment No.", str(idx + 1)],
                ["Effective", eff],
                ["Applies to", fam.variants[variant]],
            ],
        )
    )
    doc.add(
        Block(
            "para",
            "The following changes are made. Pages and clauses not listed remain "
            "unchanged. Superseded values shall not be used for lots produced on or "
            "after the effective date.",
        )
    )
    if amd is not None:
        c = next(x for x in fam.ctqs if x.ctq_id == amd.ctq_id)
        old_w = _wreq(ctx, c, amd.old)
        new_w = _wreq(ctx, c, amd.new)
        text = (
            f'Clause 4.2.{fam.ctqs.index(c) + 1} ({c.name}): delete "{old_w.text}" and '
            f'substitute "{new_w.text}".'
        )
        doc.add(Block("para", text, facts=[_fid(ctx, c)]))
        f = _state(ctx, c, amd.new, ir.AMENDED_REQUIREMENT, new_w, ["AMENDMENT_OVERRIDE"])
        f.effective = effective.isoformat()
        f.conflict_values = ()
        doc.doc_nuisances.append("AMENDMENT_OVERRIDE")
    else:
        doc.doc_nuisances.append("EDITORIAL_ONLY")
    doc.add(
        Block(
            "para",
            "Annex A, Quality plan: delete row 'Record retention' and substitute "
            "'Records retained ten years'.",
        )
    )
    doc.add(Block("para", "Clause 1.7: Add 'Invoices shall quote the amendment number.'"))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ---------------------------------------------------------------- COA / test report / mill cert


CHEM_6063 = (
    ("Si", "0.20", "0.60"),
    ("Fe", "0", "0.35"),
    ("Cu", "0", "0.10"),
    ("Mn", "0", "0.10"),
    ("Mg", "0.45", "0.90"),
    ("Cr", "0", "0.10"),
    ("Zn", "0", "0.10"),
    ("Ti", "0", "0.10"),
)


def build_coa(world: World, fam: Family, sup: Supplier, idx: int, tier: str) -> Doc:
    product = sup.products[idx % len(sup.products)]
    lot = f"L{world.base_date.year % 100}{idx + 1:02d}{sup.supplier_id[-2:]}{len(fam.ctqs):02d}"
    kind = {"ALUMINUM_FRAME": "MILL_CERT", "TOPCON_CELL": "TEST_REPORT"}.get(fam.code, "COA")
    title = {
        "MILL_CERT": "Inspection Certificate EN 10204 3.1 (type)",
        "TEST_REPORT": "Cell Test Report",
        "COA": "Certificate of Analysis",
    }[kind]
    doc_id = f"V3-{fam.prefix}-COA-{idx + 1:02d}-{sup.supplier_id[-3:]}"
    zh = sup.style == "CN_BILINGUAL" and tier == "hard"
    ctx = _new_doc(
        world,
        doc_id=doc_id,
        genre="COA_OR_CERT",
        family=fam,
        title=title,
        issuer=sup.name,
        role="SUPPLIER",
        number=f"{kind}-{lot}",
        revision="0",
        issued=world.base_date + timedelta(days=40 + 9 * idx),
        product=product,
        variant=product.variant,
        tier=tier,
        style_key=sup.style,
        zh=zh,
        purpose="coa",
    )
    doc = ctx.doc
    doc.fmt = "xlsx" if (idx + int(sup.supplier_id[-2:])) % 3 == 0 else "pdf"
    doc.add(Block("heading", title, level=1))
    doc.add(
        Block(
            "table",
            rows=[
                ["Supplier", sup.name],
                ["Product", product.grade],
                ["Lot / batch", lot],
                ["Production date", doc.issued],
                ["Customer", BUYER_NAME],
                ["PO No.", f"PO-{lot[-6:]}"],
            ],
        )
    )
    rows = [["Item", "Unit", "Specification", "Result", "Judgement"]]
    row_facts: dict[int, list[str]] = {}
    for c in fam.ctqs:
        v = product.values.get(c.ctq_id)
        if v is None or not ({"COA", "MILL_CERT"} & set(c.evidence)):
            continue
        if kind == "MILL_CERT" and c.ctq_id == "AF.MG_CONTENT":
            continue  # reported only in the transposed chemistry table
        label, tags = _label(ctx, c, bilingual=zh)
        spec_w = _wreq(ctx, c, v.guaranteed, unit_in_text=False)
        if c.kind == "ATTESTATION":
            rows.append([label, "-", spec_w.text, "Conforms", "OK"])
            f = doc.facts[_fid(ctx, c)]
            f.status, f.authority, f.text = ir.STATED, ir.MEASURED, "Conforms"
        elif c.kind == "CATEGORICAL":
            res = v.measured or (v.guaranteed.allowed[0] if v.guaranteed.allowed else "")
            rows.append([label, "-", spec_w.text, res, "OK"])
            f = doc.facts[_fid(ctx, c)]
            f.status, f.authority, f.value = ir.STATED, ir.MEASURED, res
            f.allowed = (res,)
        else:
            if v.measured is None:
                continue
            mw = measured_text(v.measured, c.unit, ctx.style, ctx.rng)
            rows.append(
                [
                    label,
                    mw.unit_as_written or display_unit(c.unit, zh) or "-",
                    spec_w.text,
                    mw.text,
                    "OK",
                ]
            )
            f = doc.facts[_fid(ctx, c)]
            f.status, f.authority, f.value = ir.STATED, ir.MEASURED, v.measured
            f.unit_as_written = mw.unit_as_written
            f.nuisances.extend(mw.nuisances)
        f.nuisances.extend(tags)
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    if kind == "MILL_CERT":
        doc.add(Block("heading", "Chemical composition (%)", level=2))
        mg = product.values.get("AF.MG_CONTENT")
        chem = [
            ["Element"] + [e for e, _, _ in CHEM_6063],
            ["Min"] + [lo for _, lo, _ in CHEM_6063],
            ["Max"] + [hi for _, _, hi in CHEM_6063],
        ]
        actual = ["Actual"]
        for e, lo, hi in CHEM_6063:
            if e == "Mg" and mg is not None and mg.measured:
                actual.append(mg.measured)
            else:
                mid = (Decimal(lo) + Decimal(hi)) / 2
                actual.append(f"{mid:.2f}")
        chem.append(actual)
        chem_facts: dict[int, list[str]] = {}
        if mg is not None and mg.measured:
            f = doc.facts[f"{doc.doc_id}:AF.MG_CONTENT"]
            f.status, f.authority, f.value = ir.STATED, ir.MEASURED, mg.measured
            f.unit_as_written = "%"
            f.nuisances.append("TRANSPOSED_TABLE")
            chem_facts[3] = [f.fact_id]
        doc.add(Block("table", rows=chem, header_rows=1, small=True, row_facts=chem_facts))
        doc.doc_nuisances.append("TRANSPOSED_TABLE")
        doc.add(
            Block(
                "para",
                "We hereby certify that the material described above has been "
                "tested and complies with the order requirements.",
            )
        )
    doc.add(Block("footnote", DISCLAIMER))
    return doc
