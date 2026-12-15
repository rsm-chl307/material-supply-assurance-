"""P8-WP1: deterministic, advisory recommendation rules (PROJECT_SCOPE.md §9).

Every rule has a ``rule_id`` and ``rule_version``. Thresholds live in ``RuleConfig`` and are
**illustrative placeholders**, not calibrated business policy. Nothing here executes an action:
the output is ``ActionRecommendation`` records. Commercial actions (``COMMERCIAL_ACTIONS``) are
always ``PENDING_APPROVAL`` with ``requires_human_approval=True``; nothing is ever APPROVED here.

No cost data exists in the inputs, so no cost is stated or estimated ("cost unknown"). The only
lead times quoted are those derivable from inputs: ETA quantiles and observed historical
order-to-release durations (labelled as history, not a quotation).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal

from action_recommendation import MODULE_NAME, __version__
from action_recommendation.inputs import Inputs
from action_recommendation.supply import (
    EtaIndex,
    ItemKind,
    LeadTime,
    OpenItem,
    Pair,
    build_open_items,
    observed_lead_times,
)
from domain_contracts.prediction import EtaPrediction, PredictionTarget
from domain_contracts.provenance import Provenance
from domain_contracts.risk import (
    COMMERCIAL_ACTIONS,
    ActionRecommendation,
    ActionType,
    RecommendationStatus,
    RecommendationTarget,
)
from domain_contracts.shortage import RiskBand, ShortageForecast

BAND_ORDER: dict[RiskBand, int] = {
    RiskBand.LOW: 0,
    RiskBand.MEDIUM: 1,
    RiskBand.HIGH: 2,
    RiskBand.CRITICAL: 3,
}
THRESHOLD_NOTE = "illustrative placeholder thresholds; not calibrated business policy"
COST_NOTE = "cost unknown: no cost data in the inputs; no cost is estimated"


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    rule_version: str
    action_type: ActionType
    trigger: str


R_FOLLOW_UP_UNKNOWN = Rule(
    "AR-FOLLOW-UP-UNKNOWN-ETA",
    "1.0.0",
    ActionType.SUPPLIER_FOLLOW_UP,
    "at-risk pair; open ON_ORDER / IN_TRANSIT item whose Available-to-Use ETA is missing, "
    "UNKNOWN or stale",
)
R_FOLLOW_UP_LATE = Rule(
    "AR-FOLLOW-UP-LATE-ETA",
    "1.0.0",
    ActionType.SUPPLIER_FOLLOW_UP,
    "at-risk pair; open ON_ORDER / IN_TRANSIT item whose Available-to-Use P50 is after the "
    "first-shortage P50 (+ tolerance)",
)
R_FOLLOW_UP_GAP = Rule(
    "AR-FOLLOW-UP-PROBABILITY-GAP",
    "1.0.0",
    ActionType.SUPPLIER_FOLLOW_UP,
    "at-risk pair; conservative minus optimistic shortage probability >= gap threshold and no "
    "item-level follow-up was generated (pair-level follow-up on unresolved supply)",
)
R_RECEIVING = Rule(
    "AR-RECEIVING-PRIORITY",
    "1.0.0",
    ActionType.CHANGE_RECEIVING_PRIORITY,
    "at-risk pair; IN_TRANSIT item whose Physical Arrival P50 is on or before the first-shortage "
    "P50",
)
R_IQC = Rule(
    "AR-IQC-PRIORITY",
    "1.0.0",
    ActionType.CHANGE_IQC_PRIORITY,
    "at-risk pair; received quantity not yet released (IQC pending or QA hold)",
)
R_EXPEDITE = Rule(
    "AR-EXPEDITE-LATE-SUPPLY",
    "1.0.0",
    ActionType.EXPEDITE,
    "pair at or above the commercial band; open ON_ORDER / IN_TRANSIT item with a usable "
    "Available-to-Use P50 after the first-shortage P50 (+ tolerance)",
)
R_ALTERNATE = Rule(
    "AR-ASSESS-ALTERNATE-SOURCE",
    "1.0.0",
    ActionType.ASSESS_ALTERNATE_SOURCE,
    "pair at or above the commercial band whose optimistic band is still at or above the "
    "alternate threshold; another approved SupplierMaterial exists for the material",
)
RULES: tuple[Rule, ...] = (
    R_FOLLOW_UP_UNKNOWN,
    R_FOLLOW_UP_LATE,
    R_FOLLOW_UP_GAP,
    R_RECEIVING,
    R_IQC,
    R_EXPEDITE,
    R_ALTERNATE,
)
_ACTION_ORDER = {r.rule_id: i for i, r in enumerate(RULES)}


@dataclass(frozen=True, slots=True)
class RuleConfig:
    """Illustrative placeholder thresholds (see ``THRESHOLD_NOTE``)."""

    min_band: RiskBand = RiskBand.MEDIUM  # pairs below this band get no recommendation
    commercial_min_band: RiskBand = RiskBand.HIGH  # EXPEDITE / ASSESS_ALTERNATE_SOURCE
    alternate_min_optimistic_band: RiskBand = RiskBand.MEDIUM
    probability_gap_threshold: float = 0.20
    late_tolerance_days: int = 0

    def __post_init__(self) -> None:
        if not 0 < self.probability_gap_threshold <= 1:
            raise ValueError("probability_gap_threshold must be within (0, 1]")
        if self.late_tolerance_days < 0:
            raise ValueError("late_tolerance_days must be >= 0")
        if BAND_ORDER[self.commercial_min_band] < BAND_ORDER[self.min_band]:
            raise ValueError("commercial_min_band must not be below min_band")

    @property
    def version(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]


@dataclass(frozen=True, slots=True)
class GenerationResult:
    recommendations: list[ActionRecommendation]
    problems: list[str]
    pairs_considered: int
    pairs_at_risk: int


def _recommendation_id(
    rule: Rule, target: RecommendationTarget, evidence: tuple[str, ...], f: ShortageForecast
) -> str:
    blob = json.dumps(
        [
            rule.rule_id,
            rule.rule_version,
            target.model_dump(mode="json"),
            list(evidence),
            f.as_of.isoformat(),
        ],
        sort_keys=True,
    )
    return "REC-" + hashlib.sha256(blob.encode()).hexdigest()[:24]


def _dedupe(ids: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(ids))


def _d(x: date | None) -> str:
    return x.isoformat() if x is not None else "n/a"


@dataclass(slots=True)
class _Draft:
    rule: Rule
    forecast: ShortageForecast
    target: RecommendationTarget
    evidence: tuple[str, ...]
    rationale: str
    covering: Decimal

    def sort_key(self) -> tuple[date, int, Decimal, int, str]:
        f = self.forecast
        return (
            f.first_shortage_p50 or f.horizon_end,
            -BAND_ORDER[f.risk_band],
            -self.covering,
            _ACTION_ORDER[self.rule.rule_id],
            json.dumps(self.target.model_dump(mode="json"), sort_keys=True),
        )


def _target(item: OpenItem, *, with_receipt: bool = False) -> RecommendationTarget:
    return RecommendationTarget(
        plant_id=item.plant_id,
        material_id=item.material_id,
        supplier_id=item.supplier_id,
        po_line_id=item.po_line_id,
        shipment_line_id=item.shipment_line_id,
        receipt_line_id=item.receipt_line_id if with_receipt else None,
    )


def _pair_summary(f: ShortageForecast) -> str:
    gap = f.shortage_probability - f.shortage_probability_optimistic
    return (
        f"Pair {f.plant_id} x {f.material_id}: P(shortage) {f.shortage_probability:.2f} "
        f"(band {f.risk_band.value}, conservative); optimistic "
        f"{f.shortage_probability_optimistic:.2f} "
        f"(band {f.risk_band_optimistic.value}); gap {gap:.2f}; first-shortage P50 "
        f"{_d(f.first_shortage_p50)} (P10 {_d(f.first_shortage_p10)}); expected max shortfall "
        f"{f.expected_max_shortfall:.1f} {f.unit.value if f.unit else ''}".rstrip()
        + f"; unknown supply {f.unknown_supply_qty} in {f.unknown_supply_lines} line(s)."
    )


def _eta_text(p: EtaPrediction) -> str:
    assert p.p50 is not None and p.p80 is not None and p.p90 is not None
    return (
        f"{p.target.value} ETA P50 {p.p50.date().isoformat()}, P80 {p.p80.date().isoformat()}, "
        f"P90 {p.p90.date().isoformat()} ({p.prediction_id}, evidence {p.evidence_origin.value})"
    )


def _covering(item: OpenItem, f: ShortageForecast) -> Decimal:
    gap = Decimal(str(round(f.expected_max_shortfall, 6)))
    return min(item.quantity, gap)


def _cov(item: OpenItem, f: ShortageForecast) -> str:
    return f"{float(_covering(item, f)):.1f} {item.unit.value}"


def generate(inp: Inputs, cfg: RuleConfig | None = None) -> GenerationResult:
    cfg = cfg or RuleConfig()
    view = build_open_items(inp)
    eta = EtaIndex(inp.predictions, inp.as_of)
    problems = [*view.problems, *eta.problems]
    lead_times = observed_lead_times(inp)
    approved: dict[str, list[str]] = {}
    for sm in inp.supplier_materials:
        if sm.approved:
            approved.setdefault(sm.material_id, []).append(sm.supplier_id)

    forecasts = sorted(inp.forecasts, key=lambda f: (f.plant_id, f.material_id))
    seen: set[Pair] = set()
    drafts: list[_Draft] = []
    at_risk = 0
    for f in forecasts:
        pair = (f.plant_id, f.material_id)
        if pair in seen:
            problems.append(f"DUPLICATE_FORECAST {pair}")
            continue
        seen.add(pair)
        if f.as_of != inp.as_of:
            problems.append(f"AS_OF_MISMATCH forecast {f.forecast_id}: {f.as_of.isoformat()}")
            continue
        if f.provenance.data_origin is not inp.data_origin:
            problems.append(f"ORIGIN_MISMATCH forecast {f.forecast_id}")
            continue
        if BAND_ORDER[f.risk_band] < BAND_ORDER[cfg.min_band]:
            continue
        at_risk += 1
        items = []
        for item in view.items.get(pair, []):
            if f.unit is None or item.unit is not f.unit:
                problems.append(f"UNIT_MISMATCH {item.kind.value} {item.item_id} vs forecast")
                continue
            items.append(item)
        drafts += _pair_drafts(f, items, eta, cfg, approved.get(f.material_id, []), lead_times)

    drafts.sort(key=_Draft.sort_key)
    recs = [_finalise(d, i + 1) for i, d in enumerate(drafts)]
    ids = [r.recommendation_id for r in recs]
    if len(ids) != len(set(ids)):  # identical rule + target + evidence: keep the first
        unique: dict[str, ActionRecommendation] = {}
        for r in recs:
            unique.setdefault(r.recommendation_id, r)
        recs = [r.model_copy(update={"priority": i + 1}) for i, r in enumerate(unique.values())]
    return GenerationResult(recs, problems, len(seen), at_risk)


def _pair_drafts(
    f: ShortageForecast,
    items: list[OpenItem],
    eta: EtaIndex,
    cfg: RuleConfig,
    approved_suppliers: list[str],
    lead_times: dict[tuple[str, str], LeadTime],
) -> list[_Draft]:
    out: list[_Draft] = []
    summary = _pair_summary(f)
    shortage_date = f.first_shortage_p50 or f.horizon_end
    gap = f.shortage_probability - f.shortage_probability_optimistic
    gap_large = gap >= cfg.probability_gap_threshold
    commercial_band = BAND_ORDER[f.risk_band] >= BAND_ORDER[cfg.commercial_min_band]
    flagged_suppliers: set[str] = set()
    item_follow_ups = 0
    au = PredictionTarget.AVAILABLE_TO_USE

    for item in items:
        key = item.prediction_key
        pred = eta.usable(au, key)
        base_ev = [f.forecast_id]
        if item.kind in (ItemKind.ON_ORDER, ItemKind.IN_TRANSIT):
            if pred is None:
                raw = eta.get(au, key)
                ev = _dedupe([*base_ev, *([raw.prediction_id] if raw else []), *item.record_ids])
                reason = eta.unusable_reason(au, key)
                extra = (
                    f" Conservative-optimistic gap {gap:.2f} >= {cfg.probability_gap_threshold} "
                    "indicates the risk depends on this kind of unresolved supply."
                    if gap_large
                    else ""
                )
                out.append(
                    _Draft(
                        R_FOLLOW_UP_UNKNOWN,
                        f,
                        _target(item),
                        ev,
                        f"Ask supplier {item.supplier_id} to confirm a dated availability for "
                        f"{item.kind.value} {item.item_id} ({item.detail}; PO line required "
                        f"{item.required_date.isoformat()}): {reason}. This quantity is not "
                        f"counted as arriving in the conservative forecast.{extra} {summary}",
                        _covering(item, f),
                    )
                )
                flagged_suppliers.add(item.supplier_id)
                item_follow_ups += 1
                continue
            assert pred.p50 is not None
            late_days = (pred.p50.date() - shortage_date).days
            if late_days > cfg.late_tolerance_days:
                ev = _dedupe([*base_ev, pred.prediction_id, *item.record_ids])
                out.append(
                    _Draft(
                        R_FOLLOW_UP_LATE,
                        f,
                        _target(item),
                        ev,
                        f"Follow up with supplier {item.supplier_id} on {item.kind.value} "
                        f"{item.item_id} ({item.detail}): {_eta_text(pred)} is {late_days} day(s) "
                        f"after the first-shortage P50 {shortage_date.isoformat()} (tolerance "
                        f"{cfg.late_tolerance_days} d). {summary}",
                        _covering(item, f),
                    )
                )
                flagged_suppliers.add(item.supplier_id)
                item_follow_ups += 1
                if commercial_band:
                    out.append(
                        _Draft(
                            R_EXPEDITE,
                            f,
                            _target(item),
                            ev,
                            f"Consider requesting expedite of {item.kind.value} {item.item_id} "
                            f"({item.quantity} {item.unit.value}; covers up to "
                            f"{_cov(item, f)} of the expected max shortfall) from supplier "
                            f"{item.supplier_id}: {_eta_text(pred)}; needed by "
                            f"{shortage_date.isoformat()} ({late_days} day(s) earlier than P50). "
                            f"Feasibility and achievable lead-time reduction are not known from "
                            f"the inputs; {COST_NOTE}. Commercial action: human approval "
                            f"required. {summary}",
                            _covering(item, f),
                        )
                    )
        if item.kind is ItemKind.IN_TRANSIT:
            pa = eta.usable(PredictionTarget.PHYSICAL_ARRIVAL, key)
            if pa is not None and pa.p50 is not None and pa.p50.date() <= shortage_date:
                ev = _dedupe(
                    [
                        *base_ev,
                        pa.prediction_id,
                        *([pred.prediction_id] if pred else []),
                        *item.record_ids,
                    ]
                )
                au_text = f"; {_eta_text(pred)}" if pred else "; Available-to-Use ETA not usable"
                out.append(
                    _Draft(
                        R_RECEIVING,
                        f,
                        _target(item),
                        ev,
                        f"Prioritise goods receipt of shipment line {item.item_id} "
                        f"({item.detail}; covers up to {_cov(item, f)} of the expected max "
                        f"shortfall): {_eta_text(pa)}, on or before the first-shortage P50 "
                        f"{shortage_date.isoformat()}{au_text}. {summary}",
                        _covering(item, f),
                    )
                )
        if item.kind is ItemKind.IN_QUALITY:
            ev = _dedupe([*base_ev, *([pred.prediction_id] if pred else []), *item.record_ids])
            au_text = f" {_eta_text(pred)}." if pred else ""
            out.append(
                _Draft(
                    R_IQC,
                    f,
                    _target(item, with_receipt=True),
                    ev,
                    f"Prioritise IQC / QA release of receipt line {item.item_id} ({item.detail}; "
                    f"covers up to {_cov(item, f)} of the expected max shortfall) before the "
                    f"first-shortage P50 {shortage_date.isoformat()}.{au_text} {summary}",
                    _covering(item, f),
                )
            )

    if item_follow_ups == 0 and gap_large:
        out.append(
            _Draft(
                R_FOLLOW_UP_GAP,
                f,
                RecommendationTarget(plant_id=f.plant_id, material_id=f.material_id),
                (f.forecast_id,),
                f"Conservative-optimistic gap {gap:.2f} >= {cfg.probability_gap_threshold}: the "
                f"forecast reports {f.unknown_supply_lines} supply line(s) "
                f"({f.unknown_supply_qty}) without a usable ETA that could not be matched to an "
                f"open item in the inputs. Review open supply for this pair with suppliers. "
                f"{summary}",
                Decimal(str(round(f.expected_max_shortfall, 6))),
            )
        )

    optimistic_high = (
        BAND_ORDER[f.risk_band_optimistic] >= BAND_ORDER[cfg.alternate_min_optimistic_band]
    )
    if commercial_band and optimistic_high:
        open_suppliers = {i.supplier_id for i in items if i.kind is not ItemKind.IN_QUALITY}
        excluded = flagged_suppliers or open_suppliers
        for supplier in sorted(set(approved_suppliers) - excluded):
            lt = lead_times.get((supplier, f.material_id))
            lt_text = (
                f"observed historical order-to-first-release median {lt.median_days:.0f} day(s) "
                f"over {lt.observations} PO line(s) (history, not a quotation)"
                if lt
                else "no observed lead time for this supplier and material"
            )
            out.append(
                _Draft(
                    R_ALTERNATE,
                    f,
                    RecommendationTarget(
                        plant_id=f.plant_id, material_id=f.material_id, supplier_id=supplier
                    ),
                    (f.forecast_id,),
                    f"Assess approved alternate supplier {supplier} for {f.material_id}: the "
                    f"shortage risk stays {f.risk_band_optimistic.value} even under the "
                    f"optimistic assumption (P {f.shortage_probability_optimistic:.2f}). Lead "
                    f"time: {lt_text}; {COST_NOTE}. Availability and capacity of the supplier "
                    f"are not known from the inputs. Commercial action: human approval "
                    f"required. {summary}",
                    Decimal(str(round(f.expected_max_shortfall, 6))),
                )
            )
    return out


def _finalise(d: _Draft, priority: int) -> ActionRecommendation:
    f = d.forecast
    commercial = d.rule.action_type in COMMERCIAL_ACTIONS
    return ActionRecommendation(
        recommendation_id=_recommendation_id(d.rule, d.target, d.evidence, f),
        action_type=d.rule.action_type,
        status=RecommendationStatus.PENDING_APPROVAL if commercial else RecommendationStatus.DRAFT,
        rationale=f"[{d.rule.rule_id} v{d.rule.rule_version}] {d.rationale}",
        target=d.target,
        priority=priority,
        rule_id=d.rule.rule_id,
        rule_version=d.rule.rule_version,
        evidence_ids=d.evidence,
        created_at=f.as_of,
        requires_human_approval=commercial,
        provenance=Provenance(
            data_origin=f.provenance.data_origin,
            generated_by=MODULE_NAME,
            generator_version=__version__,
            source_reference=f"forecast:{f.forecast_id}",
            recorded_at=f.as_of,
        ),
    )
