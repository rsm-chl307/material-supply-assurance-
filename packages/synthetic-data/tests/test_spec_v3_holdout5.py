# ruff: noqa: RUF001  (dash glyphs in number patterns)
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from test_spec_v3_holdout4 import NUMBER, _cases, _factor, _normal, _numbers, _stated_numbers

from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.ctq import Ctq, load_register
from synthetic_data.spec_v3.genres import _cond
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import LAYOUTS
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import LAYOUTS_3
from synthetic_data.spec_v3.layouts_holdout4 import LAYOUTS_4, conforms
from synthetic_data.spec_v3.layouts_holdout5 import (
    COMPETING,
    HOLDOUT5_LAYOUTS,
    LAYOUTS_5,
    pick_layout5,
)
from synthetic_data.spec_v3.phrasing import ALT_UNITS, display_unit
from synthetic_data.spec_v3.render_pdf import _layout
from synthetic_data.spec_v3.world import World, build_world

EARLIER = (LAYOUTS, LAYOUTS_2, LAYOUTS_3, LAYOUTS_4)
CERTS = LAYOUTS_5["COA_OR_CERT"]
NEW = [(genre, name) for genre, reg in LAYOUTS_5.items() for name in reg]
RIVALS = ("COMPETING", "SUPERSEDED")


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("h5") / "c"
    build_corpus(out, seed=1, preset="small", split="holdout5")
    return out


@pytest.fixture(scope="module")
def world() -> World:
    return build_world(load_register(), seed=1, suppliers_per_family=6)


def _row_text(b: Block, row: int) -> str:
    """The cells of a row; with a unit column, every bare value carries the unit of its row."""
    cells = b.rows[row]
    if "Unit" not in b.rows[0]:
        return " | ".join(cells)
    at = b.rows[0].index("Unit")
    unit = cells[at]
    if unit == "-":
        return " | ".join(cells[at + 1 :])
    return " | ".join(re.sub(NUMBER, rf"\g<0> {unit}", _normal(c)) for c in cells[at + 1 :])


def _places(doc: Doc, roles: tuple[str, ...] = ()) -> Iterator[tuple[str, str]]:
    """(fact id, text) where facts are stated or, with ``roles``, where they are referred to."""
    for b in doc.blocks:
        fids = [f for role, f in b.refs if role in roles] if roles else b.facts
        for fid in fids:
            yield fid, b.text
        by_row = (
            {r: [f for role, f in xs if role in roles] for r, xs in b.row_refs.items()}
            if roles
            else b.row_facts
        )
        for r, row_fids in by_row.items():
            for fid in row_fids:
                yield fid, _row_text(b, r)


def _with_unit(text: str, c: Ctq, shown: str | None) -> set[Decimal]:
    """Numbers in ``text`` that carry the unit ``shown``; every number if there is no unit."""
    text = text.replace(_cond(c) or "\0", "")
    if not shown:
        return _numbers(text)
    text = _normal(text)
    unit = re.escape(shown)
    low = rf"({NUMBER})(?= ?(?:–|~|to|and|±|\(|{unit}, tolerance ±|{unit} ±) ?{NUMBER})"
    found = re.findall(rf"({NUMBER})\s*{unit}(?![\w/²])", text) + re.findall(low, text)
    found += re.findall(rf"{unit} ±({NUMBER})", text)
    found += re.findall(rf"± ?({NUMBER})\s*{unit}", text)
    return {Decimal(x) for x in found}


def test_new_families_stay_out_of_the_earlier_splits() -> None:
    earlier = {n for reg in EARLIER for v in reg.values() for n in v}
    assert not HOLDOUT5_LAYOUTS & earlier
    assert [len(v) for v in LAYOUTS_5.values()] == [2, 2, 2, 2]
    assert HOLDOUT5_LAYOUTS >= COMPETING >= set(CERTS)
    assert all(COMPETING & set(v) for v in LAYOUTS_5.values())


