"""Build synthetic SPEC / COA documents with injected defects and an independent oracle.

Every random draw is keyed by ``(seed, purpose, entity ids)`` (see ``synthetic_data.rng``), so a
document does not depend on generation order. Expected outcomes are derived from how each row
was *constructed* (brief §6); nothing is imported from ``modules/spec_compliance``.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from domain_contracts.master import MaterialFamily, SpecificationVersion, SpecVersionStatus
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    NUMERIC_KINDS,
    ComplianceOutcome,
    ReasonCode,
    RequirementStatus,
    SpecRequirement,
    ValueKind,
)
from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.documents.catalogue import (
    BY_ID,
    FAMILY_CODE,
    Grade,
    ParamDef,
    ReqTemplate,
    grades_for,
)
from synthetic_data.documents.config import DefectType, DocFormat, DocType, DocumentConfig
from synthetic_data.documents.model import (
    COLUMN_SYNONYMS,
    Column,
    DefectTruth,
    Document,
    ExpectedOutcome,
    ExpectedVerdict,
    Row,
    expected_verdict,
)
from synthetic_data.rng import derive_seed, rng_for

OC = ComplianceOutcome
RC = ReasonCode
D = DefectType

# Most constrained defect types are placed first so that exact counts stay satisfiable.
PLACEMENT_ORDER: tuple[DefectType, ...] = (
    D.CENSORED_WITHIN,
    D.CENSORED_STRADDLE,
    D.CATEGORICAL_MISMATCH,
    D.DECIMAL_COMMA,
    D.ALT_UNIT,
    D.OUT_OF_SPEC_HIGH,
    D.OUT_OF_SPEC_LOW,
    D.SUPPLIER_JUDGEMENT_WRONG,
    D.MULTI_SAMPLE_ONE_FAIL,
    D.BOUNDARY_VALUE,
    D.WRONG_DIMENSION_UNIT,
    D.UNKNOWN_UNIT,
    D.MISSING_UNIT,
    D.TYPICAL_REPORTED,
    D.EMPTY_RESULT,
    D.MISSING_PARAMETER,
)
assert set(PLACEMENT_ORDER) == set(DefectType)

JUDGEMENT_WORDS: tuple[tuple[str, str], ...] = (
    ("PASS", "FAIL"),
    ("OK", "NG"),
    ("Accept", "Reject"),
)
TIMES = "\u00d7"  # multiplication sign, as in "1.2 x 10^15" written with the proper symbol
SCI_STYLES_PDF: tuple[str, ...] = (f"{TIMES}10^", "x10^", "E")
SCI_STYLES_XLSX: tuple[str, ...] = (f"{TIMES}10^", "x10^", "E", "sup")
_SUP = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


class DocumentConfigError(ValueError):
    """The configuration cannot be satisfied exactly (fail closed)."""


# ------------------------------------------------------------------------------ number text


def fmt_plain(v: Decimal, decimals: int) -> str:
    q = v.quantize(Decimal(1).scaleb(-decimals))
    if q != v:
        raise ValueError(f"{v} is not exactly representable with {decimals} decimals")
    return format(q, "f")


def fmt_sci(v: Decimal, style: str) -> str:
    e = v.adjusted()
    m = v.scaleb(-e).quantize(Decimal("0.1"))
    if m.scaleb(e) != v:
        raise ValueError(f"{v} is not exactly representable as one-decimal mantissa")
    if style == "E":
        return f"{m}E{e:+d}"
    if style == "sup":
        return f"{m}{TIMES}10{str(e).translate(_SUP)}"
    return f"{m}{style}{e}"


def fmt_free(v: Decimal) -> str:
    """Shortest exact plain decimal (used for converted alternative-unit values)."""
    n = v.normalize()
    return format(n, "f")


@dataclass(frozen=True, slots=True)
class Style:
    """Per-document writing style (all drawn from the document's own random stream)."""

    fmt: DocFormat
    sci: str
    pass_word: str
    fail_word: str
    inline_share: float

    def number(self, v: Decimal, p: ParamDef) -> str:
        return fmt_sci(v, self.sci) if p.sci else fmt_plain(v, p.decimals)

    def limit(self, text: str, p: ParamDef) -> str:
        v = Decimal(text)
        return fmt_sci(v, self.sci) if p.sci else text


# ------------------------------------------------------------------------------ specs


@dataclass(slots=True)
class SpecBundle:
    family: MaterialFamily
    code: str
    material_id: str
    material_name: str
    grade: Grade
    spec_id: str
    version: str
    effective_from_days: int
    version_record: SpecificationVersion
    requirements: list[SpecRequirement]
    templates: dict[str, ReqTemplate]  # parameter -> template
    req_ids: dict[str, str]  # parameter -> requirement_id
    suppliers: list[tuple[str, str]]  # (supplier_id, name)


def _provenance(cfg: DocumentConfig) -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        source_reference=f"synthetic-documents-config:{cfg.sha256()[:16]}",
        generated_by=GENERATOR_NAME,
        generator_version=__version__,
        recorded_at=datetime.combine(cfg.base_date, time(0, 0), tzinfo=UTC),
    )


