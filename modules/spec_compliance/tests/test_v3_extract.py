"""SPEC corpus v3 Phase D: value parser, reader, extractor and scorer (SYNTHETIC only).

The corpus is generated at test time through the msa-synthetic public API (no binaries
committed). Thresholds are regression floors for the deterministic baseline, not acceptance
targets: real-world accuracy is not claimed.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from spec_compliance.cli import main
from spec_compliance.v3.benchmark import BenchmarkError, extractions, run, select
from spec_compliance.v3.extract import Extractor, Query
from spec_compliance.v3.reader import read_document
from spec_compliance.v3.register import load_register, skeleton
from spec_compliance.v3.score import Tally, chain_scores, citation_scores, expected_status, value_ok
from spec_compliance.v3.values import parse_value
from synthetic_data.spec_v3.build import build_corpus

GENRES = ("BUYER_PURCHASE_SPEC", "SUPPLIER_DATASHEET", "COA_OR_CERT", "SUPPLIER_QUALITY_SPEC")


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("v3") / "corpus"
    build_corpus(out, seed=7, genres=GENRES)
    return out


@pytest.fixture(scope="module")
def report(corpus: Path) -> dict[str, Any]:
    return run(corpus, corpus / "truth/ctq_register.json", workers=2)


# --- value parser ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "unit", "comparator", "expect"),
    [
        ("≥ 93.5 %", "%", "MIN", ("MIN", "lower", "93.5")),
        ("不小于 80 MPa", "MPa", "MIN", ("MIN", "lower", "80")),
        ("max. 2,8 %; test per ISO 9050", "%", "MAX", ("MAX", "upper", "2.8")),
        ("80 N/mm2 min.", "MPa", "MIN", ("MIN", "lower", "80")),
        ("2.0 ± 0.15 mm", "mm", "NOMINAL_TOL", ("NOMINAL_TOL", "nominal", "2.0")),
        ("between 42 and 118", "count", "RANGE", ("RANGE", "upper", "118")),
        ("1.0×10^15 Ω·cm min.", "ohm_cm", "MIN", ("MIN", "lower", "1.0E15")),
        ("max. 2000 µm", "mm", "MAX", ("MAX", "upper", "2")),
    ],
)
def test_parse_value_forms(
    text: str, unit: str, comparator: str, expect: tuple[str, str, str]
) -> None:
    parsed, why = parse_value(text, unit, comparator, decimal_comma=False, unit_hint=None)
    assert parsed is not None, why
    comp, field, value = expect
    assert parsed.comparator == comp
    assert getattr(parsed, field) == Decimal(value)


def test_parse_value_earliest_form_wins() -> None:
    parsed, _ = parse_value(
        "< 4.0 %; retest after 3 min.", "%", "MAX", decimal_comma=False, unit_hint=None
    )
    assert parsed is not None and parsed.comparator == "MAX" and parsed.upper == Decimal("4.0")
    assert parsed.upper_inclusive is False


def test_number_inside_a_code_is_not_a_value() -> None:
    parsed, _ = parse_value("MC4", "mm2", "MIN", decimal_comma=False, unit_hint=None)
    assert parsed is None or parsed.comparator in ("CATEGORICAL", "TEXT")


def test_skeleton_folds_ocr_confusions() -> None:
    assert skeleton("Converslon") == skeleton("Conversion")  # l / i
    assert skeleton("Iron contcnt") == skeleton("Iron content")  # c / e
    assert skeleton("Thlckness") == skeleton("Thickness")


# --- extractor on the generated corpus ---------------------------------------------------


def test_corpus_has_v32_locations(corpus: Path) -> None:
    rec = json.loads((corpus / "truth/documents.jsonl").read_text("utf-8").splitlines()[0])
    stated = [f for f in rec["facts"] if f["status"] == "STATED"]
    assert stated and all("locations" in f for f in stated)


def test_benchmark_regression_floor(report: dict[str, Any]) -> None:
    o = report["results"]["overall"]["all"]
    assert report["evidence_class"] == "SYNTHETIC"
    assert o["status_accuracy"] >= 0.95
    assert o["value_accuracy"] >= 0.93
    assert o["wrong_value_rate"] <= 0.02
    assert o["citation"]["page"] >= 0.98
    assert o["citation"]["section"] >= 0.95


def test_pointer_chains_are_recalled(report: dict[str, Any]) -> None:
    ps = report["results"]["genre"]["BUYER_PURCHASE_SPEC"]
    if ps["chain_locations"]:
        assert ps["chain_recall"] >= 0.8


def test_every_ctq_gets_one_answer(corpus: Path) -> None:
    rec = json.loads((corpus / "truth/documents.jsonl").read_text("utf-8").splitlines()[0])
    exts = extractions(corpus, corpus / "truth/ctq_register.json", rec["doc_id"])
    ids = [e["ctq_id"] for e in exts]
    assert len(ids) == len(set(ids))
    assert {f["ctq_id"] for f in rec["facts"]} <= set(ids)
    for e in exts:
        assert e["status"] in {
            "STATED",
            "NOT_STATED",
            "DELEGATED",
            "PLACEHOLDER",
            "CONFLICT",
            "NEEDS_REVIEW",
        }
        if e["status"] == "STATED":
            assert e["value"] and e["citation"] and e["citation"].get("quote")


def test_image_only_pdf_needs_review(tmp_path: Path, corpus: Path) -> None:
    pdf = tmp_path / "scan.pdf"
    c = canvas.Canvas(str(pdf), pagesize=A4)
    c.rect(50, 50, 400, 600, fill=1)  # an "image": no text layer at all
    c.showPage()
    c.save()
    doc = read_document(pdf)
    assert doc.text_layer is False
    register = load_register(corpus / "truth/ctq_register.json")
    exts = Extractor(register).extract(doc, Query({"SOLAR_GLASS": "FRONT_AR"}, None, None))
    assert exts and {e.status for e in exts} == {"NEEDS_REVIEW"}
    assert all("NO_TEXT_LAYER" in (e.reason or "") for e in exts)


# --- scorer --------------------------------------------------------------------------------


def test_expected_status_for_ocr_damage() -> None:
    rec = {"text_layer": "OCR"}
    assert expected_status(rec, {"status": "STATED", "ocr_value_intact": False}) == "NEEDS_REVIEW"
    assert expected_status(rec, {"status": "STATED", "ocr_value_intact": True}) == "STATED"
    assert expected_status({"text_layer": "NONE"}, {"status": "DELEGATED"}) == "NEEDS_REVIEW"


def test_value_ok_checks_inclusivity_and_decimal() -> None:
    fact = {"status": "STATED", "comparator": "MAX", "upper": "4.0", "authority": "REQUIREMENT"}
    assert value_ok(fact, {"comparator": "MAX", "upper": "4", "upper_inclusive": True})
    assert not value_ok(fact, {"comparator": "MAX", "upper": "4", "upper_inclusive": False})
    assert not value_ok(fact, {"comparator": "MIN", "lower": "4"})


def test_wrong_value_counts_stated_on_needs_review() -> None:
    t = Tally()
    t.add(
        "NEEDS_REVIEW",
        {"status": "STATED", "comparator": "MIN", "lower": "80"},
        {"status": "STATED", "value": {"comparator": "MIN", "lower": "85"}, "chain": []},
    )
    assert t.summary()["wrong_value"] == 1


def test_citation_section_none_before_v32() -> None:
    fact = {"status": "STATED", "comparator": "MIN", "lower": "80", "pages": [2]}
    got = citation_scores(fact, {"citation": {"pages": [2], "quote": "≥ 80"}})
    assert got["page"] is True and got["section"] is None and got["anchor"] is None


def test_chain_scores_match_role_and_page() -> None:
    fact = {"references": [{"role": "POINTER", "pages": [3]}, {"role": "AMENDS"}]}
    ext = {"chain": [{"role": "POINTER", "pages": [3]}]}
    assert chain_scores(fact, ext) == (1, 1)


# --- pinned selection and CLI --------------------------------------------------------------


def test_select_refuses_a_different_corpus(tmp_path: Path, corpus: Path) -> None:
    splits = tmp_path / "splits.json"
    splits.write_text(
        json.dumps({"sources": {"dev": {"manifest_sha256": "0" * 64}}, "regression": []}), "utf-8"
    )
    with pytest.raises(BenchmarkError):
        select(corpus, splits, "regression", "dev")


def test_cli_v3_benchmark(tmp_path: Path, corpus: Path) -> None:
    md, js = tmp_path / "r.md", tmp_path / "r.json"
    rc = main(
        [
            "v3-benchmark",
            "--corpus",
            str(corpus),
            "--report",
            str(md),
            "--json",
            str(js),
            "--workers",
            "2",
        ]
    )
    assert rc == 0
    assert "Evidence class: **SYNTHETIC**" in md.read_text("utf-8")
    assert json.loads(js.read_text("utf-8"))["results"]["overall"]["all"]["facts"] > 0
    assert (
        main(["v3-benchmark", "--corpus", str(corpus), "--report", str(md), "--set", "regression"])
        == 2
    )


def test_cli_v3_benchmark_needs_a_register(tmp_path: Path) -> None:
    corpus = tmp_path / "scan"
    (corpus / "truth").mkdir(parents=True)
    rc = main(["v3-benchmark", "--corpus", str(corpus), "--report", str(tmp_path / "r.md")])
    assert rc == 2
