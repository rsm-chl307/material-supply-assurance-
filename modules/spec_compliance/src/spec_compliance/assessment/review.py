"""Human review of one assessed document (MVP step 7), as rules over an append-only event list.

    UPLOADED -> MATERIAL_CONFIRMED -> REVIEWED (per CTQ, repeatable) -> SIGNED_OFF

A reviewer confirms a reading, corrects a value, judges a written statement or asks the supplier;
the rule engine then decides again. The reviewer sets an outcome in one case only: where a value
is partly inside the requirement the rules cannot decide, and a person may fail it (ADR-062) or
accept it as different from the specification (ADR-063). The current state is always
derived from the events, so nothing is overwritten. This module holds rules only: storage and
identity belong to the backend. A sign-off here is a local review record, not the authoritative
QA verdict (backend ``spec_authority``, which needs an authenticated QA user).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any

from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    ComplianceOutcome,
    EvidenceRef,
    ExtractionMethod,
    MeasureUnit,
    ReasonCode,
    SpecMeasurement,
    SpecRequirement,
    ValueKind,
)
from spec_compliance import MODULE_NAME
from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.bridge import (
    SUPPLIER_GENRES,
    Assessment,
    Finding,
    assess,
    overall,
)
from spec_compliance.assessment.plausibility import (
    implausible,
    load_category_forms,
    register_ranges,
)
from spec_compliance.assessment.products import extract_own
from spec_compliance.assessment.requirements import (
    RegisterSpec,
    approve_demo,
    register_spec,
    specification_version,
)
from spec_compliance.rules import Context
from spec_compliance.units import UnitError, convert, parse_unit
from spec_compliance.v3.extract import Extraction, Query
from spec_compliance.v3.reader import Document, read_document
from spec_compliance.v3.register import load_register, skeleton
from spec_compliance.values import (
    ParsedValue,
    Shape,
    ValueParseError,
    normalise_text,
    parse_value,
)

OC = ComplianceOutcome
# Reasons of a finding that a person, not the rules, decided.
JUDGED_NOT_MET = "JUDGED_NOT_MET"
JUDGED_MET = "JUDGED_MET"  # accepted although a part is outside: never shown as a plain pass


class ReviewError(ValueError):
    """A command the current state or the rules do not allow."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Action(StrEnum):
    CONFIRM = "CONFIRM"  # the system read the document correctly
    CORRECT = "CORRECT"  # the document says something else: value + location
    JUDGE = "JUDGE"  # a written statement meets / does not meet the requirement
    ASK_SUPPLIER = "ASK_SUPPLIER"


def actor_key(name: str) -> str:
    """Comparison key of a person's name, so spelling variants cannot bypass four eyes."""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


@dataclass(frozen=True, slots=True)
class Choice:
    """What the user confirmed about the document before anything is extracted."""

    family: str
    variant: str
    genre: str
    product: str
    lot: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("family", "variant", "genre", "product", "lot")}


@dataclass(slots=True)
class CaseState:
    status: str = "EMPTY"
    seq: int = 0
    choice: Choice | None = None
    confirmed_at: datetime | None = None
    confirmed_by: str | None = None
    supplier: str | None = None  # asked only for a material in trial mode
    register: str | None = None  # SHA-256 of the material settings the confirmation used
    reviews: dict[str, dict[str, Any]] = field(default_factory=dict)  # ctq_id -> latest event
    doubted: frozenset[str] = frozenset()  # read by the rules, not confirmed by the second reading
    sign_off: dict[str, Any] | None = None