def test_other_documents_rotate_through_all_earlier_families() -> None:
    for genre in LAYOUTS_5:
        old = {pick_layout5(genre, i, 0)[0] for i in range(1, 41, 2)}
        assert old == {n for reg in EARLIER for n in reg[genre]}
        assert {pick_layout5(genre, i, 0)[0] for i in (0, 2)} == set(LAYOUTS_5[genre])


def test_each_new_family_is_used_and_flagged(corpus: Path) -> None:
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    assert {r["genre"] for r in records} == set(LAYOUTS_5)
    assert {r["layout"] for r in records if r["layout_holdout"]} == HOLDOUT5_LAYOUTS
    assert sum(r["layout_holdout"] for r in records) * 3 == len(records) * 2
    for r in records:
        if r["layout_holdout"]:
            assert any(f["status"] == "STATED" for f in r["facts"])
            assert all(f["pages"] for f in r["facts"] if f["status"] == "STATED")
    assert any("NONCONFORMING_RESULT" in r["nuisances"] for r in records)


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_truth_is_in_the_text_and_on_its_page(world: World, genre: str, name: str) -> None:
    checked = 0
    for doc, fam, product in _cases(world, LAYOUTS_5[genre][name], 7):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        state = _layout(doc)
        pages = [" ".join(str(op[5]) for op in p.ops if op[0] == "t") for p in state.pages]
        texts = list(_places(doc))
        stated = [f for f in doc.facts.values() if f.status != ir.NOT_STATED]
        assert sorted(fid for fid, _ in texts) == sorted(f.fact_id for f in stated)
        for f in stated:
            c, text = ctqs[f.ctq_id], dict(texts)[f.fact_id]
            page_text = " ".join(pages[p - 1] for p in sorted(state.fact_pages[f.fact_id]))
            if c.kind == "NUMERIC":
                truth = _stated_numbers(f, c)
                assert truth <= _with_unit(text, c, f.unit_as_written), (f, text)
                assert truth <= _numbers(page_text), (f, page_text)
                assert f.unit_as_written in (
                    display_unit(c.unit) or None,
                    ALT_UNITS.get(c.unit, ("",))[0],
                )
            else:
                words = f.allowed or (f.text or "",)
                assert all(w and w in text and w in page_text for w in words), (f, text)
            if f.authority == ir.GUARANTEED:
                g = product.values[c.ctq_id].guaranteed
                assert (f.lower, f.upper, f.nominal, f.tol_plus) == (
                    g.lower,
                    g.upper,
                    g.nominal,
                    g.tol,
                )
                strict = not (f.lower_inclusive and f.upper_inclusive)
                assert strict == ("STRICT_BOUND" in f.nuisances)
                if strict:  # only the statement of the fact itself, not of its competitor
                    number = _normal(next(x for x in (f.lower, f.upper) if x))
                    shown = format(
                        (Decimal(number) * _factor(c, f.unit_as_written)).normalize(), "f"
                    )
                    assert re.search(rf"[<>] ?{re.escape(shown)}", _normal(text)) or "E" in number
            checked += 1
    assert checked > 100


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_competing_values_are_present_and_different(world: World, genre: str, name: str) -> None:
    before = after = 0
    for doc, fam, _ in _cases(world, LAYOUTS_5[genre][name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        rivals = list(_places(doc, RIVALS))
        if name not in COMPETING:
            assert not rivals
            continue
        order = [("rival" if roles else "truth", fid) for roles, fid in _in_order(doc)]
        for f in doc.facts.values():
            c = ctqs[f.ctq_id]
            if f.status == ir.NOT_STATED or c.kind != "NUMERIC":
                continue
            texts = [t for fid, t in rivals if fid == f.fact_id]
            assert texts, f
            truth = _stated_numbers(f, c)
            for text in texts:
                if name == "COA-JOURNAL":  # the row repeats the limit
                    text = text.split(" | ")[4]
                numbers = _with_unit(text, c, f.unit_as_written)
                other = numbers - truth
                assert other, (f, text)
                if f.authority == ir.MEASURED:
                    assert not numbers & truth, (f, text)
            mine = [kind for kind, fid in order if fid == f.fact_id]
            before += mine[0] == "rival"
            after += mine[-1] == "rival"
    if name in COMPETING and name != "QS-PROCESSDATA":  # one row there; see the next test
        assert before > 20 and after > 20


def _in_order(doc: Doc) -> Iterator[tuple[bool, str]]:
    """(is a competitor, fact id) in reading order; a shared sentence is split at its values."""
    for b in doc.blocks:
        here = [(False, f) for f in b.facts] + [(True, f) for r, f in b.refs if r in RIVALS]
        if b.facts and len(here) > 1:  # enquiry and commitment in one sentence
            yield from here if _commitment_first(b.text) else reversed(here)
            continue
        yield from here
        for r in range(len(b.rows)):
            yield from ((False, f) for f in b.row_facts.get(r, []))
            yield from ((True, f) for role, f in b.row_refs.get(r, []) if role in RIVALS)


def _commitment_first(text: str) -> bool:
    own = min(text.find(x) for x in ("ommit", "Binding", "guarantee") if x in text)
    return own < min(text.find(x) for x in ("enquiry",) if x in text)


def test_the_guaranteed_column_stands_on_either_side_of_the_history(world: World) -> None:
    sides = set()
    for doc, _, _ in _cases(world, LAYOUTS_5["SUPPLIER_QUALITY_SPEC"]["QS-PROCESSDATA"]):
        table = next(b for b in doc.blocks if b.kind == "table")
        assert len({len(r) for r in table.rows}) == 1
        sides.add(table.rows[0][3] in ("Guaranteed", "Contract value", "Assured to customer"))
    assert sides == {True, False}


@pytest.mark.parametrize("name", CERTS)
def test_nonconforming_results_and_verdicts_agree(world: World, name: str) -> None:
    documents = failing = 0
    good = r"\bin order\b|within the limit|\bcomplies\b|, accepted"
    bad = r"NOT IN ORDER|OUTSIDE THE LIMIT|DOES NOT COMPLY|NOT ACCEPTED"
    for doc, fam, product in _cases(world, CERTS[name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        failed = 0
        for fid, text in _places(doc):
            f = doc.facts[fid]
            c = ctqs[f.ctq_id]
            ok = conforms(c, product.values[c.ctq_id].guaranteed, f.value or f.text or "")
            assert ok == ("NONCONFORMING_RESULT" not in f.nuisances)
            assert bool(re.search(good, text)) == ok
            assert bool(re.search(bad, text)) != ok
            failed += not ok
        for _, text in _places(doc, RIVALS):  # a competitor never carries a verdict
            assert not re.search(f"{good}|{bad}", text)
            assert re.search(r"not assessed|void|for information", text)
        text = "\n".join(b.text for b in doc.blocks)
        assert ("Lot on hold" in text) == (failed > 0) == ("Lot released" not in text)
        documents += 1
        failing += failed > 0
    assert 0.08 <= failing / documents <= 0.6


@pytest.mark.parametrize("name", CERTS)
def test_every_limit_carries_its_unit(world: World, name: str) -> None:
    for doc, fam, product in _cases(world, CERTS[name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        texts = [*_places(doc), *_places(doc, ("CONTEXT",))]
        for f in doc.facts.values():
            c = ctqs[f.ctq_id]
            if f.status == ir.NOT_STATED or c.kind != "NUMERIC":
                continue
            g = product.values[c.ctq_id].guaranteed
            limits = {Decimal(x) for x in (g.lower, g.upper, g.nominal, g.tol) if x}
            limits = {x * _factor(c, f.unit_as_written) for x in limits}
            text = " | ".join(t for fid, t in texts if fid == f.fact_id)
            assert limits <= _with_unit(text, c, f.unit_as_written), (f, text)


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_no_table_cell_breaks_a_value(world: World, genre: str, name: str) -> None:
    """Every word of a table is drawn whole; hard-breaking would corrupt a value."""
    for doc, _, _ in _cases(world, LAYOUTS_5[genre][name], 7):
        state = _layout(doc)
        drawn = {w for p in state.pages for op in p.ops if op[0] == "t" for w in str(op[5]).split()}
        words = {w for b in doc.blocks for r in b.rows for cell in r for w in cell.split()}
        assert words <= drawn, words - drawn
