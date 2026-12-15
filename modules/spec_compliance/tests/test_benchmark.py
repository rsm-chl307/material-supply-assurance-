"""End-to-end Synthetic Benchmark: generator -> parser -> rule engine (HANDOFF T1)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

from domain_contracts.spec import ComplianceOutcome
from spec_compliance.benchmark import BenchmarkInputError, run_benchmark, to_json, verdict_outcome
from spec_compliance.cli import main
from synthetic_data.documents import PRESETS, build_document_set, write_documents


@pytest.fixture(scope="session")
def doc_set(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("docs") / "small"
    write_documents(build_document_set(PRESETS["small"]), out, overwrite=False)
    return out


def test_truth_spec_mode_matches_ground_truth_exactly(doc_set: Path) -> None:
    m = to_json(run_benchmark(doc_set))
    mode = m["modes"]["truth_spec"]
    assert m["parse_errors"] == []
    assert m["unmapped_labels"] == {}
    total = sum(t["total"] for t in mode["checks"].values())
    assert total > 0
    assert sum(t["reason_match"] for t in mode["checks"].values()) == total
    assert mode["verdict_match"] == mode["verdict_total"]


def test_no_false_pass_in_any_mode(doc_set: Path) -> None:
    m = to_json(run_benchmark(doc_set))
    for mode in m["modes"].values():
        assert mode["verdict_false_pass"] == 0
        assert all(t["false_pass"] == 0 for t in mode["checks"].values())


def test_every_defect_type_is_exercised(doc_set: Path) -> None:
    checks = to_json(run_benchmark(doc_set))["modes"]["truth_spec"]["checks"]
    assert len([k for k in checks if k != "(clean)"]) == 16


def test_verdict_cap_for_incomplete_spec() -> None:
    def ev(o: ComplianceOutcome) -> SimpleNamespace:
        return SimpleNamespace(verdict=SimpleNamespace(outcome=o))

    assert verdict_outcome(ev(ComplianceOutcome.PASS), True) == "NEEDS_REVIEW"
    assert verdict_outcome(ev(ComplianceOutcome.PASS), False) == "PASS"
    assert verdict_outcome(ev(ComplianceOutcome.FAIL), True) == "FAIL"


def test_unmapped_spec_label_never_yields_pass(doc_set: Path, tmp_path: Path) -> None:
    """A SPEC row the parser cannot map drops a requirement; the cap must prevent PASS."""
    import shutil

    work = tmp_path / "set"
    shutil.copytree(doc_set, work)
    docs = [json.loads(x) for x in (work / "truth/documents.jsonl").read_text().splitlines()]
    spec = next(d for d in docs if d["doc_type"] == "SPEC" and d["format"] == "xlsx")
    # Make sure this SPEC document is the one used for its spec id (drop other formats).
    keep = [
        d for d in docs if not (d["doc_type"] == "SPEC" and d["spec_id"] == spec["spec_id"])
    ] + [spec]
    (work / "truth/documents.jsonl").write_text("".join(json.dumps(d) + "\n" for d in keep))
    wb = openpyxl.load_workbook(work / spec["path"])
    ws = wb.active
    assert ws is not None
    rows = [json.loads(x) for x in (work / "truth/spec_rows.jsonl").read_text().splitlines()]
    row = next(r for r in rows if r["document_id"] == spec["document_id"])
    for r in ws.iter_rows():
        for c in r:
            if c.value == row["label_used"]:
                c.value = "Zorbulence index"
    wb.save(work / spec["path"])

    res = run_benchmark(work)
    m = to_json(res)
    assert "Zorbulence index" in m["unmapped_labels"]
    assert m["modes"]["parsed_spec"]["verdict_false_pass"] == 0
    assert m["modes"]["parsed_spec"]["capped_incomplete_spec"] > 0


def test_cli_writes_report_and_json(doc_set: Path, tmp_path: Path) -> None:
    rep, js = tmp_path / "r.md", tmp_path / "m.json"
    rc = main(["benchmark", "--dataset", str(doc_set), "--report", str(rep), "--json", str(js)])
    assert rc == 0
    text = rep.read_text()
    assert "Dataset type: SYNTHETIC" in text and "false PASS" in text
    assert json.loads(js.read_text())["data_origin"] == "SYNTHETIC"


def test_missing_truth_is_refused(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{}")
    with pytest.raises(BenchmarkInputError):
        run_benchmark(tmp_path)
    rc = main(["benchmark", "--dataset", str(tmp_path), "--report", str(tmp_path / "r.md")])
    assert rc == 3
