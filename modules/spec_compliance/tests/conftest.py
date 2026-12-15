"""Shared SYNTHETIC fixtures. Values are illustrative, not any supplier's specification."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from domain_contracts.master import MaterialFamily, SpecificationVersion, SpecVersionStatus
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
from spec_compliance.rules import Context

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
PROV = Provenance(
    data_origin=DataOrigin.SYNTHETIC, generated_by="tests", generator_version="0", recorded_at=T0
)
CTX = Context(material_id="MAT-GL-001", supplier_id="SUP-1", plant_id="P01", at=T0, lot_id="LOT-1")
VERSION = SpecificationVersion(
    spec_id="SPEC-GL",
    version="2",
    status=SpecVersionStatus.APPROVED,
    effective_from=date(2026, 1, 1),
    provenance=PROV,
)


def req(
    parameter: str = "glass.thickness", kind: ValueKind = ValueKind.NOMINAL_TOL, **kw: Any
) -> SpecRequirement:
    base: dict[str, Any] = {
        "requirement_id": f"REQ-{parameter}",
        "spec_id": "SPEC-GL",
        "spec_version": "2",
        "family": MaterialFamily.SOLAR_GLASS,
        "parameter": parameter,
        "value_kind": kind,
        "unit": MeasureUnit.MILLIMETER,
        "clause_ref": "SPEC-GL v2 §4",
        "status": RequirementStatus.APPROVED,
        "provenance": PROV,
    }
    if kind is ValueKind.NOMINAL_TOL and "nominal" not in kw:
        base |= {"nominal": Decimal("3.2"), "tol_minus": Decimal("0.1"), "tol_plus": Decimal("0.2")}
    return SpecRequirement(**(base | kw))


_n = 0


def meas(
    raw: str,
    parameter: str = "glass.thickness",
    *,
    value: str | None = None,
    unit: str | None = None,
    method: ExtractionMethod = ExtractionMethod.DETERMINISTIC_PARSER,
    **kw: Any,
) -> SpecMeasurement:
    global _n
    _n += 1
    base: dict[str, Any] = {
        "measurement_id": f"M-{_n}",
        "document_id": "COA-1",
        "material_id": CTX.material_id,
        "supplier_id": CTX.supplier_id,
        "lot_id": CTX.lot_id,
        "parameter": parameter,
        "raw_text": raw,
        "evidence": EvidenceRef(document_id="COA-1", page=1, text_span=raw),
        "extraction_method": method,
        "provenance": PROV,
    }
    if value is not None:
        base |= {"value": Decimal(value), "unit_text": unit}
    else:
        base |= {"text_value": raw, "unit_text": unit}
    return SpecMeasurement(**(base | kw))
