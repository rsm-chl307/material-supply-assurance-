"""Challenge batches and pinned benchmark splits for SPEC corpus v3.1 (coverage audit)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from synthetic_data.spec_v3.build import CorpusError
from synthetic_data.spec_v3.challenge import build_challenge
from synthetic_data.spec_v3.layouts import HOLDOUT_LAYOUTS
from synthetic_data.spec_v3.splits import select_holdout, select_regression

CHALLENGES = ("PLACEHOLDER", "MISSING_ATTACHMENT", "UNIT_MISSING")


@pytest.fixture(scope="module")
def dev_batch(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("challenge") / "dev"
    return out, build_challenge(out, split="dev")


def _docs(out: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (out / "truth/documents.jsonl").open(encoding="utf-8")]


def test_dev_batch_volumes_and_provenance(dev_batch: tuple[Path, dict[str, Any]]) -> None:
    _, m = dev_batch
    assert m["batch_id"] == "V3C-dev-2001" and m["seed"] == 2001
    assert m["evidence_class"] == "SYNTHETIC" and m["status"] == "DRAFT_SYNTHETIC_NOT_APPROVED"
    assert m["documents"] == 30 and m["by_format"]["xlsx"] >= 8
    assert m["holdout_layout_documents"] == 0
    assert m["challenge_facts"]["PLACEHOLDER"] >= 20
    assert m["challenge_facts"]["MISSING_ATTACHMENT"] >= 20
    assert m["challenge_facts"]["UNIT_MISSING"] >= 20


def test_challenge_truth_semantics(dev_batch: tuple[Path, dict[str, Any]]) -> None:
    out, m = dev_batch
    for d in _docs(out):
        assert d["doc_id"].startswith("V3CD-") and d["batch_id"] == m["batch_id"]
        for f in d["facts"]:
            tags = set(f["nuisances"])
            if "PLACEHOLDER" in tags:
                assert f["status"] == "PLACEHOLDER" and f["text"]
                assert not {"lower", "upper", "nominal", "value"} & f.keys()
            if "MISSING_ATTACHMENT" in tags:
                assert f["status"] == "DELEGATED"
                assert f["delegated_to"] and not {"lower", "upper", "nominal", "value"} & f.keys()
            if "UNIT_MISSING" in tags:
                assert f["status"] == "STATED" and "unit_as_written" not in f
            assert len(tags & set(CHALLENGES)) <= 1  # one transform per fact


def test_xlsx_cells_carry_the_transformed_text(dev_batch: tuple[Path, dict[str, Any]]) -> None:
    out, _ = dev_batch
    checked = 0
    for d in _docs(out):
        if d["format"] != "xlsx":
            continue
        ws = openpyxl.load_workbook(out / d["file"]).active
        assert ws is not None
        for f in d["facts"]:
            tags = set(f["nuisances"]) & set(CHALLENGES)
            if not tags or not f.get("cells"):
                continue
            text = " ".join(
                str(c.value or "")
                for ref in f["cells"]
                for row in ws[ref.split("!")[1]]
                for c in (row if isinstance(row, tuple) else (row,))
            )
            if "PLACEHOLDER" in tags:
                assert f["text"] in text
            elif "MISSING_ATTACHMENT" in tags:
                assert f"see {f['delegated_to']}" in text
            checked += 1
    assert checked >= 5


def test_missing_attachment_is_really_missing(dev_batch: tuple[Path, dict[str, Any]]) -> None:
    out, _ = dev_batch
    for d in _docs(out):
        targets = {f["delegated_to"] for f in d["facts"] if "MISSING_ATTACHMENT" in f["nuisances"]}
        assert len(targets) <= 1  # one missing annex per document, never a real section


def test_batch_is_deterministic_and_refuses_existing(
    dev_batch: tuple[Path, dict[str, Any]], tmp_path: Path
) -> None:
    out, m = dev_batch
    again = build_challenge(tmp_path / "again", split="dev")
    assert again["files"] == m["files"]
    with pytest.raises(CorpusError):
        build_challenge(out, split="dev")
    with pytest.raises(CorpusError):
        build_challenge(tmp_path / "x", split="test")


def test_holdout_batch_uses_unseen_layouts(tmp_path: Path) -> None:
    m = build_challenge(tmp_path / "h", split="holdout")
    assert m["batch_id"] == "V3C-holdout-3001"
    assert m["holdout_layout_documents"] >= 12
    assert set(m["by_layout"]) - HOLDOUT_LAYOUTS == {"IQC-MATRIX"}


def _rec(doc_id: str, genre: str, layout: str, sha: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "doc_id": doc_id,
        "sha256": sha,
        "file": f"docs/{doc_id}.pdf",
        "genre": genre,
        "layout": layout,
        "family": kw.pop("family", "SOLAR_GLASS"),
        "tier": kw.pop("tier", "clean"),
        "format": kw.pop("format", "pdf"),
        "facts": kw.pop("facts", [{"status": "STATED"}]),
    }
    return base


def test_holdout_excludes_dev_identical_and_tops_up() -> None:
    holdout = [_rec(f"H{i}", "DRAWING_SHEET", "DWG-DIMS", f"h{i}") for i in range(15)]
    holdout += [_rec(f"K{i}", "SUPPLIER_CATALOGUE", "CAT-PAGES", f"k{i}") for i in range(15)]
    std = [_rec(f"S{i}", "DRAWING_SHEET", "DWG-TABLE", f"s{i}") for i in range(20)]
    std.append(_rec("SC", "SUPPLIER_CATALOGUE", "CAT-PAGES", "sc", facts=[{"status": "CONFLICT"}]))
    dev_shas = {"h0", "h1", "h2", "s0"}
    fixed, excluded = select_holdout(holdout, std, dev_shas)
    shas = {e["sha256"] for e in fixed}
    assert {e["sha256"] for e in excluded} == {"h0", "h1", "h2"}
    assert not shas & dev_shas
    assert sum(e["genre"] == "DRAWING_SHEET" for e in fixed) == 15
    assert any(e["stratum"] == "rare_conflict" and e["sha256"] == "sc" for e in fixed)
    assert fixed == select_holdout(holdout, std, dev_shas)[0]  # deterministic


def test_regression_covers_layouts_rare_states_and_challenges() -> None:
    dev = [
        _rec("D1", "SUPPLIER_DATASHEET", "DS-TABLE", "d1"),
        _rec("D2", "SUPPLIER_DATASHEET", "DS-TABLE", "d2", format="xlsx"),
        _rec("D3", "DRAWING_SHEET", "DWG-DIMS", "d3", facts=[{"status": "CONFLICT"}]),
        _rec("D4", "DRAWING_SHEET", "DWG-TABLE", "d4"),
    ]
    ch = [_rec(f"C{i}", "COA_OR_CERT", f"L{i % 3}", f"c{i}", family=f"F{i % 2}") for i in range(8)]
    reg = select_regression(dev, ch)
    ids = {e["doc_id"] for e in reg}
    assert {"D2", "D3", "D4"} <= ids  # rare / xlsx preferred, every layout covered
    assert sum(e["corpus"] == "challenge_dev" for e in reg) == 4  # two per family
