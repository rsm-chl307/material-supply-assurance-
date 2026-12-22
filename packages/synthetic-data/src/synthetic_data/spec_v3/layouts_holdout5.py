# ruff: noqa: RUF001  (deliberate dash glyphs)
"""Fifth generation of holdout layouts (split ``holdout5``, ADR-034 / ADR-037 / ADR-038).

Written by an author who did not read the extractor, for one blind measurement. The families are
kept apart from the earlier registries, so all earlier splits stay byte-identical.

* ``DS-EDITIONROWS``: two table rows per property, the edition in force and the withdrawn one;
* ``DS-TILES``: a wall of tiles, each cell holding value, name and condition (no competitor);
* ``CAT-BASEPLUS``: values for the whole series, plus a list of types that deviate from them;
* ``CAT-BYPROPERTY``: one section per property, one line per type and one for a common product;
* ``QS-REPLY``: the customer's wish and the supplier's commitment for each item;
* ``QS-PROCESSDATA``: landscape table with a two-level head, guaranteed limit beside lot history;
* ``COA-JOURNAL``: laboratory journal, one row per reading; only the final lot sample counts;
* ``COA-STANZA``: a few lines per characteristic: void first test, valid result, other lots.

``COMPETING`` names the families in which each numeric characteristic also shows another number
of the same kind and unit. The document always says in words which one counts. Such places are
recorded as references of the fact, with the role ``SUPERSEDED`` (replaced by the stated value)
or ``COMPETING`` (never valid for this product, lot or contract).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

from synthetic_data.spec_v3.ctq import Ctq, Family, Requirement
from synthetic_data.spec_v3.genres import (
    DISCLAIMER,
    Ctx,
    _cond,
    _fid,
    _label,
)
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import LAYOUTS, Builder, _guar, _listed, _supplier_ctx
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import LAYOUTS_3
from synthetic_data.spec_v3.layouts_holdout4 import (
    LAYOUTS_4,
    CertItem,
    _certificate,
    _disposition,
    _with_unit,
    _wreq_as,
)
from synthetic_data.spec_v3.phrasing import measured_text_as
from synthetic_data.spec_v3.sections import fill, groups, pages_for
from synthetic_data.spec_v3.world import BUYER_NAME, Supplier, World, _fmt, _sci, q, step_of

SPLIT = "holdout5"
COMPETING = frozenset(
    {
        "DS-EDITIONROWS",
        "CAT-BASEPLUS",
        "CAT-BYPROPERTY",
        "QS-REPLY",
        "QS-PROCESSDATA",
        "COA-JOURNAL",
        "COA-STANZA",
    }
)
# Ratings that exist only in fixed sizes.
_RATINGS = {
    "JB.RATED_VOLTAGE": ("1000", "1500"),
    "JB.CABLE_CSA": ("2.5", "4", "6"),
}


# ================================================================ competing values


def _span(c: Ctq) -> Decimal:
    assert c.supplier_range is not None
    low, high = (Decimal(x) for x in c.supplier_range)
    return abs(high - low) or abs(low) / 20


def _plausible(c: Ctq, d: Decimal, like: Decimal) -> bool:
    """Same sign as the real value, and no percentage above 100."""
    return (d > 0) == (like > 0) and d != 0 and (c.unit != "%" or d <= 100)


def _other_requirement(c: Ctq, req: Requirement, rng: random.Random) -> Requirement:
    """A nearby requirement that differs from ``req`` in every limit (or in the tolerance)."""
    if c.kind != "NUMERIC":
        return req
    if c.ctq_id in _RATINGS:
        assert req.lower is not None
        return Requirement(lower=rng.choice([x for x in _RATINGS[c.ctq_id] if x != req.lower]))
    bound = req.lower or req.upper or ""
    if "E" in bound.upper():
        text = _sci(Decimal(bound) * Decimal(rng.choice(("0.2", "0.5", "2", "3"))))
        return Requirement(lower=text) if req.lower else Requirement(upper=text)
    step = step_of(c, req.lower, req.upper, req.tol, *(c.supplier_range or ()))
    for _ in range(200):
        off = max(step, q(_span(c) * Decimal(str(round(rng.uniform(0.05, 0.3), 3))), step))
        off *= rng.choice((-1, 1))
        if req.nominal is not None and req.tol is not None:
            tol = Decimal(req.tol) + off
            if Decimal(req.tol) / 3 < tol < Decimal(req.tol) * 3:
                return Requirement(nominal=req.nominal, tol=_fmt(tol, step))
            continue
        if req.lower is not None and req.upper is not None:
            low, high = Decimal(req.lower) + off, Decimal(req.upper) - off
            if low < high and _plausible(c, low, low.copy_abs()) and _plausible(c, high, high):
                return Requirement(lower=_fmt(low, step), upper=_fmt(high, step))
            continue
        value = Decimal(bound) + off
        if _plausible(c, value, Decimal(bound)):
            text = _fmt(value, step)
            return Requirement(lower=text) if req.lower else Requirement(upper=text)
    raise ValueError(f"{c.ctq_id}: no other value near {req}")


def _stricter(c: Ctq, a: Requirement, b: Requirement) -> bool:
    """Whether ``a`` asks for more than ``b`` (same comparator)."""
    if a.tol and b.tol:
        return Decimal(a.tol) < Decimal(b.tol)
    if a.lower and b.lower:
        return Decimal(a.lower) > Decimal(b.lower)
    return Decimal(a.upper or "0") < Decimal(b.upper or "0")


def _limits(req: Requirement) -> set[Decimal]:
    return {Decimal(x) for x in (req.lower, req.upper, req.nominal, req.tol) if x}


def _other_reading(i: CertItem, req: Requirement, rng: random.Random) -> str:
    """A reading near the item's result that equals neither the result nor a limit."""
    c, value = i.ctq, i.value
    if "E" in value.upper():
        text = value
        while Decimal(text) in {Decimal(value), *_limits(req)}:
            text = _sci(Decimal(value) * Decimal(str(round(rng.uniform(0.6, 1.6), 2))))
        return text
    exp = Decimal(value).as_tuple().exponent
    step = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
    if c.ctq_id in _RATINGS:
        step = Decimal("0.1")
    span = Decimal(req.tol) if req.tol else _span(c)
    for _ in range(200):
        off = max(step, q(span * Decimal(str(round(rng.uniform(0.04, 0.25), 3))), step))
        d = Decimal(value) + rng.choice((-1, 1)) * off * rng.choice((1, 1, 2))
        if _plausible(c, d, Decimal(value)) and d not in _limits(req):
            return _fmt(d, step)
    raise ValueError(f"{c.ctq_id}: no other reading near {value}")