def _dec(text: str | None) -> Decimal | None:
    return None if text is None else Decimal(text)


def _requirement(
    t: ReqTemplate, p: ParamDef, spec_id: str, version: str, idx: int, prov: Provenance
) -> SpecRequirement:
    numeric = t.kind in NUMERIC_KINDS or t.kind is ValueKind.TYPICAL
    return SpecRequirement(
        requirement_id=f"{spec_id}-V{version}-R{idx + 1:02d}",
        spec_id=spec_id,
        spec_version=version,
        family=p.family,
        parameter=p.parameter,
        value_kind=t.kind,
        unit=p.unit if numeric else None,
        lower=_dec(t.lower) if t.kind in (ValueKind.MIN, ValueKind.RANGE) else None,
        upper=_dec(t.upper) if t.kind in (ValueKind.MAX, ValueKind.RANGE) else None,
        nominal=_dec(t.nominal),
        tol_minus=_dec(t.tol_minus),
        tol_plus=_dec(t.tol_plus),
        allowed_values=t.allowed,
        is_critical=t.critical,
        clause_ref=f"{spec_id} v{version} §4.{idx + 1}",
        test_method=p.method or None,
        status=RequirementStatus.APPROVED,
        provenance=prov,
    )


def build_specs(cfg: DocumentConfig) -> list[SpecBundle]:
    prov = _provenance(cfg)
    out: list[SpecBundle] = []
    for family in MaterialFamily:
        fc = FAMILY_CODE[family]
        grades = grades_for(family)
        suppliers = [
            (f"SYN-SUP-{fc}-{j:02d}", f"Synthetic {fc} Supplier {j:02d}")
            for j in range(1, cfg.suppliers_per_family + 1)
        ]
        for i in range(1, cfg.materials_per_family + 1):
            code = f"{fc}-{i:03d}"
            grade = grades[(i - 1) % len(grades)]
            r = rng_for(cfg.seed, "spec", code)
            spec_id = f"SYN-SPEC-{code}"
            version = str(r.randint(1, 3))
            days_before = r.randint(30, 400)
            record = SpecificationVersion(
                spec_id=spec_id,
                version=version,
                status=SpecVersionStatus.APPROVED,
                effective_from=cfg.base_date - timedelta(days=days_before),
                provenance=prov,
            )
            reqs = [
                _requirement(t, BY_ID[t.parameter], spec_id, version, idx, prov)
                for idx, t in enumerate(grade.requirements)
            ]
            out.append(
                SpecBundle(
                    family=family,
                    code=code,
                    material_id=f"SYN-MAT-{code}",
                    material_name=f"{grade.title} ({code})",
                    grade=grade,
                    spec_id=spec_id,
                    version=version,
                    effective_from_days=days_before,
                    version_record=record,
                    requirements=reqs,
                    templates={t.parameter: t for t in grade.requirements},
                    req_ids={q.parameter: q.requirement_id for q in reqs},
                    suppliers=suppliers,
                )
            )
    return out


# ------------------------------------------------------------------------------ eligibility


