from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from test_spec_v3_holdout4 import _cases, _factor, _numbers, _stated_numbers
from test_spec_v3_holdout5 import _with_unit

from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.ctq import Ctq, Family, load_register
from synthetic_data.spec_v3.genres import _cond
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import LAYOUTS
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import LAYOUTS_3
from synthetic_data.spec_v3.layouts_holdout4 import LAYOUTS_4, conforms
from synthetic_data.spec_v3.layouts_holdout5 import LAYOUTS_5
from synthetic_data.spec_v3.layouts_holdout6 import (
    _BOUND_TITLES,
    _COMMENT_HEADS,
    _PLACES,
    _REGIONS,
    COMPETING,
    HOLDOUT6_LAYOUTS,
    LAYOUTS_6,
    pick_layout6,
)
from synthetic_data.spec_v3.phrasing import ALT_UNITS, display_unit
from synthetic_data.spec_v3.render_pdf import _layout
from synthetic_data.spec_v3.world import World, build_world

EARLIER = (LAYOUTS, LAYOUTS_2, LAYOUTS_3, LAYOUTS_4, LAYOUTS_5)
CERTS = LAYOUTS_6["COA_OR_CERT"]
NEW = [(genre, name) for genre, reg in LAYOUTS_6.items() for name in reg]
RIVALS = ("COMPETING", "SUPERSEDED")
# Digests of all files of the small preset (supplier genres, seed 3), computed with the code as it
# was before this generation was added.
EARLIER_FILES = {
    "dev": "2f946b651fd7bf6fa0d283b1873e785629461920d30e8ffa1030879bac8c3b28",
    "holdout": "e3f1692edc2e47c1234d43ab0005d0b4025ad64e27c5bf9bd7cf9b72cee4dfe7",
    "holdout2": "3cd3d51855de3c494fd6734891d666786ffe1f6a292eccc21f15e30b13fc175d",
    "holdout3": "d1ae2b4688a9101d7b2ee7a0a1d49702f84b59537f1e801bc1767d6429a2ce0a",
    "holdout4": "d30df6c3ac6dcccfc4c3091f238919f0768b1bbae032f58e4e3f207334459898",
    "holdout5": "d6b68c168f0ef8dddee34f1e5863de1e44bed1bf902593209707dbcff4c49554",
}


def _digest(manifest: dict[str, object]) -> str:
    return hashlib.sha256(json.dumps(manifest["files"], sort_keys=True).encode()).hexdigest()


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("h6") / "c"
    build_corpus(out, seed=1, preset="small", split="holdout6")
    return out


@pytest.fixture(scope="module")
def world() -> World:
    return build_world(load_register(), seed=1, suppliers_per_family=6)


# ---------------------------------------------------------------- reading a document
#
# ``_values`` reads each layout the way its own words tell a person to read it, and returns
# (fact id, counts?, text of the value alone) in reading order.

Value = tuple[str, bool, str]
_DATE = r"1 \w+ 20\d\d"
_ROADMAP = (
    rf"(?P<v>.+) \(from {_DATE}: (?P<r>.+)\)",
    rf"(?P<v>.+) today, (?P<r>.+) planned from {_DATE}",
    rf"(?P<r>.+) from {_DATE}, until then (?P<v>.+)",
    rf"(?P<v>.+); announced for {_DATE}: (?P<r>.+)",
)
_CORRECTED = (
    r"read (?P<v>.+) instead of (?P<r>.+) \([a-z ]+\)\. Finding",
    r"(?P<r>.+) is corrected to (?P<v>.+) \([a-z ]+\)\. Finding",
    r"the result is (?P<v>.+), not (?P<r>.+) \([a-z ]+\)\. Finding",
)


def _match(patterns: tuple[str, ...], text: str) -> re.Match[str]:
    return next(m for p in patterns if (m := re.match(p, text)))


def _rivals(refs: list[tuple[str, str]]) -> list[str]:
    return [f for role, f in refs if role in RIVALS]


