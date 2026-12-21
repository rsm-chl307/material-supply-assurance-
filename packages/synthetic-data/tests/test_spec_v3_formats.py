"""SPEC corpus v3 Word / CSV format twins (CA-061). SYNTHETIC only."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
from typing import Any

import docx
import pytest

from synthetic_data.cli import main
from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.formats import FormatsError, build_format_twins, targets

GENRES = ("SUPPLIER_DATASHEET", "COA_OR_CERT", "BUYER_PURCHASE_SPEC", "BUYER_IQC_STANDARD")


@pytest.fixture(scope="module")
def twins(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, dict[str, Any]]:
    root = tmp_path_factory.mktemp("formats")
    src = root / "src"
    build_corpus(src, seed=3, genres=GENRES)
    out = root / "twins"
    return src, out, build_format_twins(src, out)


def _records(root: Path) -> list[dict[str, Any]]:
    lines = (root / "truth/documents.jsonl").read_text("utf-8").splitlines()
    return [json.loads(x) for x in lines]


def _texts(root: Path, rec: dict[str, Any]) -> dict[str, str]:
    path = root / rec["file"]
    if rec["format"] == "csv":
        text = path.read_bytes().decode(rec["encoding"])
        return {f"R{i}": " ".join(r) for i, r in enumerate(csv.reader(io.StringIO(text)), 1)}
    d = docx.Document(str(path))
    out = {f"P{i}": p.text for i, p in enumerate(d.paragraphs, 1)}
    for t, table in enumerate(d.tables, 1):
        for r, row in enumerate(table.rows, 1):
            out[f"T{t}.R{r}"] = " ".join(dict.fromkeys(c.text for c in row.cells))
    return out


def test_targets_selection() -> None:
    assert targets({"format": "pdf", "genre": "SUPPLIER_DATASHEET"}) == ["docx", "csv"]
    assert targets({"format": "pdf", "genre": "BUYER_PURCHASE_SPEC"}) == ["docx"]
    assert targets({"format": "pdf", "genre": "DRAWING_SHEET"}) == []
    assert targets({"format": "xlsx", "genre": "BUYER_IQC_STANDARD"}) == ["csv"]


def test_manifest_and_hashes(twins: tuple[Path, Path, dict[str, Any]]) -> None:
    src, out, manifest = twins
    assert manifest["evidence_class"] == "SYNTHETIC"
    assert manifest["documents"] == sum(manifest["by_format"].values())
    assert set(manifest["by_format"]) == {"docx", "csv"}
    for rel, sha in manifest["files"].items():
        assert hashlib.sha256((out / rel).read_bytes()).hexdigest() == sha
    src_recs = {r["doc_id"]: r for r in _records(src)}
    for rec in _records(out):
        assert rec["twin_of"] in src_recs
        assert rec["source_sha256"] == src_recs[rec["twin_of"]]["sha256"]
        assert rec["families"] == src_recs[rec["twin_of"]]["families"]


def test_twins_keep_facts_and_locate_them(twins: tuple[Path, Path, dict[str, Any]]) -> None:
    src, out, _ = twins
    src_recs = {r["doc_id"]: r for r in _records(src)}
    for rec in _records(out):
        base = {f["ctq_id"]: f for f in src_recs[rec["twin_of"]]["facts"]}
        texts = _texts(out, rec)
        for f in rec["facts"]:
            same = {k: v for k, v in base[f["ctq_id"]].items() if k not in ("pages", "cells")}
            mine = {k: v for k, v in f.items() if k not in ("pages", "cells", "fact_id")}
            same.pop("fact_id")
            assert mine.keys() >= {"status", "ctq_id"}
            assert mine["status"] == same["status"]
            assert mine.get("upper") == same.get("upper")
            if f["status"] != "NOT_STATED":
                assert f["cells"], (rec["doc_id"], f["ctq_id"])
                assert all(ref in texts for ref in f["cells"]), (rec["doc_id"], f["cells"])
            for loc in f.get("references", []):
                assert all(ref in texts for ref in loc.get("cells", []))


def test_csv_encodings_follow_tier(twins: tuple[Path, Path, dict[str, Any]]) -> None:
    _, out, manifest = twins
    for rec in _records(out):
        if rec["format"] != "csv":
            continue
        raw = (out / rec["file"]).read_bytes()
        raw.decode(rec["encoding"])
        if rec["encoding"] == "utf-8-sig":
            assert raw.startswith(b"\xef\xbb\xbf")
        if rec["tier"] == "clean":
            assert rec["encoding"] == "utf-8"
    assert sum(manifest["csv_encodings"].values()) == manifest["by_format"]["csv"]


def test_docx_uses_heading_styles(twins: tuple[Path, Path, dict[str, Any]]) -> None:
    _, out, _ = twins
    rec = next(r for r in _records(out) if r["format"] == "docx")
    d = docx.Document(str(out / rec["file"]))
    styles = {p.style.name for p in d.paragraphs if p.style is not None and p.text}
    assert any(s.startswith("Heading") for s in styles)
    assert d.core_properties.author.endswith("(SYNTHETIC)")


def test_deterministic(twins: tuple[Path, Path, dict[str, Any]], tmp_path: Path) -> None:
    src, _, manifest = twins
    again = build_format_twins(src, tmp_path / "again")
    assert again["files"] == manifest["files"]


def test_refuses_existing_out_and_changed_source(
    twins: tuple[Path, Path, dict[str, Any]], tmp_path: Path
) -> None:
    src, out, _ = twins
    with pytest.raises(FormatsError, match="already exists"):
        build_format_twins(src, out)
    copy = tmp_path / "copy"
    copy.mkdir()
    for p in src.rglob("*"):
        if p.is_file():
            (copy / p.relative_to(src)).parent.mkdir(parents=True, exist_ok=True)
            (copy / p.relative_to(src)).write_bytes(p.read_bytes())
    victim = next(p for p in (copy / "docs").rglob("*.pdf"))
    victim.write_bytes(victim.read_bytes() + b"%")
    with pytest.raises(FormatsError, match="changed since generation"):
        build_format_twins(copy, tmp_path / "x")
    assert not (tmp_path / "x").exists()


def test_cli(twins: tuple[Path, Path, dict[str, Any]], tmp_path: Path) -> None:
    src, out, _ = twins
    assert main(["corpus-v3-formats", "--source", str(src), "--out", str(out)]) == 2
    assert main(["corpus-v3-formats", "--source", str(src), "--out", str(tmp_path / "c")]) == 0
