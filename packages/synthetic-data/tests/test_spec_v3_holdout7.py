# ruff: noqa: RUF001  (deliberate dash glyphs)
from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from test_spec_v3_holdout4 import Case, _cases, _factor, _numbers, _stated_numbers
from test_spec_v3_holdout5 import _with_unit
from test_spec_v3_holdout6 import EARLIER as EARLIER_6
from test_spec_v3_holdout6 import EARLIER_FILES as EARLIER_FILES_6
from test_spec_v3_holdout6 import _canonical, _digest, _match

from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.ctq import Family, Requirement, load_register
from synthetic_data.spec_v3.genres import _cond
from synthetic_data.spec_v3.ir import Doc
from synthetic_data.spec_v3.layouts_holdout4 import conforms
from synthetic_data.spec_v3.layouts_holdout5 import _stricter
from synthetic_data.spec_v3.layouts_holdout6 import LAYOUTS_6
from synthetic_data.spec_v3.layouts_holdout7 import (
    _CALC_RULES,
    _CALC_TITLES,
    _CONCESSION_RULES,
    _CORRECTION_RULES,
    _FIELD_WORDS,
    _OPTION_WORDS,
    _SORT_ACTIONS,
    _SORT_RULES,
    COMPETING,
    HOLDOUT7_LAYOUTS,
    LAYOUTS_7,
    pick_layout7,
)
from synthetic_data.spec_v3.render_pdf import _layout
from synthetic_data.spec_v3.world import build_world

EARLIER = (*EARLIER_6, LAYOUTS_6)
CERTS = LAYOUTS_7["COA_OR_CERT"]
NEW = [name for reg in LAYOUTS_7.values() for name in reg]
RIVALS = ("COMPETING", "SUPERSEDED")
# As in the test of holdout6: digests of the small preset (supplier genres, seed 3), computed with
# the code as it was before this generation was added.
EARLIER_FILES = {
    **EARLIER_FILES_6,
    "holdout6": "61834da7f402713fc97a36f1412845535d586497f7e1a35115dcd50e75bfc674",
}


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("h7") / "c"
    build_corpus(out, seed=1, preset="small", split="holdout7")
    return out


@pytest.fixture(scope="module")
def cases() -> dict[str, list[Case]]:
    """65 documents of each new family."""
    world = build_world(load_register(), seed=1, suppliers_per_family=6)
    return {n: list(_cases(world, b)) for reg in LAYOUTS_7.values() for n, b in reg.items()}


# ---------------------------------------------------------------- reading a document
#
# ``_values`` reads each layout the way its own words tell a person to read it, and returns
# (fact id, counts?, text of the value alone) in reading order. Whether a value counts is taken
# from the text; facts and references only name the characteristic.

Value = tuple[str, bool, str]
_OPTION_LINES = (
    r"(?P<k>[BKRX]\d+)  (?P<n>.+): (?P<v>.+), surcharge",
    r"(?P<k>[BKRX]\d+)  (?P<n>.+) changed to (?P<v>.+) \(surcharge",
    r"(?P<k>[BKRX]\d+)  We supply (?P<v>.+) for a surcharge",
)
_SORT_LINES = (
    r"Goods with (?P<v>.+) are packed for shipment\. Goods that only reach (?P<r>.+) are sold",
    r"Second choice: (?P<r>.+?)\.? First choice: (?P<v>.+)",
    r"To the outlet store if only (?P<r>.+) is met, to the customer if (?P<v>.+) is met",
    r"We ship goods with (?P<v>.+); goods with only (?P<r>.+) are put aside",
    r"Goods with (?P<v>.+) are packed for shipment\. There is no second choice",
)
_CORRECTED = (
    r"(?P<v>.+) \(no correction needed\)$",
    r"(?P<x>.+) (?P<s>[+-]) (?P<d>\S+) = (?P<v>.+)$",
    r"(?P<v>.+) \(instrument (?P<x>.+), correction (?P<s>[+-])(?P<d>\S+)\)$",
    r"read (?P<x>.+), correction (?P<s>[+-])(?P<d>\S+), gives (?P<v>.+)$",
)
_CLAUSE = (
    r"2\.\d+ The .+? shall be (?P<v>.+)",
    r"2\.\d+ Lots are delivered with (?P<v>.+)",
    r"2\.\d+ .+?: (?P<v>.+)",
)


def _pair(fid: str, m: re.Match[str], good: str, bad: str) -> Iterator[Value]:
    found = {k: v for k, v in m.groupdict().items() if v is not None}
    parts = [(m.start(good), True, m[good])]
    if bad in found:
        parts.append((m.start(bad), False, m[bad]))
    yield from ((fid, counts, text) for _, counts, text in sorted(parts))


