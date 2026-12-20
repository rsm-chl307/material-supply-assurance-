"""SPEC corpus v3 (CA-054; v3.1 CA-056): world, genres, rendering, truth, reproducibility."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from synthetic_data.cli import main
from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.build import CorpusError, build_corpus, validate_doc
from synthetic_data.spec_v3.ctq import load_register
from synthetic_data.spec_v3.genres import GENRES, TIERS, build_drawing, build_purchase_spec
from synthetic_data.spec_v3.render_pdf import RenderError, render_pdf, runs
from synthetic_data.spec_v3.world import build_world


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("v3") / "small"
    return out, build_corpus(out, seed=1, preset="small")


def _docs(out: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in (out / "truth/documents.jsonl").read_text("utf-8").splitlines()
    ]


def test_small_preset_shape(corpus: tuple[Path, dict[str, Any]]) -> None:
    _out, m = corpus
    assert m["documents"] == 150 and m["split"] == "dev"
    assert set(m["by_genre"]) == set(GENRES) and set(m["by_genre"].values()) == {15}
    assert set(m["by_tier"]) == set(TIERS)
    assert m["evidence_class"] == "SYNTHETIC" and m["status"] == "DRAFT_SYNTHETIC_NOT_APPROVED"
    assert m["pdf_pages"]["min"] == 1 and m["pdf_pages"]["max"] >= 20
    assert m["by_format"]["xlsx"] > 0
    for status in (ir.STATED, ir.NOT_STATED, ir.DELEGATED, ir.CONFLICT):
        assert m["fact_status"].get(status, 0) > 0, status


def test_every_family_genre_has_each_tier(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, _ = corpus
    seen = {(d["family"], d["genre"], d["tier"]) for d in _docs(out)}
    families = {d["family"] for d in _docs(out)}
    assert len(seen) == len(families) * len(GENRES) * len(TIERS)


def test_one_fact_per_applicable_ctq(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, _ = corpus
    reg = load_register()
    for d in _docs(out):
        expected = {
            c.ctq_id
            for code, variant in d["target_variants"].items()
            for c in reg.families[code].ctqs
            if c.applies_to(variant)
        }
        assert {f["ctq_id"] for f in d["facts"]} == expected, d["doc_id"]
        assert d["family"] in d["families"]


def test_files_match_manifest_hashes(corpus: tuple[Path, dict[str, Any]]) -> None:
    import hashlib

    out, m = corpus
    for rel, sha in m["files"].items():
        assert hashlib.sha256((out / rel).read_bytes()).hexdigest() == sha, rel


def test_nuisances_are_recorded(corpus: tuple[Path, dict[str, Any]]) -> None:
    _, m = corpus
    for name in (
        "HEADER_FOOTER",
        "ROTATED_TEXT",
        "CHECKBOX_OPTION",
        "BILINGUAL",
        "ROC_DATE",
        "DELEGATED_VALUE",
        "CONTRADICTION",
        "DISTRACTOR_PRODUCTS",
        "AMENDMENT_OVERRIDE",
        "PROSE_VALUE",
        "DECIMAL_COMMA",
        "TYPO_LABEL",
        "CLASS_MATRIX",
        # v3.1
        "SCATTERED_CLAUSE",
        "CROSS_REFERENCE",
        "ANNEX_OVERRIDE",
        "TABLE_NOTE",
        "MULTI_MATERIAL",
        "MODULE_LEVEL_DISTRACTORS",
        "DISTRACTOR_NUMBERS",
        "DIMENSION_TABLE",
        "CHANGE_NOTICE_FORM",
        "REVISED_TABLE",
        "TRANSPOSED_TABLE",
        "KEY_VALUE_LIST",
        "STAGE_MATRIX",
    ):
        assert m["nuisance_documents"].get(name, 0) > 0, name


def test_clean_tier_has_fewer_nuisances(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, _ = corpus
    per: dict[str, list[int]] = {t: [] for t in TIERS}
    for d in _docs(out):
        per[d["tier"]].append(len(d["nuisances"]))
    mean = {t: sum(v) / len(v) for t, v in per.items()}
    assert mean["clean"] < mean["realistic"] < mean["hard"]


def test_amendment_truth_matches_world(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, _ = corpus
    reqs = [json.loads(x) for x in (out / "truth/requirements.jsonl").read_text().splitlines()]
    amended = {
        (r["family"], r["variant"], r["ctq_id"]): r["amendments"][0]
        for r in reqs
        if r["amendments"]
    }
    hits = 0
    for d in _docs(out):
        for f in d["facts"]:
            if f.get("authority") == ir.AMENDED_REQUIREMENT:
                a = amended[(d["family"], d["target_variant"], f["ctq_id"])]
                assert f["effective"] == a["effective"]
                assert {k: f.get(k) for k in a["new"]} == a["new"]
                hits += 1
    assert hits == len(amended)


def test_delegation_points_at_a_drawing_in_corpus(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, _ = corpus
    docs = _docs(out)
    drawings = {d["doc_number"] for d in docs if d["genre"] == "DRAWING_SHEET"}
    targets = {
        f["delegated_to"]
        for d in docs
        if d["genre"] == "BUYER_PURCHASE_SPEC"
        for f in d["facts"]
        if f["status"] == ir.DELEGATED
    }
    assert targets and targets <= drawings


def test_weak_guarantees_exist_in_world_truth(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, _ = corpus
    rows = [json.loads(x) for x in (out / "truth/products.jsonl").read_text().splitlines()]
    flags = [v["guarantee_meets_base_requirement"] for r in rows for v in r["values"].values()]
    assert 0 < flags.count(False) < len(flags) // 4


def test_reproducible_and_never_overwrites(
    tmp_path: Path, corpus: tuple[Path, dict[str, Any]]
) -> None:
    _, m1 = corpus
    m2 = build_corpus(tmp_path / "again", seed=1, preset="small")
    assert m1["files"] == m2["files"]
    with pytest.raises(CorpusError, match="exists"):
        build_corpus(tmp_path / "again", seed=1)
    m3 = build_corpus(tmp_path / "seed2", seed=2, preset="small")
    assert m3["files"] != m1["files"]


def test_unknown_preset_refused(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="preset"):
        build_corpus(tmp_path / "x", preset="huge")


def test_validate_doc_fails_closed() -> None:
    reg = load_register()
    world = build_world(reg, seed=1, suppliers_per_family=3)
    doc = build_purchase_spec(world, reg.families["SOLAR_GLASS"], 0, "clean", 40)
    render_pdf(doc)
    assert validate_doc(doc, 40) == []
    stated = next(f for f in doc.facts.values() if f.status == ir.STATED)
    stated.pages = []
    assert any("no page locator" in p for p in validate_doc(doc, 40))
    assert any("pages outside" in p for p in validate_doc(doc, 1))


def test_drawing_rotates_one_dimension() -> None:
    reg = load_register()
    world = build_world(reg, seed=1, suppliers_per_family=3)
    doc = build_drawing(world, reg.families["ALUMINUM_FRAME"], 0, "realistic")
    render_pdf(doc)
    assert doc.pages == 1
    rotated = [f for f in doc.facts.values() if "ROTATED_TEXT" in f.nuisances]
    assert len(rotated) == 1 and rotated[0].pages == [1]


def test_font_runs_mix_latin_and_cjk() -> None:
    parts = runs("透光率 ≥ 91.5 % µm")
    fonts = [f for f, _ in parts]
    assert "STSong-Light" in fonts and any(f.startswith("V3-Vera") for f in fonts)
    with pytest.raises(RenderError):
        runs("☐ option")


def test_cli_corpus_v3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["corpus-v3", "--out", str(tmp_path / "c"), "--seed", "3"]) == 0
    out = capsys.readouterr().out
    assert "150 synthetic documents" in out and "split dev, seed 3" in out
    assert main(["corpus-v3", "--out", str(tmp_path / "c")]) == 2