def eligible(defect: DefectType, t: ReqTemplate, p: ParamDef) -> bool:
    numeric = t.kind in NUMERIC_KINDS
    lo, hi = t.limits() if numeric else (None, None)
    match defect:
        case D.BOUNDARY_VALUE | D.MISSING_UNIT | D.TYPICAL_REPORTED:
            return numeric
        case D.OUT_OF_SPEC_LOW:
            return numeric and lo is not None
        case D.OUT_OF_SPEC_HIGH:
            return numeric and hi is not None
        case D.MISSING_PARAMETER | D.EMPTY_RESULT:
            return t.kind is not ValueKind.TYPICAL
        case D.ALT_UNIT:
            return numeric and p.alt is not None
        case D.WRONG_DIMENSION_UNIT:
            return numeric and p.wrong_unit is not None
        case D.UNKNOWN_UNIT:
            return numeric and p.unknown_unit is not None
        case D.DECIMAL_COMMA:
            return numeric and not p.sci and p.decimals in (1, 2)
        case D.CENSORED_WITHIN | D.CENSORED_STRADDLE:
            return t.kind is ValueKind.MAX
        case D.CATEGORICAL_MISMATCH:
            return t.kind in (ValueKind.CATEGORICAL, ValueKind.BIN) and bool(t.wrong_values)
        case D.SUPPLIER_JUDGEMENT_WRONG | D.MULTI_SAMPLE_ONE_FAIL:
            return numeric and (lo is not None or hi is not None)
    raise AssertionError(defect)  # pragma: no cover


@dataclass(frozen=True, slots=True)
class CoaSlot:
    coa_id: str
    spec: SpecBundle
    n: int


def assign_defects(
    cfg: DocumentConfig, slots: Sequence[CoaSlot]
) -> tuple[dict[str, dict[str, DefectType]], frozenset[str]]:
    """Place exactly ``defect_counts[type]`` defects; at most ``max_defects_per_coa`` per COA,
    each on a different parameter. COAs without a defect are preferred first, then COAs with
    spare capacity. ``min_clean_coas`` COAs are reserved and never receive a defect."""
    ranked_clean = sorted(slots, key=lambda s: (derive_seed(cfg.seed, "clean", s.coa_id), s.coa_id))
    reserved = frozenset(s.coa_id for s in ranked_clean[: cfg.min_clean_coas])
    assigned: dict[str, dict[str, DefectType]] = {s.coa_id: {} for s in slots}
    for defect in PLACEMENT_ORDER:
        need = cfg.defect_counts[defect]
        ranked = sorted(
            (s for s in slots if s.coa_id not in reserved),
            key=lambda s: (derive_seed(cfg.seed, "defect", defect.value, s.coa_id), s.coa_id),
        )
        for only_empty in (True, False):
            for s in ranked:
                if need == 0:
                    break
                current = assigned[s.coa_id]
                if (only_empty and current) or len(current) >= cfg.max_defects_per_coa:
                    continue
                free = [
                    param
                    for param, t in s.spec.templates.items()
                    if param not in current and eligible(defect, t, BY_ID[param])
                ]
                if not free:
                    continue
                param = min(
                    free,
                    key=lambda q: derive_seed(cfg.seed, "defect-param", defect.value, s.coa_id, q),
                )
                current[param] = defect
                need -= 1
        if need:
            raise DocumentConfigError(
                f"cannot place {cfg.defect_counts[defect]} x {defect.value}: {need} left without "
                "an eligible COA parameter; add materials / COAs or lower the count"
            )
    return assigned, reserved


# ------------------------------------------------------------------------------ rows


@dataclass(slots=True)
class RowSpec:
    result: str
    unit: str
    judgement: str  # "pass" | "fail" | ""
    value: Decimal | None = None


@dataclass(slots=True)
class Construction:
    rows: list[RowSpec]
    outcome: ComplianceOutcome
    reason: ReasonCode
    note: str = ""
    failing_rows: list[int] = field(default_factory=list)


def _clean_value(t: ReqTemplate, p: ParamDef, r: random.Random) -> Decimal:
    assert t.band is not None
    lo_b, hi_b = Decimal(t.band[0]), Decimal(t.band[1])
    q = Decimal(1).scaleb(lo_b.adjusted() - 1) if p.sci else Decimal(1).scaleb(-p.decimals)
    n = int((hi_b - lo_b) / q)
    lo, hi = t.limits() if t.kind in NUMERIC_KINDS else (None, None)
    for _ in range(50):
        v = lo_b + q * r.randint(0, n)
        if (lo is None or v > lo) and (hi is None or v < hi):
            return v
    raise AssertionError(f"band of {t.parameter} is not strictly inside its limits")