def _ordered_execution(doc: Doc) -> str:
    texts = [b.text for b in doc.blocks if b.kind == "para"]
    codes = {m[1] for t in texts for m in re.finditer(rf"{doc.target_product}-(\w+)", t)}
    bands = [r[0] for b in doc.blocks for r in b.rows if r[0].startswith("Execution ")]
    codes |= {t.split()[1] for t in bands if " – " in t}
    (code,) = codes
    return code


def _values(doc: Doc, fam: Family, name: str) -> Iterator[Value]:
    ctqs = {c.ctq_id: c for c in fam.ctqs}

    def bare(text: str, fid: str) -> str:
        return text.replace(f" ({_cond(ctqs[doc.facts[fid].ctq_id])})", "")

    paras = [b.text for b in doc.blocks if b.kind == "para"]
    execution = _ordered_execution(doc) if name == "DS-ORDERKEY" else ""
    chosen: set[str] = set()
    changed: set[str] = set()  # facts whose first value is replaced by an option or concession
    if name == "CAT-ONREQUEST":
        (offer,) = [t for t in paras if re.search(r"has chosen|offer to|Ordered by", t)]
        chosen = set(re.findall(r"\b[BKRX]\d\d\b", offer))
        assert chosen or "none of the options" in offer
        for b in doc.blocks:
            fids = [*b.facts, *(f for _, f in b.refs)]
            if fids and _match(_OPTION_LINES, b.text)["k"] in chosen:
                changed.update(fids)
            if b.rows and b.rows[0][0] == "Option":
                for r, row in enumerate(b.rows):
                    if row[0] in chosen:
                        changed.update(_fids(b.row_facts.get(r, []), b.row_refs.get(r, [])))
    if name == "QS-CONCESSIONS":
        for b in doc.blocks:
            for r, row in enumerate(b.rows):
                if row[-1].startswith("in force"):
                    changed.update(_fids(b.row_facts.get(r, []), b.row_refs.get(r, [])))
    heading = section = ""
    for b in doc.blocks:
        heading = b.text if b.kind == "heading" else heading
        fids = _fids(b.facts, b.refs)
        if fids:
            fid, text = fids[0], bare(b.text, fids[0])
            if name == "CAT-ONREQUEST":
                m = _match(_OPTION_LINES, text)
                yield fid, m["k"] in chosen, m["v"]
            elif name == "CAT-FAQ":
                yield fid, True, re.sub(r"^(A\d+|Answer): ", "", text)
            elif name == "QS-SORTING":
                if " → " in text:
                    value, action = text.split(" → ")
                    ship = action in {a for a, _, _ in _SORT_ACTIONS}
                    assert ship != value.startswith("only ")
                    yield fid, ship, value
                else:
                    yield from _pair(fid, _match(_SORT_LINES, text), "v", "r")
            else:
                assert name == "QS-CONCESSIONS"
                yield fid, fid not in changed, _match(_CLAUSE, text)["v"]
        for r, row in enumerate(b.rows):
            if name == "DS-ORDERKEY" and row[0].startswith("Execution "):
                section = row[0].split()[1]
            fids = _fids(b.row_facts.get(r, []), b.row_refs.get(r, []))
            if not fids:
                continue
            fid = fids[0]
            if name == "DS-ORDERKEY":
                yield fid, section == execution, row[1]
            elif name == "DS-CALCAID":
                yield fid, heading in {a for a, _ in _CALC_TITLES}, row[1]
            elif name == "CAT-ONREQUEST" and b.rows[0][0] == "Option":
                yield fid, row[0] in chosen, row[2]
            elif name == "CAT-ONREQUEST":
                titles = {a.lower() for a, _ in _OPTION_WORDS}
                assert heading.split(": ")[1].lower() in titles
                yield fid, fid not in changed, row[1]
            elif name == "QS-CONCESSIONS":
                yield fid, row[-1].startswith("in force"), row[3]
            elif name == "COA-FIELDCODES":
                found = {w[2] for w in _FIELD_WORDS}
                (box,) = [x for x in row if x.split("\n")[0].split(" ", 1)[1] in found]
                yield fid, True, box.split("\n")[1]
            else:
                assert name == "COA-CORRECTION"
                cell = row[b.rows[0].index("Evaluation")]
                if ctqs[doc.facts[fid].ctq_id].kind != "NUMERIC":
                    yield fid, True, cell
                else:
                    yield from _pair(fid, _match(_CORRECTED, cell), "v", "x")


def _fids(facts: list[str], refs: list[tuple[str, str]]) -> list[str]:
    return [*facts, *(f for role, f in refs if role in RIVALS)]


# ---------------------------------------------------------------- registry and corpus


def test_new_families_stay_out_of_the_earlier_splits() -> None:
    earlier = {n for reg in EARLIER for v in reg.values() for n in v}
    assert not HOLDOUT7_LAYOUTS & earlier
    assert [len(v) for v in LAYOUTS_7.values()] == [2, 2, 2, 2]
    assert HOLDOUT7_LAYOUTS > COMPETING
    assert len(COMPETING) == 6


