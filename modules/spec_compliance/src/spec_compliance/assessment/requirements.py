"""Turn the buyer CTQ register into DRAFT ``SpecRequirement`` records for one variant.

The records are drafts: only the approval workflow (a human) makes them rule-engine input.
CTQs the shared contract cannot express are returned separately, so they stay visible and
block a PASS verdict instead of disappearing.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from domain_contracts.master import SpecificationVersion, SpecVersionStatus
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    ActorKind,
    MeasureUnit,
    RequirementStatus,
    SpecRequirement,
    ValueKind,
)
from spec_compliance import MODULE_NAME
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.workflow import Actor, RequirementWorkflow

SYSTEM = Actor("ctq-register-import", ActorKind.SYSTEM)
DEMO_OPERATOR = Actor("synthetic-register-demo-operator", ActorKind.HUMAN)


@dataclass(frozen=True, slots=True)
class RegisterSpec:
    """Requirements of one family variant. ``unsupported``: ctq_id -> why it has no record."""

    spec_id: str
    version: str
    family: str
    variant: str
    drafts: tuple[SpecRequirement, ...]
    attestations: frozenset[str]
    unsupported: Mapping[str, str]
    critical: frozenset[str]
    trial: bool = False  # nothing passes or fails until a person confirmed the reading

    @property
    def ctq_ids(self) -> tuple[str, ...]:
        return tuple(sorted({r.parameter for r in self.drafts} | set(self.unsupported)))


def _limits(comparator: str, req: Mapping[str, Any]) -> dict[str, Any]:
    if comparator == "NOMINAL_TOL":
        plus = Decimal(req["tol_plus"] if "tol_plus" in req else req["tol"])
        minus = Decimal(req["tol_minus"] if "tol_minus" in req else req["tol"])
        return {"nominal": Decimal(req["nominal"]), "tol_minus": minus, "tol_plus": plus}
    keys = {"MIN": ("lower",), "MAX": ("upper",), "RANGE": ("lower", "upper")}[comparator]
    return {k: Decimal(req[k]) for k in keys}


def register_spec(path: Path, family: str, variant: str, at: datetime) -> RegisterSpec:
    data = json.loads(path.read_text("utf-8"))
    if data.get("evidence_class") != "SYNTHETIC":
        raise ValueError("only the SYNTHETIC register is supported; real limits need QA approval")
    fam = data["families"][family]
    if variant not in fam["variants"]:
        raise ValueError(f"{variant!r} is not a registered variant of {family}")
    version = str(data["register_version"])
    spec_id = f"CTQ-{family}-{variant}"
    drafts: list[SpecRequirement] = []
    unsupported: dict[str, str] = {}
    attestations: set[str] = set()
    critical: set[str] = set()
    for c in fam["ctqs"]:
        overrides = c.get("variant_requirements", {})
        if variant in overrides and overrides[variant] is None:
            continue  # not applicable to this variant
        ctq_id = c["ctq_id"]
        if c["criticality"] == "CRITICAL":
            critical.add(ctq_id)
        req = {**c["requirement"], **overrides.get(variant, {})}
        shape: dict[str, Any]
        if c["kind"] == "NUMERIC":
            try:
                unit = MeasureUnit(c["unit"])
            except ValueError:
                unsupported[ctq_id] = f"UNIT_NOT_IN_CONTRACT: {c['unit']}"
                continue
            shape = {
                "value_kind": ValueKind(c["comparator"]),
                "unit": unit,
                **_limits(c["comparator"], req),
            }
        elif c["kind"] == "CATEGORICAL":
            shape = {"value_kind": ValueKind.CATEGORICAL, "allowed_values": tuple(req["allowed"])}
        else:
            attestations.add(ctq_id)
            shape = {"value_kind": ValueKind.CATEGORICAL, "allowed_values": (req["text"],)}
        drafts.append(
            SpecRequirement(
                requirement_id=f"REQ-{ctq_id}-{variant}-{version}",
                spec_id=spec_id,
                spec_version=version,
                family=family,
                parameter=ctq_id,
                is_critical=ctq_id in critical,
                clause_ref=f"CTQ register {version}: {ctq_id}",
                provenance=_provenance(at, f"ctq-register:{version}:{ctq_id}"),
                **shape,
            )
        )
    return RegisterSpec(
        spec_id,
        version,
        family,
        variant,
        tuple(drafts),
        frozenset(attestations),
        unsupported,
        frozenset(critical),
        bool(fam.get("trial", False)),
    )


def specification_version(
    spec: RegisterSpec, effective_from: date, at: datetime
) -> SpecificationVersion:
    return SpecificationVersion(
        spec_id=spec.spec_id,
        version=spec.version,
        status=SpecVersionStatus.APPROVED,
        effective_from=effective_from,
        provenance=_provenance(at, f"spec:{spec.spec_id}"),
    )


def approve_demo(spec: RegisterSpec, at: datetime) -> list[SpecRequirement]:
    """Approve SYNTHETIC limits for a benchmark or local demo (ADR-021); not a QA approval."""
    wf = RequirementWorkflow(four_eyes=False)
    for d in spec.drafts:
        wf.propose(d, SYSTEM, at)
        wf.transition(d.requirement_id, RequirementStatus.REVIEWED, DEMO_OPERATOR, at)
        wf.transition(d.requirement_id, RequirementStatus.APPROVED, DEMO_OPERATOR, at)
    return wf.approved()


def _provenance(at: datetime, ref: str) -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by=MODULE_NAME,
        generator_version=ASSESSMENT_VERSION,
        source_reference=ref,
        recorded_at=at,
    )
