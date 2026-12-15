"""In-memory document model, layout rules and ground-truth records (brief §5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from domain_contracts.master import MaterialFamily
from domain_contracts.spec import ComplianceOutcome, ReasonCode
from synthetic_data.documents.config import DefectType, DocFormat, DocType

# ------------------------------------------------------------------------ columns and layout

COLUMN_SYNONYMS: dict[DocType, dict[str, tuple[str, ...]]] = {
    DocType.SPEC: {
        "clause": ("Clause", "Section"),
        "parameter": ("Parameter", "Item", "Test Item"),
        "requirement": ("Requirement", "Specification", "Limit"),
        "unit": ("Unit", "Units"),
        "critical": ("Critical",),
        "method": ("Test Method", "Method"),
    },
    DocType.COA: {
        "parameter": ("Item", "Parameter", "Test Item"),
        "requirement": ("Specification", "Standard"),
        "result": ("Result", "Test Result", "Measured Value"),
        "unit": ("Unit", "Units"),
        "method": ("Test Method", "Method"),
        "judgement": ("Judgement", "Conclusion"),
    },
}

SHEET_NAME: dict[DocType, str] = {DocType.SPEC: "SPEC", DocType.COA: "COA"}
PDF_TITLE: dict[DocType, str] = {
    DocType.SPEC: "SPECIFICATION",
    DocType.COA: "CERTIFICATE OF ANALYSIS",
}
DISCLAIMER_LINE = "SYNTHETIC TEST DOCUMENT - generated data, not a real specification or COA."


@dataclass(frozen=True, slots=True)
class Column:
    key: str  # canonical column key (see COLUMN_SYNONYMS)
    header: str  # synonym written in the document


@dataclass(slots=True)
class Row:
    """One table row. ``cells`` maps column key -> text written (missing key = empty cell)."""

    parameter: str
    label: str
    cells: dict[str, str]
    is_sample: bool = False
    requirement_id: str | None = None
    # construction facts (internal; used by validation, not written to truth)
    value: Decimal | None = None  # declared value in the canonical unit, when numeric

    def text(self, key: str) -> str:
        return self.cells.get(key, "")


@dataclass(slots=True)
class Document:
    document_id: str
    doc_type: DocType
    fmt: DocFormat
    family: MaterialFamily
    material_id: str
    spec_id: str
    spec_version: str
    header: list[tuple[str, str]]
    columns: list[Column]
    rows: list[Row] = field(default_factory=list)
    rows_per_page: int = 28
    supplier_id: str | None = None
    lot_id: str | None = None
    issue_date: date | None = None

    @property
    def relpath(self) -> str:
        return f"documents/{self.doc_type.value.lower()}/{self.document_id}.{self.fmt.value}"

    @property
    def pages(self) -> int | None:
        if self.fmt is not DocFormat.PDF:
            return None
        return max(1, -(-len(self.rows) // self.rows_per_page))

    def page_of(self, row_index: int) -> int:
        return row_index // self.rows_per_page + 1

    # XLSX layout: header block in rows 1..H (A = key, B = value), one blank row, table header,
    # then data rows. Columns start at A.
    @property
    def xlsx_header_row(self) -> int:
        return len(self.header) + 2  # H key rows, one blank row

    def xlsx_cell(self, row_index: int, key: str) -> str:
        col = next(i for i, c in enumerate(self.columns) if c.key == key)
        return f"{_col_letter(col)}{self.xlsx_header_row + 1 + row_index}"

    def row_text(self, row: Row) -> str:
        return " ".join(row.text(c.key) for c in self.columns if row.text(c.key))


def _col_letter(index: int) -> str:
    out = ""
    n = index + 1
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


# ------------------------------------------------------------------------ truth records


class _Truth(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DocumentTruth(_Truth):
    document_id: str
    doc_type: DocType
    format: DocFormat
    path: str
    supplier_id: str | None
    material_id: str
    family: MaterialFamily
    lot_id: str | None
    spec_id: str
    spec_version: str
    pages: int | None
    sheet: str | None
    table_rows: int
    column_headers: tuple[str, ...]
    data_origin: str = "SYNTHETIC"


class CoaRowTruth(_Truth):
    document_id: str
    row_index: int  # 0-based position among the table's data rows
    parameter: str
    label_used: str
    result_text: str  # exactly as written; "" for an empty result cell
    unit_text: str | None  # unit cell text, None when the cell is empty
    judgement_text: str | None
    page: int | None
    sheet: str | None
    cell: str | None  # XLSX result cell
    is_sample: bool
    row_text: str


class SpecRowTruth(_Truth):
    """Addition to the brief: where each SPEC requirement row was written."""

    document_id: str
    row_index: int
    requirement_id: str
    parameter: str
    label_used: str
    requirement_text: str
    unit_text: str | None
    clause_text: str
    critical_text: str
    page: int | None
    sheet: str | None
    cell: str | None  # XLSX requirement cell
    row_text: str


class DefectTruth(_Truth):
    document_id: str
    parameter: str | None
    requirement_id: str | None
    defect_type: DefectType
    note: str


class ExpectedOutcome(_Truth):
    document_id: str
    requirement_id: str
    parameter: str
    expected_outcome: ComplianceOutcome
    expected_reason: ReasonCode
    defect_type: DefectType | None
    is_critical: bool


class ExpectedVerdict(_Truth):
    document_id: str
    expected_outcome: ComplianceOutcome
    spec_id: str
    spec_version: str
    defect_count: int


def expected_verdict(outcomes: list[ComplianceOutcome]) -> ComplianceOutcome:
    """Brief §6: any FAIL -> FAIL; else any UNKNOWN / NEEDS_REVIEW -> NEEDS_REVIEW; else PASS.
    INFORMATIONAL (TYPICAL requirements) does not affect the verdict."""
    if ComplianceOutcome.FAIL in outcomes:
        return ComplianceOutcome.FAIL
    if ComplianceOutcome.UNKNOWN in outcomes or ComplianceOutcome.NEEDS_REVIEW in outcomes:
        return ComplianceOutcome.NEEDS_REVIEW
    return ComplianceOutcome.PASS