def test_other_documents_rotate_through_all_earlier_families() -> None:
    for genre in LAYOUTS_7:
        old = {pick_layout7(genre, i, 0)[0] for i in range(1, 81, 2)}
        assert old == {n for reg in EARLIER for n in reg.get(genre, {})}
        assert {pick_layout7(genre, i, 0)[0] for i in (0, 2)} == set(LAYOUTS_7[genre])


def test_each_new_family_is_used_and_flagged(corpus: Path) -> None:
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    assert {r["genre"] for r in records} == set(LAYOUTS_7)
    assert {r["layout"] for r in records if r["layout_holdout"]} == HOLDOUT7_LAYOUTS
    assert sum(r["layout_holdout"] for r in records) * 3 == len(records) * 2
    for r in records:
        if r["layout_holdout"]:
            assert r["format"] == "pdf"
            assert any(f["status"] == "STATED" for f in r["facts"])
            assert all(f["pages"] for f in r["facts"] if f["status"] == "STATED")
            roles = {x["role"] for f in r["facts"] for x in f.get("references", [])}
            assert bool(roles & set(RIVALS)) == (r["layout"] in COMPETING)
    assert any("NONCONFORMING_RESULT" in r["nuisances"] for r in records)


def test_equal_seeds_give_equal_files(corpus: Path, tmp_path: Path) -> None:
    first = json.loads((corpus / "manifest.json").read_text("utf-8"))
    again = build_corpus(tmp_path / "again", seed=1, preset="small", split="holdout7")
    other = build_corpus(tmp_path / "other", seed=2, preset="small", split="holdout7")
    assert _digest(first) == _digest(again) != _digest(other)


@pytest.mark.parametrize("split", EARLIER_FILES)
def test_earlier_splits_are_unchanged(split: str, tmp_path: Path) -> None:
    manifest = build_corpus(
        tmp_path / "c", seed=3, preset="small", split=split, genres=tuple(LAYOUTS_7)
    )
    assert _digest(manifest) == EARLIER_FILES[split]


# ---------------------------------------------------------------- truth


@pytest.mark.parametrize("name", NEW)
def test_the_value_that_counts_is_the_truth(cases: dict[str, list[Case]], name: str) -> None:
    """Exactly the numbers of the truth stand where the document says the value counts."""
    checked = 0
    for doc, fam, product in cases[name]:
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        binding: dict[str, list[str]] = defaultdict(list)
        for fid, counts, text in _values(doc, fam, name):
            if counts:
                binding[fid].append(text)
        stated = [f for f in doc.facts.values() if f.status != ir.NOT_STATED]
        assert set(binding) == {f.fact_id for f in stated}
        state = _layout(doc)
        pages = [" ".join(str(op[5]) for op in p.ops if op[0] == "t") for p in state.pages]
        drawn = {w for page in pages for w in page.split()}
        words = {w for b in doc.blocks for r in b.rows for cell in r for w in cell.split()}
        assert words <= drawn, words - drawn  # no word is broken inside a table cell
        for f in stated:
            c = ctqs[f.ctq_id]
            (text,) = binding[f.fact_id]
            page_text = " ".join(pages[p - 1] for p in sorted(state.fact_pages[f.fact_id]))
            checked += 1
            if c.kind != "NUMERIC":
                values = f.allowed or (f.text or "",)
                assert all(w and w in text and w in page_text for w in values), (f, text)
                continue
            if name == "QS-CONCESSIONS" and not f.unit_as_written:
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


@pytest.mark.parametrize("name", NEW)
def test_competing_values_are_present_and_different(
    cases: dict[str, list[Case]], name: str
) -> None:
    before = after = numeric = with_rival = 0
    for doc, fam, _ in cases[name]:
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
    assert with_rival >= numeric * 0.75
    assert before > 20 and after > 20  # the value that counts is neither always first nor last


@pytest.mark.parametrize(
    ("name", "rules"),
    [
        ("DS-CALCAID", _CALC_RULES),
        ("QS-SORTING", _SORT_RULES),
        ("QS-CONCESSIONS", _CONCESSION_RULES),
        ("COA-CORRECTION", _CORRECTION_RULES),
    ],
)
def test_the_rule_is_printed_once_in_varied_places(
    cases: dict[str, list[Case]], name: str, rules: tuple[str, ...]
) -> None:
    patterns = [re.sub(r"\\\{\w\\\}", ".+", re.escape(rule)) for rule in rules]
    kinds, used = set(), set()
    for doc, _, _ in cases[name]:
        hits = [
            (k, b.kind, doc.blocks[n - 1].kind, doc.blocks[n + 1].kind)
            for n, b in enumerate(doc.blocks)
            for k, p in enumerate(patterns)
            if re.search(p, b.text)
        ]
        assert len(hits) == 1
        used.add(hits[0][0])
        kinds.add(hits[0][1:])
    assert used == set(range(len(rules)))
    assert len(kinds) >= 3 and {"para", "footnote"} == {k[0] for k in kinds}


