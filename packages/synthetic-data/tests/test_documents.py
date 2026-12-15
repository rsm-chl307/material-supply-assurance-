"""Synthetic SPEC / COA documents: configuration, defect placement, oracle and contracts.

The expectations below restate docs/data/SYNTHETIC_SPEC_DOCUMENTS.md (v1) independently of the
generator's own tables, so a drift on either side fails here.
"""

from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict

import pytest
from pydantic import ValidationError

from domain_contracts.master import MaterialFamily, SpecificationVersion, SpecVersionStatus
from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import (
    ComplianceOutcome,
    ReasonCode,
    RequirementStatus,
    SpecRequirement,
    ValueKind,
)
from synthetic_data.documents import (
    DEFAULT_PRESET,
    PRESETS,
    DefectType,
    DocFormat,
    DocType,
    DocumentConfig,
    DocumentConfigError,
    DocumentSet,
    build_document_set,
)
from synthetic_data.documents.build import fmt_sci
from synthetic_data.documents.catalogue import PARAMS
from synthetic_data.documents.model import ExpectedOutcome, expected_verdict
from synthetic_data.documents.validation import validate_document_set

OC = ComplianceOutcome
RC = ReasonCode
D = DefectType
SMALL = PRESETS["small"]

# Brief §2, copied by hand.
BRIEF_PARAMS: dict[MaterialFamily, set[str]] = {
    MaterialFamily.SOLAR_GLASS: {
        "glass.thickness",
        "glass.transmittance",
        "glass.iron_content",
        "glass.surface_compressive_stress",
        "glass.length",
        "glass.width",
    },
    MaterialFamily.ENCAPSULANT_FILM: {
        "encapsulant.thickness",
        "encapsulant.density",
        "encapsulant.transmittance",
        "encapsulant.gel_content",
        "encapsulant.volume_resistivity",
        "encapsulant.type",
    },
    MaterialFamily.ALUMINUM_FRAME: {
        "frame.alloy_temper",
        "frame.wall_thickness",
        "frame.length",
        "frame.anodizing_thickness",
        "frame.tensile_strength",
        "frame.yield_strength",
    },
    MaterialFamily.TOPCON_CELL: {
        "cell.efficiency",
        "cell.efficiency_bin",
        "cell.side_length",
        "cell.thickness",
        "cell.voc",
        "cell.bifaciality",
    },
    MaterialFamily.JUNCTION_BOX: {
        "jbox.ip_rating",
        "jbox.rated_current",
        "jbox.rated_voltage",
        "jbox.contact_resistance",
        "jbox.operating_temp_max",
    },
}
BRIEF_CATEGORICAL = {"encapsulant.type", "frame.alloy_temper", "jbox.ip_rating"}
BRIEF_BIN = {"cell.efficiency_bin"}

# Brief §6, copied by hand: defect -> (outcome, allowed reasons).
BRIEF_OUTCOMES: dict[DefectType, tuple[ComplianceOutcome, set[ReasonCode]]] = {
    D.BOUNDARY_VALUE: (OC.PASS, {RC.WITHIN_LIMITS}),
    D.OUT_OF_SPEC_LOW: (OC.FAIL, {RC.BELOW_LOWER}),
    D.OUT_OF_SPEC_HIGH: (OC.FAIL, {RC.ABOVE_UPPER}),
    D.MISSING_PARAMETER: (OC.UNKNOWN, {RC.MISSING_VALUE}),
    D.EMPTY_RESULT: (OC.UNKNOWN, {RC.MISSING_VALUE}),
    D.ALT_UNIT: (OC.PASS, {RC.WITHIN_LIMITS}),
    D.WRONG_DIMENSION_UNIT: (OC.NEEDS_REVIEW, {RC.UNIT_INCOMPATIBLE}),
    D.UNKNOWN_UNIT: (OC.NEEDS_REVIEW, {RC.UNIT_UNRECOGNISED}),
    D.MISSING_UNIT: (OC.NEEDS_REVIEW, {RC.UNIT_MISSING}),
    D.TYPICAL_REPORTED: (OC.NEEDS_REVIEW, {RC.TYPICAL_ONLY}),
    D.DECIMAL_COMMA: (OC.NEEDS_REVIEW, {RC.AMBIGUOUS_NUMBER}),
    D.CENSORED_WITHIN: (OC.PASS, {RC.WITHIN_LIMITS}),
    D.CENSORED_STRADDLE: (OC.NEEDS_REVIEW, {RC.PARTIAL_OVERLAP}),
    D.CATEGORICAL_MISMATCH: (OC.FAIL, {RC.NOT_ALLOWED}),
    D.SUPPLIER_JUDGEMENT_WRONG: (OC.FAIL, {RC.BELOW_LOWER, RC.ABOVE_UPPER}),
    D.MULTI_SAMPLE_ONE_FAIL: (OC.FAIL, {RC.BELOW_LOWER, RC.ABOVE_UPPER}),
}