def _values(doc: Doc, fam: Family, name: str) -> Iterator[Value]:
    ctqs = {c.ctq_id: c for c in fam.ctqs}

    def bare(text: str, fid: str) -> str:
        return text.replace(_cond(ctqs[doc.facts[fid].ctq_id]) or "\0", "")

    heading = ""
    for b in doc.blocks:
        if b.kind == "heading":
            heading = b.text
        fids, rivals = b.facts, _rivals(b.refs)
        if name == "DS-FOOTMARKS" and (fids or rivals):
            text = re.sub(r"^(\d+\)|\[\d+\]|Note \d+:) ", "", b.text)
            own = str(doc.target_product) in text
            assert own == bool(fids)  # the note names the type on offer or other goods
            yield (fids or rivals)[0], own, re.sub(r"\b[A-Z]+-\w+", "", text)
        elif name == "CAT-ROADMAP" and (fids or rivals):
            parts = b.text.split(" • ")[1:]
            assert bool(fids) == (heading == doc.target_product)
            if not fids:  # another type
                for fid, part in zip(rivals, parts if rivals else [], strict=True):
                    text = bare(part, fid).split(": ", 1)[1]
                    values = [text]
                    if re.search(_DATE, text):
                        m = _match(_ROADMAP, text)
                        values = [m["v"], m["r"]]
                    yield from ((fid, False, value) for value in values)
                continue
            for fid, part in zip(fids, parts, strict=True):
                text = bare(part, fid).split(": ", 1)[1]
                if fid in rivals and re.search(_DATE, text):
                    m = _match(_ROADMAP, text)
                    pair = [(m.start("v"), True, m["v"]), (m.start("r"), False, m["r"])]
                    yield from ((fid, counts, value) for _, counts, value in sorted(pair))
                else:
                    yield fid, True, text
        elif name == "COA-SUPPLEMENT" and (fids or rivals):
            text = b.text.split(": ", 1)[1]
            if fids:
                m = _match(_CORRECTED, text)
                pair = [(m.start("v"), True, m["v"]), (m.start("r"), False, m["r"])]
                yield from ((fids[0], counts, value) for _, counts, value in sorted(pair))
            else:
                assert heading.startswith("Sister lot")
                yield rivals[0], False, text
        else:
            assert not fids and not rivals
        for r, row in enumerate(b.rows):
            facts, refs = b.row_facts.get(r, []), _rivals(b.row_refs.get(r, []))
            if facts or refs:
                yield from _row_values(doc, name, b, row, heading, facts, refs)


def _row_values(
    doc: Doc, name: str, b: Block, row: list[str], heading: str, facts: list[str], refs: list[str]
) -> Iterator[Value]:
    fid = (facts or refs)[0]
    if name == "CAT-REGIONS":
        own = heading == f"Type {doc.target_product}"
        assert own == bool(facts)
        if row[1].startswith("All regions: "):
            yield fid, True, row[1].removeprefix("All regions: ")
            return
        codes = {line.split(": ")[0] for line in row[1].split("\n")}
        ours = next(code for known, code, _ in _REGIONS if set(known) == codes)
        for line in row[1].split("\n"):
            code, value = line.split(": ", 1)
            yield fid, own and code == ours, value
    elif name == "QS-COMMENTARY":
        binding = {a for a, _ in _COMMENT_HEADS}
        for head, cell in zip(b.rows[0][1:], row[1:], strict=True):
            if head in binding:
                yield fid, True, cell.split("\n(")[0]
            elif refs:
                yield fid, False, cell
    elif name == "COA-BANDS":
        assert bool(facts) == (row[0] in {a for a, _, _ in _PLACES})
        yield fid, bool(facts), row[2]
    elif name == "COA-SUPPLEMENT":
        at = b.rows[0].index("Result" if "Result" in b.rows[0] else "Valid result")
        yield fid, bool(facts), row[at]
    else:  # DS-FOOTMARKS, DS-BOUNDLISTS, QS-QUESTIONS
        yield fid, bool(facts), row[1]


def _canonical(text: str, c: Ctq) -> set[Decimal]:
    """The numbers of a value in the register unit, whichever of its two units is written."""
    unit = display_unit(c.unit)
    if not unit:
        return _numbers(text)
    units = {unit, ALT_UNITS.get(c.unit, (unit,))[0]}
    return {x / _factor(c, u) for u in units for x in _with_unit(text, c, u)}


# ---------------------------------------------------------------- registry and corpus


def test_new_families_stay_out_of_the_earlier_splits() -> None:
    earlier = {n for reg in EARLIER for v in reg.values() for n in v}
    assert not HOLDOUT6_LAYOUTS & earlier
    assert [len(v) for v in LAYOUTS_6.values()] == [2, 2, 2, 2]
    assert HOLDOUT6_LAYOUTS >= COMPETING >= set(CERTS)
    assert len(COMPETING) == 6


def test_other_documents_rotate_through_all_earlier_families() -> None:
    for genre in LAYOUTS_6:
        old = {pick_layout6(genre, i, 0)[0] for i in range(1, 61, 2)}
        assert old == {n for reg in EARLIER for n in reg.get(genre, {})}
        assert {pick_layout6(genre, i, 0)[0] for i in (0, 2)} == set(LAYOUTS_6[genre])


