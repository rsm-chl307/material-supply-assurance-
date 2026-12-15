"""Raw layout → document metadata, contract records, chunks and the parse report (brief §7).

Deterministic: the same file and arguments give the same ids, records and report.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from pydantic import TypeAdapter, ValidationError

from domain_contracts.base import EntityId
from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    EvidenceRef,
    ExtractionMethod,
    MeasureUnit,
    RequirementStatus,
    SpecMeasurement,
    SpecRequirement,
    ValueKind,
)
from spec_compliance import MODULE_NAME, __version__
from spec_compliance.catalogue import BY_ID
from spec_compliance.parsing.labels import Resolution, SynonymTable
from spec_compliance.parsing.layout import DOCUMENT_TYPES, TITLES, Column, RawDocument, RawRow
from spec_compliance.parsing.model import (
    ChunkKind,
    DocType,
    DocumentChunk,
    DocumentMetadata,
    IgnoredColumn,
    Issue,
    IssueCode,
    Locator,
    ParseReport,
    ParseResult,
    Role,
)
from spec_compliance.units import UnitError, dimension, parse_unit
from spec_compliance.values import Shape, ValueParseError, parse_value

PARSER_NAME = f"{MODULE_NAME}.parsing"
TEXT_SPAN_MAX = 500

# Parameters whose requirement is a set of bin labels (ValueKind.BIN); other parameters
# without a canonical unit are CATEGORICAL.
BIN_PARAMETERS = frozenset({"cell.efficiency_bin"})
# A unit cell with one of these marks "no unit" for a categorical parameter.
NO_UNIT_MARKS = frozenset({"-", "\u2014", "\u2013", "n/a", "na", "none"})  # -, em / en dash
_SET_SPLIT = re.compile(r"\s*(?:/|;|,|\bor\b)\s*", re.IGNORECASE)

_ROLES_BY_TYPE: dict[DocType, frozenset[Role]] = {
    DocType.SPEC: frozenset(
        {Role.CLAUSE, Role.PARAMETER, Role.REQUIREMENT, Role.UNIT, Role.CRITICAL, Role.METHOD}
    ),
    DocType.COA: frozenset(
        {Role.PARAMETER, Role.REQUIREMENT, Role.RESULT, Role.UNIT, Role.METHOD, Role.JUDGEMENT}
    ),
}
_REQUIRED: dict[DocType, tuple[Role, ...]] = {
    DocType.SPEC: (Role.PARAMETER, Role.REQUIREMENT),
    DocType.COA: (Role.PARAMETER, Role.RESULT),
}
_COA_IGNORED_REASON: dict[Role, str] = {
    Role.REQUIREMENT: "supplier's copy of the specification: informational, not used",
    Role.JUDGEMENT: "supplier's judgement: never used for compliance",
    Role.METHOD: "test method: kept in chunks, not part of a measurement",
}
_Problem = Callable[[IssueCode, str], None]
_ENTITY_ID: TypeAdapter[str] = TypeAdapter(EntityId)
_SPEC_REF = re.compile(r"^(?P<spec>\S+)\s+v(?:ersion)?\s*(?P<version>\S+)$", re.IGNORECASE)


def build(
    raw: RawDocument,
    *,
    source_name: str,
    data_origin: DataOrigin,
    recorded_at: datetime,
    family: MaterialFamily | None,
    source_reference: str | None,
    synonyms: SynonymTable,
) -> ParseResult:
    meta = DocumentMetadata(format=raw.format, title=raw.title)
    report = ParseReport(source_name=source_name, metadata=meta, page_count=raw.page_count)
    report.warnings.extend(raw.warnings)
    report.errors.extend(raw.errors)
    result = ParseResult(report=report)
    _metadata(raw, meta, report, family)
    _tables(raw, report)
    if meta.doc_type is None or meta.document_id is None:
        return _finish(result)
    if meta.family is None:
        _infer_family(raw, meta, report, synonyms)

    provenance = Provenance(
        data_origin=data_origin,
        generated_by=PARSER_NAME,
        generator_version=__version__,
        source_reference=source_reference or f"document:{meta.document_id}",
        recorded_at=recorded_at,
    )
    doc_id = meta.document_id
    chunks = result.chunks
    header_text = "\n".join(f"{k}: {v}" for k, v, _ in raw.header)
    if raw.title:
        header_text = f"{raw.title}\n{header_text}" if header_text else raw.title
    if header_text:
        first = raw.header[0][2] if raw.header else Locator(page=1)
        chunks.append(_chunk(doc_id, ChunkKind.HEADER, len(chunks), header_text, first))

    can_emit = not report.errors
    row_index = 0
    for segment in raw.segments:
        roles = [c.role for c in segment.columns]
        for row in segment.rows:
            index = row_index
            row_index += 1
            label = _get(row, roles, Role.PARAMETER)
            resolution = synonyms.resolve(label, meta.family) if label else None
            parameter = resolution.parameter if resolution else None
            chunks.append(
                _chunk(
                    doc_id,
                    ChunkKind.TABLE_ROW,
                    len(chunks),
                    _row_chunk_text(segment.columns, row),
                    row.locator,
                    index,
                    parameter,
                )
            )
            if not _label_ok(label, resolution, index, row, report):
                continue
            assert parameter is not None
            if not can_emit:
                continue
            if meta.doc_type is DocType.COA:
                m = _measurement(row, roles, index, parameter, meta, provenance, report)
                if m is not None:
                    result.measurements.append(m)
            else:
                r = _requirement(row, roles, index, parameter, meta, provenance, report)
                if r is not None:
                    result.requirements.append(r)
    report.data_rows = row_index
    for block in raw.free_text:
        chunks.append(_chunk(doc_id, ChunkKind.FREE_TEXT, len(chunks), block.text, block.locator))
    if meta.doc_type is DocType.SPEC:
        seen: dict[str, int] = {}
        for r in result.requirements:
            seen[r.parameter] = seen.get(r.parameter, 0) + 1
        for parameter, n in sorted(seen.items()):
            if n > 1:
                report.warnings.append(f"{n} requirement rows for {parameter}; review the drafts")
    return _finish(result)


def _finish(result: ParseResult) -> ParseResult:
    r = result.report
    r.measurements = len(result.measurements)
    r.requirement_drafts = len(result.requirements)
    r.chunks = len(result.chunks)
    return result


# ------------------------------------------------------------------------------- metadata


def _metadata(
    raw: RawDocument, meta: DocumentMetadata, report: ParseReport, family: MaterialFamily | None
) -> None:
    values: dict[str, str] = {}
    for key, value, where in raw.header:
        if key in values and values[key] != value:
            report.errors.append(
                f"header {key!r} given twice ({values[key]!r}, {value!r} at {where})"
            )
            continue
        values[key] = value
    meta.header = dict(values)

    # Document type: "Document Type" value, PDF title, XLSX sheet name. All present must agree.
    sources: dict[str, DocType] = {}
    if "Document Type" in values:
        dt = DOCUMENT_TYPES.get(values["Document Type"].strip().upper())
        if dt is None:
            report.errors.append(f"unknown Document Type {values['Document Type']!r}")
        else:
            sources["Document Type"] = dt
    if raw.title is not None:
        sources["title"] = TITLES[raw.title.upper()]
    if raw.sheet_type is not None:
        sources["sheet"] = raw.sheet_type
    kinds = set(sources.values())
    if len(kinds) == 1:
        meta.doc_type = kinds.pop()
    elif kinds:
        report.errors.append(f"document type sources disagree: {sources}")
    else:
        report.errors.append("document type not found (Document Type / title / sheet name)")

    meta.document_id = _entity(values.get("Document No."), "Document No.", report, required=True)
    is_coa = meta.doc_type is DocType.COA
    meta.supplier_id = _either(values, "Supplier ID", "Supplier", report, required=is_coa)
    meta.material_id = _either(values, "Material Code", "Material", report, required=is_coa)
    meta.lot_id = _entity(values.get("Lot No."), "Lot No.", report, required=False)
    if is_coa and meta.lot_id is None and "Lot No." not in values:
        report.warnings.append("COA has no Lot No.")

    spec_ref = values.get("Specification")
    if spec_ref:
        m = _SPEC_REF.match(spec_ref.strip())
        if m and _valid_id(m["spec"]):
            meta.spec_id, meta.spec_version = m["spec"], m["version"]
        else:
            msg = f"Specification {spec_ref!r} is not '<spec_id> v<version>'"
            (report.errors if meta.doc_type is DocType.SPEC else report.warnings).append(msg)
    elif meta.doc_type is DocType.SPEC:
        report.errors.append("SPEC has no Specification header")

    for key in ("Effective Date", "Production Date", "Issue Date"):
        if values.get(key):
            try:
                parsed = date.fromisoformat(values[key].strip())
            except ValueError:
                report.warnings.append(f"{key} {values[key]!r} is not an ISO date")
                continue
            attr = key.lower().replace(" ", "_")
            setattr(meta, attr, parsed)

    header_family = values.get("Material Family")
    hf: MaterialFamily | None = None
    if header_family:
        try:
            hf = MaterialFamily(header_family.strip().upper().replace(" ", "_"))
        except ValueError:
            report.errors.append(f"unknown Material Family {header_family!r}")
    if hf is not None and family is not None and hf is not family:
        report.errors.append(f"Material Family {hf} in the header, but {family} was given")
    elif hf is not None:
        meta.family, meta.family_source = hf, "header"
    elif family is not None:
        meta.family, meta.family_source = family, "argument"
    elif meta.doc_type is DocType.SPEC:
        report.errors.append("SPEC has no Material Family header")


def _valid_id(value: str) -> bool:
    try:
        _ENTITY_ID.validate_python(value)
    except ValidationError:
        return False
    return True


def _entity(value: str | None, key: str, report: ParseReport, *, required: bool) -> str | None:
    if value is None or not value.strip():
        if required:
            report.errors.append(f"header {key!r} is missing")
        return None
    text = value.strip()
    if not _valid_id(text):
        report.errors.append(f"header {key!r} value {text!r} is not a valid id")
        return None
    return text


def _either(
    values: dict[str, str], primary: str, alt: str, report: ParseReport, *, required: bool
) -> str | None:
    a, b = values.get(primary), values.get(alt)
    if a and b and a.strip() != b.strip():
        report.errors.append(f"{primary!r} {a!r} and {alt!r} {b!r} disagree")
        return None
    key = primary if a else alt
    return _entity(a or b, key if (a or b) else f"{primary} / {alt}", report, required=required)


def _infer_family(
    raw: RawDocument, meta: DocumentMetadata, report: ParseReport, synonyms: SynonymTable
) -> None:
    """Only when no family is given: the single family every mapped label belongs to."""
    common: set[MaterialFamily] | None = None
    for segment in raw.segments:
        roles = [c.role for c in segment.columns]
        for row in segment.rows:
            label = _get(row, roles, Role.PARAMETER)
            fams = synonyms.families(label) if label else frozenset()
            if fams:
                common = set(fams) if common is None else common & fams
    if common is not None and len(common) == 1:
        meta.family = common.pop()
        meta.family_source = "inferred from labels"
        report.warnings.append(
            f"no Material Family header or argument; {meta.family} inferred: it is the only "
            "family that contains every mapped label"
        )
    else:
        found = sorted(common or ())
        report.warnings.append(
            f"material family unknown (candidates {found}); labels resolved across all families"
        )


# --------------------------------------------------------------------------------- tables


def _tables(raw: RawDocument, report: ParseReport) -> None:
    doc_type = report.metadata.doc_type
    report.table_segments = len(raw.segments)
    report.extraction_strategy = [s.strategy for s in raw.segments]
    previous: tuple[Role | None, ...] | None = None
    seen_ignored: set[tuple[str, Role | None]] = set()
    for segment in raw.segments:
        roles = tuple(c.role for c in segment.columns)
        if roles != previous:
            report.table_count += 1
        previous = roles
        if doc_type is None:
            continue
        missing = [r for r in _REQUIRED[doc_type] if r not in roles]
        if missing:
            report.errors.append(f"table at {segment.locator} has no {missing} column")
        for role in set(roles):
            if role is not None and roles.count(role) > 1:
                report.errors.append(f"table at {segment.locator} has two {role} columns")
        for col in segment.columns:
            reason: str | None = None
            if col.role is None:
                reason = "column header not recognised"
            elif col.role not in _ROLES_BY_TYPE[doc_type]:
                reason = f"{col.role} column is not used in a {doc_type}"
            elif doc_type is DocType.COA and col.role in _COA_IGNORED_REASON:
                reason = _COA_IGNORED_REASON[col.role]
            if reason is not None and (col.header, col.role) not in seen_ignored:
                seen_ignored.add((col.header, col.role))
                report.ignored_columns.append(IgnoredColumn(col.header, col.role, reason))
    if (
        doc_type is DocType.COA
        and raw.segments
        and not any(Role.UNIT in {c.role for c in s.columns} for s in raw.segments)
    ):
        report.warnings.append("no Unit column: units are only taken from the result cells")
    if (
        doc_type is DocType.SPEC
        and raw.segments
        and not any(Role.CRITICAL in {c.role for c in s.columns} for s in raw.segments)
    ):
        report.warnings.append(
            "no Critical column: drafts use the catalogue's default criticality (review it)"
        )


def _get(row: RawRow, roles: list[Role | None], role: Role) -> str | None:
    if role not in roles:
        return None
    value = row.cells[roles.index(role)]
    return value if value is not None and value.strip() else None


def _label_ok(
    label: str | None,
    resolution: Resolution | None,
    index: int,
    row: RawRow,
    report: ParseReport,
) -> bool:
    if label is None or resolution is None:
        report.unparseable_rows.append(
            Issue(
                IssueCode.MISSING_LABEL, index, row.locator, "row has no parameter label", row.text
            )
        )
        return False
    if resolution.unmapped:
        report.unmapped_labels.append(
            Issue(IssueCode.UNMAPPED_LABEL, index, row.locator, "label not in synonym table", label)
        )
        return False
    if resolution.ambiguous:
        report.ambiguous_labels.append(
            Issue(
                IssueCode.AMBIGUOUS_LABEL,
                index,
                row.locator,
                "label matches several parameters",
                label,
                resolution.candidates,
            )
        )
        return False
    return True


def _row_id(prefix: str, document_id: str, index: int) -> str:
    digest = hashlib.sha256(f"{document_id}|{index}".encode()).hexdigest()[:24]
    return f"{prefix}-{digest}"


def _measurement(
    row: RawRow,
    roles: list[Role | None],
    index: int,
    parameter: str,
    meta: DocumentMetadata,
    provenance: Provenance,
    report: ParseReport,
) -> SpecMeasurement | None:
    result = _get(row, roles, Role.RESULT)
    if result is None:
        report.empty_results.append(
            Issue(IssueCode.EMPTY_RESULT, index, row.locator, f"{parameter}: result cell empty")
        )
        return None
    unit = _get(row, roles, Role.UNIT)
    assert meta.document_id is not None and meta.material_id is not None
    assert meta.supplier_id is not None
    if row.locator.sheet is not None:
        ref = row.cell_refs[roles.index(Role.RESULT)] if row.cell_refs else None
        evidence = EvidenceRef(document_id=meta.document_id, sheet=row.locator.sheet, cell=ref)
    else:
        evidence = EvidenceRef(
            document_id=meta.document_id,
            page=row.locator.page,
            text_span=row.text[:TEXT_SPAN_MAX],
        )
    try:
        return SpecMeasurement(
            measurement_id=_row_id("MEAS", meta.document_id, index),
            document_id=meta.document_id,
            material_id=meta.material_id,
            supplier_id=meta.supplier_id,
            lot_id=meta.lot_id,
            parameter=parameter,
            text_value=result,
            unit_text=unit,
            raw_text=result,
            evidence=evidence,
            extraction_method=ExtractionMethod.DETERMINISTIC_PARSER,
            provenance=provenance,
        )
    except ValidationError as exc:
        report.unparseable_rows.append(
            Issue(IssueCode.CONTRACT_REJECTED, index, row.locator, _first_error(exc), row.text)
        )
        return None


def _requirement(
    row: RawRow,
    roles: list[Role | None],
    index: int,
    parameter: str,
    meta: DocumentMetadata,
    provenance: Provenance,
    report: ParseReport,
) -> SpecRequirement | None:
    assert meta.document_id is not None and meta.spec_id is not None
    assert meta.spec_version is not None and meta.family is not None

    def problem(code: IssueCode, message: str) -> None:
        report.unparseable_rows.append(
            Issue(code, index, row.locator, f"{parameter}: {message}", row.text)
        )

    text = _get(row, roles, Role.REQUIREMENT)
    if text is None:
        problem(IssueCode.VALUE_UNPARSEABLE, "requirement cell empty")
        return None
    unit_cell = _get(row, roles, Role.UNIT)
    definition = BY_ID[parameter]
    fields: dict[str, Any] = {}
    if definition.unit is None:
        if unit_cell is not None and unit_cell.strip().lower() not in NO_UNIT_MARKS:
            problem(IssueCode.UNIT_NOT_ALLOWED, f"categorical parameter has unit {unit_cell!r}")
            return None
        allowed = tuple(v for v in _SET_SPLIT.split(text.strip()))
        if not all(allowed):
            problem(IssueCode.VALUE_UNPARSEABLE, f"empty allowed value in {text!r}")
            return None
        kind = ValueKind.BIN if parameter in BIN_PARAMETERS else ValueKind.CATEGORICAL
        fields["allowed_values"] = allowed
    else:
        try:
            parsed = parse_value(text)
        except ValueParseError as exc:
            code = (
                IssueCode.AMBIGUOUS_NUMBER
                if exc.code == "AMBIGUOUS_NUMBER"
                else IssueCode.VALUE_UNPARSEABLE
            )
            problem(code, f"requirement {text!r} not parsed ({exc.code})")
            return None
        if parsed.shape is Shape.POINT:
            problem(IssueCode.POINT_NOT_A_LIMIT, f"{text!r} is a single value, not a limit")
            return None
        unit = _requirement_unit(parsed.unit_text, unit_cell, definition.unit, problem)
        if unit is None:
            return None
        kind = ValueKind(parsed.shape.value)
        fields |= {
            "unit": unit,
            "lower": parsed.lower,
            "upper": parsed.upper,
            "lower_inclusive": parsed.lower_inclusive,
            "upper_inclusive": parsed.upper_inclusive,
            "nominal": parsed.nominal,
            "tol_minus": parsed.tol_minus,
            "tol_plus": parsed.tol_plus,
        }
        if kind is ValueKind.NOMINAL_TOL or kind is ValueKind.TYPICAL:
            fields["lower"] = fields["upper"] = None
    critical = _critical(_get(row, roles, Role.CRITICAL), definition.critical, roles, problem)
    if critical is None:
        return None
    clause = _get(row, roles, Role.CLAUSE)
    clause_ref = f"{meta.spec_id} v{meta.spec_version}" + (f" §{clause.strip()}" if clause else "")
    try:
        return SpecRequirement(
            requirement_id=_row_id("REQ", meta.document_id, index),
            spec_id=meta.spec_id,
            spec_version=meta.spec_version,
            family=meta.family,
            parameter=parameter,
            value_kind=kind,
            is_critical=critical,
            clause_ref=clause_ref,
            test_method=_get(row, roles, Role.METHOD),
            status=RequirementStatus.DRAFT,
            provenance=provenance,
            **fields,
        )
    except ValidationError as exc:
        problem(IssueCode.CONTRACT_REJECTED, _first_error(exc))
        return None


def _requirement_unit(
    inline: str | None,
    cell: str | None,
    canonical: MeasureUnit,
    problem: _Problem,
) -> MeasureUnit | None:
    units: list[MeasureUnit] = []
    for text in (inline, cell):
        if text is None:
            continue
        try:
            units.append(parse_unit(text))
        except UnitError:
            problem(IssueCode.UNIT_UNRECOGNISED, f"unit {text!r} not recognised")
            return None
    if not units:
        problem(IssueCode.UNIT_MISSING, "no unit in the unit cell or the requirement")
        return None
    if len(set(units)) > 1:
        problem(IssueCode.UNIT_CONFLICT, f"inline unit {inline!r} and unit cell {cell!r} differ")
        return None
    if dimension(units[0]) is not dimension(canonical):
        problem(
            IssueCode.UNIT_INCOMPATIBLE,
            f"unit {units[0]} is not a {dimension(canonical)} unit like {canonical}",
        )
        return None
    return units[0]


def _critical(
    cell: str | None, default: bool, roles: list[Role | None], problem: _Problem
) -> bool | None:
    if cell is None:
        if Role.CRITICAL in roles:
            problem(IssueCode.CRITICAL_FLAG_INVALID, "Critical cell empty")
            return None
        return default
    flag = cell.strip().upper()
    if flag in ("Y", "YES"):
        return True
    if flag in ("N", "NO"):
        return False
    problem(IssueCode.CRITICAL_FLAG_INVALID, f"Critical {cell!r} is not Y / N")
    return None


def _first_error(exc: ValidationError) -> str:
    err = exc.errors()[0]
    return f"contract rejected: {err.get('msg', 'invalid')}"


# --------------------------------------------------------------------------------- chunks


def _row_chunk_text(columns: tuple[Column, ...], row: RawRow) -> str:
    parts = [
        f"{col.header or '?'}: {value}"
        for col, value in zip(columns, row.cells, strict=False)
        if value
    ]
    return " | ".join(parts)


def _chunk(
    document_id: str,
    kind: ChunkKind,
    ordinal: int,
    text: str,
    locator: Locator,
    row_index: int | None = None,
    parameter: str | None = None,
) -> DocumentChunk:
    digest = hashlib.sha256(f"{document_id}|{kind}|{ordinal}".encode()).hexdigest()[:24]
    return DocumentChunk(
        chunk_id=f"CHUNK-{digest}",
        document_id=document_id,
        kind=kind,
        ordinal=ordinal,
        text=text,
        locator=locator,
        row_index=row_index,
        parameter=parameter,
    )
