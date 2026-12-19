"""Buyer CTQ register: the indicators the company cares about most, per material family.

The register is authored data (``ctq_register.json``). It is the extraction target of the v3
benchmark and the source of the synthetic buyer requirements. ``validate_register`` fails closed
on any structural problem so a broken register cannot silently produce a corpus.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

REGISTER_PATH = Path(__file__).with_name("ctq_register.json")
CRITICALITIES = ("CRITICAL", "MAJOR", "MINOR")
COMPARATORS = ("MIN", "MAX", "RANGE", "NOMINAL_TOL", "CATEGORICAL", "ATTESTATION")
KINDS = ("NUMERIC", "CATEGORICAL", "ATTESTATION")
NUMERIC_FIELDS = ("lower", "upper", "nominal", "tol")


class RegisterError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Requirement:
    """A synthetic buyer requirement for one CTQ and variant (strings keep authored precision)."""

    lower: str | None = None
    upper: str | None = None
    nominal: str | None = None
    tol: str | None = None
    allowed: tuple[str, ...] = ()
    text: str | None = None

    @staticmethod
    def from_json(data: dict[str, Any]) -> Requirement:
        return Requirement(
            lower=data.get("lower"),
            upper=data.get("upper"),
            nominal=data.get("nominal"),
            tol=data.get("tol"),
            allowed=tuple(data.get("allowed", ())),
            text=data.get("text"),
        )

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {k: getattr(self, k) for k in NUMERIC_FIELDS if getattr(self, k)}
        if self.allowed:
            out["allowed"] = list(self.allowed)
        if self.text:
            out["text"] = self.text
        return out


@dataclass(frozen=True, slots=True)
class Ctq:
    ctq_id: str
    family: str
    name: str
    aliases_en: tuple[str, ...]
    aliases_zh: tuple[str, ...]
    criticality: str
    kind: str
    comparator: str
    unit: str
    requirement: Requirement
    supplier_range: tuple[str, str] | None
    context: dict[str, str]
    evidence: tuple[str, ...]
    variant_requirements: dict[str, Requirement | None] = field(default_factory=dict)
    resolution: str | None = None
    anchor_note: str = ""
    anchor_sources: tuple[str, ...] = ()

    def applies_to(self, variant: str) -> bool:
        overrides = self.variant_requirements
        return not (variant in overrides and overrides[variant] is None)

    def requirement_for(self, variant: str) -> Requirement:
        if not self.applies_to(variant):
            raise RegisterError(f"{self.ctq_id} does not apply to {variant}")
        override = self.variant_requirements.get(variant)
        return override if override is not None else self.requirement


@dataclass(frozen=True, slots=True)
class Family:
    code: str
    prefix: str
    label: str
    label_zh: str
    variants: dict[str, str]
    ctqs: tuple[Ctq, ...]


@dataclass(frozen=True, slots=True)
class Register:
    version: str
    status: str
    families: dict[str, Family]

    def ctq(self, ctq_id: str) -> Ctq:
        for fam in self.families.values():
            for c in fam.ctqs:
                if c.ctq_id == ctq_id:
                    return c
        raise KeyError(ctq_id)

    @property
    def count(self) -> int:
        return sum(len(f.ctqs) for f in self.families.values())


def _dec(value: str | None, where: str) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise RegisterError(f"{where}: not a number {value!r}") from exc


def _check_requirement(ctq: Ctq, req: Requirement, where: str) -> None:
    lo, hi = _dec(req.lower, where), _dec(req.upper, where)
    nom, tol = _dec(req.nominal, where), _dec(req.tol, where)
    comp = ctq.comparator
    ok = {
        "MIN": lo is not None and hi is None,
        "MAX": hi is not None and lo is None,
        "RANGE": lo is not None and hi is not None and lo < hi,
        "NOMINAL_TOL": nom is not None and tol is not None and tol > 0,
        "CATEGORICAL": bool(req.allowed),
        "ATTESTATION": bool(req.text),
    }[comp]
    if not ok:
        raise RegisterError(f"{where}: requirement does not fit comparator {comp}")


def load_register(path: Path = REGISTER_PATH) -> Register:
    data = json.loads(path.read_text("utf-8"))
    families: dict[str, Family] = {}
    for code, fam in data["families"].items():
        ctqs = []
        for raw in fam["ctqs"]:
            variants = {
                k: (None if v is None else Requirement.from_json(v))
                for k, v in raw.get("variant_requirements", {}).items()
            }
            rng = raw.get("supplier_range")
            ctqs.append(
                Ctq(
                    ctq_id=raw["ctq_id"],
                    family=code,
                    name=raw["name"],
                    aliases_en=tuple(raw["aliases"]["en"]),
                    aliases_zh=tuple(raw["aliases"]["zh"]),
                    criticality=raw["criticality"],
                    kind=raw["kind"],
                    comparator=raw["comparator"],
                    unit=raw["unit"],
                    requirement=Requirement.from_json(raw["requirement"]),
                    supplier_range=(rng[0], rng[1]) if rng else None,
                    context=dict(raw.get("context", {})),
                    evidence=tuple(raw.get("evidence", ())),
                    variant_requirements=variants,
                    resolution=raw.get("resolution"),
                    anchor_note=raw.get("public_anchor", {}).get("note", ""),
                    anchor_sources=tuple(raw.get("public_anchor", {}).get("sources", ())),
                )
            )
        families[code] = Family(
            code=code,
            prefix=fam["prefix"],
            label=fam["label"],
            label_zh=fam["label_zh"],
            variants=dict(fam["variants"]),
            ctqs=tuple(ctqs),
        )
    register = Register(version=data["register_version"], status=data["status"], families=families)
    validate_register(register, data)
    return register


def validate_register(register: Register, raw: dict[str, Any] | None = None) -> None:
    if register.status != "DRAFT_SYNTHETIC_NOT_APPROVED":
        raise RegisterError("register must stay DRAFT_SYNTHETIC_NOT_APPROVED")
    if raw is not None and raw.get("evidence_class") != "SYNTHETIC":
        raise RegisterError("register must be SYNTHETIC")
    seen: set[str] = set()
    for fam in register.families.values():
        if not fam.variants or not fam.ctqs:
            raise RegisterError(f"{fam.code}: needs variants and CTQs")
        if not any(c.criticality == "CRITICAL" for c in fam.ctqs):
            raise RegisterError(f"{fam.code}: needs at least one CRITICAL CTQ")
        for c in fam.ctqs:
            where = c.ctq_id
            if c.ctq_id in seen:
                raise RegisterError(f"duplicate CTQ {where}")
            seen.add(c.ctq_id)
            if not c.ctq_id.startswith(fam.prefix + "."):
                raise RegisterError(f"{where}: prefix must be {fam.prefix}")
            if c.criticality not in CRITICALITIES or c.kind not in KINDS:
                raise RegisterError(f"{where}: bad criticality/kind")
            if c.comparator not in COMPARATORS:
                raise RegisterError(f"{where}: bad comparator")
            if not c.aliases_en or not c.aliases_zh:
                raise RegisterError(f"{where}: needs English and Chinese aliases")
            if c.kind == "NUMERIC" and (not c.unit or c.supplier_range is None):
                raise RegisterError(f"{where}: numeric CTQ needs unit and supplier_range")
            unknown = set(c.variant_requirements) - set(fam.variants)
            if unknown:
                raise RegisterError(f"{where}: unknown variants {sorted(unknown)}")
            for variant in fam.variants:
                if c.applies_to(variant):
                    _check_requirement(c, c.requirement_for(variant), f"{where}/{variant}")