def test_each_new_family_is_used_and_flagged(corpus: Path) -> None:
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    assert {r["genre"] for r in records} == set(LAYOUTS_6)
    assert {r["layout"] for r in records if r["layout_holdout"]} == HOLDOUT6_LAYOUTS
    assert sum(r["layout_holdout"] for r in records) * 3 == len(records) * 2
    for r in records:
        if r["layout_holdout"]:
            assert r["format"] == "pdf"
            assert any(f["status"] == "STATED" for f in r["facts"])
            assert all(f["pages"] for f in r["facts"] if f["status"] == "STATED")
    assert any("NONCONFORMING_RESULT" in r["nuisances"] for r in records)


def test_equal_seeds_give_equal_files(corpus: Path, tmp_path: Path) -> None:
    first = json.loads((corpus / "manifest.json").read_text("utf-8"))
    again = build_corpus(tmp_path / "again", seed=1, preset="small", split="holdout6")
    other = build_corpus(tmp_path / "other", seed=2, preset="small", split="holdout6")
    assert _digest(first) == _digest(again) != _digest(other)


@pytest.mark.parametrize("split", EARLIER_FILES)
def test_earlier_splits_are_unchanged(split: str, tmp_path: Path) -> None:
    manifest = build_corpus(
        tmp_path / "c", seed=3, preset="small", split=split, genres=tuple(LAYOUTS_6)
    )
    assert _digest(manifest) == EARLIER_FILES[split]


