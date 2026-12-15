"""Document parsing (P3-WP2) against hand-built SYNTHETIC PDF / XLSX fixtures written at test
time, following docs/data/SYNTHETIC_SPEC_DOCUMENTS.md. Offline; no committed binaries."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from parsing_fixtures import Doc, coa_header, spec_header, write_pdf, write_xlsx

from conftest import CTX, T0, VERSION
from domain_contracts.master import MaterialFamily as F
from domain_contracts.master import SpecificationVersion, SpecVersionStatus
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    ComplianceOutcome,
    ExtractionMethod,
    MeasureUnit,
    ReasonCode,
    RequirementStatus,
    SpecMeasurement,
    SpecRequirement,
    ValueKind,
)
from spec_compliance.cli import main
from spec_compliance.parsing import (
    PARSER_NAME,
    ChunkKind,
    DocFormat,
    DocType,
    IssueCode,
    ParseResult,
    Role,
    parse_document,
)
from spec_compliance.rules import Context, evaluate

OC, RC, D = ComplianceOutcome, ReasonCode, Decimal
COA = "CERTIFICATE OF ANALYSIS"
SPEC = "SPECIFICATION"

Rec = Mapping[str, str | None]  # role key -> cell text
KEYS = {
    "Clause": "clause",
    "Section": "clause",
    "Parameter": "param",
    "Item": "param",
    "Test Item": "param",
    "Requirement": "req",
    "Specification": "req",
    "Limit": "req",
    "Standard": "req",
    "Result": "result",
    "Test Result": "result",
    "Measured Value": "result",
    "Unit": "unit",
    "Units": "unit",
    "Critical": "critical",
    "Test Method": "method",
    "Method": "method",
    "Judgement": "judge",
    "Conclusion": "judge",
}

COA_COLUMNS = ["Test Item", "Standard", "Result", "Unit", "Method", "Judgement"]
SPEC_COLUMNS = ["Clause", "Parameter", "Requirement", "Unit", "Critical", "Test Method"]


def rows(columns: Sequence[str], records: Sequence[Rec]) -> list[list[str | None]]:
    return [[r.get(KEYS[c]) for c in columns] for r in records]


def coa(records: Sequence[Rec], columns: Sequence[str] = COA_COLUMNS, **header: str) -> Doc:
    return Doc(COA, coa_header(**header), list(columns), rows(columns, records))


def spec(records: Sequence[Rec], columns: Sequence[str] = SPEC_COLUMNS, **header: str) -> Doc:
    return Doc(SPEC, spec_header(**header), list(columns), rows(columns, records))


def r(param: str, result: str | None, unit: str | None = None, **kw: str | None) -> Rec:
    return {"param": param, "result": result, "unit": unit, **kw}


def s(clause: str, param: str, req: str | None, unit: str | None, crit: str = "Y") -> Rec:
    return {"clause": clause, "param": param, "req": req, "unit": unit, "critical": crit}


# SPEC-GL v2 (SYNTHETIC assumption): the glass requirements used end to end.
GLASS_SPEC = [
    s("4.1", "Thickness", "3.2 +0.2/-0.1", "mm"),
    s("4.2", "Solar transmittance", "≥ 91.5", "%"),
    s("4.3", "Iron content (Fe2O3)", "≤ 120", "ppm", "N"),
    s("4.4", "Surface compressive stress", "≥ 90 MPa", None),
    s("4.5", "Length", "2278 ± 1.0", "mm", "N"),
    s("4.6", "Width", "typ. 1134", "mm", "N"),
]
CLEAN_COA = [
    r("Thickness (mm)", "3.21", "mm", req="3.2 +0.2/-0.1", judge="PASS"),
    r("Solar transmittance", "91.8", "%", req="≥ 91.5", judge="PASS"),
    r("Iron content (Fe2O3)", "<100", "ppm", req="≤ 120", judge="PASS"),
    r("Surface compressive stress", "105 MPa", None, judge="PASS"),  # inline unit
    r("Length", "2278.4", "mm", judge="PASS"),
    r("Width", "1134", "mm", judge="PASS"),
]

Parse = Callable[..., ParseResult]


@pytest.fixture
def parse() -> Parse:
    def _parse(path: Path, **kw: object) -> ParseResult:
        kw.setdefault("data_origin", DataOrigin.SYNTHETIC)
        kw.setdefault("recorded_at", T0)
        return parse_document(path, **kw)  # type: ignore[arg-type]

    return _parse


Writer = Callable[[Path, Doc], Path]
WRITERS: dict[str, Writer] = {
    "pdf-ruled": lambda d, doc: write_pdf(d / "doc.pdf", doc, ruled=True),
    "pdf-words": lambda d, doc: write_pdf(d / "doc.pdf", doc, ruled=False),
    "xlsx": lambda d, doc: write_xlsx(d / "doc.xlsx", doc),
}


@pytest.fixture(params=sorted(WRITERS))
def write(request: pytest.FixtureRequest, tmp_path: Path) -> Callable[[Doc], Path]:
    writer = WRITERS[request.param]
    return lambda doc: writer(tmp_path, doc)


def approve(reqs: Sequence[SpecRequirement]) -> list[SpecRequirement]:
    """Test stand-in for the human approval workflow (workflow.py): status only."""
    return [q.model_copy(update={"status": RequirementStatus.APPROVED}) for q in reqs]


def verdict_of(
    reqs: Sequence[SpecRequirement],
    ms: Sequence[SpecMeasurement],
    version: SpecificationVersion = VERSION,
    ctx: Context = CTX,
) -> tuple[ComplianceOutcome, dict[str, tuple[ComplianceOutcome, ReasonCode]]]:
    ev = evaluate(version.spec_id, [version], approve(reqs), ms, [], ctx)
    return ev.verdict.outcome, {c.parameter: (c.outcome, c.reason) for c in ev.checks}


# ------------------------------------------------------------------------------------ COA


class TestCoa:
    def test_clean_glass_coa(self, write: Callable[[Doc], Path], parse: Parse) -> None:
        res = parse(write(coa(CLEAN_COA)), family=F.SOLAR_GLASS)
        rep = res.report
        assert rep.ok, rep.errors
        meta = rep.metadata
        assert meta.doc_type is DocType.COA
        assert (meta.document_id, meta.supplier_id, meta.material_id, meta.lot_id) == (
            "COA-GL-0001",
            "SUP-1",
            "MAT-GL-001",
            "LOT-1",
        )
        assert (meta.spec_id, meta.spec_version) == ("SPEC-GL", "2")
        assert (meta.production_date, meta.issue_date) == (date(2026, 11, 20), date(2026, 11, 22))
        assert meta.family is F.SOLAR_GLASS and meta.family_source == "argument"
        assert rep.table_count == 1 and rep.data_rows == 6 and rep.measurements == 6
        got = {m.parameter: (m.text_value, m.unit_text) for m in res.measurements}
        assert got == {
            "glass.thickness": ("3.21", "mm"),
            "glass.transmittance": ("91.8", "%"),
            "glass.iron_content": ("<100", "ppm"),
            "glass.surface_compressive_stress": ("105 MPa", None),
            "glass.length": ("2278.4", "mm"),
            "glass.width": ("1134", "mm"),
        }
        for m in res.measurements:
            assert m.extraction_method is ExtractionMethod.DETERMINISTIC_PARSER
            assert m.value is None and m.raw_text == m.text_value
            assert m.provenance.data_origin is DataOrigin.SYNTHETIC
            assert m.provenance.generated_by == PARSER_NAME
            assert m.evidence.document_id == "COA-GL-0001"
        # supplier's judgement and copy of the spec are reported as ignored
        ignored = {c.role: c.reason for c in rep.ignored_columns}
        assert "never used for compliance" in ignored[Role.JUDGEMENT]
        assert Role.REQUIREMENT in ignored and Role.METHOD in ignored

    def test_evidence_locators(self, tmp_path: Path, parse: Parse) -> None:
        pdf = parse(write_pdf(tmp_path / "c.pdf", coa(CLEAN_COA)), family=F.SOLAR_GLASS)
        m = pdf.measurements[0]
        assert m.evidence.page == 1 and m.evidence.sheet is None
        assert m.evidence.text_span == "Thickness (mm) | 3.2 +0.2/-0.1 | 3.21 | mm | PASS"
        xlsx = parse(write_xlsx(tmp_path / "c.xlsx", coa(CLEAN_COA)), family=F.SOLAR_GLASS)
        m = xlsx.measurements[0]
        # header block = 8 rows, 1 blank row, table header in row 10 -> first data row 11;
        # Result is the third column (C).
        assert (m.evidence.sheet, m.evidence.cell, m.evidence.page) == ("COA", "C11", None)
        assert xlsx.report.metadata.format is DocFormat.XLSX

    @pytest.mark.parametrize("ruled", [True, False])
    def test_pdf_header_block_drawn_as_grid_touching_the_table(
        self, ruled: bool, tmp_path: Path, parse: Parse
    ) -> None:
        path = write_pdf(tmp_path / "g.pdf", coa(CLEAN_COA), ruled=ruled, header_grid=True)
        res = parse(path, family=F.SOLAR_GLASS)
        assert res.report.ok, res.report.errors
        meta = res.report.metadata
        assert (meta.document_id, meta.supplier_id, meta.lot_id) == (
            "COA-GL-0001",
            "SUP-1",
            "LOT-1",
        )
        assert meta.doc_type is DocType.COA and res.report.measurements == 6

    @pytest.mark.parametrize(
        "columns",
        [
            ["Measured Value", "Units", "Parameter", "Conclusion"],
            ["Unit", "Test Result", "Item", "Specification", "Test Method"],
            ["Judgement", "Result", "Test Item", "Units", "Standard"],
        ],
    )
    def test_column_order_and_synonyms(
        self, columns: list[str], write: Callable[[Doc], Path], parse: Parse
    ) -> None:
        res = parse(write(coa(CLEAN_COA, columns)), family=F.SOLAR_GLASS)
        assert res.report.ok, res.report.errors
        got = {m.parameter: (m.text_value, m.unit_text) for m in res.measurements}
        assert got["glass.thickness"] == ("3.21", "mm")
        assert got["glass.surface_compressive_stress"] == ("105 MPa", None)
        assert len(got) == 6

    def test_multi_page_table_with_repeated_header(
        self, write: Callable[[Doc], Path], parse: Parse
    ) -> None:
        samples = [r("Thickness", f"3.{20 + i % 10}", "mm") for i in range(90)]
        res = parse(write(coa([*CLEAN_COA, *samples])), family=F.SOLAR_GLASS)
        rep = res.report
        assert rep.ok, rep.errors
        assert rep.data_rows == 96 and rep.measurements == 96
        assert rep.table_count == 1  # one table, however many pages
        assert not rep.unmapped_labels and not rep.unparseable_rows  # no repeated header row
        if rep.metadata.format is DocFormat.PDF:
            assert rep.page_count >= 2
            assert rep.table_segments == rep.page_count
            pages = {m.evidence.page for m in res.measurements}
            assert pages == set(range(1, rep.page_count + 1))
        thickness = [m for m in res.measurements if m.parameter == "glass.thickness"]
        assert len(thickness) == 91  # samples: several rows share a parameter
        assert len({m.measurement_id for m in res.measurements}) == 96

    def test_empty_result_unmapped_label_and_missing_label(
        self, write: Callable[[Doc], Path], parse: Parse
    ) -> None:
        records = [
            *CLEAN_COA[:2],
            r("Length", None, "mm"),  # EMPTY_RESULT
            r("Colour", "clear", None),  # not in the synonym table
            r("Thicknes", "3.2", "mm"),  # typo: not guessed
            {"param": None, "result": "7", "unit": "mm"},
        ]
        res = parse(write(coa(records)), family=F.SOLAR_GLASS)
        rep = res.report
        assert rep.ok
        assert [m.parameter for m in res.measurements] == ["glass.thickness", "glass.transmittance"]
        assert [(i.code, i.row_index) for i in rep.empty_results] == [(IssueCode.EMPTY_RESULT, 2)]
        assert [(i.text, i.row_index) for i in rep.unmapped_labels] == [
            ("Colour", 3),
            ("Thicknes", 4),
        ]
        assert [(i.code, i.row_index) for i in rep.unparseable_rows] == [
            (IssueCode.MISSING_LABEL, 5)
        ]
        # an empty result never becomes PASS downstream: the requirement has no measurement
        reqs = parse_spec_drafts(write, parse)
        outcome, checks = verdict_of(reqs, res.measurements)
        assert checks["glass.length"] == (OC.UNKNOWN, RC.MISSING_VALUE)
        assert outcome is OC.NEEDS_REVIEW

    def test_text_is_passed_through_exactly(
        self, write: Callable[[Doc], Path], parse: Parse
    ) -> None:
        records = [
            r("Thickness", "3,21", "mm"),  # decimal comma: passed through, flagged by rules
            r("Solar transmittance", "typ. 91.8", "%"),
            r("Iron content", "<0.1", "%"),
            r("Length", "2278.4", "mils"),
            r("Width", "1134", None),
            r("Surface stress", "1.2×10²", "MPa"),
        ]
        res = parse(write(coa(records)), family=F.SOLAR_GLASS)
        got = {m.parameter: (m.text_value, m.unit_text) for m in res.measurements}
        assert got == {
            "glass.thickness": ("3,21", "mm"),
            "glass.transmittance": ("typ. 91.8", "%"),
            "glass.iron_content": ("<0.1", "%"),
            "glass.length": ("2278.4", "mils"),
            "glass.width": ("1134", None),
            "glass.surface_compressive_stress": ("1.2×10²", "MPa"),
        }
        reqs = parse_spec_drafts(write, parse)
        outcome, checks = verdict_of(reqs, res.measurements)
        assert checks["glass.thickness"] == (OC.NEEDS_REVIEW, RC.AMBIGUOUS_NUMBER)
        assert checks["glass.transmittance"] == (OC.NEEDS_REVIEW, RC.TYPICAL_ONLY)
        assert checks["glass.length"] == (OC.NEEDS_REVIEW, RC.UNIT_UNRECOGNISED)
        assert checks["glass.surface_compressive_stress"] == (OC.PASS, RC.WITHIN_LIMITS)
        assert checks["glass.width"] == (OC.INFORMATIONAL, RC.TYPICAL_ONLY)
        assert outcome is OC.NEEDS_REVIEW

    def test_family_inferred_only_when_labels_determine_it(
        self, tmp_path: Path, parse: Parse
    ) -> None:
        path = write_xlsx(tmp_path / "c.xlsx", coa(CLEAN_COA))
        res = parse(path)
        assert res.report.metadata.family is F.SOLAR_GLASS
        assert res.report.metadata.family_source == "inferred from labels"
        assert any("inferred" in w for w in res.report.warnings)
        # "Thickness" alone exists in three families: reported as ambiguous, not guessed
        only = write_xlsx(tmp_path / "t.xlsx", coa([r("Thickness", "3.2", "mm")]))
        res = parse(only)
        assert res.report.metadata.family is None and not res.measurements
        assert res.report.ambiguous_labels[0].candidates == (
            "cell.thickness",
            "encapsulant.thickness",
            "glass.thickness",
        )
        res = parse(only, family=F.ENCAPSULANT_FILM)
        assert [m.parameter for m in res.measurements] == ["encapsulant.thickness"]

    def test_unit_text_oddities_round_trip(
        self, write: Callable[[Doc], Path], parse: Parse, tmp_path: Path
    ) -> None:
        records = [
            r("Film thickness", "450", "µm"),
            r("Volume resistivity", "2.3×10¹³", "Ω·cm"),
            r("Light transmittance", "91.2", "%"),
            r("Gel content", "≥ 85", "%"),
            r("Density", "0.88", "g/cm³"),
            r("Encapsulant type", "POE", None),
        ]
        res = parse(write(coa(records, doc_no="COA-EN-1", material="MAT-EN-1")))
        assert res.report.metadata.family is F.ENCAPSULANT_FILM  # inferred, all labels agree
        got = {m.parameter: (m.text_value, m.unit_text) for m in res.measurements}
        assert got == {
            "encapsulant.thickness": ("450", "µm"),
            "encapsulant.volume_resistivity": ("2.3×10¹³", "Ω·cm"),
            "encapsulant.transmittance": ("91.2", "%"),
            "encapsulant.gel_content": ("≥ 85", "%"),
            "encapsulant.density": ("0.88", "g/cm³"),
            "encapsulant.type": ("POE", None),
        }

    def test_xlsx_superscript_exponent_and_numeric_cell(self, tmp_path: Path, parse: Parse) -> None:
        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "COA"
        for key, value in coa_header(doc_no="COA-EN-2", material="MAT-EN-1"):
            ws.append([key, value])
        ws.append(["Item", "Result", "Unit"])
        ws.append(["Volume resistivity", "1.2×10¹⁵", "Ω·cm"])
        ws.append(["Thickness", 0.45, "mm"])  # a number cell, not text
        wb.save(tmp_path / "n.xlsx")
        res = parse(tmp_path / "n.xlsx", family=F.ENCAPSULANT_FILM)
        got = {m.parameter: (m.text_value, m.unit_text) for m in res.measurements}
        assert got == {
            "encapsulant.volume_resistivity": ("1.2×10¹⁵", "Ω·cm"),
            "encapsulant.thickness": ("0.45", "mm"),
        }
        assert any("non-text cell" in w for w in res.report.warnings)


# ----------------------------------------------------------------------------------- SPEC


def parse_spec_drafts(write: Callable[[Doc], Path], parse: Parse) -> list[SpecRequirement]:
    res = parse(write(spec(GLASS_SPEC)))
    assert res.report.ok and not res.report.unparseable_rows, res.report
    return res.requirements


class TestSpec:
    def test_glass_spec_to_drafts(self, write: Callable[[Doc], Path], parse: Parse) -> None:
        res = parse(write(spec(GLASS_SPEC)))
        rep = res.report
        assert rep.ok, rep.errors
        assert rep.metadata.doc_type is DocType.SPEC
        assert rep.metadata.family is F.SOLAR_GLASS and rep.metadata.family_source == "header"
        assert rep.metadata.effective_date == date(2026, 1, 1)
        assert rep.requirement_drafts == 6 and not rep.measurements
        by = {q.parameter: q for q in res.requirements}
        assert all(q.status is RequirementStatus.DRAFT for q in res.requirements)
        t = by["glass.thickness"]
        assert (t.value_kind, t.nominal, t.tol_minus, t.tol_plus, t.unit) == (
            ValueKind.NOMINAL_TOL,
            D("3.2"),
            D("0.1"),
            D("0.2"),
            MeasureUnit.MILLIMETER,
        )
        assert (t.spec_id, t.spec_version, t.clause_ref) == ("SPEC-GL", "2", "SPEC-GL v2 §4.1")
        assert t.is_critical and t.test_method is None
        tr = by["glass.transmittance"]
        assert (tr.value_kind, tr.lower, tr.lower_inclusive, tr.unit) == (
            ValueKind.MIN,
            D("91.5"),
            True,
            MeasureUnit.PERCENT,
        )
        fe = by["glass.iron_content"]
        assert (fe.value_kind, fe.upper, fe.is_critical) == (ValueKind.MAX, D("120"), False)
        scs = by["glass.surface_compressive_stress"]
        assert (scs.lower, scs.unit) == (D("90"), MeasureUnit.MEGAPASCAL)  # inline unit
        assert by["glass.length"].limits().lower == D("2277.0")
        w = by["glass.width"]
        assert (w.value_kind, w.nominal, w.lower, w.upper) == (
            ValueKind.TYPICAL,
            D("1134"),
            None,
            None,
        )
        assert len({q.requirement_id for q in res.requirements}) == 6

    def test_unparseable_rows_are_reported_not_guessed(
        self, write: Callable[[Doc], Path], parse: Parse
    ) -> None:
        records = [
            s("1", "Thickness", "3.2", "mm"),
            s("2", "Solar transmittance", "≥ 91,5", "%"),
            s("3", "Iron content", "≤ 120", "mils"),
            s("4", "Surface compressive stress", "≥ 90", None),
            s("5", "Length", "2278 ± 1 mm", "%"),
            s("6", "Width", "≥ 1100", "%"),
            s("7", "Glass thickness", "3.2 ± 0.1", "mm", "maybe"),
            s("8", "Glass length", None, "mm"),
            s("9", "Glass width", "1200 ~ 1100", "mm"),
            s("10", "Colour", "clear", None),
        ]
        res = parse(write(spec(records)))
        rep = res.report
        assert rep.ok and not res.requirements
        assert [(i.row_index, i.code) for i in rep.unparseable_rows] == [
            (0, IssueCode.POINT_NOT_A_LIMIT),
            (1, IssueCode.AMBIGUOUS_NUMBER),
            (2, IssueCode.UNIT_UNRECOGNISED),
            (3, IssueCode.UNIT_MISSING),
            (4, IssueCode.UNIT_CONFLICT),
            (5, IssueCode.UNIT_INCOMPATIBLE),
            (6, IssueCode.CRITICAL_FLAG_INVALID),
            (7, IssueCode.VALUE_UNPARSEABLE),
            (8, IssueCode.VALUE_UNPARSEABLE),
        ]
        assert [i.text for i in rep.unmapped_labels] == ["Colour"]

    def test_categorical_and_bin_requirements(self, tmp_path: Path, parse: Parse) -> None:
        cell = spec(
            [
                s("2.1", "Efficiency bin", "25.0-25.2 / 25.2-25.4", None),
                s("2.2", "Cell efficiency", "≥ 25.0", "%"),
                s("2.3", "Wafer thickness", "130 ± 10", "µm", "N"),
            ],
            doc_no="SPEC-DOC-CL-1",
            family="TOPCON_CELL",
            spec="SPEC-CL v1",
        )
        res = parse(write_pdf(tmp_path / "cell.pdf", cell))
        by = {q.parameter: q for q in res.requirements}
        b = by["cell.efficiency_bin"]
        assert (b.value_kind, b.allowed_values, b.unit) == (
            ValueKind.BIN,
            ("25.0-25.2", "25.2-25.4"),
            None,
        )
        assert by["cell.thickness"].unit is MeasureUnit.MICROMETER
        jbox = spec(
            [
                s("3.1", "IP rating", "IP68", "-"),
                s("3.2", "Rated current", "≥ 25", "A"),
                s("3.3", "Ingress protection", "IP68", "mm"),
            ],
            ["Section", "Limit", "Item", "Critical", "Units"],
            doc_no="SPEC-DOC-JB-1",
            family="JUNCTION_BOX",
            spec="SPEC-JB v3",
        )
        res = parse(write_xlsx(tmp_path / "jb.xlsx", jbox))
        ip = res.requirements[0]
        assert (ip.parameter, ip.value_kind, ip.allowed_values) == (
            "jbox.ip_rating",
            ValueKind.CATEGORICAL,
            ("IP68",),
        )
        assert res.requirements[0].clause_ref == "SPEC-JB v3 §3.1"
        assert [i.code for i in res.report.unparseable_rows] == [IssueCode.UNIT_NOT_ALLOWED]

    def test_missing_critical_column_uses_catalogue_default_with_warning(
        self, tmp_path: Path, parse: Parse
    ) -> None:
        doc = spec(GLASS_SPEC, ["Parameter", "Requirement", "Unit"])
        res = parse(write_xlsx(tmp_path / "s.xlsx", doc))
        by = {q.parameter: q for q in res.requirements}
        assert by["glass.thickness"].is_critical and not by["glass.length"].is_critical
        assert by["glass.thickness"].clause_ref == "SPEC-GL v2"
        assert any("no Critical column" in w for w in res.report.warnings)

    def test_duplicate_parameter_rows_are_flagged(self, tmp_path: Path, parse: Parse) -> None:
        doc = spec([*GLASS_SPEC, s("4.7", "Glass thickness", "3.2 ± 0.2", "mm")])
        res = parse(write_xlsx(tmp_path / "s.xlsx", doc))
        assert res.report.requirement_drafts == 7
        assert any("2 requirement rows for glass.thickness" in w for w in res.report.warnings)


# ----------------------------------------------------------------------------- end to end


class TestEndToEnd:
    """Parsed SPEC drafts, approved (test stand-in for the human step), plus parsed COA
    measurements through rules.evaluate give the expected verdict."""

    def test_clean_coa_passes(self, write: Callable[[Doc], Path], parse: Parse) -> None:
        reqs = parse_spec_drafts(write, parse)
        ms = parse(write(coa(CLEAN_COA)), family=F.SOLAR_GLASS).measurements
        outcome, checks = verdict_of(reqs, ms)
        assert outcome is OC.PASS
        assert checks["glass.iron_content"] == (OC.PASS, RC.WITHIN_LIMITS)  # "<100" vs ≤ 120
        assert checks["glass.width"] == (OC.INFORMATIONAL, RC.TYPICAL_ONLY)

    @pytest.mark.parametrize(
        ("thickness_rows", "outcome", "reason"),
        [
            ([r("Thickness", "3.05", "mm", judge="PASS")], OC.FAIL, RC.BELOW_LOWER),
            ([r("Thickness", "3210", "µm")], OC.PASS, RC.WITHIN_LIMITS),
            ([r("Thickness", "3.4", "mm")], OC.PASS, RC.WITHIN_LIMITS),  # inclusive bound
            ([r("Thickness", "3.21", "%")], OC.NEEDS_REVIEW, RC.UNIT_INCOMPATIBLE),
            ([r("Thickness", "3.21", None)], OC.NEEDS_REVIEW, RC.UNIT_MISSING),
            (
                [r("Thickness", v, "mm") for v in ("3.21", "3.45", "3.30")],
                OC.FAIL,
                RC.ABOVE_UPPER,
            ),
        ],
    )
    def test_defects(
        self,
        thickness_rows: list[Rec],
        outcome: ComplianceOutcome,
        reason: ReasonCode,
        write: Callable[[Doc], Path],
        parse: Parse,
    ) -> None:
        reqs = parse_spec_drafts(write, parse)
        ms = parse(write(coa([*thickness_rows, *CLEAN_COA[1:]])), family=F.SOLAR_GLASS)
        verdict, checks = verdict_of(reqs, ms.measurements)
        assert checks["glass.thickness"] == (outcome, reason)
        assert verdict is outcome

    def test_encapsulant_with_unit_oddities(self, tmp_path: Path, parse: Parse) -> None:
        en_spec = spec(
            [
                s("5.1", "Thickness (mm)", "0.45 ± 0.03", "mm"),
                s("5.2", "Volume resistivity", "≥ 1.0×10¹³", "Ω·cm"),
                s("5.3", "Encapsulant type", "POE / EPE", None),
            ],
            doc_no="SPEC-DOC-EN-1",
            family="ENCAPSULANT_FILM",
            spec="SPEC-EN v1",
        )
        en_coa = coa(
            [
                r("Film thickness", "452", "µm"),
                r("Volume resistivity", "2.3×10¹³", "Ω·cm"),
                r("Film type", "EPE", None),
            ],
            doc_no="COA-EN-9",
            material="MAT-EN-1",
            spec="SPEC-EN v1",
        )
        reqs = parse(write_pdf(tmp_path / "s.pdf", en_spec)).requirements
        ms = parse(write_pdf(tmp_path / "c.pdf", en_coa), family=F.ENCAPSULANT_FILM).measurements
        version = replace_version("SPEC-EN", "1")
        ctx = Context("MAT-EN-1", "SUP-1", "P01", T0, "LOT-1")
        outcome, checks = verdict_of(reqs, ms, version, ctx)
        assert checks == {
            "encapsulant.thickness": (OC.PASS, RC.WITHIN_LIMITS),
            "encapsulant.volume_resistivity": (OC.PASS, RC.WITHIN_LIMITS),
            "encapsulant.type": (OC.PASS, RC.ALLOWED),
        }
        assert outcome is OC.PASS

    def test_junction_box_categorical_mismatch_fails(self, tmp_path: Path, parse: Parse) -> None:
        jb_spec = spec(
            [s("3.1", "IP rating", "IP68", None), s("3.2", "Rated current", "≥ 25", "A")],
            doc_no="SPEC-DOC-JB-1",
            family="JUNCTION_BOX",
            spec="SPEC-JB v3",
        )
        jb_coa = coa(
            [r("Protection rating", "IP67", None, judge="PASS"), r("Rated current", "30", "A")],
            doc_no="COA-JB-1",
            material="MAT-JB-1",
            spec="SPEC-JB v3",
        )
        reqs = parse(write_xlsx(tmp_path / "s.xlsx", jb_spec)).requirements
        ms = parse(write_xlsx(tmp_path / "c.xlsx", jb_coa)).measurements
        ctx = Context("MAT-JB-1", "SUP-1", "P01", T0, "LOT-1")
        outcome, checks = verdict_of(reqs, ms, replace_version("SPEC-JB", "3"), ctx)
        assert checks["jbox.ip_rating"] == (OC.FAIL, RC.NOT_ALLOWED)
        assert outcome is OC.FAIL


def replace_version(spec_id: str, version: str) -> SpecificationVersion:
    return replace_model(VERSION, spec_id=spec_id, version=version)


def replace_model(v: SpecificationVersion, **kw: str) -> SpecificationVersion:
    return SpecificationVersion(**(v.model_dump() | kw | {"status": SpecVersionStatus.APPROVED}))


# ------------------------------------------------------------------- document-level errors


class TestDocumentErrors:
    def test_missing_document_number(self, tmp_path: Path, parse: Parse) -> None:
        doc = coa(CLEAN_COA)
        doc.header = [h for h in doc.header if h[0] != "Document No."]
        res = parse(write_xlsx(tmp_path / "c.xlsx", doc))
        assert not res.report.ok and "header 'Document No.' is missing" in res.report.errors
        assert not res.measurements and not res.chunks

    def test_document_type_sources_must_agree(self, tmp_path: Path, parse: Parse) -> None:
        doc = coa(CLEAN_COA)
        doc.title = SPEC  # PDF title says SPECIFICATION, header says Certificate of Analysis
        res = parse(write_pdf(tmp_path / "c.pdf", doc), family=F.SOLAR_GLASS)
        assert any("disagree" in e for e in res.report.errors)
        assert not res.measurements

    def test_missing_supplier_blocks_measurements_but_keeps_chunks(
        self, tmp_path: Path, parse: Parse
    ) -> None:
        doc = coa(CLEAN_COA)
        doc.header = [h for h in doc.header if h[0] != "Supplier ID"]
        res = parse(write_xlsx(tmp_path / "c.xlsx", doc), family=F.SOLAR_GLASS)
        assert "header 'Supplier ID / Supplier' is missing" in res.report.errors
        assert not res.measurements and res.chunks

    def test_conflicting_supplier_keys(self, tmp_path: Path, parse: Parse) -> None:
        doc = coa(CLEAN_COA)
        doc.header.append(("Supplier", "SUP-2"))
        res = parse(write_xlsx(tmp_path / "c.xlsx", doc), family=F.SOLAR_GLASS)
        assert any("disagree" in e for e in res.report.errors) and not res.measurements

    def test_required_column_missing(self, tmp_path: Path, parse: Parse) -> None:
        res = parse(write_xlsx(tmp_path / "c.xlsx", coa(CLEAN_COA, ["Item", "Standard"])))
        assert any("RESULT" in e for e in res.report.errors) and not res.measurements

    def test_family_argument_conflicts_with_header(self, tmp_path: Path, parse: Parse) -> None:
        res = parse(write_xlsx(tmp_path / "s.xlsx", spec(GLASS_SPEC)), family=F.JUNCTION_BOX)
        assert any("Material Family" in e for e in res.report.errors) and not res.requirements

    def test_spec_reference_must_be_id_and_version(self, tmp_path: Path, parse: Parse) -> None:
        res = parse(write_xlsx(tmp_path / "s.xlsx", spec(GLASS_SPEC, spec="SPEC-GL")))
        assert any("<spec_id> v<version>" in e for e in res.report.errors)
        assert not res.requirements

    def test_sheet_name_fallback_and_no_table(self, tmp_path: Path, parse: Parse) -> None:
        path = write_xlsx(tmp_path / "c.xlsx", coa(CLEAN_COA), sheet="Sheet1")
        res = parse(path, family=F.SOLAR_GLASS)
        assert res.report.ok and res.report.measurements == 6
        assert any("first sheet" in w for w in res.report.warnings)
        empty = Doc(COA, coa_header(), ["Remarks"], [["nothing here"]])
        res = parse(write_pdf(tmp_path / "e.pdf", empty))
        assert "no table header row found" in res.report.errors

    def test_unsupported_and_corrupt_files(self, tmp_path: Path, parse: Parse) -> None:
        (tmp_path / "a.docx").write_bytes(b"x")
        assert "unsupported file type" in parse(tmp_path / "a.docx").report.errors[0]
        (tmp_path / "b.pdf").write_bytes(b"%PDF-1.4 not really a pdf")
        res = parse(tmp_path / "b.pdf")
        assert not res.report.ok and res.report.errors[0].startswith("cannot read b.pdf")
        (tmp_path / "c.xlsx").write_bytes(b"PK broken")
        assert parse(tmp_path / "c.xlsx").report.errors[0].startswith("cannot read c.xlsx")


# ------------------------------------------------------------------- chunks, ids, provenance


class TestChunksAndDeterminism:
    def test_chunks(self, write: Callable[[Doc], Path], parse: Parse) -> None:
        doc = coa([*CLEAN_COA, r("Colour", "clear", None)])
        doc.free_text = ["Remarks: synthetic fixture, not a real certificate."]
        res = parse(write(doc), family=F.SOLAR_GLASS)
        kinds = [c.kind for c in res.chunks]
        assert kinds == [ChunkKind.HEADER, *[ChunkKind.TABLE_ROW] * 7, ChunkKind.FREE_TEXT]
        header = res.chunks[0]
        assert "Document No.: COA-GL-0001" in header.text and "Lot No.: LOT-1" in header.text
        rows_ = res.chunks[1:8]
        assert [c.row_index for c in rows_] == list(range(7))
        assert rows_[0].parameter == "glass.thickness" and rows_[6].parameter is None
        assert "Result: 3.21" in rows_[0].text and "Judgement: PASS" in rows_[0].text
        assert res.chunks[-1].text == "Remarks: synthetic fixture, not a real certificate."
        assert [c.ordinal for c in res.chunks] == list(range(9))
        assert len({c.chunk_id for c in res.chunks}) == 9
        assert all(c.document_id == "COA-GL-0001" for c in res.chunks)
        if res.report.metadata.format is DocFormat.XLSX:
            assert rows_[0].locator.sheet == "COA" and rows_[0].locator.cell == "A11:F11"
        else:
            assert rows_[0].locator.page == 1

    def test_ids_are_deterministic_across_runs_and_formats(
        self, tmp_path: Path, parse: Parse
    ) -> None:
        doc = coa(CLEAN_COA)
        results = [
            parse(write_pdf(tmp_path / "a.pdf", doc, ruled=True), family=F.SOLAR_GLASS),
            parse(write_pdf(tmp_path / "a.pdf", doc, ruled=True), family=F.SOLAR_GLASS),
            parse(write_pdf(tmp_path / "b.pdf", doc, ruled=False), family=F.SOLAR_GLASS),
            parse(write_xlsx(tmp_path / "c.xlsx", doc), family=F.SOLAR_GLASS),
        ]
        ids = [[m.measurement_id for m in x.measurements] for x in results]
        assert ids[0] == ids[1] == ids[2] == ids[3]
        assert results[0].measurements == results[1].measurements
        assert [c.chunk_id for c in results[0].chunks] == [c.chunk_id for c in results[1].chunks]
        texts = [[(m.text_value, m.unit_text) for m in x.measurements] for x in results]
        assert texts[0] == texts[2] == texts[3]

    def test_provenance_follows_the_given_origin(self, tmp_path: Path, parse: Parse) -> None:
        path = write_xlsx(tmp_path / "c.xlsx", coa(CLEAN_COA))
        res = parse(path, family=F.SOLAR_GLASS, data_origin=DataOrigin.REAL_OBSERVED)
        p: Provenance = res.measurements[0].provenance
        assert p.data_origin is DataOrigin.REAL_OBSERVED
        assert p.source_reference == "document:COA-GL-0001" and p.recorded_at == T0

    def test_report_is_json_serialisable(self, tmp_path: Path, parse: Parse) -> None:
        doc = coa([*CLEAN_COA, r("Colour", "clear", None), r("Length", None, "mm")])
        res = parse(write_xlsx(tmp_path / "c.xlsx", doc), family=F.SOLAR_GLASS)
        out = json.loads(json.dumps(res.report.to_dict()))
        assert out["ok"] is True and out["metadata"]["doc_type"] == "COA"
        assert out["metadata"]["issue_date"] == "2026-11-22"
        assert out["unmapped_labels"][0]["text"] == "Colour"
        assert out["empty_results"][0]["code"] == "EMPTY_RESULT"


class TestCli:
    def test_parse_prints_json(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        path = write_xlsx(tmp_path / "c.xlsx", coa(CLEAN_COA))
        argv = ["parse", str(path), "--origin", "SYNTHETIC", "--family", "SOLAR_GLASS"]
        code = main([*argv, "--recorded-at", "2026-12-01T08:00:00+00:00", "--records"])
        out = json.loads(capsys.readouterr().out)
        assert code == 0
        assert out["report"]["measurements"] == 6 and len(out["measurements"]) == 6
        assert out["measurements"][0]["provenance"]["recorded_at"] == "2026-12-01T08:00:00Z"
        assert out["chunks"][0]["kind"] == "HEADER"

    def test_parse_error_exit_code(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "x.pdf").write_bytes(b"junk")
        assert main(["parse", str(tmp_path / "x.pdf"), "--origin", "SYNTHETIC"]) == 1
        assert json.loads(capsys.readouterr().out)["report"]["ok"] is False
