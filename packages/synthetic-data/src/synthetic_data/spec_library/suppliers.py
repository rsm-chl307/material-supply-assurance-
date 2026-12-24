"""Supplier documents for the library: values plus test conditions that agree or differ.

For every test item the document states, per condition facet, the same option as the company
(``SAME``), another option (``DIFFERENT``) or nothing (``NOT_STATED``). If the company states no
condition, the relation is ``COMPANY_NOT_STATED``. Relations are computed from option ids; the
wording is only rendered afterwards. The values are mostly within the limits, so a document can
meet every number and still have been measured under other conditions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from typing import Any

from synthetic_data.rng import rng_for
from synthetic_data.spec_library.conditions import BY_CTQ
from synthetic_data.spec_library.library import AS_OF, UNIT_TEXT, Library, Revision, ctq_name
from synthetic_data.spec_library.parts import SPLITS, Part
from synthetic_data.spec_v3.ctq import Ctq, Register
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.render_pdf import render_pdf

SAME, DIFFERENT, NOT_STATED = "SAME", "DIFFERENT", "NOT_STATED"
COMPANY_NOT_STATED = "COMPANY_NOT_STATED"
LAYOUTS = ("TABLE", "NOTES", "PROSE")
PARTS_PER_SPLIT = {"dev": 24, "check": 12, "final": 24}
MAKERS = ("Northfield Materials", "Kestrel PV Supply", "Lumen Bay Components", "Ardent Solar Parts")
DISCLAIMER = "SYNTHETIC test document. Company, product and values are invented."


@dataclass(slots=True)
class SupplierDoc:
    doc_id: str
    part_no: str
    spec_key: str
    split: str
    layout: str
    items: list[dict[str, Any]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    pdf: bytes = b""
    pages: int = 0

    def public(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "part_no": self.part_no,
            "split": self.split,
            "layout": self.layout,
            "file": f"supplier/{self.doc_id}.pdf",
            "pages": self.pages,
            "lines": self.lines,
        }

    def truth(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "part_no": self.part_no,
            "spec_key": self.spec_key,
            "split": self.split,
            "items": self.items,
        }


def overall(relations: list[str]) -> str:
    """One word for the item: any difference counts first, then anything not stated."""
    for r in (DIFFERENT, COMPANY_NOT_STATED, NOT_STATED):
        if r in relations:
            return r
    return SAME


def meets(limit: dict[str, Any], comparator: str, value: str) -> bool:
    if comparator == "CATEGORICAL":
        return value in limit["allowed"]
    v = Decimal(value)
    if comparator == "NOMINAL_TOL":
        return abs(v - Decimal(limit["nominal"])) <= Decimal(limit["tol"])
    low, high = limit.get("lower"), limit.get("upper")
    return (low is None or v >= Decimal(low)) and (high is None or v <= Decimal(high))


def _value(c: Ctq, limit: dict[str, Any], seed_key: str, seed: int) -> str | None:
    """A result, about one in eight outside the limit. None for attestations."""
    if c.comparator == "ATTESTATION":
        return None
    if c.comparator == "CATEGORICAL":
        return str(limit["allowed"][0])
    rng = rng_for(seed, "value", seed_key)
    bad = rng.random() < 0.125
    if c.comparator == "NOMINAL_TOL":
        nominal, tol = Decimal(limit["nominal"]), Decimal(limit["tol"])
        k = Decimal("1.4") if bad else Decimal(rng.randint(-8, 8)) / 10
        return str(
            (nominal + tol * k).normalize().quantize(tol / 10 if tol < 1 else Decimal("0.1"))
        )
    low, high = limit.get("lower"), limit.get("upper")
    if c.unit == "ohm*cm":
        return "4.0E14" if bad else rng.choice(("1.6E15", "3.2E15", "8.0E15"))
    base = Decimal(str(low if low is not None else high))
    unit = Decimal(1).scaleb(int(base.as_tuple().exponent))
    step = unit * rng.randint(1, 3)
    if low is not None and high is not None and not bad:
        return str((Decimal(low) + Decimal(high)) / 2 + step)
    inside = base + step if low is not None else base - step
    outside = base - step if low is not None else base + step
    return str(outside if bad else inside)


def _relation(rng_value: float) -> str:
    return SAME if rng_value < 0.5 else DIFFERENT if rng_value < 0.8 else NOT_STATED


def build_suppliers(seed: int, lib: Library, register: Register) -> list[SupplierDoc]:
    chosen: list[Part] = []
    for split in SPLITS:
        pool = [p for p in lib.parts.values() if p.split == split and lib.spec_for(p.part_no)]
        families = sorted({p.prefix for p in pool})
        ranked = {
            f: sorted(
                (p for p in pool if p.prefix == f),
                key=lambda p: rng_for(seed, "supplier-part", p.part_no).random(),
            )
            for f in families
        }
        picked: list[Part] = []
        while len(picked) < PARTS_PER_SPLIT[split]:
            for f in families:
                if ranked[f] and len(picked) < PARTS_PER_SPLIT[split]:
                    picked.append(ranked[f].pop(0))
        chosen += sorted(picked, key=lambda p: p.part_no)
    out = []
    for n, part in enumerate(chosen):
        spec = lib.spec_for(part.part_no)
        assert spec is not None
        for k in range(2):
            out.append(_document(seed, lib, register, part, spec, 2 * n + k))
    return out


def _document(
    seed: int, lib: Library, register: Register, part: Part, spec: Revision, n: int
) -> SupplierDoc:
    doc_id = f"SUP-{part.prefix}-{n + 1:03d}"
    rng = rng_for(seed, "supplier-doc", doc_id)
    doc = SupplierDoc(doc_id, part.part_no, spec.key, part.split, LAYOUTS[n % len(LAYOUTS)])
    rows = []
    for req in spec.requirements:
        ctq_id = req["ctq_id"]
        c = register.ctq(ctq_id)
        value = _value(c, req["limit"], f"{doc_id}/{ctq_id}", seed)
        shown = "Pass" if value is None else f"{value} {UNIT_TEXT.get(c.unit, c.unit)}".strip()
        phrases: list[tuple[str, str]] = []
        entry: dict[str, Any] = {
            "ctq_id": ctq_id,
            "value": value,
            "meets_limit": None if value is None else meets(req["limit"], c.comparator, value),
        }
        if ctq_id in spec.modes:
            res = lib.resolve(spec, ctq_id)
            facets: dict[str, dict[str, Any]] = {}
            for f in BY_CTQ[ctq_id].facets:
                company = res.facets.get(f.name)
                option: str | None
                if company is None:
                    relation = COMPANY_NOT_STATED
                    option = rng.choice(f.options).option_id if rng.random() < 0.7 else None
                else:
                    relation = _relation(rng.random())
                    others = [o.option_id for o in f.options if o.option_id != company["option"]]
                    option = {
                        SAME: company["option"],
                        DIFFERENT: rng.choice(others),
                        NOT_STATED: None,
                    }[relation]
                words = None
                if option is not None:
                    w = f.option(option).supplier
                    # ``final`` documents use wordings that ``dev`` documents never use.
                    pick = {"dev": 0, "final": len(w) - 1}.get(part.split, rng.randrange(len(w)))
                    words = w[pick]
                    phrases.append((f.label, words))
                facets[f.name] = {
                    "supplier_option": option,
                    "supplier_text": words,
                    "company_option": company["option"] if company else None,
                    "relation": relation,
                }
            entry["conditions"] = facets
            entry["relation"] = overall([x["relation"] for x in facets.values()])
        doc.items.append(entry)
        rows.append((ctq_name(c), shown, phrases))
    _render(doc, part, rows, rng.choice(MAKERS), AS_OF - timedelta(days=rng.randint(5, 200)))
    return doc


def _render(
    doc: SupplierDoc,
    part: Part,
    rows: list[tuple[str, str, list[tuple[str, str]]]],
    maker: str,
    issued: Any,
) -> None:
    d = Doc(
        doc_id=doc.doc_id,
        genre="SUPPLIER_TEST_REPORT",
        family=part.prefix,
        title="Product test report",
        issuer=maker,
        issuer_role="SUPPLIER",
        doc_number=doc.doc_id,
        revision="1",
        issued=issued.isoformat(),
        target_product=None,
        target_variant=None,
        tier="STANDARD",
        header_footer=(maker, doc.doc_id, DISCLAIMER),
    )
    d.add(Block("heading", "Product test report", level=1))
    d.add(
        Block("para", f"Customer part number: {part.part_no}. Date of issue: {issued.isoformat()}.")
    )
    d.add(Block("para", f"Product: {part.title}."))
    if doc.layout == "TABLE":
        d.add(Block("heading", "1 Results", level=2))
        table = [["Item", "Result", "Test conditions"]]
        for name, shown, phrases in rows:
            table.append([name, shown, "; ".join(w for _, w in phrases) or "-"])
        d.add(Block("table", rows=table, header_rows=1, col_widths=[0.32, 0.18, 0.5]))
        doc.lines = [" | ".join(r) for r in table[1:]]
    elif doc.layout == "NOTES":
        d.add(Block("heading", "1 Results", level=2))
        notes: list[str] = []
        table = [["Item", "Result", "Note"]]
        for name, shown, phrases in rows:
            mark = ""
            if phrases:
                mark = f"({len(notes) + 1})"
                notes.append(f"{mark} {'; '.join(w for _, w in phrases)}.")
            table.append([name, shown, mark or "-"])
        d.add(Block("table", rows=table, header_rows=1, col_widths=[0.5, 0.35, 0.15]))
        d.add(Block("heading", "2 Notes on the test method", level=2))
        for note in notes:
            d.add(Block("para", note))
        doc.lines = [" | ".join(r) for r in table[1:]] + notes
    else:
        d.add(Block("heading", "1 Results and test method", level=2))
        for name, shown, phrases in rows:
            line = f"{name}: {shown}."
            if phrases:
                line += " Tested with: " + ", ".join(f"{w}" for _, w in phrases) + "."
            d.add(Block("para", line))
            doc.lines.append(line)
    d.add(Block("heading", "Release", level=2))
    d.add(Block("para", "Released by the quality department of the supplier. " + DISCLAIMER))
    doc.pdf = render_pdf(d)
    doc.pages = d.pages