BRIEF_SYNONYMS = {
    DocType.SPEC: {
        "Clause", "Section", "Parameter", "Item", "Test Item", "Requirement", "Specification",
        "Limit", "Unit", "Units", "Critical", "Test Method", "Method",
    },
    DocType.COA: {
        "Item", "Parameter", "Test Item", "Specification", "Standard", "Result", "Test Result",
        "Measured Value", "Unit", "Units", "Test Method", "Method", "Judgement", "Conclusion",
    },
}  # fmt: skip


def with_(cfg: DocumentConfig, **changes: object) -> DocumentConfig:
    return DocumentConfig.model_validate({**cfg.model_dump(), **changes})


@pytest.fixture(scope="module")
def small() -> DocumentSet:
    return build_document_set(SMALL)


@pytest.fixture(scope="module")
def standard() -> DocumentSet:
    return build_document_set(PRESETS[DEFAULT_PRESET])


# ----------------------------------------------------------------------- catalogue / specs


def test_parameter_ids_match_brief() -> None:
    by_family: dict[MaterialFamily, set[str]] = defaultdict(set)
    for p in PARAMS:
        by_family[p.family].add(p.parameter)
    assert by_family == BRIEF_PARAMS
    for p in PARAMS:
        assert len(set(p.labels)) >= 3, p.parameter
        assert all(not label.startswith(p.parameter) for label in p.labels)  # labels, not ids


def test_every_family_has_typical_and_categorical_requirements(small: DocumentSet) -> None:
    assert {s.family for s in small.specs} == set(MaterialFamily)
    for spec in small.specs:
        kinds = {q.parameter: q.value_kind for q in spec.requirements}
        assert set(kinds) == BRIEF_PARAMS[spec.family]
        assert ValueKind.TYPICAL in kinds.values(), spec.spec_id
        for param, kind in kinds.items():
            if param in BRIEF_CATEGORICAL:
                assert kind is ValueKind.CATEGORICAL
            elif param in BRIEF_BIN:
                assert kind is ValueKind.BIN


def test_records_validate_as_contracts(small: DocumentSet) -> None:
    for v in small.spec_versions:
        again = SpecificationVersion.model_validate_json(v.model_dump_json())
        assert again == v and v.status is SpecVersionStatus.APPROVED
        assert v.provenance.data_origin is DataOrigin.SYNTHETIC
        assert v.provenance.generated_by and v.provenance.generator_version
    for q in small.requirements:
        again_q = SpecRequirement.model_validate_json(q.model_dump_json())
        assert again_q == q
        assert q.status is RequirementStatus.APPROVED
        assert q.provenance.data_origin is DataOrigin.SYNTHETIC
        assert q.clause_ref.startswith(q.spec_id)


# ----------------------------------------------------------------------- defects


@pytest.mark.parametrize("name", sorted(PRESETS))
def test_presets_meet_brief_minimums(name: str) -> None:
    cfg = PRESETS[name]
    assert all(cfg.defect_counts[d] >= 5 for d in DefectType)
    assert cfg.min_clean_coas > 0 and cfg.max_defects_per_coa == 2
    assert cfg.multipage_pdf_count > 0


@pytest.mark.parametrize("fixture", ["small", "standard"])
def test_exact_defect_counts(fixture: str, request: pytest.FixtureRequest) -> None:
    ds: DocumentSet = request.getfixturevalue(fixture)
    counts = Counter(d.defect_type for d in ds.defects)
    assert counts == Counter(ds.config.defect_counts)
    per_doc = Counter(d.document_id for d in ds.defects)
    coas = [d.document_id for d in ds.documents if d.doc_type is DocType.COA]
    clean = [c for c in coas if per_doc[c] == 0]
    assert len(clean) >= ds.config.min_clean_coas
    assert max(per_doc.values()) <= ds.config.max_defects_per_coa
    for doc_id in per_doc:
        params = [d.parameter for d in ds.defects if d.document_id == doc_id]
        assert len(params) == len(set(params))
    assert validate_document_set(ds) == []


