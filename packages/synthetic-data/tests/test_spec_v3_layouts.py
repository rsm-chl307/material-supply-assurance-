"""SPEC corpus v3.1 (CA-056): layout families, holdout split, dispersion, BOM, diversity."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any

import pytest

from synthetic_data.cli import main
from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.bom import bom_sections
from synthetic_data.spec_v3.build import CorpusError, build_corpus
from synthetic_data.spec_v3.clauses import SLOTS, structured
from synthetic_data.spec_v3.ctq import load_register
from synthetic_data.spec_v3.diversity import page_bands, signature
from synthetic_data.spec_v3.genres import GENRES
from synthetic_data.spec_v3.layouts import (
    HOLDOUT_LAYOUTS,
    LAYOUTS,
    coa_multilot,
    dev_layouts,
    pick_layout,
    ps_annex,
)
from synthetic_data.spec_v3.render_pdf import render_pdf
from synthetic_data.spec_v3.world import World, build_world


@pytest.fixture(scope="module")
def world() -> World:
    return build_world(load_register(), seed=1, suppliers_per_family=3)


@pytest.fixture(scope="module")
def dev(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("v31") / "dev"
    return out, build_corpus(out, seed=1, preset="small")


@pytest.fixture(scope="module")
def holdout(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("v31") / "holdout"
    return out, build_corpus(out, seed=1001, preset="small", split="holdout")


def _docs(out: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (out / "truth/documents.jsonl").read_text("utf-8").splitlines()]


def test_registry_covers_every_genre_with_several_families() -> None:
    assert set(LAYOUTS) == set(GENRES)
    total = sum(len(v) for v in LAYOUTS.values())
    assert all(len(v) >= 2 for v in LAYOUTS.values())
    assert {n for v in LAYOUTS.values() for n in v} >= HOLDOUT_LAYOUTS
    assert 0.15 <= len(HOLDOUT_LAYOUTS) / total <= 0.25  # Owner decision 2a: about 20 %
    assert all(dev_layouts(g) for g in GENRES)


def test_rotation_does_not_lock_layout_to_tier() -> None:
    # Tier rotates with (i + family + genre) mod 3; layouts must not follow it one-to-one.
    for genre in GENRES:
        pairs = {
            (pick_layout(genre, "dev", i, f), (i + f + GENRES.index(genre)) % 3)
            for f in range(5)
            for i in range(3)
        }
        if len(dev_layouts(genre)) > 1:
            assert len(pairs) > len(dev_layouts(genre)), genre


def test_dev_split_never_uses_holdout_layouts(dev: tuple[Path, dict[str, Any]]) -> None:
    out, m = dev
    assert m["holdout_layout_documents"] == 0
    assert not set(m["by_layout"]) & HOLDOUT_LAYOUTS
    assert all(not d["layout_holdout"] for d in _docs(out))


def test_holdout_split_mixes_unseen_and_seen(holdout: tuple[Path, dict[str, Any]]) -> None:
    _, m = holdout
    assert m["split"] == "holdout" and m["seed"] == 1001
    assert set(m["by_layout"]) >= HOLDOUT_LAYOUTS
    assert 0.3 <= m["holdout_layout_documents"] / m["documents"] <= 0.5
    assert set(m["by_layout"]) - HOLDOUT_LAYOUTS  # seen families too, for comparison


def test_unknown_split_refused(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="split"):
        build_corpus(tmp_path / "x", split="test")


def test_cli_holdout_defaults_to_its_own_seed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["corpus-v3", "--split", "holdout", "--out", str(tmp_path / "h")]) == 0
    assert "split holdout, seed 1001" in capsys.readouterr().out


def test_page_mix_is_close_to_target(dev: tuple[Path, dict[str, Any]]) -> None:
    # Owner review of v3.0: >= 10 pages about 35-40 %, 1 page about 25-30 %, some 40+.
    _, m = dev
    bands = m["pdf_page_bands"]
    n = sum(bands.values())
    assert bands == page_bands(
        [1] * bands["1"] + [5] * bands["2-9"] + [20] * bands["10-39"] + [45] * bands["40+"]
    )
    assert (bands["10-39"] + bands["40+"]) / n >= 0.33
    assert bands["1"] / n <= 0.32
    assert bands["40+"] >= 2
    assert m["pdf_pages"]["max"] <= 60


def test_diversity_metrics_in_manifest(dev: tuple[Path, dict[str, Any]]) -> None:
    _, m = dev
    d = m["diversity"]
    assert d["structure_signatures"] > 2 * len(GENRES)
    assert set(d["by_genre"]) == set(GENRES)
    for genre, g in d["by_genre"].items():
        assert g["layout_families"] >= (2 if genre != "BUYER_MODULE_SPEC" else 1), genre
    # Long documents spread their CTQs: facts on several pages, first fact well before the end.
    assert d["long_pdfs_with_facts_on_3_or_more_pages"] >= 0.3
    assert d["first_fact_position_in_long_pdfs"]["median"] <= 0.5


def test_scattered_clause_is_cited_from_the_table(world: World) -> None:
    fam = world.register.families["SOLAR_GLASS"]
    doc = ps_annex(world, fam, None, 1, "hard", 60)
    render_pdf(doc)
    scattered = [f for f in doc.facts.values() if "SCATTERED_CLAUSE" in f.nuisances]
    assert len(scattered) == 3
    cited = {
        cell
        for b in doc.blocks
        if b.kind == "table"
        for r in b.rows
        for cell in r
        if cell.startswith("see clause ")
    }
    numbers = {
        b.text.split(" ", 1)[0]
        for b in doc.blocks
        if b.kind == "para" and set(b.facts) & {f.fact_id for f in scattered}
    }
    assert {f"see clause {n}" for n in numbers} == cited
    annex_pages = [
        p for f in doc.facts.values() if "CROSS_REFERENCE" in f.nuisances for p in f.pages
    ]
    assert max(p for f in scattered for p in f.pages) < min(annex_pages)
    override = [f for f in doc.facts.values() if "ANNEX_OVERRIDE" in f.nuisances]
    assert len(override) == 1 and override[0].pages[0] == doc.pages


def test_bom_covers_five_materials_and_delegates(world: World) -> None:
    fam = world.register.families["ENCAPSULANT_FILM"]
    doc = bom_sections(world, fam, None, 0, "realistic", 60)
    render_pdf(doc)
    assert doc.families == list(world.register.families)
    assert set(doc.target_variants) == set(doc.families)
    by_family = {
        code: [
            f
            for f in doc.facts.values()
            if f.ctq_id.startswith(world.register.families[code].prefix + ".")
        ]
        for code in doc.families
    }
    assert all(by_family.values())
    primary = by_family["ENCAPSULANT_FILM"]
    assert all(f.status != ir.DELEGATED for f in primary)
    delegated = [f for f in doc.facts.values() if f.status == ir.DELEGATED]
    assert delegated and all((f.delegated_to or "").startswith("SYN-PS-") for f in delegated)
    assert all(f.pages for f in doc.facts.values() if f.status != ir.NOT_STATED)


def test_multilot_truth_is_the_delivered_lot(world: World) -> None:
    from synthetic_data.spec_v3.genres import build_coa

    fam = world.register.families["SOLAR_GLASS"]
    sup = world.suppliers[fam.code][0]
    doc = coa_multilot(world, fam, sup, 0, "realistic", 60)
    single = build_coa(world, fam, sup, 0, "realistic")  # same seed: same results and truth
    info = next(b for b in doc.blocks if b.kind == "table" and b.header_rows == 0)
    delivered = dict((r[0], r[1]) for r in info.rows)["Lot delivered"]
    table = next(b for b in doc.blocks if b.kind == "table" and b.header_rows == 1)
    base = next(b for b in single.blocks if b.kind == "table" and b.header_rows == 1)
    col = table.rows[0].index(f"Lot {delivered}")
    for ri in range(1, len(table.rows)):
        assert table.rows[ri][col] == base.rows[ri][3]
        others = [table.rows[ri][k] for k in range(3, 6) if k != col]
        if re.fullmatch(r"-?\d+([.,]\d+)?", base.rows[ri][3]):  # plain numbers are nudged
            assert base.rows[ri][3] not in others
    assert {k: f.value for k, f in doc.facts.items()} == {
        k: f.value for k, f in single.facts.items()
    }


def test_structured_clauses_are_numbered_and_consistent() -> None:
    entries = structured(random.Random(4), "1", 60)
    paras = [e for e in entries if e.kind == "para"]
    assert len(paras) == 60
    heads = [e for e in entries if e.kind == "heading"]
    assert [h.number for h in heads] == [f"1.{k}" for k in range(1, len(heads) + 1)]
    assert all(p.number.count(".") == 2 for p in paras)
    assert {"days", "pallet_mm", "aql"} <= set(SLOTS)


def test_signature_ignores_values_but_not_structure(world: World) -> None:
    fam = world.register.families["SOLAR_GLASS"]
    a = ps_annex(world, fam, None, 0, "clean", 60)
    b = bom_sections(world, fam, None, 0, "clean", 60)
    assert signature(a) != signature(b)
    assert signature(a) == signature(ps_annex(world, fam, None, 0, "clean", 60))