def fold(events: Sequence[Mapping[str, Any]]) -> CaseState:
    """Current state from the event list. A new material confirmation voids earlier reviews."""
    s = CaseState()
    for e in events:
        if s.sign_off is not None:
            raise ReviewError("SIGNED_OFF", "events after the sign-off")
        kind, data = e["type"], e["data"]
        if (kind == "UPLOADED") != (s.status == "EMPTY"):
            raise ReviewError("BROKEN_HISTORY", f"unexpected {kind}")
        if kind == "UPLOADED":
            s.status = "WAITING_MATERIAL"
        elif kind == "MATERIAL_CONFIRMED":
            s.register = data.get("register")
            s.supplier = data.get("supplier")
            more = ("register", "supplier")
            s.choice = Choice(**{k: v for k, v in data.items() if k not in more})
            s.confirmed_at = datetime.fromisoformat(e["at"])
            s.confirmed_by = e["actor"]
            s.reviews = {}
            s.doubted = frozenset()
            s.status = "IN_REVIEW"
        elif kind == "REVIEWED" and s.choice is not None:
            s.reviews[data["ctq_id"]] = {**data, "actor": e["actor"], "at": e["at"]}
        elif kind == "SECOND_READING" and s.choice is not None:
            s.doubted = frozenset(data["doubted"])
        elif kind == "SIGNED_OFF" and s.choice is not None:
            s.sign_off = {**data, "actor": e["actor"], "at": e["at"]}
            s.status = "SIGNED_OFF"
        else:
            raise ReviewError("BROKEN_HISTORY", f"unexpected {kind}")
        s.seq = int(e["seq"])
    return s


# --- assessment ------------------------------------------------------------------------------


@lru_cache(maxsize=8)
def cached_document(path: Path) -> Document:
    """Stored uploads never change, so reading them once per process is safe."""
    return read_document(path)


@lru_cache(maxsize=32)
def _extract(path: Path, register: Path, choice: Choice) -> tuple[Extraction, ...]:
    query = Query({choice.family: choice.variant}, choice.product, choice.genre, choice.lot)
    return tuple(extract_own(cached_document(path), register, query))


def extractions(path: Path, register: Path, choice: Choice) -> tuple[Query, tuple[Extraction, ...]]:
    """What the rules read, before any review."""
    query = Query({choice.family: choice.variant}, choice.product, choice.genre, choice.lot)
    return query, _extract(path, register, choice)


def forget_documents() -> None:
    """Drop every document kept in memory, for a caller that deletes the files."""
    cached_document.cache_clear()
    _extract.cache_clear()


@lru_cache(maxsize=32)
def _spec(
    register: Path, family: str, variant: str, at: datetime
) -> tuple[RegisterSpec, tuple[SpecRequirement, ...]]:
    spec = register_spec(register, family, variant, at)
    return spec, tuple(approve_demo(spec, at))


def check_choice(
    path: Path, register: Path, choice: Choice, *, product_missing_ok: bool = False
) -> None:
    families = load_register(register)
    if choice.family not in families:
        raise ReviewError("UNKNOWN_MATERIAL", "not a registered material")
    if choice.variant not in families[choice.family].variants:
        raise ReviewError("UNKNOWN_VARIANT", "not a registered variant of this material")
    if choice.genre not in SUPPLIER_GENRES:
        raise ReviewError("NOT_SUPPLIER_EVIDENCE", "only supplier documents can be assessed")
    if not choice.product.strip():
        raise ReviewError("PRODUCT_REQUIRED", "the product code is required")
    if not product_missing_ok:
        want = skeleton(choice.product)
        if not any(want in skeleton(r.text) for r in cached_document(path).rows):
            raise ReviewError("PRODUCT_NOT_FOUND", "the product code is not in the document")


def assess_case(
    document_id: str, path: Path, register: Path, state: CaseState, origin: DataOrigin
) -> Assessment:
    if state.choice is None or state.confirmed_at is None:
        raise ReviewError("MATERIAL_NOT_CONFIRMED", "confirm the material first")
    c, at = state.choice, state.confirmed_at
    spec, approved = _spec(register, c.family, c.variant, at)
    ctx = Context(f"MAT-{c.family}", "SUP-LOCAL", "PLANT-LOCAL", at)
    reqs = {r.parameter: r for r in approved}
    manual = {
        ctq: _measurement(document_id, reqs[ctq], r, ctx, origin)
        for ctq, r in state.reviews.items()
        if r["action"] in (Action.CORRECT, Action.JUDGE)
    }
    result = assess(
        document_id,
        c.genre,
        [_doubt(e) if e.ctq_id in state.doubted else e for e in _extract(path, register, c)],
        spec,
        [specification_version(spec, date(2025, 1, 1), at)],
        approved,
        ctx,
        ranges=register_ranges(register),
        category_forms=load_category_forms(),
        data_origin=origin,
        recorded_at=at,
        target_product=c.product,
        manual=manual,
        confirmed={k for k, r in state.reviews.items() if r["action"] == Action.CONFIRM},
    )
    return _with_judgements(result, state)


