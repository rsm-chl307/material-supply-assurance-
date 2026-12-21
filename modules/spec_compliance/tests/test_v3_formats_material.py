"""DOCX / CSV readers and material detection with confirmation (CA-061). SYNTHETIC only.

Thresholds are regression floors on a small generated corpus, not acceptance targets.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from spec_compliance.cli import main
from spec_compliance.v3.benchmark import run
from spec_compliance.v3.material import (
    MaterialGuess,
    MaterialSelection,
    SelectionError,
    detect_material,
    evaluate,
)
from spec_compliance.v3.reader import read_document
from spec_compliance.v3.register import load_register
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.formats import build_format_twins

GENRES = ("SUPPLIER_DATASHEET", "COA_OR_CERT", "BUYER_IQC_STANDARD", "BUYER_MODULE_SPEC")
T0 = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def corpora(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    root = tmp_path_factory.mktemp("v3fmt")
    src = root / "src"
    build_corpus(src, seed=5, genres=GENRES)
    twins = root / "twins"
    build_format_twins(src, twins)
    return src, twins


def _records(root: Path) -> list[dict[str, Any]]:
    lines = (root / "truth/documents.jsonl").read_text("utf-8").splitlines()
    return [json.loads(x) for x in lines]


# --- readers ------------------------------------------------------------------------------


def test_docx_reader_structure(corpora: tuple[Path, Path]) -> None:
    _, twins = corpora
    rec = next(r for r in _records(twins) if r["format"] == "docx")
    doc = read_document(twins / rec["file"])
    assert not doc.errors and doc.text_layer
    kinds = {r.kind for r in doc.rows}
    assert {"heading", "table"} <= kinds
    assert all(r.ref and (r.ref.startswith("P") or r.ref.startswith("T")) for r in doc.rows)
    assert any(r.section for r in doc.rows if r.kind == "table")


def test_csv_reader_decodes_cp950_and_bom(tmp_path: Path) -> None:
    text = "Technical specification\r\nItem,Value,Unit\r\n厚度 Thickness,2.0 ± 0.2,mm\r\n"
    big5 = tmp_path / "a.csv"
    big5.write_bytes(text.replace("±", "+/-").encode("cp950"))
    bom = tmp_path / "b.csv"
    bom.write_bytes(text.encode("utf-8-sig"))
    for p in (big5, bom):
        doc = read_document(p)
        assert not doc.errors
        assert doc.rows[0].kind == "heading"
        table = [r for r in doc.rows if r.kind == "table"]
        assert table[0].is_header and not table[1].is_header
        assert table[1].cells[0].startswith("厚度")
        assert table[1].header == ["Item", "Value", "Unit"]
        assert table[1].ref == "R3"


def test_csv_reader_reports_undecodable(tmp_path: Path) -> None:
    p = tmp_path / "x.csv"
    p.write_bytes(b"\xff\xfe\x00\x81\x82\x83")
    doc = read_document(p)
    assert doc.errors and not doc.text_layer


def test_extraction_on_twins(corpora: tuple[Path, Path]) -> None:
    _, twins = corpora
    report = run(twins, twins / "truth/ctq_register.json", workers=2)
    by_format = report["results"]["format"]
    assert by_format["docx"]["value_accuracy"] >= 0.95
    assert by_format["csv"]["value_accuracy"] >= 0.85
    assert report["results"]["overall"]["all"]["value_precision"] >= 0.98


# --- material detection -------------------------------------------------------------------


def test_detection_on_corpus(corpora: tuple[Path, Path]) -> None:
    src, twins = corpora
    for root in (src, twins):
        result = evaluate(root, root / "truth/ctq_register.json", workers=2)
        overall = result["groups"]["all"]
        assert overall["exact"] / overall["n"] >= 0.95, result["misses"][:5]
        assert overall["wrong"] <= overall["n"] * 0.05


def test_detection_multi_material_bom(corpora: tuple[Path, Path]) -> None:
    src, _ = corpora
    reg = load_register(src / "truth/ctq_register.json")
    rec = next(r for r in _records(src) if r["genre"] == "BUYER_MODULE_SPEC")
    guess = detect_material(read_document(src / rec["file"]), reg)
    assert len(guess.proposed) >= 3
    assert set(guess.proposed) <= set(rec["families"])


def test_detection_without_text(tmp_path: Path, corpora: tuple[Path, Path]) -> None:
    src, _ = corpora
    reg = load_register(src / "truth/ctq_register.json")
    p = tmp_path / "empty.csv"
    p.write_bytes(b"")
    guess = detect_material(read_document(p), reg)
    assert guess.proposed == () and guess.confidence == 0.0


# --- confirmation state machine -----------------------------------------------------------

REGISTERED = {"SOLAR_GLASS", "ENCAPSULANT_FILM", "ALUMINUM_FRAME", "TOPCON_CELL", "JUNCTION_BOX"}


def _guess(*fams: str) -> MaterialGuess:
    return MaterialGuess(tuple(fams), (), 0.9 if fams else 0.0, "test")


def test_confirm_flow() -> None:
    sel = MaterialSelection.propose("D1", _guess("SOLAR_GLASS"), REGISTERED, T0)
    assert sel.state == "PROPOSED" and not sel.final
    with pytest.raises(SelectionError, match="not confirmed"):
        sel.families_for_extraction()
    sel.confirm("qa.lin", T0 + timedelta(minutes=1))
    assert sel.state == "CONFIRMED"
    assert sel.families_for_extraction() == ("SOLAR_GLASS",)
    assert [e.action for e in sel.events] == ["PROPOSED", "CONFIRMED"]
    with pytest.raises(SelectionError, match="cannot confirm"):
        sel.confirm("qa.lin", T0 + timedelta(minutes=2))


def test_override_flow_and_audit() -> None:
    sel = MaterialSelection.propose("D2", _guess("ALUMINUM_FRAME"), REGISTERED, T0)
    with pytest.raises(SelectionError, match="not a registered material"):
        sel.override("qa.lin", ["COPPER_RIBBON"], T0 + timedelta(minutes=1))
    assert sel.state == "PROPOSED"
    sel.override("qa.lin", ["JUNCTION_BOX"], T0 + timedelta(minutes=1), note="wrong guess")
    assert sel.families_for_extraction() == ("JUNCTION_BOX",)
    sel.override("qa.chen", ["JUNCTION_BOX", "ALUMINUM_FRAME"], T0 + timedelta(minutes=5))
    assert sel.families == ("JUNCTION_BOX", "ALUMINUM_FRAME")
    assert [(e.action, e.actor) for e in sel.events] == [
        ("PROPOSED", "system"),
        ("OVERRIDDEN", "qa.lin"),
        ("OVERRIDDEN", "qa.chen"),
    ]


def test_selection_guards() -> None:
    empty = MaterialSelection.propose("D3", _guess(), REGISTERED, T0)
    with pytest.raises(SelectionError, match="nothing was detected"):
        empty.confirm("qa.lin", T0)
    sel = MaterialSelection.propose("D4", _guess("SOLAR_GLASS"), REGISTERED, T0)
    with pytest.raises(SelectionError, match="named user"):
        sel.confirm("system", T0)
    with pytest.raises(SelectionError, match="named user"):
        sel.confirm("", T0)
    with pytest.raises(SelectionError, match="time zone"):
        sel.confirm("qa.lin", datetime(2026, 12, 21, 9, 5))
    with pytest.raises(SelectionError, match="time order"):
        sel.confirm("qa.lin", T0 - timedelta(seconds=1))
    with pytest.raises(SelectionError, match="at least one"):
        sel.override("qa.lin", [], T0)
    with pytest.raises(SelectionError, match="time zone"):
        MaterialSelection.propose("D5", _guess("SOLAR_GLASS"), REGISTERED, datetime(2026, 1, 1))


def test_cli_material(corpora: tuple[Path, Path], tmp_path: Path) -> None:
    src, _ = corpora
    out = tmp_path / "m.json"
    assert main(["v3-material", "--corpus", str(src), "--json", str(out), "--workers", "2"]) == 0
    assert json.loads(out.read_text())["evidence_class"] == "SYNTHETIC"
    assert main(["v3-material", "--corpus", str(tmp_path)]) == 2
