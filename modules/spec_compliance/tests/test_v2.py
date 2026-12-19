"""SPEC v2 readers, interpreter, evaluator and linked-COA benchmark (all SYNTHETIC)."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from domain_contracts.spec import ComplianceOutcome as OC
from domain_contracts.spec import MeasureUnit, SpecRequirement, ValueKind
from spec_compliance.cli import main
from spec_compliance.v2.benchmark import (
    V2BenchmarkInputError,
    _approve,
    false_pass_total,
    run_v2_benchmark,
    to_json,
)
from spec_compliance.v2.evaluate import evaluate_coa
from spec_compliance.v2.interpret import interpret
from spec_compliance.v2.model import CoaRow, CoaV2, ControlRow, GateReason, Kind, Locator, SpecV2
from spec_compliance.v2.readers import V2ReadError, read_coa_v2, read_spec_v2
from synthetic_data.enterprise_coa_v2 import build_coa_benchmark

AT = datetime(2026, 3, 1, 12, tzinfo=UTC)


@pytest.fixture(scope="session")
def v2_set(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("v2") / "set"
    build_coa_benchmark(out, seed=1)
    return out


@pytest.fixture(scope="session")
def metrics(v2_set: Path) -> dict[str, Any]:
    return to_json(run_v2_benchmark(v2_set))


def _row(
    requirement: str, criticality: str = "CRITICAL", evidence: str = "Lot report"
) -> ControlRow:
    return ControlRow(
        clause="4.99",
        section="Test",
        characteristic="Test characteristic",
        requirement=requirement,
        applicability="All",
        method="SYN-TM-X-01 Rev A",
        condition="23 C",
        sampling="n=5",
        evidence=evidence,
        criticality=criticality,
        locator=Locator("t.xlsx", cell="D9"),
    )


# ------------------------------------------------------------------ interpreter


@pytest.mark.parametrize(
    ("text", "kind", "value_kind", "unit"),
    [
        ("2.00 +/- 0.20 mm", Kind.NUMERIC, ValueKind.NOMINAL_TOL, MeasureUnit.MILLIMETER),
        (">= 40 N/cm", Kind.NUMERIC, ValueKind.MIN, MeasureUnit.NEWTON_PER_CM),
        ("45.0 +/- 0.3 degrees", Kind.NUMERIC, ValueKind.NOMINAL_TOL, MeasureUnit.DEGREE),
        ("Synthetic bin 25.0-25.2%", Kind.NUMERIC, ValueKind.RANGE, MeasureUnit.PERCENT),
        (
            ">= 1.5 mm at drawing control points",
            Kind.NUMERIC,
            ValueKind.MIN,
            MeasureUnit.MILLIMETER,
        ),
        ("Synthetic 6063-T5", Kind.CATEGORICAL, ValueKind.CATEGORICAL, None),
        ("4.0 mm2 nominal", Kind.ATTESTATION, None, None),
        ("No delamination, bubbles or cracks", Kind.ATTESTATION, None, None),
    ],
)
def test_interpreter_shapes(
    text: str, kind: Kind, value_kind: ValueKind | None, unit: MeasureUnit | None
) -> None:
    (req,) = interpret(_row(text), "X")
    assert (req.kind, req.value_kind, req.unit) == (kind, value_kind, unit)


def test_interpreter_dual_tolerance_and_deviation() -> None:
    a, b = interpret(_row("182.2 +/- 0.2 mm x 210.0 +/- 0.2 mm"), "CELL")
    assert (a.key, a.nominal, b.key, b.nominal) == (
        "4.99a",
        Decimal("182.2"),
        "4.99b",
        Decimal("210.0"),
    )
    (dev,) = interpret(_row("See controlled drawing; +/- 0.5 mm"), "FRAME")
    assert dev.drawing_relative and (dev.lower, dev.upper) == (Decimal("-0.5"), Decimal("0.5"))
    assert dev.requires_drawing


def test_interpreter_hold_and_informational_are_never_judged() -> None:
    (hold,) = interpret(_row("Per approved visual atlas; no chips"), "CELL")
    assert hold.kind is Kind.HOLD and hold.hold_reason == "approved visual atlas"
    (info,) = interpret(_row(">= 91.0%", criticality="INFORMATIONAL"), "X")
    assert info.kind is Kind.INFORMATIONAL


def test_interpreter_unknown_unit_fails_safe_to_hold() -> None:
    (req,) = interpret(_row(">= 3 furlongs"), "X")
    assert req.kind is Kind.HOLD and req.hold_reason is not None
    assert req.hold_reason.startswith("unparsed requirement")


# ------------------------------------------------------------------ readers


def test_spec_readers_agree_across_formats(v2_set: Path) -> None:
    for code in ("GL-FRONT", "FRAME", "CELL"):
        x = read_spec_v2(v2_set / "specs" / f"SYN-SPEC2-{code}.xlsx")
        p = read_spec_v2(v2_set / "specs" / f"SYN-SPEC2-{code}.pdf")
        assert x.requirements == p.requirements, code  # locators live on ControlRow only
        assert (x.document_id, x.drawing, x.variant) == (p.document_id, p.drawing, p.variant)
        assert x.status == p.status == "DRAFT_SYNTHETIC_NOT_APPROVED"


def test_readers_refuse_foreign_documents(v2_set: Path, tmp_path: Path) -> None:
    with pytest.raises(V2ReadError):
        read_spec_v2(v2_set / "coa" / "SYN-COA2-GL-FRONT-001.pdf")
    with pytest.raises(V2ReadError):
        read_coa_v2(v2_set / "specs" / "SYN-SPEC2-GL-FRONT.xlsx")
    bad = tmp_path / "x.docx"
    bad.write_text("no")
    with pytest.raises(V2ReadError):
        read_spec_v2(bad)


def test_coa_rows_keep_locators(v2_set: Path) -> None:
    pdf = read_coa_v2(v2_set / "coa" / "SYN-COA2-GL-FRONT-001.pdf")
    xlsx = read_coa_v2(v2_set / "coa" / "SYN-COA2-GL-FRONT-003.xlsx")
    assert all(r.locator.page == 1 for r in pdf.rows)
    assert all(r.locator.cell and r.locator.cell.startswith("D") for r in xlsx.rows)


# ------------------------------------------------------------------ evaluator


def _clean(
    v2_set: Path, code: str = "GL-FRONT"
) -> tuple[SpecV2, CoaV2, dict[str, SpecRequirement]]:
    spec = read_spec_v2(v2_set / "specs" / f"SYN-SPEC2-{code}.xlsx")
    first = {"GL-FRONT": "001", "FRAME": "001"}[code]
    coa = read_coa_v2(v2_set / "coa" / f"SYN-COA2-{code}-{first}.pdf")
    return spec, coa, _approve(spec, AT)


def _with_row(
    coa: CoaV2, key: str, *, result: str | None = None, evidence: str | None = None
) -> CoaV2:
    def change(r: CoaRow) -> CoaRow:
        if r.key != key:
            return r
        return replace(
            r,
            result=r.result if result is None else result,
            evidence=r.evidence if evidence is None else evidence,
        )

    rows = tuple(change(r) for r in coa.rows)
    return replace(coa, rows=rows)


def test_clean_coa_passes(v2_set: Path) -> None:
    spec, coa, approved = _clean(v2_set)
    ev = evaluate_coa(spec, coa, approved, AT)
    assert ev.verdict is OC.PASS and ev.critical_not_passed == ()
    numeric = [c for c in ev.rows if c.kind is Kind.NUMERIC]
    assert numeric and all(c.check is not None for c in numeric)


def test_missing_critical_evidence_is_never_pass(v2_set: Path) -> None:
    spec, coa, approved = _clean(v2_set)
    for req in spec.requirements:
        if req.kind is Kind.INFORMATIONAL or not req.critical:
            continue
        ev = evaluate_coa(spec, _with_row(coa, req.key, evidence=""), approved, AT)
        assert ev.verdict is not OC.PASS, req.key
        assert req.key in ev.critical_not_passed


def test_attestation_needs_explicit_conforms(v2_set: Path) -> None:
    spec, coa, approved = _clean(v2_set)
    key = next(r.key for r in spec.requirements if r.kind is Kind.ATTESTATION)
    for text, outcome in (
        ("OK", OC.NEEDS_REVIEW),
        ("", OC.NEEDS_REVIEW),
        ("NONCONFORMING", OC.FAIL),
    ):
        ev = evaluate_coa(spec, _with_row(coa, key, result=text), approved, AT)
        assert next(c for c in ev.rows if c.key == key).outcome is outcome


def test_hold_rows_stay_review_even_when_supplier_conforms(v2_set: Path) -> None:
    spec, coa, approved = _clean(v2_set, "FRAME")
    ev = evaluate_coa(spec, coa, approved, AT)
    hold = [c for c in ev.rows if c.kind is Kind.HOLD]
    assert hold and all(c.outcome is OC.NEEDS_REVIEW for c in hold)
    assert ev.verdict is OC.NEEDS_REVIEW


def test_unapproved_numeric_requirement_is_review(v2_set: Path) -> None:
    spec, coa, _ = _clean(v2_set)
    ev = evaluate_coa(spec, coa, {}, AT)
    numeric = [c for c in ev.rows if c.kind is Kind.NUMERIC]
    assert all(c.outcome is OC.NEEDS_REVIEW for c in numeric)
    assert ev.verdict is OC.NEEDS_REVIEW


def test_document_gates(v2_set: Path) -> None:
    spec, coa, approved = _clean(v2_set)
    wrong = replace(coa, spec_reference="SYN-SPEC2-GL-REAR Rev A")
    ev = evaluate_coa(spec, wrong, approved, AT)
    assert (ev.verdict, ev.gate) == (OC.FAIL, GateReason.APPLICABILITY_MISMATCH)
    rev = replace(coa, spec_reference="SYN-SPEC2-GL-FRONT Rev B")
    ev = evaluate_coa(spec, rev, approved, AT)
    assert (ev.verdict, ev.gate) == (OC.NEEDS_REVIEW, GateReason.SPEC_REVISION_MISMATCH)


def test_unjudgeable_document_is_never_pass(v2_set: Path) -> None:
    spec, coa, approved = _clean(v2_set)
    only_info = replace(
        spec, requirements=tuple(r for r in spec.requirements if r.kind is Kind.INFORMATIONAL)
    )
    assert evaluate_coa(only_info, coa, approved, AT).verdict is OC.NEEDS_REVIEW
    blank = replace(coa, rows=tuple(CoaRow(r.key, "", "", "", "", "", r.locator) for r in coa.rows))
    assert evaluate_coa(spec, blank, approved, AT).verdict is not OC.PASS


# ------------------------------------------------------------------ benchmark


def test_benchmark_zero_false_pass_all_modes(metrics: dict[str, Any]) -> None:
    assert false_pass_total(metrics) == 0
    modes = metrics["modes"]
    assert isinstance(modes, dict) and set(modes) == {
        "truth_spec",
        "parsed_spec_xlsx",
        "parsed_spec_pdf",
    }
    for m in modes.values():
        assert m["missing_critical_evidence_coas"] > 0
        assert m["missing_critical_evidence_false_pass"] == 0
        assert m["evidence_missing_row_false_pass"] == 0
        assert m["verdicts"] == 168


def test_benchmark_truth_mode_exact_and_every_defect_exercised(metrics: dict[str, Any]) -> None:
    truth = metrics["modes"]["truth_spec"]
    assert truth["row_exact_accuracy"] == 1.0 and truth["verdict_accuracy"] == 1.0
    assert set(truth["by_defect"]) >= {
        "CLEAN",
        "OUT_OF_SPEC",
        "BOUNDARY_VALUE",
        "ALT_UNIT",
        "MISSING_UNIT",
        "MISSING_ROW",
        "METHOD_MISSING",
        "METHOD_REVISION_MISMATCH",
        "DRAWING_REVISION_MISMATCH",
        "PROFILE_CONFUSION",
        "MISSING_CRITICAL_EVIDENCE",
        "INFORMATIONAL_AS_PASS",
        "NONCONFORMING_ATTESTATION",
    }


def test_benchmark_spec_parse_fields(metrics: dict[str, Any]) -> None:
    parse = metrics["spec_parse"]
    assert isinstance(parse, dict)
    for mode in ("parsed_spec_xlsx", "parsed_spec_pdf"):
        assert parse[mode]["requirements_expected"] == 85
        assert parse[mode]["field_accuracy"] == 1.0  # fixture-developed rules: not generalisation


def test_benchmark_detects_a_tampered_coa(v2_set: Path, tmp_path: Path) -> None:
    """Changing a clean COA's file without updating truth must surface as a mismatch."""
    copy = tmp_path / "set"
    shutil.copytree(v2_set, copy)
    truth = copy / "truth" / "coa_expected.jsonl"
    lines = [json.loads(x) for x in truth.read_text().splitlines()]
    target = next(x for x in lines if x["defect"] is None and x["expected_verdict"] == "PASS")
    target["expected_verdict"] = "FAIL"
    truth.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    got = to_json(run_v2_benchmark(copy))
    assert got["modes"]["truth_spec"]["verdict_accuracy"] < 1.0


def test_benchmark_refuses_wrong_dataset(tmp_path: Path) -> None:
    with pytest.raises(V2BenchmarkInputError):
        run_v2_benchmark(tmp_path)
    (tmp_path / "manifest.json").write_text('{"dataset_type": "other"}')
    with pytest.raises(V2BenchmarkInputError):
        run_v2_benchmark(tmp_path)


def test_cli_benchmark_v2(v2_set: Path, tmp_path: Path) -> None:
    report, out = tmp_path / "r.md", tmp_path / "r.json"
    assert (
        main(
            ["benchmark-v2", "--dataset", str(v2_set), "--report", str(report), "--json", str(out)]
        )
        == 0
    )
    text = report.read_text()
    assert "SYNTHETIC" in text and "not expert-reviewed" in text
    assert json.loads(out.read_text())["evidence_class"] == "SYNTHETIC"