def test_custom_counts_and_single_defect_cap() -> None:
    counts = dict.fromkeys(DefectType, 2) | {D.ALT_UNIT: 9, D.MISSING_UNIT: 0}
    cfg = with_(SMALL, defect_counts=counts, max_defects_per_coa=1, min_clean_coas=5)
    ds = build_document_set(cfg)
    got = Counter(d.defect_type for d in ds.defects)
    assert got[D.ALT_UNIT] == 9 and got[D.MISSING_UNIT] == 0 and got[D.EMPTY_RESULT] == 2
    assert max(Counter(d.document_id for d in ds.defects).values()) == 1
    assert validate_document_set(ds) == []


def test_unsatisfiable_counts_fail_closed() -> None:
    # Only SOLAR_GLASS and JUNCTION_BOX specs have a MAX requirement (censored values).
    cfg = with_(SMALL, defect_counts=dict.fromkeys(DefectType, 0) | {D.CENSORED_WITHIN: 40})
    with pytest.raises(DocumentConfigError, match="CENSORED_WITHIN"):
        build_document_set(cfg)


@pytest.mark.parametrize(
    "changes",
    [
        {"defect_counts": {D.ALT_UNIT: 1}},  # every type must be listed
        {"defect_counts": dict.fromkeys(DefectType, -1)},
        {"defect_counts": dict.fromkeys(DefectType, 50)},  # exceeds capacity
        {"min_clean_coas": 10_000},
        {"max_defects_per_coa": 0},
        {"coa_pdf_share": 1.5},
        {"rows_per_page": 2},
        {"name": "Bad Name"},
        {"unexpected": True},
    ],
)
def test_invalid_config_rejected(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        with_(SMALL, **changes)


# ----------------------------------------------------------------------- oracle


def test_expected_outcomes_follow_brief_table(standard: DocumentSet) -> None:
    reqs = {q.requirement_id: q for q in standard.requirements}
    for o in standard.expected_outcomes:
        kind = reqs[o.requirement_id].value_kind
        if o.defect_type is None:
            if kind is ValueKind.TYPICAL:
                assert (o.expected_outcome, o.expected_reason) == (
                    OC.INFORMATIONAL,
                    RC.TYPICAL_ONLY,
                )
            elif kind in (ValueKind.CATEGORICAL, ValueKind.BIN):
                assert (o.expected_outcome, o.expected_reason) == (OC.PASS, RC.ALLOWED)
            else:
                assert (o.expected_outcome, o.expected_reason) == (OC.PASS, RC.WITHIN_LIMITS)
        else:
            outcome, reasons = BRIEF_OUTCOMES[o.defect_type]
            assert o.expected_outcome is outcome and o.expected_reason in reasons
            assert kind is not ValueKind.TYPICAL  # TYPICAL requirements never carry a defect


def test_every_coa_has_one_outcome_per_requirement(small: DocumentSet) -> None:
    reqs: dict[str, set[str]] = defaultdict(set)
    for q in small.requirements:
        reqs[q.spec_id].add(q.requirement_id)
    got: dict[str, list[str]] = defaultdict(list)
    for o in small.expected_outcomes:
        got[o.document_id].append(o.requirement_id)
    for doc in small.documents:
        if doc.doc_type is DocType.COA:
            assert sorted(got[doc.document_id]) == sorted(reqs[doc.spec_id])


def test_expected_verdict_rule(standard: DocumentSet) -> None:
    by_doc: dict[str, list[ExpectedOutcome]] = defaultdict(list)
    for o in standard.expected_outcomes:
        by_doc[o.document_id].append(o)
    defects = Counter(d.document_id for d in standard.defects)
    for v in standard.expected_verdicts:
        outs = {o.expected_outcome for o in by_doc[v.document_id]}
        if OC.FAIL in outs:
            want = OC.FAIL
        elif outs & {OC.UNKNOWN, OC.NEEDS_REVIEW}:
            want = OC.NEEDS_REVIEW
        else:
            want = OC.PASS
        assert v.expected_outcome is want
        assert v.defect_count == defects[v.document_id]
        if v.defect_count == 0:
            assert v.expected_outcome is OC.PASS
    assert {v.expected_outcome for v in standard.expected_verdicts} == {
        OC.PASS,
        OC.FAIL,
        OC.NEEDS_REVIEW,
    }


def test_verdict_function_ignores_informational() -> None:
    assert expected_verdict([OC.PASS, OC.INFORMATIONAL]) is OC.PASS
    assert expected_verdict([OC.INFORMATIONAL]) is OC.PASS
    assert expected_verdict([OC.PASS, OC.UNKNOWN]) is OC.NEEDS_REVIEW
    assert expected_verdict([OC.NEEDS_REVIEW, OC.FAIL]) is OC.FAIL


def test_defect_constructions_are_visible_in_rows(standard: DocumentSet) -> None:
    docs = {d.document_id: d for d in standard.documents}
    for d in standard.defects:
        doc = docs[d.document_id]
        rows = [r for r in doc.rows if r.parameter == d.parameter]
        match d.defect_type:
            case D.MISSING_PARAMETER:
                assert rows == []
            case D.EMPTY_RESULT:
                assert len(rows) == 1 and rows[0].text("result") == ""
            case D.DECIMAL_COMMA:
                assert "," in rows[0].text("result") and "." not in rows[0].text("result")
            case D.CENSORED_WITHIN | D.CENSORED_STRADDLE:
                assert rows[0].text("result").startswith("<")
            case D.TYPICAL_REPORTED:
                assert rows[0].text("result").lower().startswith("typ")
            case D.MISSING_UNIT:
                assert rows[0].text("unit") == "" and not rows[0].text("result")[-1].isalpha()
            case D.MULTI_SAMPLE_ONE_FAIL:
                assert len(rows) >= 3 and all(r.is_sample for r in rows)
            case D.SUPPLIER_JUDGEMENT_WRONG:
                assert rows[0].text("judgement") in {"PASS", "OK", "Accept"}
            case D.CATEGORICAL_MISMATCH:
                q = next(q for q in standard.requirements if q.requirement_id == d.requirement_id)
                assert rows[0].text("result") not in q.allowed_values


def test_validation_detects_tampering(small: DocumentSet) -> None:
    first = small.expected_outcomes[0]
    flipped = first.model_copy(update={"expected_outcome": OC.FAIL})
    tampered = dataclasses.replace(small, expected_outcomes=[flipped, *small.expected_outcomes[1:]])
    assert validate_document_set(tampered)
    dropped = dataclasses.replace(small, defects=small.defects[1:])
    assert any("placed" in p for p in validate_document_set(dropped))


# ----------------------------------------------------------------------- variety


def test_columns_synonyms_formats_and_pages_vary(standard: DocumentSet) -> None:
    for doc_type in DocType:
        docs = [d for d in standard.documents if d.doc_type is doc_type]
        assert {d.fmt for d in docs} == set(DocFormat)
        headers = {c.header for d in docs for c in d.columns}
        assert headers <= BRIEF_SYNONYMS[doc_type]
        orders = {tuple(c.key for c in d.columns) for d in docs}
        assert len(orders) > 3
    coa_headers = {
        c.header for d in standard.documents for c in d.columns if d.doc_type is DocType.COA
    }
    assert coa_headers == BRIEF_SYNONYMS[DocType.COA]
    forced = [d for d in standard.documents if d.document_id in standard.multipage_forced]
    assert len(forced) == standard.config.multipage_pdf_count
    assert all(d.fmt is DocFormat.PDF and (d.pages or 0) >= 2 for d in forced)
    assert {d.doc_type for d in forced} <= set(DocType)


def test_labels_and_unit_spellings_vary(standard: DocumentSet) -> None:
    labels: dict[str, set[str]] = defaultdict(set)
    inline = 0
    for d in standard.documents:
        for r in d.rows:
            labels[r.parameter].add(r.label)
            inline += bool(d.doc_type is DocType.COA and r.text("unit") == "" and r.value)
    assert all(len(v) >= 2 for v in labels.values())
    assert inline > 0  # some units are written inline with the value


def test_documents_are_order_independent() -> None:
    a = build_document_set(with_(SMALL, defect_counts=dict.fromkeys(DefectType, 0)))
    b = build_document_set(
        with_(SMALL, defect_counts=dict.fromkeys(DefectType, 0), coas_per_material=40)
    )
    headers_b = {d.document_id: d.header for d in b.documents}
    for doc in a.documents:
        assert doc.header == headers_b[doc.document_id]

    def strip(ds: DocumentSet) -> list[dict[str, object]]:
        return [q.model_dump(exclude={"provenance"}) for q in ds.requirements]

    assert strip(a) == strip(b)


def test_scientific_formats() -> None:
    from decimal import Decimal

    v = Decimal("2.3E15")
    assert fmt_sci(v, "E") == "2.3E+15"
    assert fmt_sci(v, "x10^") == "2.3x10^15"
    assert fmt_sci(v, "sup") == "2.3\u00d710\u00b9\u2075"
    with pytest.raises(ValueError):
        fmt_sci(Decimal("2.34E15"), "E")
