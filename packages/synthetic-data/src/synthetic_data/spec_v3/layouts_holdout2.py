"""Second generation of holdout layouts (split ``holdout2``, ADR-037).

DS-PROSE, CAT-CARDS and COA-MULTILOT were released to development for extractor 0.3.0, so they
no longer measure unseen formats. These four families replace them. They were written after
extractor 0.3.0 was committed (``13ed7f8``) and are kept apart from ``layouts.LAYOUTS``: the
``dev`` and ``holdout`` splits, and every corpus pinned by hash, stay byte-identical.

Each family states the values in an arrangement that no earlier family uses:

* ``DS-NARRATIVE``: running sentences, two characteristics in one sentence, no "label:" form;
* ``CAT-TYPEBLOCKS``: one table per grade under a single heading; only the table corner names it;
* ``QS-STACKED``: label, requirement and method of an item on three separate lines;
* ``COA-LOTSHEETS``: one result table per lot, the shipped lot named in the delivery table.
"""

from __future__ import annotations

from synthetic_data.rng import rng_for
from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.ctq import Family
from synthetic_data.spec_v3.genres import DISCLAIMER, _cond, _fid, _label, _state, _wreq, build_coa
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import (
    LAYOUTS,
    Builder,
    _grade_columns,
    _guar,
    _is_target,
    _listed,
    _nudge,
    _results_table,
    _supplier_ctx,
)
from synthetic_data.spec_v3.phrasing import display_unit
from synthetic_data.spec_v3.sections import fill, groups, pages_for
from synthetic_data.spec_v3.world import Supplier, World

SPLIT = "holdout2"

_OPENERS = (
    "For {a}, the guaranteed value is {x}",
    "The {a} of every delivery is {x}",
    "We guarantee {x} for {a}",
)
_LINKS = (", while {b} is {y}.", "; {b} is held at {y}.", ", and for {b} we guarantee {y}.")