def _unit_cells(p: ParamDef, r: random.Random, style: Style, number: str) -> tuple[str, str]:
    """(result text, unit cell) for a correctly-united clean value: unit column or inline."""
    if p.inline and r.random() < style.inline_share:
        return f"{number} {r.choice(p.inline)}", ""
    return number, r.choice(p.spellings)


def _fail_value(t: ReqTemplate, r: random.Random, side: str) -> tuple[Decimal, ReasonCode]:
    lo, hi = t.limits()
    assert t.step is not None
    step = Decimal(t.step) * r.randint(1, 3)
    if side == "low":
        assert lo is not None
        v = lo - step
        if v <= 0:
            raise AssertionError(f"{t.parameter}: step too large for an out-of-spec value")
        return v, RC.BELOW_LOWER
    assert hi is not None
    return hi + step, RC.ABOVE_UPPER


def _side(t: ReqTemplate, r: random.Random) -> str:
    lo, hi = t.limits()
    sides = [s for s, b in (("low", lo), ("high", hi)) if b is not None]
    return r.choice(sides)


def construct(
    defect: DefectType | None,
    t: ReqTemplate,
    p: ParamDef,
    r: random.Random,
    style: Style,
    samples: int,
) -> Construction:
    """Rows for one requirement in one COA, and the outcome their construction implies."""
    kind = t.kind
    if defect is None:
        if kind in (ValueKind.CATEGORICAL, ValueKind.BIN):
            return Construction([RowSpec(r.choice(t.allowed), "", "pass")], OC.PASS, RC.ALLOWED)
        rows: list[RowSpec] = []
        for _ in range(samples if kind in NUMERIC_KINDS else 1):
            v = _clean_value(t, p, r)
            res, unit = _unit_cells(p, r, style, style.number(v, p))
            rows.append(RowSpec(res, unit, "pass", v))
        if kind is ValueKind.TYPICAL:
            return Construction(rows, OC.INFORMATIONAL, RC.TYPICAL_ONLY)
        return Construction(rows, OC.PASS, RC.WITHIN_LIMITS)

    unit = r.choice(p.spellings) if p.spellings else ""
    match defect:
        case D.MISSING_PARAMETER:
            return Construction([], OC.UNKNOWN, RC.MISSING_VALUE, "requirement row omitted")
        case D.EMPTY_RESULT:
            return Construction(
                [RowSpec("", unit, "")], OC.UNKNOWN, RC.MISSING_VALUE, "result cell left empty"
            )
        case D.CATEGORICAL_MISMATCH:
            bad = r.choice(t.wrong_values)
            return Construction(
                [RowSpec(bad, "", "fail")],
                OC.FAIL,
                RC.NOT_ALLOWED,
                f"{bad!r} not in allowed {list(t.allowed)}",
                [0],
            )
        case D.BOUNDARY_VALUE:
            lo, hi = t.limits()
            bound = lo if _side(t, r) == "low" else hi
            assert bound is not None
            res, unit = _unit_cells(p, r, style, style.number(bound, p))
            return Construction(
                [RowSpec(res, unit, "pass", bound)],
                OC.PASS,
                RC.WITHIN_LIMITS,
                f"value exactly on inclusive bound {bound}",
            )
        case D.OUT_OF_SPEC_LOW | D.OUT_OF_SPEC_HIGH | D.SUPPLIER_JUDGEMENT_WRONG:
            side = {D.OUT_OF_SPEC_LOW: "low", D.OUT_OF_SPEC_HIGH: "high"}.get(defect) or _side(t, r)
            v, reason = _fail_value(t, r, side)
            res, unit = _unit_cells(p, r, style, style.number(v, p))
            wrong = defect is D.SUPPLIER_JUDGEMENT_WRONG
            note = f"value {v} {'below lower' if side == 'low' else 'above upper'} bound"
            if wrong:
                note += "; supplier judgement claims PASS"
            return Construction(
                [RowSpec(res, unit, "pass" if wrong else "fail", v)], OC.FAIL, reason, note, [0]
            )
        case D.MULTI_SAMPLE_ONE_FAIL:
            n = max(3, samples)
            bad_at = r.randrange(n)
            rows = []
            reason = RC.WITHIN_LIMITS
            for i in range(n):
                if i == bad_at:
                    v, reason = _fail_value(t, r, _side(t, r))
                    res, unit_i = _unit_cells(p, r, style, style.number(v, p))
                    rows.append(RowSpec(res, unit_i, "fail", v))
                else:
                    v = _clean_value(t, p, r)
                    res, unit_i = _unit_cells(p, r, style, style.number(v, p))
                    rows.append(RowSpec(res, unit_i, "pass", v))
            return Construction(
                rows, OC.FAIL, reason, f"{n} samples, sample {bad_at + 1} out of spec", [bad_at]
            )
        case D.CENSORED_WITHIN | D.CENSORED_STRADDLE:
            _, hi = t.limits()
            assert hi is not None and t.step is not None
            step = Decimal(t.step)
            if defect is D.CENSORED_WITHIN:
                x = hi - step * r.randint(0, 2)
                outcome, reason = OC.PASS, RC.WITHIN_LIMITS
            else:
                x = hi + step * r.randint(1, 3)
                outcome, reason = OC.NEEDS_REVIEW, RC.PARTIAL_OVERLAP
            assert x > 0
            text = r.choice(("<", "< ")) + style.number(x, p)
            return Construction(
                [RowSpec(text, unit, "pass", x)], outcome, reason, f"censored '<{x}' vs max {hi}"
            )

    # Remaining defects all start from a clean, in-spec numeric value.
    v = _clean_value(t, p, r)
    number = style.number(v, p)
    match defect:
        case D.ALT_UNIT:
            assert p.alt is not None
            alt = fmt_free(v * p.alt.factor)
            if r.random() < style.inline_share:
                res, unit = f"{alt} {p.alt.text}", ""
            else:
                res, unit = alt, p.alt.text
            note = f"{alt} {p.alt.text} == {number} {p.unit}"
            return Construction([RowSpec(res, unit, "pass", v)], OC.PASS, RC.WITHIN_LIMITS, note)
        case D.WRONG_DIMENSION_UNIT:
            assert p.wrong_unit is not None
            return Construction(
                [RowSpec(number, p.wrong_unit, "pass", v)],
                OC.NEEDS_REVIEW,
                RC.UNIT_INCOMPATIBLE,
                f"unit {p.wrong_unit!r} has another dimension than {p.unit}",
            )
        case D.UNKNOWN_UNIT:
            assert p.unknown_unit is not None
            return Construction(
                [RowSpec(number, p.unknown_unit, "pass", v)],
                OC.NEEDS_REVIEW,
                RC.UNIT_UNRECOGNISED,
                f"unit {p.unknown_unit!r} is not a known alias",
            )
        case D.MISSING_UNIT:
            return Construction(
                [RowSpec(number, "", "pass", v)],
                OC.NEEDS_REVIEW,
                RC.UNIT_MISSING,
                "unit cell empty and no inline unit",
            )
        case D.TYPICAL_REPORTED:
            text = r.choice(("typ. ", "Typ. ", "typical ")) + number
            return Construction(
                [RowSpec(text, unit, "pass", v)],
                OC.NEEDS_REVIEW,
                RC.TYPICAL_ONLY,
                "result written as a typical value",
            )
        case D.DECIMAL_COMMA:
            text = number.replace(".", ",")
            return Construction(
                [RowSpec(text, unit, "pass", v)],
                OC.NEEDS_REVIEW,
                RC.AMBIGUOUS_NUMBER,
                f"decimal comma {text!r}",
            )
    raise AssertionError(defect)  # pragma: no cover