def _requirement(numbers: set[Decimal], like: Requirement) -> Requirement:
    values = sorted(numbers)
    if like.tol:
        return Requirement(nominal=like.nominal, tol=str(min(values)))
    if like.lower and like.upper:
        return Requirement(lower=str(values[0]), upper=str(values[-1]))
    return Requirement(lower=str(values[0])) if like.lower else Requirement(upper=str(values[0]))


@pytest.mark.parametrize(
    ("name", "first_is_stricter"),
    [("DS-CALCAID", None), ("QS-SORTING", None), ("QS-CONCESSIONS", True), ("CAT-ONREQUEST", None)],
)
def test_the_other_value_makes_sense(
    cases: dict[str, list[Case]], name: str, first_is_stricter: bool | None
) -> None:
    """Allowances, second choice and concessions are looser; options are better than the base."""
    checked = 0
    for doc, fam, product in cases[name]:
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        superseded = {
            fid
            for b in doc.blocks
            for refs in [b.refs, *b.row_refs.values()]
            for role, fid in refs
            if role == "SUPERSEDED"
        }
        for fid, counts, text in _values(doc, fam, name):
            c = ctqs[doc.facts[fid].ctq_id]
            shown = doc.facts[fid].unit_as_written
            if counts or not shown:
                continue
            req = product.values[c.ctq_id].guaranteed
            numbers = {x / _factor(c, shown) for x in _with_unit(text, c, shown)}
            stricter = _stricter(c, _requirement(numbers, req), req)
            # An option in the offer replaces a looser base; one that is not ordered is better.
            wanted = name == "CAT-ONREQUEST" and fid not in superseded
            if first_is_stricter and fid in superseded:  # the clause that a concession relaxes
                wanted = True
            assert stricter == wanted, (fid, text, req)
            checked += 1
    assert checked > 200


# ---------------------------------------------------------------- certificates


@pytest.mark.parametrize("name", CERTS)
def test_nonconforming_results_and_verdicts_agree(cases: dict[str, list[Case]], name: str) -> None:
    documents = failing = 0
    good = r"(^|\n)(in order|accepted|complies|yes|kept|OK)$"
    bad = r"(^|\n)(NOT IN ORDER|NOT ACCEPTED|DOES NOT COMPLY|NO|NOT KEPT|NOT OK)$"
    for doc, fam, product in cases[name]:
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        failed = 0
        for b in doc.blocks:
            for r, (fid,) in b.row_facts.items():
                f = doc.facts[fid]
                c = ctqs[f.ctq_id]
                g = product.values[c.ctq_id].guaranteed
                ok = conforms(c, g, f.value or f.text or "")
                assert ok == ("NONCONFORMING_RESULT" not in f.nuisances)
                verdict = b.rows[r][-1]
                assert bool(re.search(good, verdict)) == ok
                assert bool(re.search(bad, verdict)) != ok
                failed += not ok
                if c.kind == "NUMERIC":  # the limit stands in the same row, with its unit
                    wanted = {Decimal(x) for x in (g.lower, g.upper, g.nominal, g.tol) if x}
                    wanted = {x * _factor(c, f.unit_as_written) for x in wanted}
                    row = " | ".join(b.rows[r])
                    assert wanted <= _with_unit(row, c, f.unit_as_written), f
        text = "\n".join([b.text for b in doc.blocks] + [r[0] for b in doc.blocks for r in b.rows])
        assert ("Lot on hold" in text) == (failed > 0) == ("Lot released" not in text)
        documents += 1
        failing += failed > 0
    assert 0.08 <= failing / documents <= 0.6


def test_reading_plus_correction_is_the_result(cases: dict[str, list[Case]]) -> None:
    signs = set()
    for doc, fam, _ in cases["COA-CORRECTION"]:
        ctqs = {c.ctq_id: c for c in fam.ctqs}
        for b in doc.blocks:
            for r, (fid,) in b.row_facts.items():
                f = doc.facts[fid]
                c = ctqs[f.ctq_id]
                if c.kind != "NUMERIC":
                    continue
                m = _match(_CORRECTED, b.rows[r][b.rows[0].index("Evaluation")])
                if "x" not in m.groupdict():
                    continue
                (x,), (v,) = (_with_unit(m[k], c, f.unit_as_written) for k in "xv")
                (d,) = _numbers(m["d"])
                assert x + (d if m["s"] == "+" else -d) == v, m[0]
                signs.add(m["s"])
    assert signs == {"+", "-"}