def may_be_judged(f: Finding) -> bool:
    """The value is read, but only a part of what it allows meets the requirement: a promised
    minimum of 35 A against 40 A. The rules cannot decide this; a person may."""
    return f.outcome is OC.NEEDS_REVIEW and f.reason == ReasonCode.PARTIAL_OVERLAP


def _with_judgements(result: Assessment, state: CaseState) -> Assessment:
    """A person's decision about such a value (ADR-062, ADR-063). ``check`` and ``verdict`` stay
    what the rule engine said, so the history shows who decided."""
    judged = {
        k: r["meets"]
        for k, r in state.reviews.items()
        if r["action"] in (Action.CORRECT, Action.CONFIRM) and r.get("meets") is not None
    }

    def decide(f: Finding) -> Finding:
        if f.ctq_id not in judged or not may_be_judged(f):
            return f
        if judged[f.ctq_id]:
            return replace(f, outcome=OC.PASS, reason=JUDGED_MET)
        return replace(f, outcome=OC.FAIL, reason=JUDGED_NOT_MET)

    findings = tuple(decide(f) for f in result.findings)
    if findings == result.findings:
        return result
    return replace(result, outcome=overall(findings), findings=findings)


def _doubt(e: Extraction) -> Extraction:
    """The rules read it, the AI read something else or nothing: neither reading may decide."""
    return replace(e, status="NEEDS_REVIEW", value=None, reason="SECOND_READING_DIFFERS")


def _measurement(
    document_id: str, req: SpecRequirement, r: Mapping[str, Any], ctx: Context, origin: DataOrigin
) -> SpecMeasurement:
    fields: dict[str, Any]
    if r["action"] == Action.JUDGE:
        fields = {"text_value": req.allowed_values[0] if r["meets"] else "NOT ACCEPTED"}
    elif req.unit is None:
        fields = {"text_value": r["value"]}
    else:
        p = parse_value(r["value"])
        unit = p.unit_text or MeasureUnit.DIMENSIONLESS.value
        fields = {"unit_text": unit}
        fields |= {"value": p.lower} if p.shape is Shape.POINT else {"text_value": r["value"]}
    return SpecMeasurement(
        measurement_id=f"MAN-{document_id[:32]}-{req.parameter}",
        document_id=document_id,
        material_id=ctx.material_id,
        supplier_id=ctx.supplier_id,
        lot_id=ctx.lot_id,
        parameter=req.parameter,
        raw_text=r.get("value") or r["reason"],
        evidence=EvidenceRef(
            document_id=document_id,
            page=r.get("page"),
            cell=r.get("cell"),
            text_span=f"Reviewer {r['actor']}: {r['reason']}"[:500],
        ),
        extraction_method=ExtractionMethod.MANUAL,
        provenance=Provenance(
            data_origin=origin,
            generated_by=MODULE_NAME,
            generator_version=ASSESSMENT_VERSION,
            source_reference=f"document:{document_id}",
            recorded_at=datetime.fromisoformat(r["at"]),
        ),
        **fields,
    )


# --- commands: validate and return the event data --------------------------------------------


