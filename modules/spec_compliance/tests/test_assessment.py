"""MVP step 6: extraction -> rule engine (hand-made SYNTHETIC extractions and register)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import ComplianceOutcome as OC
from domain_contracts.spec import RequirementStatus, ValueKind
from spec_compliance.assessment.benchmark import approve, oracle, plausibility_check, summary
from spec_compliance.assessment.bridge import (
    Assessment,
    Finding,
    NotSupplierEvidence,
    assess,
    evidence_ref,
)
from spec_compliance.assessment.plausibility import (
    from_condition,
    implausible,
    load_category_forms,
    load_ranges,
    other_product,
)
from spec_compliance.assessment.products import extract_own, own_columns
from spec_compliance.assessment.requirements import register_spec, specification_version
from spec_compliance.rules import Context
from spec_compliance.v3.extract import Citation, Extraction, Query
from spec_compliance.v3.reader import read_document
from spec_compliance.v3.register import load_register

AT = datetime(2026, 1, 1, tzinfo=UTC)
GLASS, FILM, CELL = "SOLAR_GLASS", "ENCAPSULANT_FILM", "TOPCON_CELL"


@pytest.fixture(scope="module")
def register() -> Path:
    with resources.as_file(resources.files("synthetic_data.spec_v3") / "ctq_register.json") as p:
        return Path(p)


def ext(
    ctq: str,
    value: dict[str, Any] | None = None,
    *,
    status: str = "STATED",
    authority: str | None = "GUARANTEED",
    quote: str = "quoted row",
    context: str = "",
    reason: str = "",
) -> Extraction:
    cit = Citation("VALUE", {"pages": [3]}, ["4 Requirements", "4.2 Optical"], None, quote)
    return Extraction(ctq, status, authority, value, context=context, citation=cit, reason=reason)


def run(
    register: Path,
    family: str,
    variant: str,
    *exts: Extraction,
    genre: str = "SUPPLIER_DATASHEET",
    approved: bool = True,
) -> Assessment:
    spec = register_spec(register, family, variant, AT)
    return assess(
        "DOC-1",
        genre,
        exts,
        spec,
        [specification_version(spec, date(2025, 1, 1), AT)],
        approve(spec) if approved else list(spec.drafts),
        Context(f"MAT-{family}", "SUP-1", "PLANT-1", AT),
        ranges=load_ranges(),
        category_forms=load_category_forms(),
        data_origin=DataOrigin.SYNTHETIC,
        recorded_at=AT,
    )


def one(result: Assessment, ctq: str) -> Finding:
    return next(f for f in result.findings if f.ctq_id == ctq)


def check(register: Path, e: Extraction, **kw: Any) -> tuple[OC, str]:
    family = {"GL": GLASS, "EN": FILM, "CE": CELL, "JB": "JUNCTION_BOX", "AF": "ALUMINUM_FRAME"}
    fam = family[e.ctq_id[:2]]
    variant = {GLASS: "FRONT_AR", FILM: "POE_FRONT"}.get(fam)
    if variant is None:
        variant = next(iter(load_register(register)[fam].variants))
    f = one(run(register, fam, variant, e, **kw), e.ctq_id)
    return f.outcome, f.reason


# --- requirements ----------------------------------------------------------------------------


def test_register_becomes_drafts_and_variant_rules_apply(register: Path) -> None:
    front = register_spec(register, GLASS, "FRONT_AR", AT)
    rear = register_spec(register, GLASS, "REAR", AT)
    by = {r.parameter: r for r in front.drafts}
    assert all(r.status is RequirementStatus.DRAFT for r in front.drafts)
    assert by["GL.TRANSMITTANCE"].lower == Decimal("93.5")  # variant override
    assert by["GL.THICKNESS"].value_kind is ValueKind.NOMINAL_TOL
    assert "GL.AR_DH_LOSS" not in rear.ctq_ids  # not applicable to rear glass
    assert front.attestations == {"GL.VISUAL"}
    with pytest.raises(ValueError, match="not a registered variant"):
        register_spec(register, GLASS, "NO_SUCH", AT)


def test_unit_missing_from_contract_stays_visible(register: Path, tmp_path: Path) -> None:
    data = json.loads(register.read_text("utf-8"))
    ctq = next(c for c in data["families"][FILM]["ctqs"] if c["ctq_id"] == "EN.SHELF_LIFE")
    ctq["unit"] = "fortnight"
    path = tmp_path / "register.json"
    path.write_text(json.dumps(data), "utf-8")
    assert register_spec(path, FILM, "POE_FRONT", AT).unsupported == {
        "EN.SHELF_LIFE": "UNIT_NOT_IN_CONTRACT: fortnight"
    }
    value = {"comparator": "MIN", "lower": "12", "lower_inclusive": True}
    f = one(run(path, FILM, "POE_FRONT", ext("EN.SHELF_LIFE", value)), "EN.SHELF_LIFE")
    assert (f.outcome, f.check) == (OC.NEEDS_REVIEW, None)


def test_every_registered_unit_is_in_the_contract(register: Path) -> None:
    for family, spec in load_register(register).items():
        for variant in spec.variants:
            assert not register_spec(register, family, variant, AT).unsupported


def test_drafts_are_never_judged(register: Path) -> None:
    e = ext("GL.TRANSMITTANCE", {"comparator": "MIN", "lower": "94"})
    result = run(register, GLASS, "FRONT_AR", e, approved=False)
    assert result.outcome is OC.NEEDS_REVIEW
    assert not any(f.outcome is OC.PASS for f in result.findings)
    assert one(result, "GL.TRANSMITTANCE").reason == "REQUIREMENT_NOT_APPROVED"


# --- supported outcomes ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ctq", "value", "want"),
    [
        ("GL.TRANSMITTANCE", {"comparator": "MIN", "lower": "93.5"}, OC.PASS),
        ("GL.TRANSMITTANCE", {"comparator": "MIN", "lower": "93.4"}, OC.NEEDS_REVIEW),
        ("GL.TRANSMITTANCE", {"comparator": "MAX", "upper": "92"}, OC.FAIL),
        (
            "GL.THICKNESS",
            {"comparator": "NOMINAL_TOL", "nominal": "2.0", "tol_plus": "0.1", "tol_minus": "0.1"},
            OC.PASS,
        ),
        (
            "GL.THICKNESS",
            {"comparator": "NOMINAL_TOL", "nominal": "2.0", "tol_plus": "0.2", "tol_minus": "0.1"},
            OC.NEEDS_REVIEW,
        ),
        (
            "GL.THICKNESS",
            {"comparator": "NOMINAL_TOL", "nominal": "3.2", "tol_plus": "0.1", "tol_minus": "0.1"},
            OC.FAIL,
        ),
        ("EN.VOLUME_RESISTIVITY", {"comparator": "MIN", "lower": "1.0E15"}, OC.PASS),
        ("EN.CROSSLINK", {"comparator": "RANGE", "lower": "78", "upper": "92"}, OC.PASS),
        ("EN.CROSSLINK", {"comparator": "RANGE", "lower": "60", "upper": "70"}, OC.FAIL),
        ("EN.SHELF_LIFE", {"comparator": "MIN", "lower": "6"}, OC.PASS),
        ("EN.SHELF_LIFE", {"comparator": "MAX", "upper": "2"}, OC.FAIL),
        ("CE.TC_PMAX", {"comparator": "MIN", "lower": "-0.30"}, OC.PASS),
        ("CE.TC_PMAX", {"comparator": "RANGE", "lower": "-0.31", "upper": "-0.29"}, OC.PASS),
        ("CE.TC_PMAX", {"comparator": "MAX", "upper": "-0.35"}, OC.FAIL),
        ("EN.TYPE", {"comparator": "CATEGORICAL", "allowed": ["poe"]}, OC.PASS),
        ("EN.TYPE", {"comparator": "CATEGORICAL", "allowed": ["EVA"]}, OC.FAIL),
    ],
)
def test_guarantee_against_limits(
    register: Path, ctq: str, value: dict[str, Any], want: OC
) -> None:
    assert check(register, ext(ctq, value))[0] is want


@pytest.mark.parametrize(
    ("v", "want"), [("93.5", OC.PASS), ("93.4", OC.FAIL), ("99", OC.PASS), ("12", OC.NEEDS_REVIEW)]
)
def test_measured_point(register: Path, v: str, want: OC) -> None:
    e = ext("GL.TRANSMITTANCE", {"comparator": "POINT", "value": v}, authority="MEASURED")
    assert check(register, e, genre="COA_OR_CERT")[0] is want


@pytest.mark.parametrize(
    ("singles", "mean", "want"),
    [
        (["93.6", "93.9"], "93.7", OC.PASS),
        (["93.2", "94.2"], "93.7", OC.NEEDS_REVIEW),  # ADR-039: one specimen outside the limit
        (["93.2", "93.4"], "93.3", OC.FAIL),
        ([], "93.7", OC.PASS),
    ],
)
def test_single_specimens_behind_a_mean(
    register: Path, singles: list[str], mean: str, want: OC
) -> None:
    e = ext("GL.TRANSMITTANCE", {"comparator": "POINT", "value": mean}, authority="MEASURED")
    e.singles = singles
    outcome, reason = check(register, e, genre="COA_OR_CERT")
    assert outcome is want
    assert (reason == "SPECIMEN_OUTSIDE_LIMIT") == (want is OC.NEEDS_REVIEW)


# --- withheld evidence can never PASS --------------------------------------------------------

GOOD = {"comparator": "MIN", "lower": "95"}


@pytest.mark.parametrize(
    ("e", "outcome", "reason"),
    [
        (ext("GL.TRANSMITTANCE", status="NOT_STATED"), OC.UNKNOWN, "NOT_STATED"),
        (ext("GL.TRANSMITTANCE", GOOD, status="CONFLICT"), OC.NEEDS_REVIEW, "CONFLICT"),
        (ext("GL.TRANSMITTANCE", status="DELEGATED"), OC.NEEDS_REVIEW, "DELEGATED"),
        (ext("GL.TRANSMITTANCE", status="PLACEHOLDER"), OC.NEEDS_REVIEW, "PLACEHOLDER"),
        (
            ext("GL.TRANSMITTANCE", status="NEEDS_REVIEW", reason="MULTI_LOT: 3 lots"),
            OC.NEEDS_REVIEW,
            "MULTI_LOT: 3 lots",
        ),
        (
            ext("GL.TRANSMITTANCE", {"comparator": "POINT", "value": "95"}, authority="TYPICAL"),
            OC.NEEDS_REVIEW,
            "TYPICAL_ONLY",
        ),
        (
            ext("GL.TRANSMITTANCE", {"comparator": "POINT", "value": "95"}),
            OC.NEEDS_REVIEW,
            "POINT_IS_NOT_A_GUARANTEE",
        ),
        (
            ext("GL.TRANSMITTANCE", {"comparator": "MIN", "lower": "9.5"}),
            OC.NEEDS_REVIEW,
            "IMPLAUSIBLE_VALUE: lower 9.5 % outside 70..100",
        ),
        (
            ext("EN.TYPE", {"comparator": "CATEGORICAL", "allowed": ["POE", "EVA"]}),
            OC.NEEDS_REVIEW,
            "CATEGORY_PARTLY_ALLOWED: POE / EVA",
        ),
        (
            ext("EN.TYPE", {"comparator": "CATEGORICAL", "allowed": ["n: POE"]}),
            OC.NEEDS_REVIEW,
            "CATEGORY_NOT_RECOGNISED: n: POE",
        ),
        (
            ext("GL.VISUAL", {"comparator": "TEXT", "text": "CONFORMS"}),
            OC.NEEDS_REVIEW,
            "ATTESTATION_NEEDS_HUMAN",
        ),
    ],
)
def test_uncertain_evidence_is_withheld(
    register: Path, e: Extraction, outcome: OC, reason: str
) -> None:
    assert check(register, e) == (outcome, reason)


def test_missing_ctqs_block_a_pass_verdict(register: Path) -> None:
    result = run(register, GLASS, "FRONT_AR", ext("GL.TRANSMITTANCE", GOOD))
    assert one(result, "GL.TRANSMITTANCE").outcome is OC.PASS
    assert one(result, "GL.THICKNESS").reason == "NOT_EXTRACTED"
    assert result.outcome is OC.NEEDS_REVIEW


def test_any_fail_fails_the_document(register: Path) -> None:
    result = run(
        register, GLASS, "FRONT_AR", ext("GL.TRANSMITTANCE", {"comparator": "MAX", "upper": "92"})
    )
    assert result.outcome is OC.FAIL


@pytest.mark.parametrize("genre", ["BUYER_PURCHASE_SPEC", "AMENDMENT_NOTICE", "DRAWING_SHEET"])
def test_requirements_are_not_supplier_evidence(register: Path, genre: str) -> None:
    with pytest.raises(NotSupplierEvidence):
        run(register, GLASS, "FRONT_AR", ext("GL.TRANSMITTANCE", GOOD), genre=genre)


def test_two_extractions_for_one_ctq_are_refused(register: Path) -> None:
    with pytest.raises(ValueError, match="two extractions"):
        run(register, GLASS, "FRONT_AR", ext("GL.THICKNESS"), ext("GL.THICKNESS"))


# --- evidence --------------------------------------------------------------------------------


def test_evidence_carries_page_section_and_quote(register: Path) -> None:
    result = run(register, GLASS, "FRONT_AR", ext("GL.TRANSMITTANCE", GOOD, quote="PV ≥ 95 %"))
    c = one(result, "GL.TRANSMITTANCE").check
    assert c is not None
    (ref,) = c.evidence
    assert (ref.page, ref.section) == (3, ("4 Requirements", "4.2 Optical"))
    assert ref.text_span == "PV ≥ 95 %"
    assert result.as_dict()["final_authority"] == "QA"


@pytest.mark.parametrize(
    ("cell", "sheet", "ref"), [("Spec!A12:E12", "Spec", "A12:E12"), ("R9", None, "R9")]
)
def test_evidence_cells(cell: str, sheet: str | None, ref: str) -> None:
    e = evidence_ref("D", Citation("VALUE", {"cells": [cell]}, ["", " A "], None, " "))
    assert (e.sheet, e.cell, e.text_span, e.section) == (sheet, ref, None, ("A",))


# --- plausibility ----------------------------------------------------------------------------


def test_ranges_cover_every_numeric_ctq_and_contain_every_limit(register: Path) -> None:
    ranges = load_ranges()
    ctqs = [c for f in load_register(register).values() for c in f.ctqs]
    numeric = {c.ctq_id: c for c in ctqs if c.kind == "NUMERIC"}
    assert set(ranges) == set(numeric)
    assert {k: r.unit for k, r in ranges.items()} == {k: c.unit for k, c in numeric.items()}
    assert set(load_category_forms()) == {c.ctq_id for c in ctqs if c.kind == "CATEGORICAL"}
    for family, variant in ((GLASS, "FRONT_AR"), (FILM, "POE_FRONT")):
        for r in register_spec(register, family, variant, AT).drafts:
            if r.unit is None:
                form = load_category_forms().get(r.parameter)
                assert form is None or all(form.fullmatch(a) for a in r.allowed_values)
                continue
            limits = {"nominal": r.nominal, "lower": r.lower, "upper": r.upper}
            assert implausible(limits, ranges[r.parameter]) is None


def test_lost_decimal_point_is_caught_but_nonconformity_is_not() -> None:
    glass = load_ranges()["GL.THICKNESS"]
    assert implausible({"nominal": "32"}, glass)  # 3.2 mm written as 32
    assert implausible({"nominal": "3.2"}, glass) is None  # wrong product, a genuine FAIL


def test_value_read_from_test_condition(register: Path) -> None:
    cond = "angle: 180°; speed: 100 mm/min"
    row = f"Peel strength N/cm 68 {cond}"
    value = {"comparator": "MIN", "lower": "100"}
    assert from_condition(value, row, cond)
    assert from_condition({"comparator": "MIN", "lower": "68"}, row, cond) is None
    assert from_condition(value, f"Peel ≥ 100 N/cm {cond}", cond) is None  # also in the value
    assert from_condition({"lower": "6800"}, row, cond) is None  # converted unit
    assert from_condition(value, row, "") is None
    out, reason = check(register, ext("EN.PEEL_GLASS", value, quote=row, context=cond))
    assert out is OC.NEEDS_REVIEW
    assert reason.startswith("VALUE_FROM_CONDITION")


@pytest.mark.parametrize(
    ("section", "target", "want"),
    [
        (["Glass product cards", "Card: SG-211AR"], "SG-221AR", "SG-211AR"),
        (["Glass product cards", "Card: SG-221AR"], "SG-221AR", None),
        (["Series SG-211AR", "Card: SG-221AR"], "SG-221AR", None),  # innermost decides
        (["Card: SG-211AR", "Optical"], "SG-221AR", "SG-211AR"),
        (["Card: ＳＧ-211AR"], "SG-221AR", "SG-211AR"),  # full width
        (["IEC 62790", "Table 3"], "JX-11130A", None),
        (["Card: SG-211AR"], None, None),
        ([], "SG-221AR", None),
    ],
)
def test_other_product_section(section: list[str], target: str | None, want: str | None) -> None:
    assert other_product(section, target) == want


def test_value_of_another_product_is_withheld(register: Path) -> None:
    spec = register_spec(register, GLASS, "FRONT_AR", AT)
    e = ext("GL.TRANSMITTANCE", GOOD)
    assert e.citation is not None
    e.citation.section[:] = ["Product cards", "Card: SG-211AR"]
    result = assess(
        "DOC-1",
        "SUPPLIER_CATALOGUE",
        [e],
        spec,
        [specification_version(spec, date(2025, 1, 1), AT)],
        approve(spec),
        Context("MAT-GLASS", "SUP-1", "PLANT-1", AT),
        ranges=load_ranges(),
        category_forms=load_category_forms(),
        data_origin=DataOrigin.SYNTHETIC,
        recorded_at=AT,
        target_product="SG-221AR",
    )
    f = one(result, "GL.TRANSMITTANCE")
    assert (f.outcome, f.reason) == (OC.NEEDS_REVIEW, "OTHER_PRODUCT_SECTION: SG-211AR")


# --- benchmark helpers -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fact", "want"),
    [
        ({"status": "NOT_STATED"}, "NOT_DECIDED"),
        ({"status": "STATED", "authority": "TYPICAL", "value": "95"}, "NOT_DECIDED"),
        ({"status": "STATED", "authority": "MEASURED", "value": "93.5"}, "PASS"),
        ({"status": "STATED", "authority": "MEASURED", "value": "93.4"}, "FAIL"),
        ({"status": "STATED", "comparator": "MIN", "lower": "91"}, "NOT_DECIDED"),
    ],
)
def test_oracle(fact: dict[str, Any], want: str) -> None:
    ctq = {
        "kind": "NUMERIC",
        "comparator": "MIN",
        "requirement": {"lower": "91.5"},
        "variant_requirements": {"FRONT_AR": {"lower": "93.5"}},
    }
    assert oracle(fact, ctq, "FRONT_AR") == want


def test_summary_and_plausibility_counts() -> None:
    from collections import Counter

    s = summary(Counter({"PASS->PASS": 3, "NOT_DECIDED->PASS": 1, "PASS->FAIL": 2}))
    assert (s["false_pass"], s["false_fail"], s["decidable"]) == (1, 2, 5)
    facts = [{"fact_id": "x", "ctq_id": "GL.THICKNESS", "status": "STATED", "nominal": "2.0"}]
    p = plausibility_check([{"facts": facts}])
    assert p["false_alarms"] == []
    assert p["scaled"]["10"] == {"values": 1, "caught": 1}


def _table(tmp_path: Path, header: str, *rows: str) -> Path:
    path = tmp_path / "t.csv"
    path.write_text("\n".join(["Encapsulant film EF-221P", header, *rows]) + "\n", "utf-8")
    return path


def test_sibling_product_column_is_not_used(register: Path, tmp_path: Path) -> None:
    query = Query({FILM: "EPE_REAR"}, "EF-221P", "SUPPLIER_DATASHEET")
    path = _table(
        tmp_path, "Property,Unit,Typical value,EF-211P", "Peel strength to glass,N/cm,71,≥ 61"
    )
    doc = read_document(path)
    (peel,) = [e for e in extract_own(doc, register, query) if e.ctq_id == "EN.PEEL_GLASS"]
    assert peel.authority == "TYPICAL"  # the limit belongs to EF-211P
    assert any("EF-211P" in r.text for r in doc.rows)  # the original document is unchanged


@pytest.mark.parametrize(
    "header", ["Property,Unit,EF-221P,EF-211P", "Property,Unit,Guaranteed value,IEC 62788"]
)
def test_other_tables_are_left_alone(tmp_path: Path, header: str) -> None:
    doc = read_document(_table(tmp_path, header, "Peel strength to glass,N/cm,≥ 71,≥ 61"))
    assert own_columns(doc, "EF-221P") is doc
    assert own_columns(doc, None) is doc
