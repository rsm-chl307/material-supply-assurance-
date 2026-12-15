"""Result types of the document parser (P3-WP2).

These are module-internal outputs. The records handed to the rule engine are the shared
contracts ``SpecMeasurement`` and ``SpecRequirement`` (``domain_contracts.spec``); everything
else here is the parse report and the retrieval chunks.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any

from domain_contracts.master import MaterialFamily
from domain_contracts.spec import SpecMeasurement, SpecRequirement


class DocType(StrEnum):
    SPEC = "SPEC"
    COA = "COA"


class DocFormat(StrEnum):
    PDF = "PDF"
    XLSX = "XLSX"


class Role(StrEnum):
    """What a table column means (brief §4)."""

    CLAUSE = "CLAUSE"
    PARAMETER = "PARAMETER"
    REQUIREMENT = "REQUIREMENT"
    RESULT = "RESULT"
    UNIT = "UNIT"
    CRITICAL = "CRITICAL"
    METHOD = "METHOD"
    JUDGEMENT = "JUDGEMENT"


class IssueCode(StrEnum):
    UNMAPPED_LABEL = "UNMAPPED_LABEL"
    AMBIGUOUS_LABEL = "AMBIGUOUS_LABEL"
    EMPTY_RESULT = "EMPTY_RESULT"
    MISSING_LABEL = "MISSING_LABEL"
    VALUE_UNPARSEABLE = "VALUE_UNPARSEABLE"
    AMBIGUOUS_NUMBER = "AMBIGUOUS_NUMBER"
    POINT_NOT_A_LIMIT = "POINT_NOT_A_LIMIT"
    UNIT_MISSING = "UNIT_MISSING"
    UNIT_UNRECOGNISED = "UNIT_UNRECOGNISED"
    UNIT_CONFLICT = "UNIT_CONFLICT"
    UNIT_INCOMPATIBLE = "UNIT_INCOMPATIBLE"
    UNIT_NOT_ALLOWED = "UNIT_NOT_ALLOWED"
    CRITICAL_FLAG_INVALID = "CRITICAL_FLAG_INVALID"
    CONTRACT_REJECTED = "CONTRACT_REJECTED"


@dataclass(frozen=True, slots=True)
class Locator:
    """Where something is in the source: a PDF page, or an XLSX sheet and cell / range."""

    page: int | None = None
    sheet: str | None = None
    cell: str | None = None

    def __str__(self) -> str:
        if self.sheet is not None:
            return f"{self.sheet}!{self.cell}" if self.cell else self.sheet
        return f"page {self.page}" if self.page is not None else "?"


@dataclass(frozen=True, slots=True)
class Issue:
    """A row-level parse problem. Reported, never silently fixed."""

    code: IssueCode
    row_index: int | None
    locator: Locator
    message: str
    text: str | None = None
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IgnoredColumn:
    header: str
    role: Role | None  # None = header text not recognised
    reason: str


@dataclass(slots=True)
class DocumentMetadata:
    document_id: str | None = None
    doc_type: DocType | None = None
    format: DocFormat | None = None
    title: str | None = None
    supplier_id: str | None = None
    material_id: str | None = None
    family: MaterialFamily | None = None
    family_source: str | None = None  # "header" | "argument" | "inferred from labels"
    spec_id: str | None = None
    spec_version: str | None = None
    effective_date: date | None = None
    lot_id: str | None = None
    production_date: date | None = None
    issue_date: date | None = None
    header: dict[str, str] = field(default_factory=dict)  # header block exactly as read


class ChunkKind(StrEnum):
    HEADER = "HEADER"
    TABLE_ROW = "TABLE_ROW"
    FREE_TEXT = "FREE_TEXT"


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    """A structure-aware retrieval unit (input to P3-WP3; no embeddings here)."""

    chunk_id: str
    document_id: str
    kind: ChunkKind
    ordinal: int  # position in the document, 0-based
    text: str
    locator: Locator
    row_index: int | None = None
    parameter: str | None = None


@dataclass(slots=True)
class ParseReport:
    source_name: str
    metadata: DocumentMetadata
    page_count: int = 0  # PDF pages, or 1 for the XLSX sheet read
    table_count: int = 0
    table_segments: int = 0  # table pieces, e.g. one per PDF page of a multi-page table
    extraction_strategy: list[str] = field(default_factory=list)  # per segment: ruled / words
    data_rows: int = 0
    measurements: int = 0
    requirement_drafts: int = 0
    chunks: int = 0
    unmapped_labels: list[Issue] = field(default_factory=list)
    ambiguous_labels: list[Issue] = field(default_factory=list)
    empty_results: list[Issue] = field(default_factory=list)
    unparseable_rows: list[Issue] = field(default_factory=list)
    ignored_columns: list[IgnoredColumn] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)  # document-level: no records were produced

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def unresolved_rows(self) -> int:
        """Rows whose parameter or value could not be resolved (unmapped / ambiguous label,
        unparseable row). For a SPEC document any such row means the parsed requirement set is
        **incomplete**: a check would silently be missing, so it must not support a PASS."""
        return len(self.unmapped_labels) + len(self.ambiguous_labels) + len(self.unparseable_rows)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = _jsonable(asdict(self))
        out["ok"] = self.ok
        return out


@dataclass(slots=True)
class ParseResult:
    report: ParseReport
    measurements: list[SpecMeasurement] = field(default_factory=list)
    requirements: list[SpecRequirement] = field(default_factory=list)  # DRAFT only
    chunks: list[DocumentChunk] = field(default_factory=list)


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, date):
        return value.isoformat()
    return value
