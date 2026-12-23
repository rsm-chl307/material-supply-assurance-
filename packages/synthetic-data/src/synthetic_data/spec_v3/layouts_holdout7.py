# ruff: noqa: RUF001  (deliberate dash glyphs)
"""Seventh generation of holdout layouts (split ``holdout7``, ADR-034 step 5, blind round).

Written by an author who did not read the reader under test, for one blind measurement. The
families are kept apart from the earlier registries, so all earlier splits stay byte-identical.

* ``DS-ORDERKEY``: one table with a section per execution of the type; the last part of the
  ordered article number says which section applies;
* ``DS-CALCAID``: a table of guaranteed values and a table of figures for the customer's own
  module calculation;
* ``CAT-ONREQUEST``: standard values and a list of options; the options in the offer replace the
  standard value, the others are not part of it;
* ``CAT-FAQ``: customer questions, each answer holds one guaranteed value (no competitor);
* ``QS-SORTING``: sorting steps, one limit for goods shipped under the specification and a looser
  one for goods that are sold as second choice;
* ``QS-CONCESSIONS``: numbered clauses and a register of concessions, of which only those in force
  change a clause;
* ``COA-FIELDCODES``: a form without a head row; each box carries its own code and caption (no
  competitor);
* ``COA-CORRECTION``: the instrument reading, its correction and the corrected result in one cell.

``COMPETING`` names the families in which most numeric characteristics also show another number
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
)
from synthetic_data.spec_v3.layouts_holdout6 import LAYOUTS_6, Refs, _other_text, _towards
from synthetic_data.spec_v3.phrasing import Written, measured_text_as
from synthetic_data.spec_v3.sections import fill, groups, pages_for
from synthetic_data.spec_v3.world import BUYER_NAME, Supplier, World, _sci

SPLIT = "holdout7"
COMPETING = frozenset(
    {
        "DS-ORDERKEY",
        "DS-CALCAID",
        "CAT-ONREQUEST",
        "QS-SORTING",
        "QS-CONCESSIONS",
        "COA-CORRECTION",
    }
)
RIVAL_SHARE = 0.9  # share of characteristics with an option, a concession or a correction


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _beside(c: Ctq, req: Requirement, rng: random.Random, *, stricter: bool) -> Requirement | None:
    """A requirement that is really stricter (or looser) than ``req``; None if there is none."""
    other = _towards(c, req, rng, stricter=stricter)
    return other if other != req and _stricter(c, other, req) == stricter else None


# ================================================================ supplier datasheet

_EXECUTIONS = (("S", "T", "V", "W"), ("10", "20", "30", "40"), ("NA", "NB", "NC", "ND"))
_KEY_WORDS = (
    "The last part of the article number names the execution.",
    "We add the execution to the type name, separated by a hyphen.",
    "Type name and execution together form the article number.",
)
_ORDER_LINES = (
    "Article number in your order: {a}.",
    "We have booked your order under article number {a}.",
    "{b} has ordered {a}; the values of the other executions do not concern this order.",
)
_BAND_MARKS = ("ordered by you", "this is the execution of your order", "applies to your order")


def ds_orderkey(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One table with a section per execution; the ordered article number selects the section."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} type sheet", number=f"TY-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-110 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    codes = list(rng.choice(_EXECUTIONS))[: {"clean": 2, "realistic": 3, "hard": 4}[tier]]
    ours = rng.choice(codes)
    where = rng.choice(("before", "after", "section head", "last page"))
    key = f"{product.grade} is made in the executions {_and(codes)}. {rng.choice(_KEY_WORDS)}"
    order = rng.choice(_ORDER_LINES).format(a=f"{product.grade}-{ours}", b=BUYER_NAME)
    doc.add(Block("heading", f"{product.grade} – type sheet", level=1))
    doc.add(Block("para", f"{fam.label}\n{sup.name}\nSheet {doc.doc_number} of {doc.issued}"))
    doc.add(Block("para", f"{key} {order}" if where == "before" else key))
    rows = [["Property", "Guaranteed value", "Condition"]]
    spans: list[tuple[int, int, int, int]] = []
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    listed = []
    for c in _listed(ctx, fam, product, 0.25):
        label, tags = _name(ctx, c)
        listed.append((c, label, _guar(ctx, c, product, [*tags, "ORDER_KEY"])))
    mark = rng.choice(_BAND_MARKS)
    for code in codes:
        band = f"Execution {code}"
        if where == "section head" and code == ours:
            band = f"{band} – {mark}"
        spans.append((0, len(rows), 2, len(rows)))
        rows.append([band, "", ""])
        for c, label, w in listed:
            at, shown = len(rows), w.text
            if code == ours:
                row_facts[at] = [_fid(ctx, c)]
            elif c.kind == "NUMERIC":
                other = _other_requirement(c, product.values[c.ctq_id].guaranteed, rng)
                shown = _other_text(ctx, c, other, w)
                row_refs[at] = [("COMPETING", _fid(ctx, c))]
            rows.append([label, shown, _cond(c) or "-"])
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            spans=spans,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=[2.4, 2.4, 3.2],
            small=True,
        )
    )
    if where == "after":
        doc.add(Block("para", order))
    doc.doc_nuisances.append("ORDER_KEY")
    if tier == "hard":
        doc.add(Block("heading", "Handling", level=2))
        fill(ctx, "Handling", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    if where == "last page":
        doc.add(Block("pagebreak"))
        doc.add(Block("heading", "Order data", level=2))
        doc.add(Block("para", f"Customer: {BUYER_NAME}"))
        doc.add(Block("para", order))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# (heading of the guaranteed values, heading of the calculation figures)
_CALC_TITLES = (
    ("Properties of the delivered goods", "Figures for your module calculation"),
    ("Delivery values", "Planning values"),
    ("What we deliver", "What we suggest to calculate with"),
)
_CALC_RULES = (
    'Our guarantee covers the section "{g}". The section "{p}" is a calculation aid with a safety '
    "allowance; nobody can claim these figures from us.",
    'Goods are accepted or rejected by the values under "{g}". The figures under "{p}" are meant '
    "for the designer of the module and are not a property of our goods.",
    'Please do not use "{p}" for incoming inspection: these figures contain a reserve for ageing '
    'and scatter. What we answer for is listed under "{g}".',
)
_ALLOWANCES = (
    "reserve for ageing",
    "scatter of your process",
    "measuring uncertainty",
    "reserve for handling",
    "general safety allowance",
)


def ds_calcaid(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """A table of guaranteed values and a separate table of figures for the module designer."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} data for designers", number=f"DD-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-105 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    real_title, calc_title = rng.choice(_CALC_TITLES)
    calc_first = rng.random() < 0.5
    bare = rng.random() < 0.5
    where = rng.choice(("top", "calculation", "end", "footnote"))
    rule = rng.choice(_CALC_RULES).format(g=real_title, p=calc_title)
    real_rows = [["Property", "Value", "Condition"]]
    real_facts: dict[int, list[str]] = {}
    calc: list[tuple[list[str], str]] = []
    for c in _listed(ctx, fam, product, 0.25):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "CALCULATION_AID"])
        fid = _fid(ctx, c)
        real_facts[len(real_rows)] = [fid]
        real_rows.append([label, w.text, _cond(c) or "-"])
        if c.kind != "NUMERIC":
            continue
        # A cautious designer calculates with a looser limit; without one the line is left out.
        other = _beside(c, product.values[c.ctq_id].guaranteed, rng, stricter=False)
        if other is not None:
            shown = _bare(ctx, c, other, w) if bare else _other_text(ctx, c, other, w)
            calc.append(([label, shown, rng.choice(_ALLOWANCES)], fid))
    rng.shuffle(calc)
    calc_rows = [["Quantity", "Calculate with", "Allowance for"], *[row for row, _ in calc]]
    calc_refs: Refs = {k: [("COMPETING", fid)] for k, (_, fid) in enumerate(calc, start=1)}
    real = [
        Block("heading", real_title, level=2),
        Block(
            "table",
            rows=real_rows,
            header_rows=1,
            row_facts=real_facts,
            col_widths=[2.4, 2.4, 3.2],
            small=True,
        ),
    ]
    aid = [
        Block("heading", calc_title, level=2),
        *([Block("para", rule)] if where == "calculation" else []),
        Block(
            "table",
            rows=calc_rows,
            header_rows=1,
            row_refs=calc_refs,
            col_widths=[2.8, 2.6, 2.6],
            small=True,
        ),
    ]
    doc.add(Block("heading", f"{product.grade}: data for designers", level=1))
    doc.add(Block("para", f"{fam.label} from {sup.name}, {doc.doc_number}, {doc.issued}"))
    if where == "top":
        doc.add(Block("para", rule))
    for b in [*aid, *real] if calc_first else [*real, *aid]:
        doc.add(b)
    if where == "end":
        doc.add(Block("heading", "Use of this sheet", level=2))
        doc.add(Block("para", rule))
    doc.doc_nuisances.append("CALCULATION_AID")
    if tier == "hard":
        doc.add(Block("heading", "Storage", level=2))
        fill(ctx, "Storage", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    if where == "footnote":
        doc.add(Block("footnote", rule))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _bare(ctx: Ctx, c: Ctq, req: Requirement, like: Written) -> str:
    """One-sided limits as a figure without "min." or "max."."""
    number = req.lower or req.upper
    if number is None or (req.lower and req.upper):
        return _other_text(ctx, c, req, like)
    return _with_unit(
        measured_text_as(number, c.unit, like.unit_as_written, ctx.style).text,
        like.unit_as_written,
    )


# ================================================================ supplier catalogue

_OPTION_WORDS = (
    ("Standard execution", "Options at extra cost"),
    ("Series properties", "Special requests"),
    ("Basic version", "Available on request"),
)
_OPTION_FORMS = (
    "{k}  {n}: {v}, surcharge EUR {e} per {u}",
    "{k}  {n} changed to {v} (surcharge EUR {e} per {u})",
    "{k}  We supply {n} {v} for a surcharge of EUR {e} per {u}",
)
_OFFER_RULES = (
    "This catalogue is part of our offer to {b} for {g}. The offer includes {o}. An option in the "
    'offer replaces the value under "{s}"; options that are not in the offer are not supplied.',
    "{b} has chosen {g} with {o}. For these points the value of the option is guaranteed, for "
    'everything else the value under "{s}".',
    'Unless an option is ordered, the value under "{s}" is guaranteed. Ordered by {b} for {g}: '
    "{o}, no others.",
)


def cat_onrequest(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Standard values and a list of options, some of which belong to the customer's offer."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} with options", number=f"OP-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-50, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    base_title, option_title = rng.choice(_OPTION_WORDS)
    as_table = rng.random() < 0.5
    options_first = rng.random() < 0.3
    where = rng.choice(("first page", "before", "after", "own page"))
    form = rng.choice(_OPTION_FORMS)
    per = "m²" if fam.code in ("SOLAR_GLASS", "ENCAPSULANT_FILM") else "piece"
    listed = _listed(ctx, fam, product, 0.2)
    numeric = [c.ctq_id for c in listed if c.kind == "NUMERIC"]
    wanted = set(rng.sample(numeric, max(1, (len(numeric) + rng.randrange(2)) // 2)))
    base = [["Property", "Guaranteed", "Condition"]]
    base_facts: dict[int, list[str]] = {}
    base_refs: Refs = {}
    letter, number = rng.choice("BKRX"), rng.randrange(11, 20)
    chosen: list[str] = []
    options: list[tuple[str, str, str, str, bool, str]] = []
    for c in listed:
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "OPTION_LIST"])
        fid, req, shown = _fid(ctx, c), product.values[c.ctq_id].guaranteed, w.text
        option, ordered = None, False
        if c.kind == "NUMERIC" and rng.random() < RIVAL_SHARE:
            standard = _beside(c, req, rng, stricter=False) if c.ctq_id in wanted else None
            if standard is not None:  # the ordered option gives the value that counts
                option, shown, ordered = w.text, _other_text(ctx, c, standard, w), True
            elif (better := _beside(c, req, rng, stricter=True)) is not None:
                option = _other_text(ctx, c, better, w)
        if option is not None:
            code = f"{letter}{number}"
            number += rng.choice((1, 1, 2, 3))
            price = f"{rng.randrange(2, 90) / 100:.2f}"
            options.append((code, label, option, price, ordered, fid))
            if ordered:
                chosen.append(code)
        if ordered:
            base_refs[len(base)] = [("SUPERSEDED", fid)]
        else:
            base_facts[len(base)] = [fid]
        base.append([label, shown, _cond(c) or "-"])
    base_blocks = [
        Block("heading", f"{product.grade}: {_mid(base_title)}", level=2),
        Block(
            "table",
            rows=base,
            header_rows=1,
            row_facts=base_facts,
            row_refs=base_refs,
            col_widths=[2.4, 2.4, 3.2],
            small=True,
        ),
    ]
    option_blocks = [Block("heading", f"{product.grade}: {_mid(option_title)}", level=2)]
    if as_table:
        rows = [["Option", "Property", "Value with this option", f"Surcharge per {per}"]]
        facts: dict[int, list[str]] = {}
        refs: Refs = {}
        for code, label, text, price, ordered, fid in options:
            if ordered:
                facts[len(rows)] = [fid]
            else:
                refs[len(rows)] = [("COMPETING", fid)]
            rows.append([code, label, text, f"EUR {price}"])
        option_blocks.append(
            Block(
                "table",
                rows=rows,
                header_rows=1,
                row_facts=facts,
                row_refs=refs,
                col_widths=[0.9, 2.8, 2.6, 1.7],
                small=True,
            )
        )
    else:
        for code, label, text, price, ordered, fid in options:
            name = label if form.startswith("{k}  {n}") else _mid(label)
            line = form.format(k=code, n=name, v=text, e=price, u=per)
            option_blocks.append(
                Block(
                    "para",
                    line,
                    facts=[fid] if ordered else [],
                    refs=[] if ordered else [("COMPETING", fid)],
                )
            )
    if chosen:
        names = f"option {chosen[0]}" if len(chosen) == 1 else f"the options {_and(chosen)}"
        text = rng.choice(_OFFER_RULES).format(b=BUYER_NAME, g=product.grade, o=names, s=base_title)
    else:
        text = (
            f"Our offer to {BUYER_NAME} for {product.grade} includes none of the options. The "
            f'values under "{base_title}" are guaranteed.'
        )
    offer = Block("para", text)
    doc.add(Block("heading", f"{fam.label}: programme and options", level=1))
    doc.add(Block("para", f"Catalogue {doc.doc_number}, {sup.name}, {doc.issued}"))
    if where == "first page":
        doc.add(offer)
    fill(ctx, "Overview", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    if where == "before":
        doc.add(Block("heading", "Your version", level=2))
        doc.add(offer)
    parts = [option_blocks, base_blocks] if options_first else [base_blocks, option_blocks]
    for b in [*parts[0], *parts[1]]:
        doc.add(b)
    if where in ("after", "own page"):
        if where == "own page":
            doc.add(Block("pagebreak"))
        doc.add(Block("heading", "Your version", level=2))
        doc.add(offer)
    doc.doc_nuisances.extend(["OPTION_LIST", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_FAQ_QUESTIONS = (
    "Which {n} can I expect from {g}?",
    "What do you guarantee for the {n}?",
    "What does {g} offer with regard to {n}?",
    "I need a figure for the {n}. What may I rely on?",
    "How do you specify the {n} of {g}?",
)
_FAQ_MATERIAL_QUESTIONS = (
    "What do you guarantee for the {n}?",
    "How do you specify the {n} of {g}?",
    "What will I find on the delivery note under {n}?",
)
_FAQ_ANSWERS = (
    "{v}{c}.",
    "We guarantee {v}{c}.",
    "In every delivery: {v}{c}.",
    "You can rely on {v}{c}.",
)
_FAQ_GENERAL = (
    ("What is the smallest quantity I can order?", "{a} pallets of one type."),
    ("How long does a delivery take?", "Usually {b} weeks from the date of your order."),
    ("Can I visit the plant?", "Yes, please announce your visit {b} weeks in advance."),
    ("Do you send samples?", "Yes, up to {a} pieces are free of charge."),
    ("How are the goods packed?", "On wooden pallets with edge protection, {a} pallets per load."),
    ("Who answers technical questions?", "Our service team, normally within {a} working days."),
    ("Can we agree on other values?", "Please ask our sales office before you place the order."),
    ("Do you take pallets back?", "Yes, from {a} empty pallets of the same size."),
)


def cat_faq(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Frequently asked questions: the question names the property, the answer gives its value."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} questions and answers",
        number=f"QA-{sup.supplier_id}-{idx + 1}", revision=f"{idx + 1}", days=-45, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    q_mark, a_mark = rng.choice((("Q{k}: ", "A{k}: "), ("{k}. ", "Answer: "), ("{k}) ", "")))
    general = rng.sample(_FAQ_GENERAL, len(_FAQ_GENERAL))
    k = 0

    def ask(question: str, answer: str, facts: list[str]) -> None:
        nonlocal k
        k += 1
        doc.add(Block("para", q_mark.format(k=k) + question))
        doc.add(Block("para", _tidy(a_mark.format(k=k) + answer), facts=facts))

    def ask_general() -> None:
        question, answer = general.pop()
        ask(question, answer.format(a=rng.choice((2, 3, 4, 5)), b=rng.choice((4, 6, 8))), [])

    doc.add(Block("heading", f"{fam.label} {product.grade}: questions and answers", level=1))
    intro = (
        f"Our customers often ask the same questions about {product.grade}. The answers in this "
        "catalogue are binding for all our deliveries."
    )
    doc.add(Block("para", intro))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "Ordering", level=2))
    ask_general()
    ask_general()
    for group, cs in groups(_listed(ctx, fam, product, 0.2)):
        doc.add(Block("heading", group, level=2))
        for c in cs:
            label, tags = _name(ctx, c)
            w = _guar(ctx, c, product, [*tags, "QUESTION_ANSWER"])
            pool = _FAQ_QUESTIONS if c.kind == "NUMERIC" else _FAQ_MATERIAL_QUESTIONS
            question = rng.choice(pool).format(n=_mid(label), g=product.grade)
            cond = f" ({_cond(c)})" if c.context else ""
            ask(question, rng.choice(_FAQ_ANSWERS).format(v=w.text, c=cond), [_fid(ctx, c)])
        if len(general) > 2 and rng.random() < 0.5:
            ask_general()
    doc.add(Block("heading", "After the delivery", level=2))
    ask_general()
    doc.doc_nuisances.extend(["QUESTION_ANSWER", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier quality spec

# One sentence per step: {v} goods for this contract, {r} goods that are sold elsewhere.
_SORT_SENTENCES = (
    "Goods with {v} are packed for shipment. Goods that only reach {r} are sold as second choice.",
    "Second choice: {r}. First choice: {v}.",
    "To the outlet store if only {r} is met, to the customer if {v} is met.",
    "We ship goods with {v}; goods with only {r} are put aside as second choice.",
)
# (action for first-choice goods, action for second-choice goods, action for the rest)
_SORT_ACTIONS = (
    ("pack for shipment", "put aside as second choice", "scrap"),
    ("first choice, green label", "second choice, yellow label", "scrap, red label"),
    ("release to the customer", "move to the outlet store", "return to melting or recycling"),
)
_SORT_RULES = (
    "This specification covers first-choice goods, that is goods packed or released for the "
    "customer. Second-choice goods are sold through our outlet store and never delivered under "
    "this specification.",
    "You receive first-choice goods only. The limits for second choice are printed because our "
    "sorting staff work with the same document.",
    "Contract quality is first choice. Whatever we set aside for the outlet store as second "
    "choice is not offered to you.",
)


def qs_sorting(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Sorting instruction with a limit for shipped goods and a looser one for second choice."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Final sorting and delivery quality {fam.label}",
        number=f"FS-{sup.supplier_id}-{idx + 1}", revision=f"{idx + 1}", days=-75, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    sentences = rng.random() < 0.5
    form = rng.choice(_SORT_SENTENCES)
    ship, second, rest = rng.choice(_SORT_ACTIONS)
    ship_first = rng.random() < 0.5
    where = rng.choice(("first page", "before", "after", "footnote"))
    rule = rng.choice(_SORT_RULES)
    doc.add(Block("heading", f"Final sorting and delivery quality of {product.grade}", level=1))
    if where == "first page":
        doc.add(Block("para", rule))
    fill(ctx, "1", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "2 Sorting steps", level=2))
    if where == "before":
        doc.add(Block("para", rule))
    for n, c in enumerate(_listed(ctx, fam, product, 0.15), start=1):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "SORTING_RULE"])
        fid = _fid(ctx, c)
        title = f"Step {n}: {label}" + (f" ({_cond(c)})" if c.context else "")
        other = None
        if c.kind == "NUMERIC":
            other = _beside(c, product.values[c.ctq_id].guaranteed, rng, stricter=False)
        if sentences:
            doc.add(Block("heading", title, level=3))
            if other is None:
                text = f"Goods with {w.text} are packed for shipment. There is no second choice."
                doc.add(Block("para", text, facts=[fid]))
                continue
            text = _tidy(form.format(v=w.text, r=_other_text(ctx, c, other, w)))
            doc.add(Block("para", text, facts=[fid], refs=[("COMPETING", fid)]))
            continue
        doc.add(Block("heading", title, level=3))
        lines = [Block("para", f"{w.text} → {ship}", facts=[fid])]
        if other is not None:
            line = f"only {_other_text(ctx, c, other, w)} → {second}"
            lines.append(Block("para", line, refs=[("COMPETING", fid)]))
        for b in lines if ship_first else reversed(lines):
            doc.add(b)
        doc.add(Block("para", f"all others → {rest}"))
    if where == "after":
        doc.add(Block("heading", "3 Scope of delivery", level=2))
        doc.add(Block("para", rule))
    if where == "footnote":
        doc.add(Block("footnote", rule))
    doc.doc_nuisances.extend(["SORTING_RULE", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_CLAUSE_FORMS = (
    "The {n} shall be {v}{c}.",
    "{N}: {v}{c}",
    "Lots are delivered with {n} {v}{c}.",
)
_CONCESSION_TITLES = ("Concessions", "Register of deviations", "Deviation permits")
_IN_FORCE = (
    "in force, all deliveries",
    "in force until further notice",
    "in force for all new lots",
)
_NO_EFFECT = (
    "closed on {d}",
    "applied for on {d}, refused",
    "lot {t} only, used up",
    "withdrawn on {d}",
)
_CONCESSION_RULES = (
    "An entry in force takes the place of the value in the clause. Entries that are closed, "
    "refused, withdrawn or used up have no effect; there the clause applies unchanged.",
    "Please read section 2 together with the entries that are in force: they change the value of "
    "the clause. All other entries are kept as a record only.",
    'The last column decides. "In force" means that the value of the entry applies instead of '
    "the clause; with any other remark the clause applies.",
)


def qs_concessions(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Numbered clauses and a register of concessions; only those in force change a clause."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Delivery specification {fam.label}", number=f"DV-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-70, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    title = rng.choice(_CONCESSION_TITLES)
    form = rng.choice(_CLAUSE_FORMS)
    where = rng.choice(("clauses", "before", "after", "footnote"))
    rule = rng.choice(_CONCESSION_RULES)
    issued = date.fromisoformat(doc.issued)
    clauses: list[Block] = []
    entries: list[tuple[str, str, str, bool, str]] = []
    in_force = rng.choice(_IN_FORCE)
    for n, c in enumerate(_listed(ctx, fam, product, 0.15), start=1):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "CONCESSION_REGISTER"])
        fid, req, shown = _fid(ctx, c), product.values[c.ctq_id].guaranteed, w.text
        valid = False
        if c.kind == "NUMERIC" and rng.random() < RIVAL_SHARE:
            # A concession is always looser than the clause that it relaxes.
            stricter = _beside(c, req, rng, stricter=True) if rng.random() < 0.5 else None
            looser = _beside(c, req, rng, stricter=False)
            if stricter is not None:
                shown, valid = _other_text(ctx, c, stricter, w), True
                entries.append((f"2.{n}", label, w.text, True, fid))
            elif looser is not None:
                entries.append((f"2.{n}", label, _other_text(ctx, c, looser, w), False, fid))
        cond = f" ({_cond(c)})" if c.context else ""
        text = _tidy(form.format(n=_mid(label), N=label, v=shown, c=cond))
        clauses.append(
            Block(
                "para",
                f"2.{n} {text}",
                facts=[] if valid else [fid],
                refs=[("SUPERSEDED", fid)] if valid else [],
            )
        )
    rng.shuffle(entries)
    rows = [["Entry", "Clause", "Characteristic", "Value allowed", "Remark"]]
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    first = rng.randrange(3, 40)
    for clause, label, text, valid, fid in entries:
        at = len(rows)
        if valid:
            remark = in_force
            row_facts[at] = [fid]
        else:
            day = (issued - timedelta(days=rng.randrange(20, 400))).isoformat()
            remark = rng.choice(_NO_EFFECT).format(d=day, t=f"T{rng.randrange(100, 999)}")
            row_refs[at] = [("COMPETING", fid)]
        rows.append([f"D{first + at}", clause, label, text, remark])
    doc.add(Block("heading", f"Delivery specification for {product.grade}", level=1))
    fill(ctx, "1", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "2 Characteristics of the goods", level=2))
    if where == "clauses":
        doc.add(Block("para", f'See also section 3 "{title}". {rule}'))
    for b in clauses:
        doc.add(b)
    doc.add(Block("heading", f"3 {title}", level=2))
    if where == "before":
        doc.add(Block("para", rule))
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=[0.8, 0.8, 2.3, 2.2, 2.4],
            small=True,
        )
    )
    if where == "after":
        doc.add(Block("para", rule))
    if where == "footnote":
        doc.add(Block("footnote", f"Note on section 3: {rule}"))
    doc.doc_nuisances.extend(["CONCESSION_REGISTER", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ certificates


def _own_names(items: list[CertItem]) -> None:
    """Length and width of a cell share an alias; a certificate must tell them apart."""
    for i in items:
        if i.ctq.ctq_id in ("CE.LENGTH", "CE.WIDTH"):
            i.label = i.ctq.name


_FIELD_WORDS = (
    ("Characteristic", "Ordered", "Found", "Finding", ("in order", "NOT IN ORDER")),
    ("Test", "Limit agreed", "Test result", "Decision", ("accepted", "NOT ACCEPTED")),
    ("Property", "Requirement", "Measured on the lot", "Rating", ("complies", "DOES NOT COMPLY")),
)


def coa_fieldcodes(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Certificate form without a head row: every box carries its field code and caption."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Inspection certificate", prefix="FC", tag="FIELD_CODES",
    )  # fmt: skip
    _own_names(items)
    doc, rng = ctx.doc, ctx.rng
    name_cap, limit_cap, result_cap, verdict_cap, (good, bad) = rng.choice(_FIELD_WORDS)
    result_first = rng.random() < 0.4
    doc.add(Block("heading", doc.title, level=1))
    head = [
        [f"A01 Manufacturer\n{sup.name}", f"A02 Certificate No.\n{doc.doc_number}"],
        [f"A03 Customer\n{BUYER_NAME}", f"A04 Date of issue\n{doc.issued}"],
        [f"B01 Product\n{doc.target_product}", f"B02 Lot delivered\n{lot}"],
    ]
    doc.add(Block("table", rows=head, col_widths=[1.0, 1.0], small=True))
    rows: list[list[str]] = []
    row_facts: dict[int, list[str]] = {}
    first = rng.choice((1, 10, 20))
    for n, i in enumerate(items, start=first):
        cond = f"\n({_cond(i.ctq)})" if i.ctq.context else ""
        middle = [(limit_cap, i.limit), (result_cap, i.result_text)]
        if result_first:
            middle.reverse()
        boxes = [
            (name_cap, f"{i.label}{cond}"),
            *middle,
            (verdict_cap, good if i.ok else bad),
        ]
        row_facts[len(rows)] = [i.fact_id]
        rows.append([f"C{n:02d}{x} {cap}\n{t}" for x, (cap, t) in zip("abcd", boxes, strict=True)])
    doc.add(Block("table", rows=rows, row_facts=row_facts, col_widths=[2.6, 2.3, 2.3, 1.7]))
    signed = [[f"Z01 Statement\n{_disposition(items)}"], ["Z02 Inspector\nQuality Assurance"]]
    doc.add(Block("table", rows=signed, small=True))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_CORRECTION_FORMS = (
    "{x} {s} {d} = {v}",
    "{v} (instrument {x}, correction {s}{d})",
    "read {x}, correction {s}{d}, gives {v}",
)
_CORRECTION_RULES = (
    "The result of the lot is the value after correction. The uncorrected reading of the "
    "instrument is only given so that the calculation can be followed.",
    "Compare the corrected value with the agreed limit. What the instrument displayed before the "
    "correction is not a test result.",
    "We certify corrected values. Uncorrected instrument readings must not be used to judge the "
    "lot.",
)
_CORRECTION_REASONS = ("instrument calibration", "reference conditions", "zero drift")


def coa_correction(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """The cell of a result shows the instrument reading, the correction and what is certified."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Certificate of measured values", prefix="MV", tag="CORRECTED_READING",
    )  # fmt: skip
    _own_names(items)
    doc, rng = ctx.doc, ctx.rng
    form = rng.choice(_CORRECTION_FORMS)
    where = rng.choice(("before", "after", "footnote", "own page"))
    rule = rng.choice(_CORRECTION_RULES)
    limit_first = rng.random() < 0.5
    good, bad = rng.choice((("yes", "NO"), ("kept", "NOT KEPT"), ("OK", "NOT OK")))
    doc.add(Block("heading", doc.title, level=1))
    about = f"No. {doc.doc_number}, {doc.issued}\nLot {lot}, {doc.target_product}"
    doc.add(Block("para", f"{about}\n{sup.name} for {BUYER_NAME}"))
    if where == "before":
        doc.add(Block("para", rule))
    pair = ["Agreed limit", "Evaluation"]
    head = ["Characteristic", *(pair if limit_first else pair[::-1]), "Correction for"]
    rows = [[*head, "Limit kept"]]
    row_facts: dict[int, list[str]] = {}
    row_refs: Refs = {}
    for i in items:
        at = len(rows)
        cell, reason = i.result_text, "-"
        if i.ctq.kind == "NUMERIC":
            cell = f"{i.result_text} (no correction needed)"
            if rng.random() < RIVAL_SHARE:
                cell = _corrected(ctx, i, _guaranteed(world, sup, doc, i.ctq), form)
                reason = rng.choice(_CORRECTION_REASONS)
                row_refs[at] = [("COMPETING", i.fact_id)]
        row_facts[at] = [i.fact_id]
        cond = f"\n({_cond(i.ctq)})" if i.ctq.context else ""
        middle = [i.limit, cell] if limit_first else [cell, i.limit]
        rows.append([f"{i.label}{cond}", *middle, reason, good if i.ok else bad])
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            row_refs=row_refs,
            col_widths=[2.3, *([1.8, 2.7] if limit_first else [2.7, 1.8]), 1.5, 0.9],
            small=True,
        )
    )
    if where == "after":
        doc.add(Block("para", rule))
    doc.add(Block("para", _disposition(items)))
    if where == "own page":
        doc.add(Block("pagebreak"))
        doc.add(Block("heading", "Notes on the evaluation", level=2))
        doc.add(Block("para", rule))
    if where == "footnote":
        doc.add(Block("footnote", rule))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _corrected(ctx: Ctx, i: CertItem, req: Requirement, form: str) -> str:
    """Reading, correction and result such that reading plus correction is exactly the result."""
    value = Decimal(i.value)
    for _ in range(100):
        reading = _other_reading(i, req, ctx.rng)
        gap = value - Decimal(reading)
        size = _sci(abs(gap)) if "E" in i.value.upper() else format(abs(gap), "f")
        if Decimal(size) == abs(gap):
            shown = measured_text_as(size, i.ctq.unit, i.unit, ctx.style).text
            return form.format(
                x=_reading_text(ctx, i, reading),
                s="+" if gap > 0 else "-",
                d=shown,
                v=i.result_text,
            )
    raise ValueError(f"{i.ctq.ctq_id}: no reading near {i.value}")


LAYOUTS_7: dict[str, dict[str, Builder]] = {
    "SUPPLIER_DATASHEET": {"DS-ORDERKEY": ds_orderkey, "DS-CALCAID": ds_calcaid},
    "SUPPLIER_CATALOGUE": {"CAT-ONREQUEST": cat_onrequest, "CAT-FAQ": cat_faq},
    "SUPPLIER_QUALITY_SPEC": {"QS-SORTING": qs_sorting, "QS-CONCESSIONS": qs_concessions},
    "COA_OR_CERT": {"COA-FIELDCODES": coa_fieldcodes, "COA-CORRECTION": coa_correction},
}
HOLDOUT7_LAYOUTS = frozenset(n for v in LAYOUTS_7.values() for n in v)


def pick_layout7(genre: str, i: int, offset: int) -> tuple[str, Builder]:
    """Every other document uses a new family; the rest rotate through all earlier families."""
    new = LAYOUTS_7[genre]
    if i % 2 == 0:
        name = list(new)[(i // 2 + offset) % len(new)]
        return name, new[name]
    earlier: dict[str, Builder] = {}
    for registry in (LAYOUTS, LAYOUTS_2, LAYOUTS_3, LAYOUTS_4, LAYOUTS_5, LAYOUTS_6):
        earlier.update(registry[genre])
    name = list(earlier)[(i // 2 + offset) % len(earlier)]
    return name, earlier[name]
