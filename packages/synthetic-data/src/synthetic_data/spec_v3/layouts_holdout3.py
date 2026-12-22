"""Third generation of holdout layouts (split ``holdout3``, ADR-038).

DS-NARRATIVE and QS-STACKED were released to development for extractor 0.3.1. These four
families were written after that extractor was committed (``c7bac11``) and are kept apart from
the earlier registries, so the ``dev``, ``holdout`` and ``holdout2`` splits stay byte-identical.

* ``DS-VALUEFIRST``: bullet list with the value first and the name after a dash;
* ``CAT-TWOUP``: one section per grade, two name / value pairs side by side in each table row;
* ``QS-SUBITEMS``: numbered item name, then "a) Acceptance value" and "b) Test" sub-items;
* ``COA-LINES``: one line of text per result, with result and specification in the same line.
"""

from __future__ import annotations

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
    _results_table,
    _supplier_ctx,
)
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.phrasing import display_unit
from synthetic_data.spec_v3.sections import fill, groups, pages_for
from synthetic_data.spec_v3.world import Supplier, World

SPLIT = "holdout3"


def ds_valuefirst(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Bullets such as "min. 93.5% - Solar transmittance (band: 380-1100 nm)"."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} at a glance", number=f"AG-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-150 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{product.grade} at a glance", level=1))
    doc.add(Block("para", "Guaranteed values of the delivered product:"))
    for group, cs in groups(_listed(ctx, fam, product, 0.3)):
        doc.add(Block("heading", group, level=2))
        for c in cs:
            label, tags = _label(ctx, c)
            w = _guar(ctx, c, product, [*tags, "VALUE_FIRST"])
            cond = f" ({_cond(c)})" if c.context and ctx.rng.random() < 0.5 else ""
            doc.add(Block("para", f"• {w.text} – {label}{cond}", facts=[_fid(ctx, c)]))  # noqa: RUF001
    doc.doc_nuisances.append("VALUE_FIRST")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def cat_twoup(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """A section per grade; every table row holds two characteristics."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} programme", number=f"PG-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-75, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"{fam.label} programme", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 3, 6), 2, max_pages // 3))
    listed = _listed(ctx, fam, product, 0.2)
    n_decoys = {"clean": 2, "realistic": 4, "hard": 8}[tier]
    for col in _grade_columns(world, sup, product, n_decoys, "U"):
        grade, p, decoy = col
        cells: list[tuple[str, str, list[str]]] = []
        for c in listed:
            label, tags = _label(ctx, c)
            if p is not None and c.ctq_id in p.values:
                req = p.values[c.ctq_id].guaranteed
                w = _wreq(ctx, c, req)
                facts: list[str] = []
                if _is_target(col, product):
                    extra = [*tags, "TWO_UP_TABLE", "DISTRACTOR_PRODUCTS"]
                    _state(ctx, c, req, ir.GUARANTEED, w, extra)
                    facts = [_fid(ctx, c)]
                cells.append((label, w.text, facts))
            elif decoy is not None and c.ctq_id in decoy:
                value = f"{decoy[c.ctq_id]} {display_unit(c.unit) or ''}".strip()
                cells.append((label, value, []))
        rows = [["Property", "Guaranteed", "Property", "Guaranteed"]]
        row_facts: dict[int, list[str]] = {}
        for k in range(0, len(cells), 2):
            pair = [*cells[k : k + 2], ("", "", [])][:2]
            rows.append([x for label, value, _ in pair for x in (label, value)])
            row_facts[len(rows) - 1] = [f for _, _, fs in pair for f in fs]
        doc.add(Block("heading", grade, level=2))
        doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, small=True))
        doc.add(Block("spacer"))
    doc.doc_nuisances.extend(["TWO_UP_TABLE", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def qs_subitems(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Item name as a numbered line, acceptance value and test as lettered sub-items."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Acceptance specification {fam.label}", number=f"AS-{sup.supplier_id}-{idx + 1}",
        revision="A", days=-110, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    doc.add(Block("heading", f"Acceptance specification {product.grade}", level=1))
    fill(ctx, "2", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "3 Acceptance criteria", level=2))
    for n, c in enumerate(_listed(ctx, fam, product, 0.15), start=1):
        label, tags = _label(ctx, c)
        w = _guar(ctx, c, product, [*tags, "SUB_ITEMS"])
        doc.add(Block("para", f"3.{n} {label}"))
        doc.add(Block("para", f"a) Acceptance value: {w.text}", facts=[_fid(ctx, c)]))
        doc.add(Block("para", f"b) Test: {_cond(c) or 'supplier method'}"))
    doc.doc_nuisances.extend(["SUB_ITEMS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def coa_lines(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Results as lines of text: "Name: found 94.1 %, specified min. 93.5 %, OK"."""
    assert sup is not None
    doc = build_coa(world, fam, sup, idx, tier)
    doc.fmt = "pdf"
    table = _results_table(doc)
    blocks = [Block("heading", "Results", level=2)]
    for k, (item, unit, spec, result, verdict) in enumerate(table.rows[1:], start=1):
        u = "" if unit == "-" else f" {unit}"
        name = item.replace("\n", " ")
        line = f"{name}: found {result}{u}, specified {spec}{u}, {verdict}"
        blocks.append(Block("para", line, facts=table.row_facts.get(k, [])))
    i = doc.blocks.index(table)
    doc.blocks[i : i + 1] = blocks
    doc.doc_nuisances.append("RESULT_LINES")
    for f in doc.facts.values():
        if f.status != ir.NOT_STATED:
            f.nuisances.append("RESULT_LINES")
    return doc


LAYOUTS_3: dict[str, dict[str, Builder]] = {
    "SUPPLIER_DATASHEET": {"DS-VALUEFIRST": ds_valuefirst},
    "SUPPLIER_CATALOGUE": {"CAT-TWOUP": cat_twoup},
    "SUPPLIER_QUALITY_SPEC": {"QS-SUBITEMS": qs_subitems},
    "COA_OR_CERT": {"COA-LINES": coa_lines},
}
HOLDOUT3_LAYOUTS = frozenset(n for v in LAYOUTS_3.values() for n in v)


def pick_layout3(genre: str, i: int, offset: int) -> tuple[str, Builder]:
    """Every other document uses a new family; the rest rotate through all earlier families."""
    new = LAYOUTS_3[genre]
    if i % 2 == 0:
        name = list(new)[(i // 2) % len(new)]
        return name, new[name]
    earlier = {**LAYOUTS[genre], **LAYOUTS_2[genre]}
    name = list(earlier)[(i // 2 + offset) % len(earlier)]
    return name, earlier[name]