# ------------------------------------------------------------------------------ documents


def _pick_columns(doc_type: DocType, r: random.Random, keys: list[str]) -> list[Column]:
    r.shuffle(keys)
    return [Column(k, r.choice(COLUMN_SYNONYMS[doc_type][k])) for k in keys]


def _id_keys(r: random.Random, keys: tuple[str, str], value: str) -> list[tuple[str, str]]:
    """Brief §3 lists ``Supplier`` / ``Supplier ID`` (and ``Material`` / ``Material Code``) as
    alternative keys. The generator writes either key, or both, always with the *identifier* as
    value, so the two never disagree."""
    choice = r.choice((keys[:1], keys[1:], keys))
    return [(k, value) for k in choice]


def _label(p: ParamDef, r: random.Random, allow_unit_hint: bool) -> str:
    labels = list(p.labels)
    if allow_unit_hint and p.unit is not None and p.spellings:
        labels.append(f"{p.labels[0]} ({p.spellings[0]})")
    return r.choice(labels)


def _style(cfg: DocumentConfig, fmt: DocFormat, r: random.Random) -> Style:
    words = r.choice(JUDGEMENT_WORDS)
    sci = r.choice(SCI_STYLES_PDF if fmt is DocFormat.PDF else SCI_STYLES_XLSX)
    return Style(fmt, sci, words[0], words[1], cfg.inline_unit_share)


