# ruff: noqa: RUF001  (deliberate dash glyphs)
"""Fourth generation of holdout layouts (split ``holdout4``, ADR-034 / ADR-037 / ADR-038).

Written by an author who did not read the extractor, for one blind measurement. The families are
kept apart from the earlier registries, so ``dev``, ``holdout``, ``holdout2`` and ``holdout3``
stay byte-identical.

* ``DS-LIMITCOLS``: the limit type is the column (min. / nominal / tolerance / max.), cells hold
  bare numbers;
* ``CAT-GRADEROWS``: one row per grade, one column per characteristic, unit (and sometimes
  "min." / "max.") in the column head;
* ``QS-RELEASE``: a tighter internal control limit beside the binding delivery limit, rows merged
  under their test station;
* ``COA-LETTER``: a letter; result and limit in one sentence, in either order;
* ``COA-SPECIMENS``: three specimens per characteristic, the mean is the reported result;
* ``COA-TWOPART``: limits and results in two separate tables joined by a reference number.

Certificates differ from ``build_coa`` in two ways. Every number is written in one unit per
characteristic, which stands beside it or in its unit cell. And ``NONCONFORMING_RATE`` of them
hold one or two results outside **both** the printed limit and the buyer's base requirement
(``build_coa`` never leaves the printed limit); the printed verdict is derived from the values.
Such a result belongs to the certificate's lot only: ``truth/products.jsonl`` keeps the world
model's ``measured_lot``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from decimal import Decimal

from synthetic_data.rng import rng_for
from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.ctq import Ctq, Family, Requirement
from synthetic_data.spec_v3.genres import (
    DISCLAIMER,
    STANDARDS,
    Ctx,
    _cond,
    _fid,
    _label,
    _shift,
    _state,
    _wreq,
)
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import (
    LAYOUTS,
    Builder,
    _grade_columns,
    _guar,
    _is_target,
    _listed,
    _supplier_ctx,
)
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import LAYOUTS_3
from synthetic_data.spec_v3.phrasing import Written, measured_text, measured_text_as
from synthetic_data.spec_v3.sections import fill, groups, pages_for
from synthetic_data.spec_v3.world import BUYER_NAME, Supplier, World, _fmt, _sci, q

SPLIT = "holdout4"
NONCONFORMING_RATE = 0.35  # share of the new certificates with a result outside the limit


def _with_unit(number: str, unit: str | None) -> str:
    if not unit:
        return number
    return f"{number}{unit}" if unit in ("%", "°") else f"{number} {unit}"


def _wreq_as(ctx: Ctx, c: Ctq, req: Requirement, like: Written, *, unit_in_text: bool) -> Written:
    """Write ``req`` in the unit already chosen for ``like``."""
    style = ctx.style
    ctx.style = replace(style, alt_unit_share=1.0 if "ALT_UNIT" in like.nuisances else 0.0)
    w = _wreq(ctx, c, req, unit_in_text=unit_in_text)
    ctx.style = style
    if w.unit_as_written != like.unit_as_written:
        raise ValueError(f"{c.ctq_id}: {w.unit_as_written} instead of {like.unit_as_written}")
    return w


# ================================================================ supplier datasheet

_LIMIT_HEADS = (
    ("Min.", "Nom.", "Tol. (±)", "Max."),
    ("Minimum", "Nominal", "± Tolerance", "Maximum"),
    ("Lower limit", "Target", "Tolerance ±", "Upper limit"),
)


def ds_limitcols(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Bare numbers; the column says whether a number is a minimum, nominal or maximum."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_DATASHEET", code="DS",
        title=f"{fam.label} technical data", number=f"LD-{sup.supplier_id[-3:]}-{idx + 1}",
        revision=f"{2025 + idx % 2}", days=-145 + 10 * (idx % 5), zh=False,
    )  # fmt: skip
    doc = ctx.doc
    heads = ctx.rng.choice(_LIMIT_HEADS)
    unit_first = ctx.rng.random() < 0.5
    doc.add(Block("heading", f"{product.grade} – {fam.label}", level=1))
    doc.add(Block("para", fam.variants[product.variant]))
    doc.add(Block("heading", "Guaranteed limits", level=2))
    head = ["Parameter", "Conditions"]
    rows = [[*head, "Unit", *heads] if unit_first else [*head, *heads, "Unit"]]
    first = 3 if unit_first else 2
    row_facts: dict[int, list[str]] = {}
    spans: list[tuple[int, int, int, int]] = []
    for c in _listed(ctx, fam, product, 0.25):
        label, tags = _label(ctx, c)
        req = product.values[c.ctq_id].guaranteed
        values = ["-", "-", "-", "-"]
        w = Written("")
        if c.kind == "NUMERIC":
            lead = req.nominal or req.lower or req.upper
            assert lead is not None
            shown = measured_text(lead, c.unit, ctx.style, ctx.rng)
            for k, v in enumerate((req.lower, req.nominal, req.tol, req.upper)):
                if v is not None:
                    values[k] = measured_text_as(v, c.unit, shown.unit_as_written, ctx.style).text
            w = Written("", unit_as_written=shown.unit_as_written, nuisances=shown.nuisances)
        else:
            values = [" / ".join(req.allowed), "", "", ""]
            spans.append((first, len(rows), first + 3, len(rows)))
        unit = w.unit_as_written or "-"
        lead_cells = [label, _cond(c) or "-"]
        rows.append([*lead_cells, unit, *values] if unit_first else [*lead_cells, *values, unit])
        row_facts[len(rows) - 1] = [_fid(ctx, c)]
        _state(ctx, c, req, ir.GUARANTEED, w, [*tags, "LIMIT_COLUMNS"])
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, spans=spans, small=True))
    doc.doc_nuisances.append("LIMIT_COLUMNS")
    if tier != "clean":
        doc.add(Block("heading", "Handling", level=2))
        fill(ctx, "Handling", 1)
        doc.doc_nuisances.append("DISTRACTOR_NUMBERS")
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier catalogue


def _decoy_requirement(own: Requirement, value: str | None) -> Requirement:
    """``own`` with its first limit replaced by the decoy grade's value."""
    if value is None or (Decimal(value) <= 0 < Decimal(own.lower or own.upper or "1")):
        return own  # no decoy value, or one that no real product could have
    if own.lower is not None:
        return replace(own, lower=value)
    if own.upper is not None:
        return replace(own, upper=value)
    return replace(own, nominal=value)


