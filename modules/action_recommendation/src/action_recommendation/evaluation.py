"""Diagnostic evaluation of recommendations on synthetic ground truth (SYNTHETIC only).

This checks technical behaviour, not real-world business usefulness:

* **Recall:** share of plant x material pairs whose ground-truth first shortage falls after
  ``as_of`` and within the forecast horizon that received at least one recommendation.
* **Comparators:** the base rate (precision of recommending every pair) and the recall of the
  risk-band filter alone (upper bound for the rules).
* **Volume:** recommendations per pair, per action type, share commercial.
* **Governance:** every commercial action is ``PENDING_APPROVAL`` with
  ``requires_human_approval``; every evidence id resolves to an input record.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from action_recommendation import __version__
from action_recommendation.inputs import Inputs, load_jsonl
from action_recommendation.rules import (
    BAND_ORDER,
    RULES,
    THRESHOLD_NOTE,
    GenerationResult,
    RuleConfig,
)
from domain_contracts.demand import DemandCategory, DemandRequirement
from domain_contracts.risk import COMMERCIAL_ACTIONS, ActionRecommendation, RecommendationStatus
from domain_contracts.shortage import ShortageForecast

Pair = tuple[str, str]


def input_record_ids(inp: Inputs) -> set[str]:
    """Every id an ``evidence_ids`` entry may legitimately reference."""
    ids: set[str] = set()
    ids |= {f.forecast_id for f in inp.forecasts}
    ids |= {p.prediction_id for p in inp.predictions}
    ids |= {po.po_id for po in inp.purchase_orders}
    ids |= {pl.po_line_id for pl in inp.po_lines}
    ids |= {s.shipment_id for s in inp.shipments}
    ids |= {sl.shipment_line_id for sl in inp.shipment_lines}
    ids |= {rl.receipt_line_id for rl in inp.receipt_lines}
    ids |= {i.inspection_id for i in inp.inspections}
    ids |= {r.release_id for r in inp.releases}
    return ids


def governance_violations(recs: list[ActionRecommendation]) -> list[str]:
    out = []
    for r in recs:
        if r.action_type in COMMERCIAL_ACTIONS and (
            not r.requires_human_approval or r.status is not RecommendationStatus.PENDING_APPROVAL
        ):
            out.append(f"{r.recommendation_id}: commercial {r.action_type} not approval-gated")
        if r.status in (RecommendationStatus.APPROVED, RecommendationStatus.REJECTED):
            out.append(f"{r.recommendation_id}: decided status {r.status} set by the engine")
    return out


def _demand_plan(
    rows: list[DemandRequirement], scenario: str | None
) -> dict[Pair, dict[date, Decimal]]:
    """CONFIRMED over FORECAST per plant x material x date; a scenario replaces its own dates."""
    base: dict[tuple[str, str, date], dict[DemandCategory, Decimal]] = defaultdict(dict)
    overrides: dict[tuple[str, str, date], Decimal] = {}
    for r in rows:
        key = (r.plant_id, r.material_id, r.required_date)
        if r.category is DemandCategory.SCENARIO:
            if scenario is not None and r.scenario_id == scenario:
                overrides[key] = r.required_quantity
            continue
        base[key][r.category] = base[key].get(r.category, Decimal(0)) + r.required_quantity
    plan: dict[Pair, dict[date, Decimal]] = defaultdict(dict)
    for (plant, mat, day), cats in base.items():
        qty = cats.get(DemandCategory.CONFIRMED, cats.get(DemandCategory.FORECAST, Decimal(0)))
        plan[(plant, mat)][day] = qty
    for (plant, mat, day), qty in overrides.items():
        plan[(plant, mat)][day] = qty
    return plan


def realised_shortage_pairs(
    dataset_dir: Path, forecasts: list[ShortageForecast]
) -> dict[Pair, date]:
    """Pairs that are actually short after ``as_of`` within the forecast horizon (ground truth).

    Realised balance per day = starting available stock at as_of (``starting_available``, an
    observed value) + actual Available-to-Use quantities after as_of (generator ground truth
    ``truth/receipt_line_outcomes.jsonl``: ``accepted_qty`` at ``available_at``) - demand plan
    (observed ``demand_requirements``). Returns the realised first shortage date per short pair.
    The generator's ``shortage_labels`` hold only the first shortage over the whole generated
    horizon, which is usually before as_of, so they cannot answer this question directly.
    """
    demand_rows = load_jsonl(
        dataset_dir / "observed" / "demand_requirements.jsonl", DemandRequirement
    )
    outcomes: list[tuple[Pair, datetime, Decimal]] = []
    with (dataset_dir / "truth" / "receipt_line_outcomes.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            if row["available_at"] is None:
                continue
            outcomes.append(
                (
                    (row["plant_id"], row["material_id"]),
                    datetime.fromisoformat(row["available_at"]),
                    Decimal(row["accepted_qty"]),
                )
            )
    out: dict[Pair, date] = {}
    plans: dict[str | None, dict[Pair, dict[date, Decimal]]] = {}
    for f in forecasts:
        pair = (f.plant_id, f.material_id)
        if f.demand_scenario not in plans:
            plans[f.demand_scenario] = _demand_plan(demand_rows, f.demand_scenario)
        start = f.as_of.date()
        h = (f.horizon_end - start).days
        delta = [Decimal(0)] * (h + 1)
        for day, qty in plans[f.demand_scenario].get(pair, {}).items():
            off = (day - start).days
            if 1 <= off <= h:
                delta[off] -= qty
        for opair, at, qty in outcomes:
            if opair != pair or at <= f.as_of:
                continue
            off = max(1, (at.date() - start).days)
            if off <= h:
                delta[off] += qty
        balance = f.starting_available
        for off in range(1, h + 1):
            balance += delta[off]
            if balance < 0:
                out[pair] = start + timedelta(days=off)
                break
    return out


@dataclass(slots=True)
class Evaluation:
    config: dict[str, Any]
    dataset: dict[str, Any]
    metrics: dict[str, Any] = field(default_factory=dict)


def evaluate(
    dataset_dir: Path, inp: Inputs, result: GenerationResult, cfg: RuleConfig
) -> Evaluation:
    recs = result.recommendations
    forecasts = {(f.plant_id, f.material_id): f for f in inp.forecasts}
    end = max((f.horizon_end for f in inp.forecasts), default=inp.as_of.date())
    realised = realised_shortage_pairs(dataset_dir, list(forecasts.values()))
    positives = set(realised)
    at_risk = {
        p for p, f in forecasts.items() if BAND_ORDER[f.risk_band] >= BAND_ORDER[cfg.min_band]
    }
    recommended = {(r.target.plant_id, r.target.material_id) for r in recs if r.target}
    known = input_record_ids(inp)
    unresolved = sorted({e for r in recs for e in r.evidence_ids if e not in known})
    n_comm = sum(r.action_type in COMMERCIAL_ACTIONS for r in recs)

    def ratio(a: int, b: int) -> float | None:
        return a / b if b else None

    metrics: dict[str, Any] = {
        "pairs": len(forecasts),
        "pairs_at_risk": len(at_risk),
        "pairs_recommended": len(recommended),
        "truth_positive_pairs": len(positives),
        "recall_any_recommendation": ratio(len(positives & recommended), len(positives)),
        "recall_band_filter": ratio(len(positives & at_risk), len(positives)),
        "precision_recommended_pairs": ratio(len(positives & recommended), len(recommended)),
        "base_rate_all_pairs": ratio(len(positives), len(forecasts)),
        "recommendations": len(recs),
        "recommendations_per_recommended_pair": ratio(len(recs), len(recommended)),
        "recommendations_per_pair": ratio(len(recs), len(forecasts)),
        "by_action_type": dict(sorted(Counter(r.action_type.value for r in recs).items())),
        "by_rule": dict(sorted(Counter(r.rule_id or "" for r in recs).items())),
        "share_commercial": ratio(n_comm, len(recs)),
        "governance_violations": governance_violations(recs),
        "unresolved_evidence_ids": unresolved,
        "missed_pairs": sorted(f"{p[0]}:{p[1]}" for p in positives - recommended),
        "input_problems": len(result.problems),
    }
    manifest = json.loads((dataset_dir / "manifest.json").read_text("utf-8"))
    return Evaluation(
        config={
            "rule_config": {k: str(v) for k, v in _cfg_dict(cfg).items()},
            "rule_config_version": cfg.version,
            "rules": [f"{r.rule_id} v{r.rule_version}" for r in RULES],
            "module_version": __version__,
        },
        dataset={
            "name": dataset_dir.name,
            "data_origin": inp.data_origin.value,
            "as_of": inp.as_of.isoformat(),
            "horizon_end": end.isoformat(),
            "input_version": inp.input_version,
            "generator": manifest.get("generator"),
            "generator_version": manifest.get("generator_version"),
            "seed": manifest.get("config", {}).get("seed"),
            "forecasts": len(inp.forecasts),
            "predictions": len(inp.predictions),
        },
        metrics=metrics,
    )


def _cfg_dict(cfg: RuleConfig) -> dict[str, Any]:
    return {name: getattr(cfg, name) for name in cfg.__dataclass_fields__}


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{100 * v:.1f}%"


def render_markdown(ev: Evaluation) -> str:
    m, d = ev.metrics, ev.dataset
    lines = [
        "# Action Recommendation — rule evaluation on SYNTHETIC data",
        "",
        "> **Dataset type: SYNTHETIC.** These numbers check that the deterministic rules behave "
        "as specified on generated data. They are **not** evidence of real-world business "
        "usefulness or of value to Procurement / QA / Planning (AGENTS.md §4, §6).",
        "",
        "## Run configuration",
        "",
        f"- Dataset: `{d['name']}` ({d['data_origin']}), generator `{d['generator']}` "
        f"{d['generator_version']}, seed {d['seed']}, input version `{d['input_version']}`",
        f"- as_of {d['as_of']}, forecast horizon end {d['horizon_end']}",
        f"- Inputs: {d['forecasts']} ShortageForecast records, {d['predictions']} EtaPrediction "
        "records",
        f"- Module version {ev.config['module_version']}; rule config version "
        f"`{ev.config['rule_config_version']}` ({THRESHOLD_NOTE})",
        f"- Rule config: {ev.config['rule_config']}",
        f"- Rules: {', '.join(ev.config['rules'])}",
        "- Split strategy: none (rules are not fitted; a single as_of cut-off is evaluated)",
        "",
        "## Metrics",
        "",
        "Truth-positive pair = realised shortage after as_of within the forecast horizon: "
        "starting available stock at as_of + actual Available-to-Use quantities from the "
        "generator ground truth (`truth/receipt_line_outcomes.jsonl`) - demand plan goes "
        "negative on some day. The generator's `shortage_labels` hold only the first shortage "
        "over the whole generated horizon and are not used.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Plant x material pairs (sample size) | {m['pairs']} |",
        f"| Pairs at or above the minimum band | {m['pairs_at_risk']} |",
        f"| Pairs with any recommendation | {m['pairs_recommended']} |",
        f"| Truth-positive pairs | {m['truth_positive_pairs']} |",
        f"| **Recall** (truth-positive pairs with any recommendation) | "
        f"{_pct(m['recall_any_recommendation'])} |",
        f"| Comparator: recall of the risk-band filter alone | {_pct(m['recall_band_filter'])} |",
        f"| Precision of recommended pairs | {_pct(m['precision_recommended_pairs'])} |",
        f"| Comparator: base rate (recommend every pair) | {_pct(m['base_rate_all_pairs'])} |",
        f"| Recommendations | {m['recommendations']} |",
        f"| Recommendations per recommended pair | "
        f"{_fmt(m['recommendations_per_recommended_pair'])} |",
        f"| Recommendations per pair | {_fmt(m['recommendations_per_pair'])} |",
        f"| Share commercial (EXPEDITE, ASSESS_ALTERNATE_SOURCE) | {_pct(m['share_commercial'])} |",
        f"| Commercial actions without approval gating | {len(m['governance_violations'])} |",
        f"| Evidence ids not resolving to an input record | {len(m['unresolved_evidence_ids'])} |",
        f"| Input integrity problems reported | {m['input_problems']} |",
        "",
        "### By action type",
        "",
        "| Action type | Count |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in m["by_action_type"].items()],
        "",
        "### By rule",
        "",
        "| Rule | Count |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in m["by_rule"].items()],
        "",
        f"Missed truth-positive pairs: {', '.join(m['missed_pairs']) or 'none'}",
        "",
        "## Limitations",
        "",
        "- SYNTHETIC data only; usefulness as business decision support (PROJECT_SCOPE.md §9) "
        "needs review by real users on real or realistic cases.",
        "- Recall is measured at pair level only: it does not check that the recommended action "
        "would have prevented the shortage, or that it targets the right supply line.",
        "- Ground truth includes supply from orders placed after as_of, which no rule can see. "
        "A backlog carried into as_of is not counted (same convention as the shortage forecast).",
        "- Thresholds and risk bands are illustrative placeholders, not calibrated policy.",
        "- No cost data exists: commercial options state 'cost unknown'. Alternate-source lead "
        "times are observed history, not quotations.",
        "",
    ]
    return "\n".join(lines)


def _fmt(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}"