def ds_narrative(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Running sentences; most of them state two characteristics."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} technical note", number=f"TN-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-160 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"Technical note: {product.grade}", level=1))
    doc.add(Block("para", f"This note describes {product.grade} and the values we guarantee."))
    for group, cs in groups(_listed(ctx, fam, product, 0.3)):
        doc.add(Block("heading", group, level=2))
        for k in range(0, len(cs), 2):
            pair = cs[k : k + 2]
            texts, facts = [], []
            for c in pair:
                w = _guar(ctx, c, product, ["PROSE_VALUE", "NARRATIVE"])
                cond = f" ({_cond(c)})" if c.context and ctx.rng.random() < 0.4 else ""
                texts.append((c.aliases_en[0], w.text + cond))
                facts.append(_fid(ctx, c))
            text = ctx.rng.choice(_OPENERS).format(a=texts[0][0], x=texts[0][1])
            if len(texts) > 1:
                text += ctx.rng.choice(_LINKS).format(b=texts[1][0], y=texts[1][1])
            else:
                text += "."
            doc.add(Block("para", text, facts=facts))
    doc.doc_nuisances.append("PROSE_VALUE")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def cat_typeblocks(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One small table per grade; the grade stands only in the corner cell of its table."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} range", number=f"RG-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-85, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{fam.label} range", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 3, 6), 2, max_pages // 3))
    doc.add(Block("heading", "Guaranteed data by type", level=2))
    listed = _listed(ctx, fam, product, 0.2)
    n_decoys = {"clean": 3, "realistic": 6, "hard": 10}[tier]
    for col in _grade_columns(world, sup, product, n_decoys, "T"):
        grade, p, decoy = col
        rows = [[f"Type {grade}", "Guaranteed"]]
        row_facts: dict[int, list[str]] = {}
        for c in listed:
            label, tags = _label(ctx, c)
            if p is not None and c.ctq_id in p.values:
                req = p.values[c.ctq_id].guaranteed
                w = _wreq(ctx, c, req)
                rows.append([label, w.text])
                if _is_target(col, product):
                    extra = [*tags, "TYPE_BLOCKS", "DISTRACTOR_PRODUCTS"]
                    _state(ctx, c, req, ir.GUARANTEED, w, extra)
                    row_facts[len(rows) - 1] = [_fid(ctx, c)]
            elif decoy is not None and c.ctq_id in decoy:
                rows.append([label, f"{decoy[c.ctq_id]} {display_unit(c.unit) or ''}".strip()])
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, small=True))
        doc.add(Block("spacer"))
    doc.doc_nuisances.extend(["TYPE_BLOCKS", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def qs_stacked(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Item name, requirement and method on separate lines."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Delivery specification {fam.label}", number=f"DS-{sup.supplier_id}-{idx + 1}",
        revision="B", days=-120, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"Delivery specification {product.grade}", level=1))
    fill(ctx, "General", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "Characteristics", level=2))
    for n, c in enumerate(_listed(ctx, fam, product, 0.15), start=1):
        label, tags = _label(ctx, c)
        w = _guar(ctx, c, product, [*tags, "STACKED_ITEM"])
        fid = _fid(ctx, c)
        doc.add(Block("para", f"({n}) {label.replace(chr(10), ' ')}"))
        doc.add(Block("para", f"Requirement: {w.text}", facts=[fid]))
        if c.context:
            doc.add(Block("para", f"Condition: {_cond(c)}"))
    doc.doc_nuisances.extend(["STACKED_ITEM", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def coa_lotsheets(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One result table per lot; truth is the lot named as shipped."""
    assert sup is not None
    doc = build_coa(world, fam, sup, idx, tier)
    doc.fmt = "pdf"
    rng = rng_for(world.seed, "v3-lotsheets", doc.doc_id)
    table = _results_table(doc)
    lot = doc.doc_number.split("-", 1)[1]
    lots = [f"{lot}{k}" for k in (1, 2, 3)]
    target = rng.randrange(3)
    blocks: list[Block] = []
    for k, name in enumerate(lots):
        blocks.append(Block("heading", f"Test results, lot {name}", level=2))
        if k == target:
            blocks.append(table)
            continue
        rows = [table.rows[0], *[[*r[:3], _nudge(r[3], rng), *r[4:]] for r in table.rows[1:]]]
        blocks.append(
            Block("table", rows=rows, header_rows=1, small=table.small, col_widths=table.col_widths)
        )
    i = doc.blocks.index(table)
    doc.blocks[i : i + 1] = blocks
    info = next(b for b in doc.blocks if b.kind == "table" and b.header_rows == 0)
    for r in info.rows:
        if r[1] == lot:
            r[0], r[1] = "Shipped lot", lots[target]
    if not any(r[1] == lots[target] for r in info.rows):
        info.rows.append(["Shipped lot", lots[target]])
    doc.doc_nuisances.append("MULTI_LOT")
    for f in doc.facts.values():
        if f.status != ir.NOT_STATED:
            f.nuisances.append("MULTI_LOT")
    return doc


LAYOUTS_2: dict[str, dict[str, Builder]] = {
    "SUPPLIER_DATASHEET": {"DS-NARRATIVE": ds_narrative},
    "SUPPLIER_CATALOGUE": {"CAT-TYPEBLOCKS": cat_typeblocks},
    "SUPPLIER_QUALITY_SPEC": {"QS-STACKED": qs_stacked},
    "COA_OR_CERT": {"COA-LOTSHEETS": coa_lotsheets},
}
HOLDOUT2_LAYOUTS = frozenset(n for v in LAYOUTS_2.values() for n in v)


def pick_layout2(genre: str, i: int, offset: int) -> tuple[str, Builder]:
    """Every other document uses a new family; the rest rotate through all earlier families."""
    new = LAYOUTS_2[genre]
    if i % 2 == 0:
        name = list(new)[(i // 2) % len(new)]
        return name, new[name]
    old = list(LAYOUTS[genre])
    name = old[(i // 2 + offset) % len(old)]
    return name, LAYOUTS[genre][name]
