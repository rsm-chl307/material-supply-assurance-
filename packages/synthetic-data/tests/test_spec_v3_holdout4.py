# ruff: noqa: RUF001  (multiplication sign in the notation pattern)
from __future__ import annotations

import json
import random
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.ctq import Ctq, Family, load_register
from synthetic_data.spec_v3.genres import TIERS, _cond
from synthetic_data.spec_v3.ir import Doc, Fact
from synthetic_data.spec_v3.layouts import LAYOUTS
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import LAYOUTS_3, coa_lines
from synthetic_data.spec_v3.layouts_holdout4 import (
    HOLDOUT4_LAYOUTS,
    LAYOUTS_4,
    _specimens,
    conforms,
)
from synthetic_data.spec_v3.phrasing import ALT_UNITS, display_unit
from synthetic_data.spec_v3.render_pdf import _layout
from synthetic_data.spec_v3.world import Product, World, build_world

CERTS = LAYOUTS_4["COA_OR_CERT"]
NUMBER = r"-?\d+(?:\.\d+)?(?:E-?\d+)?"
NEW = [(genre, name) for genre, reg in LAYOUTS_4.items() for name in reg]
Case = tuple[Doc, Family, Product]


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("h4") / "c"
    build_corpus(out, seed=1, preset="small", split="holdout4")
    return out


@pytest.fixture(scope="module")
def world() -> World:
    return build_world(load_register(), seed=1, suppliers_per_family=6)