def cat_graderows(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Selection tables with one row per grade; units stand in the column heads."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_CATALOGUE", code="CAT",
        title=f"{sup.name} {fam.label} assortment", number=f"AT-{sup.supplier_id}-{idx + 1}",
        revision=f"{idx + 1}", days=-80, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    limit_in_head = ctx.rng.random() < 0.5
    corner = ctx.rng.choice(("Type", "Grade", "Article"))
    doc.add(Block("heading", f"{fam.label} assortment", level=1))
    fill(ctx, "Overview", pages_for(tier, idx, (1, 3, 6), 2, max_pages // 3))
    doc.add(Block("heading", "Guaranteed values by grade", level=2))
    cols = _grade_columns(world, sup, product, {"clean": 3, "realistic": 6, "hard": 10}[tier], "R")
    listed = _listed(ctx, fam, product, 0.2)
    per = 4
    for start in range(0, len(listed), per):
        rows = [[corner], [""], *[[grade] for grade, _, _ in cols]]
        facts: list[str] = []
        for c in listed[start : start + per]:
            label, tags = _label(ctx, c)
            own = product.values[c.ctq_id].guaranteed
            target = _wreq(ctx, c, own, unit_in_text=False)
            bare = limit_in_head and c.comparator in ("MIN", "MAX")
            if bare:
                target.lower_inclusive = target.upper_inclusive = True
                target.nuisances = [n for n in target.nuisances if n != "STRICT_BOUND"]
            unit = f"[{target.unit_as_written}]" if target.unit_as_written else ""
            rows[0].append(label)
            rows[1].append(f"{c.comparator.lower()}. {unit}".strip() if bare else unit)
            for row, col in zip(rows[2:], cols, strict=True):
                _, p, decoy = col
                req: Requirement | None = None
                if p is not None:
                    req = p.values[c.ctq_id].guaranteed if c.ctq_id in p.values else None
                elif decoy is not None:
                    req = _decoy_requirement(own, decoy.get(c.ctq_id))
                if req is None:
                    row.append("-")
                elif bare:
                    number = req.lower or req.upper
                    assert number is not None
                    shown = target.unit_as_written
                    row.append(measured_text_as(number, c.unit, shown, ctx.style).text)
                elif _is_target(col, product):
                    row.append(target.text)
                else:
                    row.append(_wreq_as(ctx, c, req, target, unit_in_text=False).text)
            extra = [*tags, "GRADE_ROWS", "DISTRACTOR_PRODUCTS"]
            _state(ctx, c, own, ir.GUARANTEED, target, extra)
            facts.append(_fid(ctx, c))
        heads = 2 if any(rows[1]) else 1  # no unit row when no column has a unit
        del rows[heads:2]
        at = heads + next(k for k, col in enumerate(cols) if _is_target(col, product))
        doc.add(Block("table", rows=rows, header_rows=heads, row_facts={at: facts}, small=True))
        doc.add(Block("spacer"))
    doc.doc_nuisances.extend(["GRADE_ROWS", "DISTRACTOR_PRODUCTS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ supplier quality spec

_STATIONS = {
    "Electrical": "Electrical test bench",
    "Optical and ageing": "Optical laboratory",
    "Dimensional": "Metrology room",
    "Mechanical, thermal and other": "Materials laboratory",
    "Material, construction and compliance": "Document check",
}
_RELEASE_WORDS = (
    ("Internal control limit", "Delivery limit"),
    ("In-house control value", "Value guaranteed to customer"),
    ("Process warning limit", "Release limit for shipment"),
)


def qs_release(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Internal control limit and binding delivery limit side by side, grouped by station."""
    assert sup is not None
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="SUPPLIER_QUALITY_SPEC", code="QS",
        title=f"Outgoing release standard {fam.label}", number=f"RS-{sup.supplier_id}-{idx + 1}",
        revision="C", days=-105, zh=False,
    )  # fmt: skip
    doc = ctx.doc
    internal, delivery = ctx.rng.choice(_RELEASE_WORDS)
    delivery_first = ctx.rng.random() < 0.5
    doc.add(Block("heading", f"Outgoing release standard {product.grade}", level=1))
    fill(ctx, "1", pages_for(tier, idx, (1, 2, 4), 2, max_pages // 3))
    doc.add(Block("pagebreak"))  # keeps every merged station cell on one page
    doc.add(Block("heading", "2 Release limits", level=2))
    note = (
        f'Only the column "{delivery}" is binding towards the customer. '
        f'The column "{internal}" serves our own process control.'
    )
    doc.add(Block("para", note))
    pair = [delivery, internal] if delivery_first else [internal, delivery]
    rows = [["Station", "Characteristic", *pair, "Method"]]
    row_facts: dict[int, list[str]] = {}
    spans: list[tuple[int, int, int, int]] = []
    for group, cs in groups(_listed(ctx, fam, product, 0.15)):
        start = len(rows)
        for k, c in enumerate(cs):
            label, tags = _label(ctx, c)
            w = _guar(ctx, c, product, [*tags, "INTERNAL_LIMIT"])
            req = product.values[c.ctq_id].guaranteed
            tight = _shift(c, req, 1)
            usable = tight != req and (tight.upper is None or Decimal(tight.upper) > 0)
            fixed = c.supplier_range is not None and c.supplier_range[0] == c.supplier_range[1]
            own = "-"
            if usable and not fixed:
                own = _wreq_as(ctx, c, tight, w, unit_in_text=True).text
            cells = [w.text, own] if delivery_first else [own, w.text]
            method = _cond(c) or STANDARDS[fam.code][k % 4]
            rows.append([_STATIONS[group] if k == 0 else "", label, *cells, method])
            row_facts[len(rows) - 1] = [_fid(ctx, c)]
        if len(rows) - start > 1:
            spans.append((0, start, 0, len(rows) - 1))
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, spans=spans, small=True))
    doc.doc_nuisances.extend(["INTERNAL_LIMIT", "MERGED_CELLS", "DISTRACTOR_NUMBERS"])
    doc.add(Block("footnote", DISCLAIMER))
    return doc


# ================================================================ certificates


@dataclass(slots=True)
class CertItem:
    """One tested characteristic; ``limit`` and ``result`` are written in the same unit."""

    ctq: Ctq
    fact_id: str
    label: str
    limit: str
    result: str  # number (or text) without unit
    unit: str | None
    value: str  # canonical result
    ok: bool

    @property
    def result_text(self) -> str:
        return _with_unit(self.result, self.unit)


def conforms(c: Ctq, req: Requirement, value: str) -> bool:
    if c.kind == "ATTESTATION":
        return True
    if c.kind == "CATEGORICAL":
        return value in req.allowed
    v = Decimal(value)
    if req.nominal is not None and req.tol is not None:
        return abs(v - Decimal(req.nominal)) <= Decimal(req.tol)
    low = req.lower is None or v >= Decimal(req.lower)
    return low and (req.upper is None or v <= Decimal(req.upper))


def _outside(c: Ctq, limits: list[Requirement], measured: str, rng: random.Random) -> str:
    """A plausible result just outside every requirement in ``limits``."""
    lows = [Decimal(r.lower) for r in limits if r.lower]
    highs = [Decimal(r.upper) for r in limits if r.upper]
    if "E" in measured.upper():
        factor = Decimal(str(round(rng.uniform(0.2, 0.7), 2)))
        return _sci(min(lows) * factor if lows else max(highs) / factor)
    exp = Decimal(measured).as_tuple().exponent
    step = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
    frac = Decimal(str(round(rng.uniform(0.03, 0.15), 3)))
    if not lows and not highs:  # nominal with tolerance
        tol = max(Decimal(r.tol) for r in limits if r.tol)
        nominal = Decimal(next(r.nominal for r in limits if r.nominal))
        off = tol + max(step, q(tol * frac * 3, step))
        return _fmt(nominal + rng.choice((-1, 1)) * off, step)
    assert c.supplier_range is not None
    span = abs(Decimal(c.supplier_range[1]) - Decimal(c.supplier_range[0]))
    off = max(step, q(span * frac, step))
    if lows and (not highs or rng.random() < 0.5):
        return _fmt(min(lows) - off, step)
    return _fmt(max(highs) + off, step)


def _certificate(
    world: World,
    fam: Family,
    sup: Supplier,
    idx: int,
    tier: str,
    *,
    title: str,
    prefix: str,
    tag: str,
    unit_in_text: bool = True,
) -> tuple[Ctx, str, list[CertItem]]:
    """Context, lot number and tested characteristics; facts are recorded here."""
    lot = f"L{world.base_date.year % 100}{idx + 1:02d}{sup.supplier_id[-2:]}{len(fam.ctqs):02d}"
    ctx, product = _supplier_ctx(
        world, fam, sup, idx, tier, genre="COA_OR_CERT", code="COA", title=title,
        number=f"{prefix}-{lot}", revision="0", days=40 + 9 * idx, zh=False,
    )  # fmt: skip
    # A result equal to the limit must stay conforming, so limits are never written strictly.
    ctx.style.strict_share = 0.0
    doc = ctx.doc
    tested = [
        c
        for c in fam.ctqs
        if c.ctq_id in product.values
        and {"COA", "MILL_CERT"} & set(c.evidence)
        and (c.kind != "NUMERIC" or product.values[c.ctq_id].measured is not None)
    ]
    rng = rng_for(world.seed, "v3-h4-nonconforming", doc.doc_id)
    bad: set[str] = set()
    if rng.random() < NONCONFORMING_RATE:
        numeric = [c.ctq_id for c in tested if c.kind == "NUMERIC"]
        bad = set(rng.sample(numeric, min(len(numeric), 2 if rng.random() < 0.25 else 1)))
    items: list[CertItem] = []
    for c in tested:
        v = product.values[c.ctq_id]
        label, tags = _label(ctx, c)
        f = doc.facts[_fid(ctx, c)]
        f.status, f.authority = ir.STATED, ir.MEASURED
        f.nuisances.extend([*tags, tag])
        unit: str | None = None
        ok = True
        if c.kind == "ATTESTATION":
            limit, value = c.requirement.text or "", "Conforms"
            result = f.text = value
        elif c.kind == "CATEGORICAL":
            value = v.measured or v.guaranteed.allowed[0]
            limit, result = " / ".join(v.guaranteed.allowed), value
            ok = conforms(c, v.guaranteed, value)
            f.value, f.allowed = value, (value,)
        else:
            assert v.measured is not None
            value = v.measured
            if c.ctq_id in bad:
                value = _outside(c, [v.guaranteed, c.requirement_for(product.variant)], value, rng)
            w = _wreq(ctx, c, v.guaranteed, unit_in_text=unit_in_text)
            m = measured_text_as(value, c.unit, w.unit_as_written, ctx.style)
            limit, result, unit = w.text, m.text, w.unit_as_written
            ok = conforms(c, v.guaranteed, value)
            f.value, f.unit_as_written = value, unit
            f.nuisances.extend(m.nuisances)
        if not ok:
            f.nuisances.append("NONCONFORMING_RESULT")
        items.append(CertItem(c, f.fact_id, label, limit, result, unit, value, ok))
    doc.doc_nuisances.append(tag)
    return ctx, lot, items


def _disposition(items: list[CertItem]) -> str:
    failed = [i.label for i in items if not i.ok]
    if failed:
        return f"Lot on hold. Outside the limit: {', '.join(failed)}."
    return "Lot released. All tested characteristics are within their limits."


_PLAIN_FIRST = frozenset({"Webster", "Pmpp", "Pmax"})


def _mid(name: str) -> str:
    """Lower-case the first letter inside a sentence, except for symbols and proper names."""
    first = name.replace("/", " ").split(" ")[0]
    if first.isalpha() and len(first) > 2 and first[1:].islower() and first not in _PLAIN_FIRST:
        return name[0].lower() + name[1:]
    return name


_MEASURED_SENTENCES = (
    "The {n} was measured at {r}; the order asks for {l}.",
    "Where the order asks for {l} as {n}, the lot gave {r}.",
    "For {n} our laboratory recorded {r} (agreed limit: {l}).",
    "Against a permitted {n} of {l}, we obtained {r}.",
)
_IDENTITY_SENTENCES = (
    "The {n} was identified as {r}; the order asks for {l}.",
    "Where the order asks for {l} as {n}, the lot was confirmed to be {r}.",
)


def coa_letter(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """A letter to the customer: result and limit in one sentence, in either order."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier, title="Letter of analysis", prefix="LA", tag="LETTER_RESULTS"
    )
    doc, rng = ctx.doc, ctx.rng
    doc.add(Block("heading", doc.title, level=1))
    doc.add(Block("para", f"{sup.name}\nTo: {BUYER_NAME}\nDate: {doc.issued}"))
    doc.add(Block("para", f"Reference {doc.doc_number}, your order PO-{lot[-6:]}"))
    intro = f"we tested lot {lot} of {doc.target_product} before dispatch and report as follows."
    doc.add(Block("para", f"Dear customer,\n{intro}"))
    at = 0
    while at < len(items):
        chunk = items[at : at + rng.choice((1, 2, 2, 3))]
        at += len(chunk)
        sentences = []
        for i in chunk:
            name = _mid(i.label)
            if i.ctq.kind == "NUMERIC" and i.ctq.context and rng.random() < 0.3:
                name = f"{name} ({_cond(i.ctq)})"
            if i.ctq.kind == "ATTESTATION":
                text = f'The {name} was checked against "{i.limit}". Finding: {i.result}.'
            else:
                pool = _MEASURED_SENTENCES if i.ctq.kind == "NUMERIC" else _IDENTITY_SENTENCES
                text = rng.choice(pool).format(n=name, r=i.result_text, l=i.limit)
                text = text.replace("min..", "min.").replace("max..", "max.")
            if not i.ok:
                text += " This result does not meet the order."
            sentences.append(text)
        doc.add(Block("para", " ".join(sentences), facts=[i.fact_id for i in chunk]))
    doc.add(Block("para", _disposition(items)))
    doc.add(Block("para", "Yours faithfully,\nQuality Assurance"))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


def _specimens(value: str, rng: random.Random) -> list[str]:
    """Three single values whose arithmetic mean is exactly ``value``."""
    mantissa, e, exponent = value.upper().partition("E")
    d = Decimal(mantissa)
    exp = d.as_tuple().exponent
    step = Decimal(1).scaleb(exp) if isinstance(exp, int) else Decimal(1)
    a, b = rng.choice(((1, 0), (1, 1), (2, -1), (-1, -1), (2, 0), (1, -3)))
    out = [d + a * step, d + b * step, d - (a + b) * step]
    if min(out) <= 0 or (e and not all(1 <= x < 10 for x in out)):
        out = [d, d, d]
    return [f"{x}{e}{exponent}" for x in out]


_SPECIMEN_WORDS = (
    ("Order requirement", "Mean", "Assessment", "Specimen {k}"),
    ("Tolerance limit", "Average of 3", "Rating", "No. {k}"),
    ("Permitted", "Reported mean", "Evaluation", "Sample {k}"),
)


def coa_specimens(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Laboratory report with three single values and their mean, the reported result."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world, fam, sup, idx, tier,
        title="Laboratory test report", prefix="LR", tag="SPECIMEN_MEAN", unit_in_text=False,
    )  # fmt: skip
    doc, rng = ctx.doc, ctx.rng
    limit_head, mean_head, verdict_head, specimen = rng.choice(_SPECIMEN_WORDS)
    limit_last = rng.random() < 0.5
    doc.add(Block("heading", doc.title, level=1))
    info = [
        ["Report No.", doc.doc_number, "Lot", lot],
        ["Manufacturer", sup.name, "Grade", doc.target_product or ""],
        ["Customer", BUYER_NAME, "Date of issue", doc.issued],
    ]
    doc.add(Block("table", rows=info, small=True))
    note = (
        f'Three specimens were tested per characteristic. The column "{mean_head}" is the result '
        f'of the lot and is compared with the column "{limit_head}".'
    )
    doc.add(Block("para", note))
    singles = [specimen.format(k=k) for k in (1, 2, 3)]
    if limit_last:
        rows = [["Characteristic", "Unit", *singles, mean_head, limit_head, verdict_head]]
    else:
        rows = [["Characteristic", "Unit", limit_head, *singles, mean_head, verdict_head]]
    row_facts: dict[int, list[str]] = {}
    checks: list[CertItem] = []
    for i in items:
        if i.ctq.kind != "NUMERIC":
            checks.append(i)
            continue
        cells = [
            measured_text_as(s, i.ctq.unit, i.unit, ctx.style).text
            for s in _specimens(i.value, rng)
        ]
        verdict = "pass" if i.ok else "FAIL"
        body = [*cells, i.result, i.limit] if limit_last else [i.limit, *cells, i.result]
        rows.append([i.label, i.unit or "-", *body, verdict])
        row_facts[len(rows) - 1] = [i.fact_id]
    doc.add(Block("table", rows=rows, header_rows=1, row_facts=row_facts, small=True))
    if checks:
        doc.add(Block("heading", "Identity and visual checks", level=2))
        for i in checks:
            text = f"{i.label}: ordered {i.limit}; established on the lot: {i.result}"
            doc.add(Block("para", text, facts=[i.fact_id]))
    doc.add(Block("para", _disposition(items)))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


_TWOPART_WORDS = (
    ("Limits agreed for this order", "Contract value", "Values obtained on the lot", "Obtained"),
    ("Ordered properties", "Ordered", "Inspection findings", "Actual"),
    ("Acceptance basis", "Acceptance limit", "Test record of the lot", "As tested"),
)


def coa_twopart(
    world: World, fam: Family, sup: Supplier | None, idx: int, tier: str, max_pages: int
) -> Doc:
    """Limits and results in separate tables that share a reference number."""
    assert sup is not None
    ctx, lot, items = _certificate(
        world,
        fam,
        sup,
        idx,
        tier,
        title="Inspection record for shipment",
        prefix="IR",
        tag="SPLIT_CERTIFICATE",
    )
    doc, rng = ctx.doc, ctx.rng
    limit_title, limit_head, result_title, result_head = rng.choice(_TWOPART_WORDS)
    results_first = rng.random() < 0.5
    doc.add(Block("heading", doc.title, level=1))
    about = f"Record {doc.doc_number}, lot {lot}, grade {doc.target_product}, issued {doc.issued}"
    doc.add(Block("para", f"{about}\nMade by {sup.name} for {BUYER_NAME}"))
    limits = [["Ref.", "Characteristic", limit_head, "Test conditions"]]
    results = [["Ref.", "Characteristic", result_head, "Decision"]]
    facts: dict[int, list[str]] = {}
    refs: dict[int, list[tuple[str, str]]] = {}
    for n, i in enumerate(items, start=1):
        ref = f"{fam.prefix}{n:02d}"
        limits.append([ref, i.label, i.limit, _cond(i.ctq) or "-"])
        results.append([ref, i.label, i.result_text, "accepted" if i.ok else "REJECTED"])
        facts[n] = [i.fact_id]
        refs[n] = [("CONTEXT", i.fact_id)]
    limit_block = Block("table", rows=limits, header_rows=1, row_refs=refs)
    result_block = Block("table", rows=results, header_rows=1, row_facts=facts)
    parts = [(limit_title, limit_block), (result_title, result_block)]
    for letter, (heading, block) in zip("AB", parts[:: -1 if results_first else 1], strict=True):
        doc.add(Block("heading", f"Part {letter} – {heading}", level=2))
        doc.add(block)
    doc.add(Block("para", _disposition(items)))
    doc.add(Block("footnote", DISCLAIMER))
    return doc


LAYOUTS_4: dict[str, dict[str, Builder]] = {
    "SUPPLIER_DATASHEET": {"DS-LIMITCOLS": ds_limitcols},
    "SUPPLIER_CATALOGUE": {"CAT-GRADEROWS": cat_graderows},
    "SUPPLIER_QUALITY_SPEC": {"QS-RELEASE": qs_release},
    "COA_OR_CERT": {
        "COA-LETTER": coa_letter,
        "COA-SPECIMENS": coa_specimens,
        "COA-TWOPART": coa_twopart,
    },
}
HOLDOUT4_LAYOUTS = frozenset(n for v in LAYOUTS_4.values() for n in v)


def pick_layout4(genre: str, i: int, offset: int) -> tuple[str, Builder]:
    """Every other document uses a new family; the rest rotate through all earlier families.

    The family index shifts both rotations, so the three certificate families all occur even in
    the small preset, which has two new certificates per material family.
    """
    new = LAYOUTS_4[genre]
    if i % 2 == 0:
        name = list(new)[(i // 2 + offset) % len(new)]
        return name, new[name]
    earlier = {**LAYOUTS[genre], **LAYOUTS_2[genre], **LAYOUTS_3[genre]}
    name = list(earlier)[(i // 2 + offset) % len(earlier)]
    return name, earlier[name]
