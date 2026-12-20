"""SPEC corpus v3 Phase C (scan variants). Skipped unless the optional `scan` extra and the
tesseract-ocr system package are installed (CI installs neither)."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("augraphy")
pytest.importorskip("pytesseract")
pytest.importorskip("pypdfium2")
if shutil.which("tesseract") is None:  # pragma: no cover - environment dependent
    pytest.skip("tesseract-ocr not installed", allow_module_level=True)

import pypdfium2 as pdfium

from synthetic_data.cli import main
from synthetic_data.spec_v3 import scan
from synthetic_data.spec_v3.build import build_corpus


@pytest.fixture(scope="module")
def scanned(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, dict[str, Any]]:
    root = tmp_path_factory.mktemp("scan")
    src = root / "src"
    build_corpus(src, seed=1, preset="small")
    original = scan._select

    def few(docs: list[dict[str, Any]], seed: int) -> list[tuple[dict[str, Any], scan.Profile]]:
        keep = {"SUPPLIER_DATASHEET", "DRAWING_SHEET"}
        picked = [x for x in original(docs, seed) if x[0]["genre"] in keep]
        light = [x for x in picked if x[1].name == "light"][:1]
        heavy = [x for x in picked if x[1].name == "heavy"][:2]
        return heavy + light

    scan._select = few
    try:
        out = root / "scan"
        manifest = scan.build_scan_corpus(src, out, seed=1)
    finally:
        scan._select = original
    return src, out, manifest


def _docs(out: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (out / "truth/documents.jsonl").read_text("utf-8").splitlines()]


def test_selection_rule_covers_hard_and_some_realistic(tmp_path: Path) -> None:
    src = tmp_path / "s"
    build_corpus(src, seed=1, preset="small")
    docs = _docs(src)
    sel = scan._select(docs, 1)
    hard = [d for d in docs if d["tier"] == "hard" and d["format"] == "pdf"]
    assert {d["doc_id"] for d, p in sel if p.name == "heavy"} == {d["doc_id"] for d in hard}
    realistic = [d for d in docs if d["tier"] == "realistic" and d["format"] == "pdf"]
    light = [d for d, p in sel if p.name == "light"]
    assert len(light) == round(0.2 * len(realistic))


def test_two_variants_per_source_with_same_facts(
    scanned: tuple[Path, Path, dict[str, Any]],
) -> None:
    src, out, manifest = scanned
    assert manifest["documents"] == 2 * manifest["source_documents"] == 6
    source = {d["doc_id"]: d for d in _docs(src)}
    for d in _docs(out):
        s = source[d["source_doc_id"]]
        assert d["sha256"] != s["sha256"]
        assert [f["ctq_id"] for f in d["facts"]] == [f["ctq_id"] for f in s["facts"]]
        assert "SCAN_DEGRADATION" in d["nuisances"]
        assert hashlib.sha256((out / d["file"]).read_bytes()).hexdigest() == d["sha256"]


def test_image_only_has_no_text_and_ocr_layer_has_text(
    scanned: tuple[Path, Path, dict[str, Any]],
) -> None:
    _, out, _ = scanned
    for d in _docs(out):
        pdf = pdfium.PdfDocument(str(out / d["file"]))
        text = "".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf)))
        pdf.close()
        if d["text_layer"] == "NONE":
            assert text.strip() == "" and "NO_TEXT_LAYER" in d["nuisances"]
        else:
            assert len(text) > 50 and "OCR_TEXT_LAYER" in d["nuisances"]
            assert all(0 <= s <= 1 for s in d["ocr_page_similarity"])
            stated = [f for f in d["facts"] if f["status"] not in ("NOT_STATED", "PLACEHOLDER")]
            assert stated and all("ocr_value_intact" in f for f in stated)


def test_manifest_records_tools_and_rates(scanned: tuple[Path, Path, dict[str, Any]]) -> None:
    _, _, m = scanned
    assert m["evidence_class"] == "SYNTHETIC" and m["tools"]["tesseract"].startswith("5")
    assert set(m["ocr_value_intact_rate"]) <= {"heavy", "light"}
    assert 0 < m["ocr_value_intact_rate"]["heavy"] <= 1


def test_degradation_is_deterministic(scanned: tuple[Path, Path, dict[str, Any]]) -> None:
    src, _, _ = scanned
    d = next(x for x in _docs(src) if x["genre"] == "SUPPLIER_DATASHEET")
    pdf = pdfium.PdfDocument(str(src / d["file"]))
    raw = pdf[0].render(scale=150 / 72, grayscale=True).to_pil().convert("L")
    pdf.close()
    a = scan.degrade(raw, scan.PROFILES["heavy"], 11).tobytes()
    b = scan.degrade(raw, scan.PROFILES["heavy"], 11).tobytes()
    c = scan.degrade(raw, scan.PROFILES["heavy"], 12).tobytes()
    assert a == b and a != c


def test_degrade_leaves_no_cache_in_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    monkeypatch.chdir(tmp_path)
    scan.degrade(Image.new("L", (200, 200), 255), scan.PROFILES["light"], 3)
    assert not (tmp_path / "augraphy_cache").exists()
    assert Path.cwd() == tmp_path


def test_value_intact_tokens() -> None:
    fact = {"status": "STATED", "lower": "91.5", "unit": "%", "nuisances": []}
    assert scan.value_intact(fact, "Transmittance >= 91,5 %")
    assert not scan.value_intact(fact, "Transmittance >= 9l.5 %")
    rot = {"status": "STATED", "nominal": "2382", "unit": "mm", "nuisances": ["ROTATED_TEXT"]}
    assert scan.value_intact(rot, "0.1±2832")
    dele = {"status": "DELEGATED", "delegated_to": "SYN-DWG-GL-01"}
    assert scan.value_intact(dele, "as per drawing SYN-DWG-GL-01")


def test_refusals(tmp_path: Path, scanned: tuple[Path, Path, dict[str, Any]]) -> None:
    src, out, _ = scanned
    with pytest.raises(scan.ScanError, match="exists"):
        scan.build_scan_corpus(src, out)
    with pytest.raises(scan.ScanError, match="manifest"):
        scan.build_scan_corpus(tmp_path, tmp_path / "x")
    assert main(["corpus-v3-scan", "--source", str(tmp_path), "--out", str(tmp_path / "y")]) == 2