def _exact_select(seed: int, purpose: str, ids: Sequence[str], count: int) -> frozenset[str]:
    ranked = sorted(set(ids), key=lambda i: (derive_seed(seed, "select", purpose, i), i))
    return frozenset(ranked[:count])


def _share_count(share: float, n: int) -> int:
    return min(n, round(share * n))


@dataclass(slots=True)
class DocumentSet:
    config: DocumentConfig
    specs: list[SpecBundle]
    documents: list[Document]
    defects: list[DefectTruth]
    expected_outcomes: list[ExpectedOutcome]
    expected_verdicts: list[ExpectedVerdict]
    multipage_forced: frozenset[str]

    @property
    def spec_versions(self) -> list[SpecificationVersion]:
        return [s.version_record for s in self.specs]

    @property
    def requirements(self) -> list[SpecRequirement]:
        return [q for s in self.specs for q in s.requirements]

    def defect_counts(self) -> dict[str, int]:
        c = Counter(d.defect_type.value for d in self.defects)
        return {d.value: c.get(d.value, 0) for d in DefectType}


def _coa_document(
    cfg: DocumentConfig,
    slot: CoaSlot,
    fmt: DocFormat,
    defects: dict[str, DefectType],
    multi_sample: bool,
) -> tuple[Document, list[DefectTruth], list[ExpectedOutcome], ExpectedVerdict]:
    spec = slot.spec
    head = rng_for(cfg.seed, "coa-header", slot.coa_id)
    supplier_id, _ = head.choice(spec.suppliers)
    produced = cfg.base_date + timedelta(days=head.randint(0, cfg.horizon_days))
    issued = produced + timedelta(days=head.randint(1, 5))
    r = rng_for(cfg.seed, "coa-layout", slot.coa_id)
    style = _style(cfg, fmt, rng_for(cfg.seed, "coa-style", slot.coa_id, fmt.value))
    lot_id = f"SYN-LOT-{spec.code}-{slot.n:04d}"
    keys = ["parameter", "result", "unit"]
    for key, share in (
        ("requirement", cfg.standard_column_share),
        ("method", cfg.method_column_share),
        ("judgement", cfg.judgement_column_share),
    ):
        if r.random() < share:
            keys.append(key)
    if D.SUPPLIER_JUDGEMENT_WRONG in defects.values() and "judgement" not in keys:
        keys.append("judgement")
    columns = _pick_columns(DocType.COA, r, keys)
    doc = Document(
        document_id=slot.coa_id,
        doc_type=DocType.COA,
        fmt=fmt,
        family=spec.family,
        material_id=spec.material_id,
        spec_id=spec.spec_id,
        spec_version=spec.version,
        header=[
            ("Document No.", slot.coa_id),
            ("Document Type", "Certificate of Analysis"),
            *_id_keys(head, ("Supplier ID", "Supplier"), supplier_id),
            *_id_keys(head, ("Material Code", "Material"), spec.material_id),
            ("Specification", f"{spec.spec_id} v{spec.version}"),
            ("Lot No.", lot_id),
            ("Production Date", produced.isoformat()),
            ("Issue Date", issued.isoformat()),
        ],
        columns=columns,
        rows_per_page=cfg.rows_per_page,
        supplier_id=supplier_id,
        lot_id=lot_id,
        issue_date=issued,
    )
    truth_defects: list[DefectTruth] = []
    outcomes: list[ExpectedOutcome] = []
    for req in spec.requirements:
        t = spec.templates[req.parameter]
        p = BY_ID[req.parameter]
        defect = defects.get(req.parameter)
        pr = rng_for(cfg.seed, "coa-row", slot.coa_id, req.parameter)
        samples = pr.randint(2, cfg.max_samples) if multi_sample else 1
        if defect is D.MULTI_SAMPLE_ONE_FAIL:
            samples = pr.randint(3, max(3, cfg.max_samples))
        c = construct(defect, t, p, pr, style, samples)
        hint_ok = defect not in (D.ALT_UNIT, D.WRONG_DIMENSION_UNIT, D.UNKNOWN_UNIT, D.MISSING_UNIT)
        label = _label(p, pr, hint_ok)
        standard = _requirement_text(t, p, pr, style)[0]
        for spec_row in c.rows:
            cells = {
                "parameter": label,
                "result": spec_row.result,
                "unit": spec_row.unit,
                "requirement": standard,
                "method": p.method,
                "judgement": {"pass": style.pass_word, "fail": style.fail_word}.get(
                    spec_row.judgement, ""
                ),
            }
            doc.rows.append(
                Row(
                    parameter=req.parameter,
                    label=label,
                    cells={k: v for k, v in cells.items() if v and k in keys},
                    is_sample=len(c.rows) > 1,
                    requirement_id=req.requirement_id,
                    value=spec_row.value,
                )
            )
        if defect is not None:
            truth_defects.append(
                DefectTruth(
                    document_id=slot.coa_id,
                    parameter=req.parameter,
                    requirement_id=req.requirement_id,
                    defect_type=defect,
                    note=c.note,
                )
            )
        outcomes.append(
            ExpectedOutcome(
                document_id=slot.coa_id,
                requirement_id=req.requirement_id,
                parameter=req.parameter,
                expected_outcome=c.outcome,
                expected_reason=c.reason,
                defect_type=defect,
                is_critical=req.is_critical,
            )
        )
    verdict = ExpectedVerdict(
        document_id=slot.coa_id,
        expected_outcome=expected_verdict([o.expected_outcome for o in outcomes]),
        spec_id=spec.spec_id,
        spec_version=spec.version,
        defect_count=len(truth_defects),
    )
    return doc, truth_defects, outcomes, verdict


