"""Synthetic SPEC / COA documents: rendered files, ground-truth files, manifest and CLI.

PDF text is checked with a small reader written here (zlib / ASCII85 / ToUnicode CMaps from the
standard library) instead of the reportlab code that wrote it, so "the truth text appears in
the document" is verified from the bytes. XLSX files are read back with openpyxl.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from synthetic_data.cli import main
from synthetic_data.documents import (
    PRESETS,
    DefectType,
    DocumentsInvalidError,
    build_document_set,
    write_documents,
)
from synthetic_data.documents import writer as writer_module
from synthetic_data.documents.render_pdf import RenderError

SMALL = PRESETS["small"]
PDF_TITLES = {"SPEC": "SPECIFICATION", "COA": "CERTIFICATE OF ANALYSIS"}


# ----------------------------------------------------------------------- tiny PDF text reader


def _objects(data: bytes) -> dict[int, tuple[bytes, bytes | None]]:
    """Walk the file object by object (stream lengths are honoured, so binary font data is
    never mistaken for an object header)."""
    out: dict[int, tuple[bytes, bytes | None]] = {}
    header = re.compile(rb"(\d+) 0 obj\s*")
    pos = 0
    while (m := header.search(data, pos)) is not None:
        start = m.end()
        end = data.index(b"endobj", start)
        body = data[start:end]
        s = body.find(b"stream")
        if s == -1 or b"/Length" not in body[:s]:
            out[int(m.group(1))] = (body, None)
            pos = end + len(b"endobj")
            continue
        head = body[:s]
        length_match = re.search(rb"/Length (\d+)", head)
        assert length_match is not None
        raw_start = start + s + len(b"stream")
        raw_start += 2 if data[raw_start : raw_start + 2] == b"\r\n" else 1
        raw = data[raw_start : raw_start + int(length_match.group(1))]
        pos = data.index(b"endobj", raw_start + len(raw)) + len(b"endobj")
        if b"/ASCII85Decode" in head:
            raw = base64.a85decode(raw.strip().removesuffix(b"~>"))
        if b"/FlateDecode" in head:
            raw = zlib.decompress(raw)
        out[int(m.group(1))] = (head, raw)
    return out


def _ref(head: bytes, key: bytes) -> int:
    m = re.search(rb"/" + key + rb" (\d+) 0 R", head)
    assert m is not None, key
    return int(m.group(1))


def _cmap(stream: bytes) -> dict[int, str]:
    out: dict[int, str] = {}
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", stream, re.S):
        for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            out[int(src, 16)] = bytes.fromhex(dst.decode()).decode("utf-16-be")
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", stream, re.S):
        for lo, hi, dst in re.findall(
            rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block
        ):
            base = int(dst, 16)
            for code in range(int(lo, 16), int(hi, 16) + 1):
                out[code] = chr(base + code - int(lo, 16))
    return out


_ESC = {b"n": 10, b"r": 13, b"t": 9, b"b": 8, b"f": 12, b"(": 40, b")": 41, b"\\": 92}


def _literal(content: bytes, i: int) -> tuple[bytes, int]:
    """Read a PDF literal string starting after '(' at index i."""
    out = bytearray()
    depth = 1
    while True:
        c = content[i : i + 1]
        if c == b"\\":
            nxt = content[i + 1 : i + 2]
            if nxt in _ESC:
                out.append(_ESC[nxt])
                i += 2
            else:
                octal = re.match(rb"[0-7]{1,3}", content[i + 1 : i + 4])
                assert octal is not None
                out.append(int(octal.group(0), 8))
                i += 1 + len(octal.group(0))
            continue
        if c == b"(":
            depth += 1
        elif c == b")":
            depth -= 1
            if depth == 0:
                return bytes(out), i + 1
        out += c
        i += 1


def pdf_pages(path: Path) -> list[list[str]]:
    """Text runs per page, decoded through each font's ToUnicode map."""
    data = path.read_bytes()
    objs = _objects(data)
    pages_obj = next(h for h, _ in objs.values() if b"/Type /Pages" in h)
    kids = [int(k) for k in re.findall(rb"(\d+) 0 R", pages_obj.split(b"/Kids")[1].split(b"]")[0])]
    pages: list[list[str]] = []
    for kid in kids:
        head, _ = objs[kid]
        fonts_head, _ = objs[_ref(head, b"Font")]
        fonts: dict[bytes, dict[int, str] | None] = {}
        for name, num in re.findall(rb"/(\S+) (\d+) 0 R", fonts_head):
            fhead, _ = objs[int(num)]
            fonts[name] = (
                _cmap(objs[_ref(fhead, b"ToUnicode")][1] or b"")
                if (b"/ToUnicode" in fhead)
                else None
            )
        content = objs[_ref(head, b"Contents")][1]
        assert content is not None
        runs: list[str] = []
        current: dict[int, str] | None = None
        i = 0
        while i < len(content):
            if content[i : i + 1] == b"/":
                m = re.match(rb"/(\S+) [\d.]+ Tf", content[i:])
                if m:
                    current = fonts[m.group(1)]
                    i += m.end()
                    continue
            if content[i : i + 1] == b"(":
                raw, i = _literal(content, i + 1)
                if current is None:
                    runs.append(raw.decode("cp1252"))
                else:
                    runs.append("".join(current[b] for b in raw))
                continue
            i += 1
        pages.append(runs)
    return pages