def _lot_history(c: Ctq, req: Requirement, rng: random.Random) -> list[str]:
    """Lowest, average and highest lot of a process that keeps the limit; none equals it."""
    bound = req.lower or req.upper or ""
    if "E" in bound.upper():
        factors = ("1.4", "2.1", "3.3") if req.lower else ("0.3", "0.5", "0.8")
        return [_sci(Decimal(bound) * Decimal(f)) for f in factors]
    a = Decimal(str(round(rng.uniform(0.1, 0.25), 3)))
    b = a + Decimal(str(round(rng.uniform(0.15, 0.3), 3)))
    d = b + Decimal(str(round(rng.uniform(0.15, 0.3), 3)))
    if req.nominal and req.tol:
        nominal, tol = Decimal(req.nominal), Decimal(req.tol)
        raw = [nominal - tol * d, nominal + tol * (b - a), nominal + tol * d]
    elif req.lower and req.upper:
        low, width = Decimal(req.lower), Decimal(req.upper) - Decimal(req.lower)
        raw = [low + width * x for x in (a, b, d)]
    elif req.lower:
        room = _span(c)
        if c.unit == "%":
            room = min(room, 100 - Decimal(req.lower))
        raw = [Decimal(req.lower) + room * x for x in (a, b, d)]
    else:
        raw = [Decimal(req.upper or "0") * (1 - x) for x in (d, b, a)]
    step = step_of(c, req.lower, req.upper, req.nominal, req.tol)
    for _ in range(4):
        out = [q(x, step) for x in raw]
        if len({*out, *_limits(req)}) == 3 + len(_limits(req)):
            return [_fmt(x, step) for x in out]
        step /= 10
    raise ValueError(f"{c.ctq_id}: no lot history for {req}")