def _requirement_text(
    t: ReqTemplate, p: ParamDef, r: random.Random, style: Style
) -> tuple[str, str]:
    """Written requirement (without unit) and a unit spelling for the unit column."""
    unit = r.choice(p.spellings) if p.spellings else ""
    lim = style.limit
    match t.kind:
        case ValueKind.MIN:
            assert t.lower is not None
            x = lim(t.lower, p)
            text = r.choice((f"≥ {x}", f"≥{x}", f"min. {x}", f">= {x}", f"not less than {x}"))
        case ValueKind.MAX:
            assert t.upper is not None
            x = lim(t.upper, p)
            text = r.choice((f"≤ {x}", f"≤{x}", f"max. {x}", f"{x} max", f"<= {x}"))
        case ValueKind.RANGE:
            assert t.lower is not None and t.upper is not None
            a, b = lim(t.lower, p), lim(t.upper, p)
            text = r.choice((f"{a} ~ {b}", f"{a}~{b}", f"{a} to {b}"))
        case ValueKind.NOMINAL_TOL:
            assert t.nominal is not None and t.tol_plus is not None and t.tol_minus is not None
            n, tp, tm = t.nominal, t.tol_plus, t.tol_minus
            if tp == tm:
                text = r.choice((f"{n} ± {tp}", f"{n}±{tp}", f"{n} +/- {tp}"))
            else:
                text = r.choice((f"{n} +{tp}/-{tm}", f"{n} (+{tp}/-{tm})"))
        case ValueKind.TYPICAL:
            assert t.nominal is not None
            x = lim(t.nominal, p)
            text = r.choice((f"typ. {x}", f"typical {x}", f"{x} typ."))
        case _:
            text = " / ".join(t.allowed)
    return text, unit