def _cases(world: World, builder: object, instances: int = 13) -> Iterator[Case]:
    assert callable(builder)
    for fam in world.register.families.values():
        sups = world.suppliers[fam.code]
        for i in range(instances):
            sup = sups[i % len(sups)]
            doc = builder(world, fam, sup, i, TIERS[(i + i // 3) % 3], 60)
            yield doc, fam, sup.products[i % len(sup.products)]


def _normal(text: str) -> str:
    """Decimal commas, powers of ten and "(+t/-t)" tolerances in one notation."""
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"\(\+([\d.]+)/-\1\)", r"±\1", text)
    return re.sub(r"[×*]10\^", "E", text)


def _numbers(text: str) -> set[Decimal]:
    return {Decimal(x) for x in re.findall(NUMBER, _normal(text))}


def _factor(c: Ctq, shown: str | None) -> Decimal:
    alt = ALT_UNITS.get(c.unit)
    return alt[1] if alt and shown == alt[0] else Decimal(1)


def _fact_texts(doc: Doc, *, refs: bool = False) -> Iterator[tuple[list[str], str]]:
    """Fact ids and text of every paragraph or table row that states them.

    In a table with a unit column each number gets the unit of its row; single specimens are
    left out because only their mean is a stated value.
    """
    for b in doc.blocks:
        if b.facts and b.kind == "para":
            yield b.facts, b.text
        rows = dict(b.row_facts)
        if refs:
            rows.update({r: [f for _, f in xs] for r, xs in b.row_refs.items()})
        for r, fids in rows.items():
            head, cells = b.rows[0], b.rows[r]
            if "Unit" in head and refs:
                unit = cells[head.index("Unit")]
                keep = [
                    c
                    for h, c in zip(head, cells, strict=True)
                    if h not in ("Characteristic", "Unit")
                    and not re.fullmatch(r"(Specimen|No\.|Sample) \d", h)
                ]
                cells = [re.sub(NUMBER, rf"\g<0> {unit}", _normal(c)) for c in keep]
            yield fids, " | ".join(cells)


def _unit_errors(doc: Doc, fam: Family, product: Product) -> list[str]:
    """Printed "number unit" pairs that are neither the result nor a limit of a stated CTQ, and
    results or limits that carry no unit."""
    ctqs = {c.ctq_id: c for c in fam.ctqs}
    errors = []
    seen: dict[str, set[Decimal]] = {}
    expected: dict[str, tuple[Decimal, set[Decimal]]] = {}
    for f in doc.facts.values():
        c = ctqs[f.ctq_id]
        if f.status == ir.STATED and c.kind == "NUMERIC" and display_unit(c.unit):
            g = product.values[c.ctq_id].guaranteed
            assert f.value is not None
            limits = {Decimal(x) for x in (g.lower, g.upper, g.nominal, g.tol) if x}
            expected[f.fact_id] = Decimal(f.value), limits
    for fids, raw in _fact_texts(doc, refs=True):
        text = raw
        for fid in fids:
            text = text.replace(_cond(ctqs[doc.facts[fid].ctq_id]) or "\0", "")
        here = [(fid, ctqs[doc.facts[fid].ctq_id]) for fid in fids if fid in expected]
        units = {display_unit(c.unit) for _, c in here}
        units |= {ALT_UNITS[c.unit][0] for _, c in here if c.unit in ALT_UNITS}
        if not units:
            continue
        pattern = "|".join(re.escape(u) for u in sorted(units, key=len, reverse=True))
        for m in re.finditer(rf"({NUMBER})\s*({pattern})(?![\w/²])", _normal(text)):
            hit = False
            for fid, c in here:
                if m[2] not in (display_unit(c.unit), ALT_UNITS.get(c.unit, ("",))[0]):
                    continue
                canonical = Decimal(m[1]) / _factor(c, m[2])
                value, limits = expected[fid]
                if canonical == value or canonical in limits:
                    seen.setdefault(fid, set()).add(canonical)
                    hit = True
            if not hit:
                errors.append(f"{doc.doc_id}: {m[0]!r} in {raw!r}")
    for fid, (value, limits) in expected.items():
        got = seen.get(fid, set())
        if value not in got or not got & limits:
            errors.append(f"{fid}: result or limit without its unit")
    return errors


def test_new_families_stay_out_of_the_earlier_splits() -> None:
    earlier = {n for reg in (LAYOUTS, LAYOUTS_2, LAYOUTS_3) for v in reg.values() for n in v}
    assert not HOLDOUT4_LAYOUTS & earlier
    assert [len(v) for v in LAYOUTS_4.values()] == [1, 1, 1, 3]


def test_each_new_family_is_used_and_flagged(corpus: Path) -> None:
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    assert {r["genre"] for r in records} == set(LAYOUTS_4)
    assert {r["layout"] for r in records if r["layout_holdout"]} == HOLDOUT4_LAYOUTS
    assert {r["layout_holdout"] for r in records} == {True, False}
    for r in records:
        if r["layout_holdout"]:
            assert any(f["status"] == "STATED" for f in r["facts"])
            assert all(f["pages"] for f in r["facts"] if f["status"] == "STATED")
    assert any("NONCONFORMING_RESULT" in r["nuisances"] for r in records)


def _stated_numbers(f: Fact, c: Ctq) -> set[Decimal]:
    texts = [f.value] if f.authority == ir.MEASURED else [f.lower, f.upper, f.nominal, f.tol_plus]
    return {Decimal(x) * _factor(c, f.unit_as_written) for x in texts if x}


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_truth_is_in_the_text_and_on_its_page(world: World, genre: str, name: str) -> None:
    checked = 0
    for doc, fam, _ in _cases(world, LAYOUTS_4[genre][name], 6):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        state = _layout(doc)
        pages = [" ".join(str(op[5]) for op in p.ops if op[0] == "t") for p in state.pages]
        texts = {fid: text for fids, text in _fact_texts(doc) for fid in fids}
        for f in doc.facts.values():
            if f.status == ir.NOT_STATED:
                continue
            c = ctqs[f.ctq_id]
            page_text = " ".join(pages[p - 1] for p in sorted(state.fact_pages[f.fact_id]))
            for text in (texts[f.fact_id], page_text):
                if c.kind == "NUMERIC":
                    assert _stated_numbers(f, c) <= _numbers(text), (f, text)
                else:
                    words = f.allowed or (f.text or "",)
                    assert all(w and w in text for w in words), (f, text)
            checked += 1
    assert checked > 100


@pytest.mark.parametrize("name", CERTS)
def test_every_printed_number_carries_its_right_unit(world: World, name: str) -> None:
    for doc, fam, product in _cases(world, CERTS[name]):
        assert not _unit_errors(doc, fam, product)


def test_the_unit_check_finds_the_known_flaw_of_an_earlier_family(world: World) -> None:
    # COA-LINES prints a limit written in another unit with the unit of the result.
    assert any(_unit_errors(doc, fam, product) for doc, fam, product in _cases(world, coa_lines))


@pytest.mark.parametrize("name", CERTS)
def test_nonconforming_results_and_verdicts_agree(world: World, name: str) -> None:
    documents = failing = 0
    for doc, fam, product in _cases(world, CERTS[name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        failed = 0
        for f in doc.facts.values():
            if f.status == ir.NOT_STATED:
                continue
            c = ctqs[f.ctq_id]
            shown = f.value or f.text or ""
            ok = conforms(c, product.values[c.ctq_id].guaranteed, shown)
            assert ok == ("NONCONFORMING_RESULT" not in f.nuisances)
            if not ok:
                failed += 1
                assert not conforms(c, c.requirement_for(product.variant), shown)
                assert c.unit != "%" or 0 <= Decimal(shown) <= 100
        parts = [b.text for b in doc.blocks]
        text = "\n".join([*parts, *(x for b in doc.blocks for r in b.rows for x in r)])
        verdicts = len(re.findall(r"does not meet the order|\bFAIL\b|\bREJECTED\b", text))
        assert verdicts == failed
        assert ("Lot on hold" in text) == (failed > 0) == ("Lot released" not in text)
        documents += 1
        failing += failed > 0
    assert 0.08 <= failing / documents <= 0.6


def test_specimens_average_to_the_reported_result() -> None:
    rng = random.Random(1)
    for value in ("93.9", "0.016", "72", "2382", "6.4E15", "1.0E16"):
        for _ in range(20):
            assert sum(map(Decimal, _specimens(value, rng))) == 3 * Decimal(value)