def allowed_actions(result: Assessment, ctq_id: str, *, attestation: bool) -> list[Action]:
    f = next((x for x in result.findings if x.ctq_id == ctq_id), None)
    if f is None:
        raise ReviewError("UNKNOWN_CTQ", "no such item for this material")
    out = [Action.JUDGE] if attestation else [Action.CORRECT]
    # Confirming is meaningful only when the reading itself was compared with the limits.
    if f.check and f.check.measurement_ids and f.outcome is not OC.UNKNOWN:
        out.insert(0, Action.CONFIRM)
    return [*out, Action.ASK_SUPPLIER]


def _canonical(p: ParsedValue, unit: MeasureUnit) -> dict[str, Decimal]:
    source = parse_unit(p.unit_text) if p.unit_text else MeasureUnit.DIMENSIONLESS
    return {
        k: convert(v, source, unit)
        for k in ("nominal", "lower", "upper")
        if (v := getattr(p, k)) is not None
    }


def check_value(
    req: SpecRequirement,
    genre: str,
    text: str,
    register: Path,
    *,
    implausible_ok: bool,
    supplier_spec: bool = False,
) -> None:
    """A corrected value must be readable, comparable and plausible (or knowingly unusual).

    ``supplier_spec``: a person has said that the supplier stands by this bare number (ADR-049).
    It can then meet a minimum or a maximum. A requirement with two sides needs a tolerance."""
    if req.unit is None:
        form = load_category_forms().get(req.parameter)
        known = {normalise_text(a) for a in req.allowed_values}
        value = normalise_text(text)
        if value not in known and not (form and form.fullmatch(value)):
            if form is not None:
                raise ReviewError("CATEGORY_NOT_RECOGNISED", "not a recognised category")
            if not implausible_ok:  # an administrator's item has no known form
                raise ReviewError("IMPLAUSIBLE_VALUE", "not one of the accepted values")
        return
    try:
        p = parse_value(text)
        limits = _canonical(p, req.unit)
    except ValueParseError as exc:
        raise ReviewError("VALUE_UNREADABLE", f"cannot read the value ({exc.code})") from None
    except UnitError as exc:
        raise ReviewError("UNIT_MISMATCH", f"the unit must fit {req.unit.value}") from exc
    if p.shape is Shape.TYPICAL:
        raise ReviewError("TYPICAL_ONLY", "a typical value is not evidence")
    if p.shape is Shape.POINT and genre != "COA_OR_CERT":
        if not supplier_spec:
            raise ReviewError("POINT_IS_NOT_A_GUARANTEE", "write the limit, for example >= 80 MPa")
        if req.value_kind not in (ValueKind.MIN, ValueKind.MAX):
            raise ReviewError("POINT_HAS_NO_TOLERANCE", "the document gives no tolerance")
    if not implausible_ok and (
        why := implausible(limits, register_ranges(register)[req.parameter])
    ):
        raise ReviewError("IMPLAUSIBLE_VALUE", why)


