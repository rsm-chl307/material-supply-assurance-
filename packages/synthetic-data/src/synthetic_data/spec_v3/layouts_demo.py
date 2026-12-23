"""Layout of the website's standard samples (split ``demo``; Owner request of 2026-12-23).

``CAT-TABLEFAQ``: a catalogue with half of its guaranteed values in a table and the other half in
answers to customer questions. The rules read the table; the answers are left to the AI and to a
person. It is written for a demonstration, after the reader was frozen and with its limits in
mind. It must not be used to measure the reader or the AI.
"""

from __future__ import annotations

from synthetic_data.spec_v3.ctq import Family
from synthetic_data.spec_v3.genres import DISCLAIMER, _cond, _fid, _unit_cell
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import Builder, _guar, _listed, _supplier_ctx
from synthetic_data.spec_v3.layouts_holdout4 import _mid
from synthetic_data.spec_v3.layouts_holdout5 import _name, _tidy
from synthetic_data.spec_v3.layouts_holdout7 import (
    _FAQ_ANSWERS,
    _FAQ_GENERAL,
    _FAQ_MATERIAL_QUESTIONS,
    _FAQ_QUESTIONS,
)
from synthetic_data.spec_v3.world import Supplier, World

SPLIT = "demo"
_DELIVERY = (
    "The goods are packed on wooden pallets with edge protection. Every pallet carries a label "
    "with the type, the lot number and the date of production.",
    "Store the pallets indoors in a dry place and do not stack them. Use opened packages within "
    "14 days.",
    "Please report transport damage within 3 working days and keep the packaging until our "
    "service team has answered.",
)


def cat_tablefaq(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Every other characteristic is in the table, the rest in the answers; none is in both."""
    assert sup is not None
    ctx, product = _supplier_ctx(  # always "clean": no simulated typing errors in a demonstration
        world, fam, sup, idx, "clean", genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} {{grade}}",
        number=f"PC-{sup.supplier_id}-{idx + 1}", revision=f"{idx + 1}", days=-30, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    doc.add(Block("heading", f"{fam.label} {product.grade}", level=1))
    intro = (
        f"This catalogue describes {product.grade}. The table shows the values that most customers "
        "ask for. Further guaranteed values are given in the answers to customer questions."
    )
    doc.add(Block("para", intro))
    listed = _listed(ctx, fam, product, 0.1)
    doc.add(Block("heading", "Guaranteed values", level=2))
    rows = [["Characteristic", "Value", "Unit", "Condition"]]
    row_facts: dict[int, list[str]] = {}
    for c in listed[::2]:
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, tags, unit_in_text=False)
        row_facts[len(rows)] = [_fid(ctx, c)]
        rows.append([label, w.text, _unit_cell(w, c, False), _cond(c) or "-"])
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts))
    doc.add(Block("heading", "Questions from our customers", level=2))
    general = rng.sample(_FAQ_GENERAL, 2)
    asked: list[tuple[str, str, list[str]]] = []
    for c in listed[1::2]:
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "QUESTION_ANSWER"])
        pool = _FAQ_QUESTIONS if c.kind == "NUMERIC" else _FAQ_MATERIAL_QUESTIONS
        cond = f" ({_cond(c)})" if c.context else ""
        asked.append(
            (
                rng.choice(pool).format(n=_mid(label), g=product.grade),
                rng.choice(_FAQ_ANSWERS).format(v=w.text, c=cond),
                [_fid(ctx, c)],
            )
        )
    for question, answer in general:
        asked.append((question, answer.format(a=rng.choice((2, 3, 4)), b=rng.choice((4, 6))), []))
    for k, (question, answer, facts) in enumerate(asked, 1):
        doc.add(Block("para", f"Q{k}: {question}"))
        doc.add(Block("para", _tidy(f"A{k}: {answer}"), facts=facts))
    doc.add(Block("heading", "Delivery and storage", level=2))
    for text in _DELIVERY:
        doc.add(Block("para", text))
    doc.doc_nuisances.extend(["QUESTION_ANSWER", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


LAYOUTS_DEMO: dict[str, dict[str, Builder]] = {"SUPPLIER_CATALOGUE": {"CAT-TABLEFAQ": cat_tablefaq}}
DEMO_LAYOUTS = frozenset(LAYOUTS_DEMO["SUPPLIER_CATALOGUE"])