# ---------------------------------------------------------------- truth


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_the_value_that_counts_is_the_truth(world: World, genre: str, name: str) -> None:
    """Exactly the numbers of the truth stand where the document says the value counts."""
    checked = 0
    for doc, fam, product in _cases(world, LAYOUTS_6[genre][name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        binding: dict[str, list[str]] = defaultdict(list)
        for fid, counts, text in _values(doc, fam, name):
            if counts:
                binding[fid].append(text)
        stated = [f for f in doc.facts.values() if f.status != ir.NOT_STATED]
        assert set(binding) == {f.fact_id for f in stated}
        state = _layout(doc)
        pages = [" ".join(str(op[5]) for op in p.ops if op[0] == "t") for p in state.pages]
        for f in stated:
            c = ctqs[f.ctq_id]
            (text,) = binding[f.fact_id]
            page_text = " ".join(pages[p - 1] for p in sorted(state.fact_pages[f.fact_id]))
            checked += 1
            if c.kind != "NUMERIC":
                words = f.allowed or (f.text or "",)
                assert all(w and w in text and w in page_text for w in words), (f, text)
                continue
            if name in ("QS-QUESTIONS", "QS-COMMENTARY") and not f.unit_as_written:
                assert _stated_numbers(f, c) <= _numbers(text)  # the name may hold numbers
            else:
                assert _with_unit(text, c, f.unit_as_written) == _stated_numbers(f, c), (f, text)
            assert _stated_numbers(f, c) <= _numbers(page_text), (f, page_text)
            assert bool(re.search(r"[<>]", text)) != (f.lower_inclusive and f.upper_inclusive)
            if f.authority == ir.GUARANTEED:
                g = product.values[c.ctq_id].guaranteed
                assert (f.lower, f.upper) == (g.lower, g.upper)
                assert (f.nominal, f.tol_plus) == (g.nominal, g.tol)
    assert checked > 200


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_competing_values_are_present_and_different(world: World, genre: str, name: str) -> None:
    before = after = numeric = with_rival = 0
    for doc, fam, _ in _cases(world, LAYOUTS_6[genre][name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        places: dict[str, list[tuple[bool, str]]] = defaultdict(list)
        for fid, counts, text in _values(doc, fam, name):
            places[fid].append((counts, text))
        for f in doc.facts.values():
            c = ctqs[f.ctq_id]
            if f.status == ir.NOT_STATED or c.kind != "NUMERIC":
                continue
            truth = {x / _factor(c, f.unit_as_written) for x in _stated_numbers(f, c)}
            rivals = [t for counts, t in places[f.fact_id] if not counts]
            numeric += 1
            with_rival += bool(rivals)
            for text in rivals:
                other = _canonical(text, c)
                assert other - truth, (f, text)
                if f.authority == ir.MEASURED:
                    assert not other & truth, (f, text)
            before += not places[f.fact_id][0][0]
            after += not places[f.fact_id][-1][0]
    if name not in COMPETING:
        assert with_rival == 0
        return
    assert with_rival >= numeric * 0.95
    assert before > 20 and after > 20  # the value that counts is neither always first nor last


def test_worked_examples_judge_their_reading_correctly(world: World) -> None:
    seen = set()
    for doc, fam, product in _cases(world, LAYOUTS_6["SUPPLIER_QUALITY_SPEC"]["QS-COMMENTARY"]):
        for fid, counts, text in _values(doc, fam, "QS-COMMENTARY"):
            m = re.search(
                r"(?:reading of|reading:|finds) (.+?),?(?: the lot)? would be (\w+)", text
            )
            if counts or not m:
                continue
            f = doc.facts[fid]
            c = next(c for c in fam.ctqs if c.ctq_id == f.ctq_id)
            (x,) = _with_unit(m[1], c, f.unit_as_written)
            ok = conforms(
                c, product.values[c.ctq_id].guaranteed, str(x / _factor(c, f.unit_as_written))
            )
            assert m[2] == ("accepted" if ok else "rejected"), (f, text)
            seen.add(m[2])
    assert seen == {"accepted", "rejected"}


def test_the_heading_of_a_bound_list_fits_its_rows(world: World) -> None:
    kinds = set()
    for doc, fam, _ in _cases(world, LAYOUTS_6["SUPPLIER_DATASHEET"]["DS-BOUNDLISTS"]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        titles = {t: kind for words in _BOUND_TITLES for kind, t in words.items()}
        heading = ""
        for b in doc.blocks:
            heading = b.text if b.kind == "heading" else heading
            for r, (fid,) in b.row_facts.items():
                kind = ctqs[doc.facts[fid].ctq_id].comparator
                assert titles[heading] == kind
                if kind in ("MIN", "MAX"):  # the number stands alone
                    assert not re.search(r"min|max|less|more|[≥≤<>]", b.rows[r][1])
                kinds.add(kind)
    assert kinds == {"MIN", "MAX", "RANGE", "NOMINAL_TOL", "CATEGORICAL"}


# ---------------------------------------------------------------- certificates


@pytest.mark.parametrize("name", CERTS)
def test_nonconforming_results_and_verdicts_agree(world: World, name: str) -> None:
    documents = failing = 0
    good = r"\b(meets|passed|good|conforming)\b"
    bad = r"DOES NOT MEET|NOT PASSED|REJECTED|NOT CONFORMING"
    for doc, fam, product in _cases(world, CERTS[name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        failed = 0
        for b in doc.blocks:
            rows = [(fids, b.rows[r][-1]) for r, fids in b.row_facts.items()]
            for (fid,), verdict in [*rows, *([(b.facts, b.text)] if b.facts else [])]:
                f = doc.facts[fid]
                c = ctqs[f.ctq_id]
                ok = conforms(c, product.values[c.ctq_id].guaranteed, f.value or f.text or "")
                assert ok == ("NONCONFORMING_RESULT" not in f.nuisances)
                assert bool(re.search(good, verdict)) == ok
                assert bool(re.search(bad, verdict)) != ok
                failed += not ok
            for r, refs in b.row_refs.items():
                if _rivals(refs):  # a competitor never carries a verdict
                    assert b.rows[r][-1] in ("-", "see supplement")
        text = "\n".join(b.text for b in doc.blocks)
        assert ("Lot on hold" in text) == (failed > 0) == ("Lot released" not in text)
        documents += 1
        failing += failed > 0
    assert 0.08 <= failing / documents <= 0.6


@pytest.mark.parametrize("name", CERTS)
def test_every_limit_carries_its_unit(world: World, name: str) -> None:
    for doc, fam, product in _cases(world, CERTS[name]):
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        limits: dict[str, str] = {}
        for b in doc.blocks:
            for r, refs in b.row_refs.items():
                limits.update(
                    {fid: " | ".join(b.rows[r]) for role, fid in refs if role == "CONTEXT"}
                )
            for r, fids in b.row_facts.items():
                if "Limit" in b.rows[0]:
                    limits.update({fid: " | ".join(b.rows[r]) for fid in fids})
        for f in doc.facts.values():
            c = ctqs[f.ctq_id]
            if f.status == ir.NOT_STATED or c.kind != "NUMERIC":
                continue
            g = product.values[c.ctq_id].guaranteed
            wanted = {Decimal(x) for x in (g.lower, g.upper, g.nominal, g.tol) if x}
            wanted = {x * _factor(c, f.unit_as_written) for x in wanted}
            assert wanted <= _with_unit(limits[f.fact_id], c, f.unit_as_written), f


# ---------------------------------------------------------------- rendering


@pytest.mark.parametrize(("genre", "name"), NEW)
def test_no_table_cell_breaks_a_value(world: World, genre: str, name: str) -> None:
    """Every word of a table is drawn whole, and a region keeps its value on one line."""
    for doc, _, _ in _cases(world, LAYOUTS_6[genre][name], 7):
        lines = [str(op[5]) for p in _layout(doc).pages for op in p.ops if op[0] == "t"]
        drawn = {w for line in lines for w in line.split()}
        words = {w for b in doc.blocks for r in b.rows for cell in r for w in cell.split()}
        assert words <= drawn, words - drawn
        if name == "CAT-REGIONS":
            cells = {x for b in doc.blocks for r in b.rows[1:] for x in r[1].split("\n")}
            assert cells <= set(lines), cells - set(lines)