def review_data(
    result: Assessment,
    state: CaseState,
    register: Path,
    *,
    ctq_id: str,
    action: Action,
    reason: str,
    value: str | None = None,
    meets: bool | None = None,
    page: int | None = None,
    cell: str | None = None,
    pages: int = 0,
    implausible_ok: bool = False,
    supplier_spec: bool = False,
) -> dict[str, Any]:
    if state.sign_off is not None:
        raise ReviewError("SIGNED_OFF", "the document is signed off")
    if state.choice is None or state.confirmed_at is None:
        raise ReviewError("MATERIAL_NOT_CONFIRMED", "confirm the material first")
    spec, approved = _spec(register, state.choice.family, state.choice.variant, state.confirmed_at)
    attestation = ctq_id in spec.attestations
    if action not in allowed_actions(result, ctq_id, attestation=attestation):
        raise ReviewError("ACTION_NOT_ALLOWED", "this action does not fit the item")
    if not reason.strip():
        raise ReviewError("REASON_REQUIRED", "a reason is required")
    if meets is not None and action is not Action.JUDGE:
        if action is Action.ASK_SUPPLIER:
            raise ReviewError("JUDGEMENT_NOT_ALLOWED", "a question to the supplier decides nothing")
        earlier = state.reviews.get(ctq_id, {})
        if action is Action.CONFIRM and earlier.get("action") == Action.CORRECT:
            # The verdict is about the value a person entered: it must not get lost.
            kept = {k: v for k, v in earlier.items() if k not in ("actor", "at")}
            return kept | {"reason": reason.strip(), "meets": meets}
    data: dict[str, Any] = {"ctq_id": ctq_id, "action": action.value, "reason": reason.strip()}
    if meets is not None:
        data["meets"] = meets
    if action in (Action.CORRECT, Action.JUDGE):
        cell = (cell or "").strip() or None
        if page is None and cell is None:
            raise ReviewError("LOCATION_REQUIRED", "give the page or cell of the value")
        if page is not None and not 1 <= page <= max(pages, 1):
            raise ReviewError("LOCATION_REQUIRED", "the document has no such page")
        data |= {"page": page, "cell": cell}
    if action is Action.JUDGE and meets is None:
        raise ReviewError("JUDGEMENT_REQUIRED", "say whether the statement is sufficient")
    if action is Action.CORRECT:
        req = next((r for r in approved if r.parameter == ctq_id), None)
        if req is None:
            raise ReviewError("ACTION_NOT_ALLOWED", "this item has no comparable requirement")
        text = (value or "").strip()
        check_value(
            req,
            state.choice.genre,
            text,
            register,
            implausible_ok=implausible_ok,
            supplier_spec=supplier_spec,
        )
        data |= {"value": text, "implausible_confirmed": implausible_ok}
    return data


def check_judgement(result: Assessment, data: Mapping[str, Any]) -> None:
    """``result`` includes the new review. A judgement that decides nothing is refused: the rules
    decide alone, or there is no value to judge."""
    if data["action"] == Action.JUDGE or data.get("meets") is None:
        return
    want = JUDGED_MET if data["meets"] else JUDGED_NOT_MET
    if not any(f.ctq_id == data["ctq_id"] and f.reason == want for f in result.findings):
        raise ReviewError("JUDGEMENT_NOT_ALLOWED", "the rules decide this value without a person")


def open_items(result: Assessment, state: CaseState) -> list[str]:
    """Items that still need a person: everything that is not PASS and has no review."""
    return [
        f.ctq_id
        for f in result.findings
        if f.outcome is not OC.PASS and f.ctq_id not in state.reviews
    ]


def sign_off_data(
    result: Assessment, state: CaseState, actor: str, *, four_eyes: bool
) -> dict[str, Any]:
    if state.sign_off is not None:
        raise ReviewError("SIGNED_OFF", "the document is already signed off")
    if left := open_items(result, state):
        raise ReviewError("OPEN_ITEMS", f"{len(left)} items still need a review")
    changed = {
        actor_key(r["actor"])
        for r in state.reviews.values()
        if r["action"] in (Action.CORRECT, Action.JUDGE) or r.get("meets") is not None
    }
    self_approval = actor_key(actor) in changed
    if self_approval and four_eyes:
        raise ReviewError("FOUR_EYES", "a person who changed a value cannot sign off")
    return {
        "outcome": result.outcome.value,
        "outcomes": {f.ctq_id: f.outcome.value for f in result.findings},
        "accepted_deviations": sorted(f.ctq_id for f in result.findings if f.reason == JUDGED_MET),
        "asked_supplier": sorted(
            k for k, r in state.reviews.items() if r["action"] == Action.ASK_SUPPLIER
        ),
        "assessment_version": ASSESSMENT_VERSION,
        "self_approval": self_approval,
        "authority": "LOCAL_REVIEW_NOT_A_QA_VERDICT",
    }


def with_review(state: CaseState, data: Mapping[str, Any], actor: str, at: datetime) -> CaseState:
    """State as it would be after a review, to validate it before it is stored."""
    review = {**data, "actor": actor, "at": at.isoformat()}
    return replace(state, reviews={**state.reviews, data["ctq_id"]: review})