# ----------------------------------------------------------------------- fixtures


def load(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
    }


@pytest.fixture(scope="module")
def out(tmp_path_factory: pytest.TempPathFactory) -> Path:
    target = tmp_path_factory.mktemp("docs") / "small"
    write_documents(build_document_set(SMALL), target)
    return target


@pytest.fixture(scope="module")
def truth(out: Path) -> dict[str, list[dict[str, Any]]]:
    return {p.stem: load(p) for p in sorted((out / "truth").glob("*.jsonl"))}


# ----------------------------------------------------------------------- determinism


def test_same_seed_byte_identical_in_process(tmp_path: Path, out: Path) -> None:
    write_documents(build_document_set(SMALL), tmp_path / "again")
    assert tree_bytes(tmp_path / "again") == tree_bytes(out)


def test_same_seed_byte_identical_across_processes(tmp_path: Path, out: Path) -> None:
    env = {**os.environ, "PYTHONHASHSEED": "12345", "TZ": "Pacific/Auckland"}
    cmd = [sys.executable, "-m", "synthetic_data", "documents", "--preset", "small"]
    cmd += ["--seed", str(SMALL.seed), "--out", str(tmp_path / "proc")]
    subprocess.run(cmd, check=True, env=env, capture_output=True)
    assert tree_bytes(tmp_path / "proc") == tree_bytes(out)


def test_different_seed_changes_documents(tmp_path: Path, out: Path) -> None:
    cfg = SMALL.model_copy(update={"seed": SMALL.seed + 1})
    write_documents(build_document_set(cfg), tmp_path / "other")
    a, b = tree_bytes(tmp_path / "other"), tree_bytes(out)
    assert len(a) == len(b) and a["truth/coa_rows.jsonl"] != b["truth/coa_rows.jsonl"]


# ----------------------------------------------------------------------- layout and manifest


