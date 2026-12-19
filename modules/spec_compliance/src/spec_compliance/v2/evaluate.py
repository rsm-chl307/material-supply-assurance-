"""Deterministic evaluation of one v2 lot certificate against one v2 SPEC.

Document gate: the certificate must name the evaluated SPEC document and its variant
(otherwise APPLICABILITY_MISMATCH -> verdict FAIL, no row is trusted); a different SPEC
revision -> NEEDS_REVIEW.

Per structured requirement, in this precedence order:

1. INFORMATIONAL -> INFORMATIONAL (whatever the certificate says, e.g. "PASS").
2. HOLD -> NEEDS_REVIEW (controlled reference absent; a CONFORMS claim is not enough).
3. Row absent -> UNKNOWN (MISSING_VALUE). A missing value can never PASS.
4. Requirement needs the drawing and the certificate's drawing revision differs -> NEEDS_REVIEW.
5. Method blank -> NEEDS_REVIEW; method id / revision differs -> NEEDS_REVIEW.
6. Evidence reference blank -> NEEDS_REVIEW (EVIDENCE_MISSING), also for critical rows.
7. NUMERIC / CATEGORICAL -> the shared rule engine with the APPROVED ``SpecRequirement`` for the
   parameter (no approved requirement -> NEEDS_REVIEW). ATTESTATION -> CONFORMS = PASS,
   NONCONFORMING = FAIL, anything else NEEDS_REVIEW.

Verdict: gate FAIL or any FAIL -> FAIL; any UNKNOWN / NEEDS_REVIEW -> NEEDS_REVIEW; else PASS.
QA keeps final authority.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    ComplianceOutcome,
    EvidenceRef,
    ExtractionMethod,
    RequirementStatus,
    SpecMeasurement,
    SpecRequirement,
)
from spec_compliance import MODULE_NAME, __version__
from spec_compliance.rules import Context, check_requirement
from spec_compliance.v2.model import (
    CoaRow,
    CoaV2,
    GateReason,
    Kind,
    Locator,
    RowCheck,
    SpecV2,
    StructuredRequirement,
    V2Evaluation,
    V2Reason,
)

OC = ComplianceOutcome
FAMILIES = {
    "Solar Glass": MaterialFamily.SOLAR_GLASS,
    "Encapsulant Film": MaterialFamily.ENCAPSULANT_FILM,
    "Aluminum Frame": MaterialFamily.ALUMINUM_FRAME,
    "TOPCon Solar Cell": MaterialFamily.TOPCON_CELL,
    "Junction Box": MaterialFamily.JUNCTION_BOX,
}


def _provenance(at: datetime, ref: str) -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by=MODULE_NAME,
        generator_version=__version__,
        source_reference=ref,
        recorded_at=at,
    )


def material_id(spec: SpecV2) -> str:
    return f"SYN-MAT-{spec.profile}"


def draft_requirement(req: StructuredRequirement, spec: SpecV2, at: datetime) -> SpecRequirement:
    """A DRAFT shared-contract requirement for a NUMERIC / CATEGORICAL row (needs approval)."""
    if req.kind not in (Kind.NUMERIC, Kind.CATEGORICAL) or req.value_kind is None:
        raise ValueError(f"{req.key}: only numeric / categorical rows become SpecRequirement")
    family = FAMILIES.get(spec.family)
    if family is None:
        raise ValueError(f"{spec.document_id}: unknown family {spec.family!r}")
    return SpecRequirement(
        requirement_id=f"REQ2-{req.parameter}",
        spec_id=spec.document_id,
        spec_version=spec.revision,
        family=family,
        parameter=req.parameter,
        value_kind=req.value_kind,
        unit=req.unit,
        lower=req.lower,
        upper=req.upper,
        nominal=req.nominal,
        tol_minus=req.tol_minus,
        tol_plus=req.tol_plus,
        allowed_values=req.allowed_values,
        is_critical=req.critical,
        clause_ref=f"{spec.document_id} Rev {spec.revision} §{req.key}",
        test_method=req.method,
        status=RequirementStatus.DRAFT,
        provenance=_provenance(at, f"document:{spec.source_file}"),
    )


def _evidence(coa: CoaV2, row: CoaRow) -> EvidenceRef:
    loc: Locator = row.locator
    if loc.cell is not None:
        return EvidenceRef(document_id=coa.coa_id, sheet="COA", cell=loc.cell)
    return EvidenceRef(
        document_id=coa.coa_id, page=loc.page or 1, text_span=f"{row.key} {row.result}"[:500]
    )


def _numeric(
    req: StructuredRequirement,
    approved: SpecRequirement | None,
    coa: CoaV2,
    row: CoaRow,
    spec: SpecV2,
    at: datetime,
) -> RowCheck:
    if approved is None or approved.status is not RequirementStatus.APPROVED:
        return RowCheck(
            req.key,
            req.parameter,
            req.kind,
            req.critical,
            OC.NEEDS_REVIEW,
            V2Reason.REQUIREMENT_NOT_APPROVED,
            locator=row.locator,
        )
    measurement = SpecMeasurement(
        measurement_id=f"MEAS2-{coa.coa_id}-{req.key}"[:64],
        document_id=coa.coa_id,
        material_id=material_id(spec),
        supplier_id=coa.supplier or "SYN-SUP-UNKNOWN",
        lot_id=coa.lot or None,
        parameter=req.parameter,
        text_value=row.result,
        unit_text=row.unit or None,
        raw_text=row.result,
        evidence=_evidence(coa, row),
        extraction_method=ExtractionMethod.DETERMINISTIC_PARSER,
        provenance=_provenance(at, f"document:{coa.source_file}"),
    )
    ctx = Context(material_id(spec), measurement.supplier_id, "SYN-PLANT-ANY", at, coa.lot or None)
    check = check_requirement(approved, [measurement], [], ctx)
    return RowCheck(
        req.key,
        req.parameter,
        req.kind,
        req.critical,
        check.outcome,
        check.reason.value,
        check=check,
        locator=row.locator,
    )


def evaluate_coa(
    spec: SpecV2,
    coa: CoaV2,
    approved: Mapping[str, SpecRequirement],
    at: datetime,
) -> V2Evaluation:
    """``approved`` maps parameter -> APPROVED SpecRequirement for numeric / categorical rows."""
    ref_doc, _, ref_rev = coa.spec_reference.partition(" Rev ")
    if ref_doc.strip() != spec.document_id or coa.variant != spec.variant:
        return V2Evaluation(
            coa.coa_id, spec.document_id, OC.FAIL, GateReason.APPLICABILITY_MISMATCH
        )
    gate = GateReason.SPEC_REVISION_MISMATCH if ref_rev.strip() != spec.revision else None
    present = {r.key: r for r in coa.rows}
    drawing_ok = coa.drawing == spec.drawing
    checks: list[RowCheck] = []
    for req in spec.requirements:
        row = present.get(req.key)

        def fixed(
            outcome: OC,
            reason: V2Reason,
            *,
            _r: StructuredRequirement = req,
            _c: CoaRow | None = row,
        ) -> RowCheck:
            return RowCheck(
                _r.key,
                _r.parameter,
                _r.kind,
                _r.critical,
                outcome,
                reason,
                locator=_c.locator if _c else None,
            )

        if req.kind is Kind.INFORMATIONAL:
            checks.append(fixed(OC.INFORMATIONAL, V2Reason.INFORMATIONAL_NOT_JUDGED))
        elif req.kind is Kind.HOLD:
            checks.append(fixed(OC.NEEDS_REVIEW, V2Reason.HOLD_CONTROLLED_REFERENCE))
        elif row is None:
            checks.append(fixed(OC.UNKNOWN, V2Reason.MISSING_VALUE))
        elif req.requires_drawing and not drawing_ok:
            checks.append(fixed(OC.NEEDS_REVIEW, V2Reason.DRAWING_REVISION_MISMATCH))
        elif not row.method:
            checks.append(fixed(OC.NEEDS_REVIEW, V2Reason.METHOD_MISSING))
        elif row.method != req.method:
            checks.append(fixed(OC.NEEDS_REVIEW, V2Reason.METHOD_MISMATCH))
        elif not row.evidence:
            checks.append(fixed(OC.NEEDS_REVIEW, V2Reason.EVIDENCE_MISSING))
        elif req.kind in (Kind.NUMERIC, Kind.CATEGORICAL):
            checks.append(_numeric(req, approved.get(req.parameter), coa, row, spec, at))
        else:
            text = " ".join(row.result.split()).upper()
            if text == "CONFORMS":
                checks.append(fixed(OC.PASS, V2Reason.ATTESTED))
            elif text == "NONCONFORMING":
                checks.append(fixed(OC.FAIL, V2Reason.NOT_CONFORMING))
            else:
                checks.append(fixed(OC.NEEDS_REVIEW, V2Reason.UNRECOGNISED_ATTESTATION))
    outcomes = {c.outcome for c in checks}
    if OC.FAIL in outcomes:
        verdict = OC.FAIL
    elif outcomes & {OC.UNKNOWN, OC.NEEDS_REVIEW} or gate is not None:
        verdict = OC.NEEDS_REVIEW
    elif OC.PASS in outcomes:
        verdict = OC.PASS
    else:
        verdict = OC.NEEDS_REVIEW  # nothing judged: never PASS
    critical = tuple(
        c.key for c in checks if c.critical and c.outcome not in (OC.PASS, OC.INFORMATIONAL)
    )
    if verdict is OC.PASS and critical:  # defensive: mirrors ComplianceVerdict's invariant
        verdict = OC.NEEDS_REVIEW
    return V2Evaluation(coa.coa_id, spec.document_id, verdict, gate, checks, critical)