# ================================================================ writing helpers


def _name(ctx: Ctx, c: Ctq) -> tuple[str, list[str]]:
    """Like ``_label``, without the aliases that length and width of a cell share."""
    if c.ctq_id in ("CE.LENGTH", "CE.WIDTH"):
        return ctx.rng.choice((c.name, c.name.removeprefix("Cell ").capitalize())), []
    return _label(ctx, c)


def _tidy(text: str) -> str:
    """No double full stop after "min." or "max."."""
    return text.replace("min..", "min.").replace("max..", "max.")


# ================================================================ supplier datasheet

_EDITION_WORDS = (
    ("Edition {n} (this sheet)", "Edition {m} (withdrawn)", "Edition"),
    ("In force since {d}", "Until {e}, no longer valid", "Validity"),
    ("Current issue {n}", "Former issue {m}", "Issue"),
    ("New value", "Old value, replaced", "Status"),
)


def ds_editionrows(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Each property takes two rows: the edition in force and the withdrawn edition."""
    assert sup is not None
    edition = 2 + idx % 4
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"Data sheet {{grade}}, edition {edition}",
        number=f"ES-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=str(edition), days=-130 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    now_word, old_word, head = rng.choice(_EDITION_WORDS)
    before = (date.fromisoformat(doc.issued) - timedelta(days=1)).isoformat()
    now, old = (
        x.format(n=edition, m=edition - 1, d=doc.issued, e=before) for x in (now_word, old_word)
    )
    old_first = rng.random() < 0.5
    value_head = rng.choice(("Guaranteed value", "Assured property value", "Warranted limit"))
    doc.add(Block("heading", f"{product.grade} {fam.label}: data sheet", level=1))
    doc.add(Block("para", f"Edition {edition}, issued {doc.issued} by {sup.name}"))
    note = (
        f'Edition {edition} changes the values below. Rows marked "{now}" apply to every delivery '
        f'under this data sheet. Rows marked "{old}" are printed for comparison only.'
    )
    doc.add(Block("para", note))
    rows = [["Property", head, value_head, "Condition"]]
    row_facts: dict[int, list[str]] = {}
    row_refs: dict[int, list[tuple[str, str]]] = {}
    # The property is named in both rows or, as in many papers, only in the upper one.
    repeat = rng.random() < 0.5
    for c in _listed(ctx, fam, product, 0.3):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "EDITION_ROWS"])
        fid, at, cond = _fid(ctx, c), len(rows), _cond(c) or "-"
        if c.kind != "NUMERIC":
            rows.append([label, "All editions", w.text, cond])
            row_facts[at] = [fid]
            continue
        other = _other_requirement(c, product.values[c.ctq_id].guaranteed, rng)
        pair = [(now, w.text), (old, _wreq_as(ctx, c, other, w, unit_in_text=True).text)]
        if old_first:
            pair.reverse()
        rows.append([label, *pair[0], cond])
        rows.append([label, *pair[1], cond] if repeat else ["", *pair[1], ""])
        row_facts[at + old_first] = [fid]
        row_refs[at + (not old_first)] = [("SUPERSEDED", fid)]
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=1,
            row_facts=row_facts,
            row_refs=row_refs,
            small=True,
        )
    )
    doc.doc_nuisances.append("EDITION_ROWS")
    if tier != "clean":
        doc.add(Block("heading", "Storage", level=2))
        fill(ctx, "Storage", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def ds_tiles(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """A grid of tiles; every tile holds a value, its name and its condition."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} fact sheet", number=f"FS-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-125 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    across = rng.choice((2, 3, 3))
    value_first = rng.random() < 0.6
    doc.add(Block("heading", product.grade, level=1))
    doc.add(Block("para", f"{fam.label} by {sup.name}"))
    claim = rng.choice(
        (
            "What we guarantee for each delivery:",
            "Every tile shows one guaranteed property of the product.",
            "Our assured figures in brief:",
        )
    )
    doc.add(Block("para", claim))
    tiles: list[tuple[str, str]] = []
    for c in _listed(ctx, fam, product, 0.25):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "TILE_GRID"])
        lines = [w.text, label] if value_first else [label, w.text]
        if c.context:
            lines.append(f"({_cond(c)})")
        tiles.append(("\n".join(lines), _fid(ctx, c)))
    rows: list[list[str]] = []
    row_facts: dict[int, list[str]] = {}
    for k in range(0, len(tiles), across):
        chunk = tiles[k : k + across]
        row_facts[len(rows)] = [fid for _, fid in chunk]
        rows.append([*[text for text, _ in chunk], *[""] * (across - len(chunk))])
    doc.add(Block("table", rows=rows, row_facts=row_facts, col_widths=[1.0] * across))
    doc.doc_nuisances.append("TILE_GRID")
    if tier == "hard":
        doc.add(Block("heading", "Good to know", level=2))
        fill(ctx, "Advice", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier catalogue


def _type_names(grade: str, n: int) -> list[str]:
    """Names of further types: the real grade with another last digit (SG-111AR -> SG-114AR)."""
    at = max(k for k, ch in enumerate(grade[:6]) if ch.isdigit())
    others = [d for d in "123456789" if d != grade[at]]
    return [f"{grade[:at]}{d}{grade[at + 1 :]}" for d in others[:n]]


_SERIES_WORDS = (
    ("Series values", "Deviating types", "Series value"),
    ("Standard programme data", "Types with other values", "Standard value"),
    ("Common properties", "Exceptions", "Common value"),
)


def cat_baseplus(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Values of the whole series and a separate list of types that deviate from them."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} series", number=f"SR-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-70, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    base_title, dev_title, base_head = rng.choice(_SERIES_WORDS)
    dev_first = rng.random() < 0.4
    dev_as_table = rng.random() < 0.5
    others = _type_names(product.grade, {"clean": 2, "realistic": 4, "hard": 6}[tier])
    order = sorted([product.grade, *others])
    doc.add(Block("heading", f"{fam.label} series", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 3, 6), 2, max_pages // 3))
    rule = (
        f'The series consists of the types {", ".join(order)}. The values under "{base_title}" are '
        f'guaranteed for all of them, except where "{dev_title}" names another guaranteed value '
        "for a type; that value then takes the place of the common one."
    )
    listed = _listed(ctx, fam, product, 0.2)
    numeric = [c for c in listed if c.kind == "NUMERIC"]
    own = {c.ctq_id for c in rng.sample(numeric, max(1, (len(numeric) + rng.randrange(2)) // 2))}
    base = [["Property", base_head, "Condition"]]
    base_facts: dict[int, list[str]] = {}
    base_refs: dict[int, list[tuple[str, str]]] = {}
    # (type, property, value, series value, fact stated here, fact of the target it competes with)
    deviations: list[tuple[str, str, str, str, str, str]] = []
    for c in listed:
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "SERIES_EXCEPTIONS"])
        fid, req = _fid(ctx, c), product.values[c.ctq_id].guaranteed
        shown = w.text
        if c.ctq_id in own:
            other = _other_requirement(c, req, rng)
            shown = _wreq_as(ctx, c, other, w, unit_in_text=True).text
            deviations.append((product.grade, label, w.text, shown, fid, ""))
            base_refs[len(base)] = [("SUPERSEDED", fid)]
        else:
            base_facts[len(base)] = [fid]
        if c.kind == "NUMERIC" and (c.ctq_id not in own or rng.random() < 0.3):
            series = other if c.ctq_id in own else req
            rival = _other_requirement(c, series, rng)
            if rival != req:  # another type must not share the value of the target
                text = _wreq_as(ctx, c, rival, w, unit_in_text=True).text
                deviations.append((rng.choice(others), label, text, shown, "", fid))
        base.append([label, shown, _cond(c) or "-"])
    deviations.sort(key=lambda d: d[0])
    base_blocks = [
        Block("heading", base_title, level=2),
        Block(
            "table",
            rows=base,
            header_rows=1,
            row_facts=base_facts,
            row_refs=base_refs,
            small=True,
        ),
    ]
    dev_blocks = [Block("heading", dev_title, level=2)]
    if dev_as_table:
        rows = [["Type", "Property", "Guaranteed value of this type"]]
        facts: dict[int, list[str]] = {}
        refs: dict[int, list[tuple[str, str]]] = {}
        for grade, label, text, _, fid, target_fid in deviations:
            if fid:
                facts[len(rows)] = [fid]
            else:
                refs[len(rows)] = [("COMPETING", target_fid)]
            rows.append([grade, label, text])
        dev_blocks.append(
            Block("table", rows=rows, header_rows=1, row_facts=facts, row_refs=refs, small=True)
        )
    else:
        form = rng.choice(
            (
                "{g}: {n} {v} instead of {s}",
                "{g} is supplied with {n} {v} in place of the common {s}",
                "Instead of {s}, type {g} has {n} {v}",
            )
        )
        for grade, label, text, series_text, fid, target_fid in deviations:
            line = form.format(g=grade, n=label, v=text, s=series_text)
            dev_blocks.append(
                Block(
                    "para",
                    line,
                    facts=[fid] if fid else [],
                    refs=[] if fid else [("COMPETING", target_fid)],
                )
            )
    doc.add(Block("heading", "How to read this catalogue", level=2))
    doc.add(Block("para", rule))
    for b in [*dev_blocks, *base_blocks] if dev_first else [*base_blocks, *dev_blocks]:
        doc.add(b)
    doc.doc_nuisances.extend(["SERIES_EXCEPTIONS", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_MARKET_WORDS = (
    "Usual product on the market",
    "Conventional product (not from us)",
    "For comparison: average of other makes",
)
_TYPE_LINES: tuple[Callable[[str, str], str], ...] = (
    lambda g, v: f"{g}: {v}",
    lambda g, v: f"{v} for {g}",
    lambda g, v: f"{g} | {v}",
    lambda g, v: f"• {g} – {v}",
)


def cat_byproperty(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """One section per property; a line for each type and one for a common market product."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} buyer's guide", number=f"BG-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-65, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    names = [
        product.grade,
        *_type_names(product.grade, {"clean": 2, "realistic": 3, "hard": 5}[tier]),
    ]
    rng.shuffle(names)
    market = rng.choice(_MARKET_WORDS)
    lines = [*names, market] if rng.random() < 0.5 else [market, *names]
    write_line = rng.choice(_TYPE_LINES)
    doc.add(Block("heading", f"{fam.label}: buyer's guide", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "Property by property", level=2))
    intro = (
        "Each section takes one property and lists the value we guarantee for each of our types. "
        f'The line "{market}" is not an offer; it only helps to place our types.'
    )
    doc.add(Block("para", intro))
    for c in _listed(ctx, fam, product, 0.2):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "PROPERTY_SECTIONS", "DISTRACTOR_PRODUCTS"])
        req, fid = product.values[c.ctq_id].guaranteed, _fid(ctx, c)
        doc.add(Block("heading", label, level=3))
        if c.context:
            doc.add(Block("para", f"Condition – {_cond(c)}"))
        if c.kind != "NUMERIC":
            doc.add(Block("para", write_line("All our types", w.text), facts=[fid]))
            continue
        for name in lines:
            if name == product.grade:
                doc.add(Block("para", write_line(name, w.text), facts=[fid]))
                continue
            other = _wreq_as(ctx, c, _other_requirement(c, req, rng), w, unit_in_text=True)
            doc.add(Block("para", write_line(name, other.text), refs=[("COMPETING", fid)]))
    doc.doc_nuisances.extend(["PROPERTY_SECTIONS", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier quality spec

_REPLY_LINES = (
    ("Customer's wish", "Our commitment"),
    ("Enquiry", "Guaranteed by us"),
    ("Asked for", "Agreed and binding"),
)
_REPLY_SENTENCES = (
    "We commit to {c}; the enquiry had asked for {r}.",
    "The enquiry asks for {r}. Our binding commitment is {c}.",
    "Binding for our deliveries: {c}. Value in the enquiry: {r}.",
)
_REPLY_STRICTER = (
    "The enquiry asks for {r}. We cannot hold this in series production and guarantee {c}.",
    "We guarantee {c}. The value of {r} in the enquiry is declined.",
)


def qs_reply(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Reply to an enquiry: the customer's wish beside the supplier's binding commitment."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Quality commitment {fam.label}", number=f"QC-{sup.supplier_id}-{idx + 1}",
        revision="1", days=-95, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    sentences = rng.random() < 0.5
    wish, commit = rng.choice(_REPLY_LINES)
    commit_first = rng.random() < 0.5
    doc.add(Block("heading", f"Quality commitment for {product.grade}", level=1))
    doc.add(Block("para", f"{sup.name} in reply to the enquiry of {BUYER_NAME}"))
    fill(ctx, "1", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("heading", "2 Reply to the technical points of the enquiry", level=2))
    intro = (
        "For each point we repeat the value of the enquiry and state the value we commit to. Only "
        "our commitment becomes part of the contract; the enquiry itself does not."
    )
    doc.add(Block("para", intro))
    n = 0
    for group, cs in groups(_listed(ctx, fam, product, 0.15)):
        doc.add(Block("heading", group, level=3))
        for c in cs:
            n += 1
            label, tags = _name(ctx, c)
            w = _guar(ctx, c, product, [*tags, "ENQUIRY_REPLY"])
            fid, req = _fid(ctx, c), product.values[c.ctq_id].guaranteed
            title = f"Point {n}: {label}" + (f" ({_cond(c)})" if c.context else "")
            if c.kind != "NUMERIC":
                text = f"{title}. The enquiry leaves this open. We commit to {w.text}."
                doc.add(Block("para", text, facts=[fid]))
                continue
            other = _other_requirement(c, req, rng)
            asked = _wreq_as(ctx, c, other, w, unit_in_text=True).text
            if sentences:
                pool: tuple[str, ...] = _REPLY_SENTENCES
                if _stricter(c, other, req):
                    pool = (*pool, *_REPLY_STRICTER)
                text = _tidy(rng.choice(pool).format(c=w.text, r=asked))
                block = Block("para", f"{title}. {text}", facts=[fid], refs=[("COMPETING", fid)])
                doc.add(block)
                continue
            doc.add(Block("para", title))
            pair = [
                Block("para", f"{commit}: {w.text}", facts=[fid]),
                Block("para", f"{wish}: {asked}", refs=[("COMPETING", fid)]),
            ]
            for b in pair if commit_first else reversed(pair):
                doc.add(b)
    doc.doc_nuisances.extend(["ENQUIRY_REPLY", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_HISTORY_WORDS = (
    ("Guaranteed", "Limit", "Lots of last year, for information", "Lowest", "Average", "Highest"),
    ("Contract value", "Requirement", "Process history (not guaranteed)", "Low", "Mean", "High"),
    ("Assured to customer", "Bound", "Own statistics, no commitment", "Least", "Typical", "Most"),
)


def qs_processdata(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Landscape table with a two-level head: the guaranteed limit beside the lot history."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Quality data sheet {fam.label}", number=f"QD-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-90, zh=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    doc.layout = "landscape"
    group, limit, history, low, mean, high = rng.choice(_HISTORY_WORDS)
    limit_first = rng.random() < 0.5
    doc.add(Block("heading", f"Quality data {product.grade}", level=1))
    note = (
        f'We guarantee the values under "{group}". The figures under "{history}" describe past '
        "production and give no right to the same result in future."
    )
    doc.add(Block("para", note))
    doc.add(Block("heading", "1 Characteristics", level=2))
    lead = ["Characteristic", "Condition", "Unit"]
    if limit_first:
        rows = [[*lead, group, history, "", ""], ["", "", "", limit, low, mean, high]]
        wide = (4, 0, 6, 0)
    else:
        rows = [[*lead, history, "", "", group], ["", "", "", low, mean, high, limit]]
        wide = (3, 0, 5, 0)
    past_widths, limit_width = [1.1, 1.1, 1.1], [2.4]
    widths = [*limit_width, *past_widths] if limit_first else [*past_widths, *limit_width]
    row_facts: dict[int, list[str]] = {}
    row_refs: dict[int, list[tuple[str, str]]] = {}
    for c in _listed(ctx, fam, product, 0.15):
        label, tags = _name(ctx, c)
        w = _guar(ctx, c, product, [*tags, "PROCESS_DATA", "TWO_LEVEL_HEAD"], unit_in_text=False)
        fid, past = _fid(ctx, c), ["-", "-", "-"]
        if c.kind == "NUMERIC":
            values = _lot_history(c, product.values[c.ctq_id].guaranteed, rng)
            past = [measured_text_as(v, c.unit, w.unit_as_written, ctx.style).text for v in values]
            row_refs[len(rows)] = [("COMPETING", fid)]
        row_facts[len(rows)] = [fid]
        cells = [w.text, *past] if limit_first else [*past, w.text]
        rows.append([label, _cond(c) or "-", w.unit_as_written or "-", *cells])
    doc.add(
        Block(
            "table",
            rows=rows,
            header_rows=2,
            row_facts=row_facts,
            row_refs=row_refs,
            spans=[wide],
            col_widths=[2.2, 4.0, 0.9, *widths],
            small=True,
        )
    )
    doc.doc_nuisances.extend(["PROCESS_DATA", "TWO_LEVEL_HEAD", "MERGED_CELLS"])
    doc.add(Block("heading", "2 Inspection and records", level=2))
    fill(ctx, "2", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ certificates


def _reading_text(ctx: Ctx, i: CertItem, value: str) -> str:
    return _with_unit(measured_text_as(value, i.ctq.unit, i.unit, ctx.style).text, i.unit)


def _guaranteed(world: World, sup: Supplier, doc: Doc, c: Ctq) -> Requirement:
    product = next(p for p in sup.products if p.grade == doc.target_product)
    return product.values[c.ctq_id].guaranteed


_JOURNAL_WORDS = (
    ("final sample", "pilot sample", "retained sample"),
    ("shipping sample", "start-up sample", "reserve sample"),
    ("release sample", "set-up sample", "reference sample"),
)


def coa_journal(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Laboratory journal with one row per reading; only the final lot sample is certified."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Certified journal extract", prefix="JE", tag="LAB_JOURNAL",
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    final, pilot, retained = rng.choice(_JOURNAL_WORDS)
    before = f"{lot[:-2]}{int(lot[-2:]) - 1:02d}"
    by_item = rng.random() < 0.5
    doc.add(Block("heading", doc.title, level=1))
    doc.add(Block("para", f"{doc.doc_number}, issued {doc.issued} by {sup.name} for {BUYER_NAME}"))
    about = (
        f"This extract certifies lot {lot} of {doc.target_product}. The result of the lot is the "
        f"reading of the {final}. A {pilot} was taken before the process was stable, and a "
        f"{retained} belongs to the earlier lot {before}; neither counts for lot {lot}."
    )
    doc.add(Block("para", about))
    issued = date.fromisoformat(doc.issued)
    day = {pilot: 6, final: 3, retained: 2}
    stages = [pilot, final, retained]
    rng.shuffle(stages)
    entries: list[tuple[int, int, CertItem, str]] = []
    for k, i in enumerate(items):
        used = [final]
        if i.ctq.kind == "NUMERIC":
            used = [final, *rng.sample([pilot, retained], rng.choice((1, 2)))]
        entries.extend((k, stages.index(s), i, s) for s in used)
    entries.sort(key=(lambda e: (e[0], e[1])) if by_item else (lambda e: (e[1], e[0])))
    head = ["Entry", "Date", "Sample", "Characteristic", "Reading", "Limit", "Finding"]
    rows = [head]
    row_facts: dict[int, list[str]] = {}
    row_refs: dict[int, list[tuple[str, str]]] = {}
    first = rng.randrange(100, 900)
    for _, _, i, stage in entries:
        at = len(rows)
        if stage == final:
            reading, finding = i.result_text, "in order" if i.ok else "NOT IN ORDER"
            row_facts[at] = [i.fact_id]
        else:
            other = _other_reading(i, _guaranteed(world, sup, doc, i.ctq), rng)
            reading, finding = _reading_text(ctx, i, other), "not assessed"
            row_refs[at] = [("COMPETING", i.fact_id)]
        taken = (issued - timedelta(days=day[stage])).isoformat()
        rows.append([str(first + at), taken, stage, i.label, reading, i.limit, finding])
    doc.add(
        Block("table", rows=rows, header_rows=1, row_facts=row_facts, row_refs=row_refs, small=True)
    )
    doc.add(Block("para", _disposition(items)))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_VOID_REASONS = (
    "void, instrument out of calibration",
    "void, specimen mixed up",
    "void, wrong specimen size",
    "void, specimen damaged before the test",
)
_STANZA_WORDS = (
    ("Limit in the order", "Valid result of this lot", "within the limit", "OUTSIDE THE LIMIT"),
    ("Ordered", "Certified for this lot", "complies", "DOES NOT COMPLY"),
    ("Agreed", "Result of the delivered lot", "accepted", "NOT ACCEPTED"),
)
_OTHER_LOTS = ("Average of the last ten lots", "Previous delivery", "First lot of last year")


def coa_stanza(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Some lines per characteristic: void first test, valid result, figures of other lots."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Certificate of conformity with test values", prefix="CV", tag="RESULT_STANZA",
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    ordered, valid, good, bad = rng.choice(_STANZA_WORDS)
    issued = date.fromisoformat(doc.issued)
    doc.add(Block("heading", doc.title, level=1))
    info = (
        f"Certificate {doc.doc_number}\nProduct {doc.target_product}\nLot {lot}\n"
        f"Issued {doc.issued} by {sup.name}\nFor {BUYER_NAME}"
    )
    doc.add(Block("para", info))
    note = (
        f'The line "{valid}" gives the certified value. Void tests are listed because our '
        "procedure requires it; figures of other lots are for information."
    )
    doc.add(Block("para", note))
    for n, i in enumerate(items, start=1):
        cond = f" ({_cond(i.ctq)})" if i.ctq.context else ""
        doc.add(Block("heading", f"{n}. {i.label}{cond}", level=3))
        context = [("CONTEXT", i.fact_id)]
        limit = Block("para", f"{ordered}: {i.limit}", refs=context)
        verdict = good if i.ok else bad
        tested = (issued - timedelta(days=3)).isoformat()
        result = Block(
            "para", f"{valid} (tested {tested}): {i.result_text}, {verdict}", facts=[i.fact_id]
        )
        body = [result]
        if i.ctq.kind == "NUMERIC":
            req = _guaranteed(world, sup, doc, i.ctq)
            rival = [("COMPETING", i.fact_id)]
            kinds = rng.choice((("void",), ("other",), ("void", "other")))
            if "void" in kinds:
                day = (issued - timedelta(days=5)).isoformat()
                text = _reading_text(ctx, i, _other_reading(i, req, rng))
                line = f"First test (tested {day}): {text}, {rng.choice(_VOID_REASONS)}"
                body.insert(0, Block("para", line, refs=rival))
            if "other" in kinds:
                text = _reading_text(ctx, i, _other_reading(i, req, rng))
                at = rng.choice((0, len(body)))
                line = f"{rng.choice(_OTHER_LOTS)}: {text}, for information"
                body.insert(at, Block("para", line, refs=rival))
        for b in [limit, *body] if rng.random() < 0.6 else [*body, limit]:
            doc.add(b)
    doc.add(Block("heading", "Decision", level=2))
    doc.add(Block("para", _disposition(items)))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


LAYOUTS_5: dict[str, dict[str, Builder]] = {
    "SUPPLIER_DATASHEET": {"DS-EDITIONROWS": ds_editionrows, "DS-TILES": ds_tiles},
    "SUPPLIER_CATALOGUE": {"CAT-BASEPLUS": cat_baseplus, "CAT-BYPROPERTY": cat_byproperty},
    "SUPPLIER_QUALITY_SPEC": {"QS-REPLY": qs_reply, "QS-PROCESSDATA": qs_processdata},
    "COA_OR_CERT": {"COA-JOURNAL": coa_journal, "COA-STANZA": coa_stanza},
}
HOLDOUT5_LAYOUTS = frozenset(n for v in LAYOUTS_5.values() for n in v)


def pick_layout5(genre: str, i: int, offset: int) -> tuple[str, Builder]:
    """Every other document uses a new family; the rest rotate through all earlier families."""
    new = LAYOUTS_5[genre]
    if i % 2 == 0:
        name = list(new)[(i // 2 + offset) % len(new)]
        return name, new[name]
    earlier = {**LAYOUTS[genre], **LAYOUTS_2[genre], **LAYOUTS_3[genre], **LAYOUTS_4[genre]}
    name = list(earlier)[(i // 2 + offset) % len(earlier)]
    return name, earlier[name]