def test_layout_and_manifest(out: Path, truth: dict[str, list[dict[str, Any]]]) -> None:
    assert set(truth) == {
        "documents",
        "spec_versions",
        "spec_requirements",
        "spec_rows",
        "coa_rows",
        "defects",
        "expected_outcomes",
        "expected_verdicts",
    }
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["data_origin"] == "SYNTHETIC" and "not any supplier" in manifest["disclaimer"]
    assert manifest["seed"] == SMALL.seed and manifest["config_sha256"] == SMALL.sha256()
    assert manifest["generator_version"] and manifest["libraries"]["reportlab"]
    assert manifest["assumptions"]["basis"] == "ASSUMPTION"
    assert len(manifest["assumptions"]["grades"]) == 10
    assert manifest["counts"]["defects"] == {d.value: 5 for d in DefectType}
    assert set(manifest["defect_rates_per_coa"]) == {d.value for d in DefectType}
    docs = manifest["counts"]["documents"]
    assert docs["COA"]["pdf"] > 0 and docs["COA"]["xlsx"] > 0
    assert docs["SPEC"]["pdf"] > 0 and docs["SPEC"]["xlsx"] > 0
    assert manifest["counts"]["multipage_pdfs"] >= SMALL.multipage_pdf_count
    for rel, meta in manifest["files"].items():
        data = (out / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
        if rel.endswith(".jsonl"):
            assert data.count(b"\n") == meta["records"]
    on_disk = {str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()}
    assert on_disk == set(manifest["files"]) | {"manifest.json"}
    for d in truth["documents"]:
        assert d["path"] == f"documents/{d['doc_type'].lower()}/{d['document_id']}.{d['format']}"
        assert (out / d["path"]).is_file() and d["data_origin"] == "SYNTHETIC"
    for rec in truth["spec_requirements"]:
        assert rec["status"] == "APPROVED"
        assert rec["provenance"]["data_origin"] == "SYNTHETIC"


def test_truth_files_are_consistent(truth: dict[str, list[dict[str, Any]]]) -> None:
    docs = {d["document_id"]: d for d in truth["documents"]}
    rows_per_doc = Counter(r["document_id"] for r in truth["coa_rows"])
    for doc_id, d in docs.items():
        if d["doc_type"] == "COA":
            assert rows_per_doc[doc_id] == d["table_rows"]
            assert d["supplier_id"] and d["lot_id"]
    coa_ids = {k for k, d in docs.items() if d["doc_type"] == "COA"}
    assert {v["document_id"] for v in truth["expected_verdicts"]} == coa_ids
    params_by_doc: dict[str, set[str]] = {}
    for r in truth["coa_rows"]:
        params_by_doc.setdefault(r["document_id"], set()).add(r["parameter"])
    for defect in truth["defects"]:
        assert defect["document_id"] in coa_ids
        present = defect["parameter"] in params_by_doc.get(defect["document_id"], set())
        assert present is (defect["defect_type"] != "MISSING_PARAMETER")


# ----------------------------------------------------------------------- documents vs truth


def test_xlsx_cells_match_truth(out: Path, truth: dict[str, list[dict[str, Any]]]) -> None:
    rows: dict[str, list[dict[str, Any]]] = {}
    for r in truth["coa_rows"] + truth["spec_rows"]:
        rows.setdefault(r["document_id"], []).append(r)
    checked = 0
    for d in truth["documents"]:
        if d["format"] != "xlsx":
            continue
        wb = openpyxl.load_workbook(out / d["path"])
        assert wb.sheetnames == [d["doc_type"]] and d["sheet"] == d["doc_type"]
        ws = wb[d["doc_type"]]
        keys: dict[Any, Any] = {}
        for i in range(1, ws.max_row + 1):  # header block: key/value rows up to the blank row
            if ws.cell(row=i, column=1).value is None:
                break
            keys[ws.cell(row=i, column=1).value] = ws.cell(row=i, column=2).value
        assert keys["Document No."] == d["document_id"]
        assert {keys.get("Material Code"), keys.get("Material")} - {None} == {d["material_id"]}
        assert keys["Specification"] == f"{d['spec_id']} v{d['spec_version']}"
        if d["doc_type"] == "COA":
            assert {keys.get("Supplier ID"), keys.get("Supplier")} - {None} == {d["supplier_id"]}
            assert keys["Lot No."] == d["lot_id"]
        for r in rows[d["document_id"]]:
            text = r["result_text"] if d["doc_type"] == "COA" else r["requirement_text"]
            cell = ws[r["cell"]]
            assert (cell.value or "") == text and r["sheet"] == d["doc_type"]
            line = [c.value for c in ws[cell.row] if c.value is not None]
            assert r["label_used"] in line
            if r["unit_text"] is not None:
                assert r["unit_text"] in line
            assert " ".join(str(v) for v in line) == r["row_text"]
            header = [c.value for c in ws[cell.row - 1 - r["row_index"]] if c.value is not None]
            assert tuple(header) == tuple(d["column_headers"])
            checked += 1
    assert checked > 100


def test_pdf_text_matches_truth(out: Path, truth: dict[str, list[dict[str, Any]]]) -> None:
    rows: dict[str, list[dict[str, Any]]] = {}
    for r in truth["coa_rows"] + truth["spec_rows"]:
        rows.setdefault(r["document_id"], []).append(r)
    checked = multipage = 0
    for d in truth["documents"]:
        if d["format"] != "pdf":
            continue
        pages = pdf_pages(out / d["path"])
        assert len(pages) == d["pages"]
        multipage += len(pages) > 1
        for runs in pages:
            assert PDF_TITLES[d["doc_type"]] in runs
            for header in d["column_headers"]:  # header row repeated on every page
                assert header in runs
        assert f"Document No.: {d['document_id']}" in pages[0]
        assert f"Specification: {d['spec_id']} v{d['spec_version']}" in pages[0]
        if d["doc_type"] == "COA":
            ids = {f"{k}: {d['supplier_id']}" for k in ("Supplier ID", "Supplier")}
            assert ids & set(pages[0])
            assert not any(
                run.startswith(("Supplier:", "Supplier ID:")) and run not in ids for run in pages[0]
            )
            assert f"Lot No.: {d['lot_id']}" in pages[0]
        for r in rows[d["document_id"]]:
            runs = pages[r["page"] - 1]
            text = r["result_text"] if d["doc_type"] == "COA" else r["requirement_text"]
            if text:
                assert text in runs, (d["document_id"], text)
            assert r["label_used"] in runs
            if r["unit_text"] is not None:
                assert r["unit_text"] in runs
            checked += 1
    assert checked > 100 and multipage >= SMALL.multipage_pdf_count


def test_pdf_reader_sees_special_characters(
    out: Path, truth: dict[str, list[dict[str, Any]]]
) -> None:
    pdf_ids = {d["document_id"] for d in truth["documents"] if d["format"] == "pdf"}
    special = [
        r
        for r in truth["spec_rows"] + truth["coa_rows"]
        if r["document_id"] in pdf_ids and any(ch in r["row_text"] for ch in "≥≤±µΩ°")
    ]
    assert special  # >=, <=, +-, micro, ohm or degree signs are present and were matched above


# ----------------------------------------------------------------------- writer / CLI safety


def test_cli_refuses_overwrite_without_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "docs"
    args = ["documents", "--preset", "small", "--seed", "7", "--out", str(target)]
    assert main(args) == 0
    before = tree_bytes(target)
    assert main(args) == 1
    assert "exists" in capsys.readouterr().err
    assert tree_bytes(target) == before
    assert main([*args, "--overwrite"]) == 0
    assert tree_bytes(target) == before


def test_refuses_foreign_directory(tmp_path: Path) -> None:
    target = tmp_path / "mine"
    target.mkdir()
    (target / "notes.txt").write_text("user data")
    ds = build_document_set(SMALL)
    with pytest.raises(FileExistsError):
        write_documents(ds, target)
    with pytest.raises(FileExistsError, match="not created by"):
        write_documents(ds, target, overwrite=True)
    assert (target / "notes.txt").read_text() == "user data"


def test_invalid_set_is_never_written(tmp_path: Path) -> None:
    ds = build_document_set(SMALL)
    ds.defects.pop()
    with pytest.raises(DocumentsInvalidError):
        write_documents(ds, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_render_failure_leaves_no_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: object) -> bytes:
        raise RenderError("simulated")

    monkeypatch.setattr(writer_module, "render", boom)
    with pytest.raises(DocumentsInvalidError, match="simulated"):
        write_documents(build_document_set(SMALL), tmp_path / "x")
    assert list(tmp_path.iterdir()) == []


def test_cli_rejects_invalid_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg = tmp_path / "bad.toml"
    cfg.write_text('preset = "small"\nmax_defects_per_coa = 0\n', encoding="utf-8")
    assert main(["documents", "--config", str(cfg), "--out", str(tmp_path / "o")]) == 2
    assert "refused" in capsys.readouterr().err
    cfg.write_text('preset = "small"\n[defect_counts]\nCENSORED_WITHIN = 60\n', encoding="utf-8")
    assert main(["documents", "--config", str(cfg), "--out", str(tmp_path / "o")]) == 2
    assert not (tmp_path / "o").exists()


def test_cli_config_overrides_preset(tmp_path: Path) -> None:
    cfg = tmp_path / "c.toml"
    cfg.write_text(
        'preset = "small"\ncoas_per_material = 10\nmin_clean_coas = 0\n[defect_counts]\n'
        "ALT_UNIT = 7\n",
        encoding="utf-8",
    )
    assert main(["documents", "--config", str(cfg), "--out", str(tmp_path / "o")]) == 0
    manifest = json.loads((tmp_path / "o" / "manifest.json").read_text("utf-8"))
    assert manifest["counts"]["defects"]["ALT_UNIT"] == 7
    assert manifest["counts"]["defects"]["EMPTY_RESULT"] == 5
    assert sum(manifest["counts"]["documents"]["COA"].values()) == 50