def _spec_document(cfg: DocumentConfig, spec: SpecBundle, fmt: DocFormat) -> Document:
    doc_id = f"SYN-SPECDOC-{spec.code}"
    r = rng_for(cfg.seed, "spec-layout", doc_id)
    style = _style(cfg, fmt, rng_for(cfg.seed, "spec-style", doc_id, fmt.value))
    keys = ["clause", "parameter", "requirement", "unit", "critical"]
    if r.random() < cfg.method_column_share:
        keys.append("method")
    columns = _pick_columns(DocType.SPEC, r, keys)
    effective = spec.version_record.effective_from
    doc = Document(
        document_id=doc_id,
        doc_type=DocType.SPEC,
        fmt=fmt,
        family=spec.family,
        material_id=spec.material_id,
        spec_id=spec.spec_id,
        spec_version=spec.version,
        header=[
            ("Document No.", doc_id),
            ("Document Type", "Specification"),
            *_id_keys(
                rng_for(cfg.seed, "spec-header", doc_id),
                ("Material Code", "Material"),
                spec.material_id,
            ),
            ("Material Family", spec.family.value),
            ("Specification", f"{spec.spec_id} v{spec.version}"),
            ("Effective Date", effective.isoformat()),
        ],
        columns=columns,
        rows_per_page=cfg.rows_per_page,
    )
    for idx, req in enumerate(spec.requirements):
        t = spec.templates[req.parameter]
        p = BY_ID[req.parameter]
        pr = rng_for(cfg.seed, "spec-row", doc_id, req.parameter)
        label = _label(p, pr, allow_unit_hint=True)
        text, unit = _requirement_text(t, p, pr, style)
        if unit and p.inline and pr.random() < cfg.inline_unit_share:
            text, unit = f"{text} {pr.choice(p.inline)}", ""
        cells = {
            "clause": f"4.{idx + 1}",
            "parameter": label,
            "requirement": text,
            "unit": unit,
            "critical": "Y" if req.is_critical else "N",
            "method": p.method,
        }
        doc.rows.append(
            Row(
                parameter=req.parameter,
                label=label,
                cells={k: v for k, v in cells.items() if v and k in keys},
                requirement_id=req.requirement_id,
            )
        )
    return doc


def build_document_set(cfg: DocumentConfig) -> DocumentSet:
    specs = build_specs(cfg)
    slots = [
        CoaSlot(f"SYN-COA-{s.code}-{n:04d}", s, n)
        for s in specs
        for n in range(1, cfg.coas_per_material + 1)
    ]
    assigned, _ = assign_defects(cfg, slots)

    spec_doc_ids = [f"SYN-SPECDOC-{s.code}" for s in specs]
    coa_ids = [s.coa_id for s in slots]
    spec_pdf = _exact_select(
        cfg.seed, "spec-pdf", spec_doc_ids, _share_count(cfg.spec_pdf_share, len(specs))
    )
    coa_pdf = _exact_select(
        cfg.seed, "coa-pdf", coa_ids, _share_count(cfg.coa_pdf_share, len(slots))
    )
    multi = _exact_select(
        cfg.seed, "multi-sample", coa_ids, _share_count(cfg.multi_sample_share, len(slots))
    )

    documents: list[Document] = []
    defects: list[DefectTruth] = []
    outcomes: list[ExpectedOutcome] = []
    verdicts: list[ExpectedVerdict] = []
    for spec, doc_id in zip(specs, spec_doc_ids, strict=True):
        fmt = DocFormat.PDF if doc_id in spec_pdf else DocFormat.XLSX
        documents.append(_spec_document(cfg, spec, fmt))
    for slot in slots:
        fmt = DocFormat.PDF if slot.coa_id in coa_pdf else DocFormat.XLSX
        doc, d, o, v = _coa_document(cfg, slot, fmt, assigned[slot.coa_id], slot.coa_id in multi)
        documents.append(doc)
        defects += d
        outcomes += o
        verdicts.append(v)

    pdf_ids = [d.document_id for d in documents if d.fmt is DocFormat.PDF and len(d.rows) >= 2]
    if cfg.multipage_pdf_count > len(pdf_ids):
        raise DocumentConfigError(
            f"multipage_pdf_count {cfg.multipage_pdf_count} exceeds {len(pdf_ids)} PDF documents"
        )
    forced = _exact_select(cfg.seed, "multipage", pdf_ids, cfg.multipage_pdf_count)
    for doc in documents:
        if doc.document_id in forced:
            pages = min(len(doc.rows), rng_for(cfg.seed, "pages", doc.document_id).choice((2, 3)))
            doc.rows_per_page = -(-len(doc.rows) // pages)
    return DocumentSet(cfg, specs, documents, defects, outcomes, verdicts, forced)
