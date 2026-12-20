"""SPEC corpus v3.2: section paths, anchors and reference chains in the truth (ADR-032 (2)-(3))."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from synthetic_data.spec_v3 import CORPUS_VERSION
from synthetic_data.spec_v3.anchors import annotate, points_to
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.ctq import load_register
from synthetic_data.spec_v3.ir import NOT_STATED
from synthetic_data.spec_v3.layouts import ps_annex
from synthetic_data.spec_v3.render_pdf import render_pdf
from synthetic_data.spec_v3.world import World, build_world

GENRES = ("BUYER_PURCHASE_SPEC", "SUPPLIER_QUALITY_SPEC", "AMENDMENT_NOTICE", "COA_OR_CERT")


@pytest.fixture(scope="module")
def world() -> World:
    return build_world(load_register(), seed=1, suppliers_per_family=3)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("v32") / "dev"
    return out, build_corpus(out, seed=1, genres=GENRES)


def _records(out: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (out / "truth/documents.jsonl").read_text("utf-8").splitlines()]


def test_version_is_32(corpus: tuple[Path, dict[str, Any]]) -> None:
    assert CORPUS_VERSION == "3.2.0"
    assert corpus[1]["corpus_version"] == "3.2.0"


def test_every_stated_fact_has_a_location(corpus: tuple[Path, dict[str, Any]]) -> None:
    for rec in _records(corpus[0]):
        for f in rec["facts"]:
            if f["status"] == NOT_STATED:
                assert "locations" not in f
                continue
            assert f["locations"], (rec["doc_id"], f["ctq_id"])
            for loc in f["locations"]:
                assert isinstance(loc["section"], list) and "kind" in loc["anchor"]


def test_pdf_sections_come_from_headings(corpus: tuple[Path, dict[str, Any]]) -> None:
    placed = [
        loc
        for rec in _records(corpus[0])
        if rec["format"] == "pdf"
        for f in rec["facts"]
        for loc in f.get("locations", [])
        if loc["anchor"]["kind"] != "unplaced"
    ]
    assert placed
    assert sum(1 for loc in placed if loc["section"]) / len(placed) > 0.9


def test_reference_roles_are_counted_in_the_manifest(corpus: tuple[Path, dict[str, Any]]) -> None:
    out, manifest = corpus
    counted = Counter(
        r["role"] for rec in _records(out) for f in rec["facts"] for r in f.get("references", [])
    )
    assert manifest["reference_roles"] == dict(sorted(counted.items()))
    assert counted["POINTER"] > 0 and counted["AMENDS"] > 0


def test_pointer_chains_resolve_within_the_document(corpus: tuple[Path, dict[str, Any]]) -> None:
    for rec in _records(corpus[0]):
        for f in rec["facts"]:
            labels = {
                a.get("label") or a.get("table")
                for a in [loc["anchor"] for loc in f.get("locations", [])]
                + [r["anchor"] for r in f.get("references", []) if "anchor" in r]
            }
            for r in f.get("references", []):
                if r["role"] != "POINTER":
                    continue
                assert r["pages"] or r.get("cells"), (rec["doc_id"], r)
                target = r["points_to"]
                assert target is None or target in labels, (rec["doc_id"], f["ctq_id"], r)


def test_points_to_forms() -> None:
    assert points_to("see clause 1.4.2.") == "1.4.2"
    assert points_to("see Note 2") == "Note 2"
    assert points_to("3.6 Bow shall comply with Table A.3 of Annex A.") == "Table A.3"
    assert points_to("≤ 0.20 %") is None


def test_annotate_changes_no_rendered_text(world: World) -> None:
    fam = world.register.families["SOLAR_GLASS"]
    doc = ps_annex(world, fam, None, 1, "hard", 60)
    first = render_pdf(doc)

    def text(blocks: list[Any]) -> list[Any]:
        return [(b.kind, b.text, b.rows, text(b.children)) for b in blocks]

    before = text(doc.blocks)
    annotate(doc)
    assert text(doc.blocks) == before
    roles = Counter(r["role"] for f in doc.facts.values() for r in f.references)
    assert roles["POINTER"] >= 3 and roles["SUPERSEDED"] == 1
    assert render_pdf(doc)[:4] == first[:4] == b"%PDF"
