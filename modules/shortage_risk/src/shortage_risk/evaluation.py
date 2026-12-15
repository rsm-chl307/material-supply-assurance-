"""Shortage-probability evaluation on synthetic ground truth (diagnostic, SYNTHETIC only).

Truth = the realised outcome of the **supply known at as_of** (open PO quantity and open
shipment lines), using actual accepted quantities and actual release times from the generator's
ground truth, against the same demand plan. Orders placed after ``as_of`` are excluded on both
sides, so the comparison isolates timing / quantity uncertainty of known supply.

Metrics: Brier score of P(shortage) vs realised shortage; calibration by illustrative band;
comparator = deterministic plan (every line arrives at its P50, as a 0/1 forecast).
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

from domain_contracts.prediction import EtaPrediction
from domain_contracts.shortage import ShortageForecast
from shortage_risk import __version__
from shortage_risk.demand import build_demand
from shortage_risk.inputs import Inputs, load_dataset
from shortage_risk.positions import Pair, SupplyState, build_positions
from shortage_risk.simulation import ShortageConfig, band, simulate, usable


@dataclass(slots=True)
class PairOutcome:
    run: str
    stock_scale: float
    plant_id: str
    material_id: str
    predicted: float
    deterministic: float
    actual: bool
    band: str
    unknown_supply: bool
    optimistic: float


@dataclass(slots=True)
class ShortageEvaluation:
    config: dict[str, Any]
    runs: list[dict[str, Any]] = field(default_factory=list)
    outcomes: list[PairOutcome] = field(default_factory=list)


def _read(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _balance_short(stock0: float, arrivals: np.ndarray, demand: np.ndarray) -> bool:
    return bool((stock0 + np.cumsum(arrivals - demand)[1:] < 0).any())


def evaluate_run(
    dataset_dir: Path,
    predictions_path: Path,
    cfg: ShortageConfig,
    stock_scales: tuple[float, ...] = (1.0,),
) -> tuple[dict[str, Any], list[PairOutcome]]:
    inp: Inputs = load_dataset(dataset_dir, predictions_path)
    pos = build_positions(inp)
    plan = build_demand(inp.demand, inp.materials)
    preds = {
        p.po_line_id or p.shipment_line_id or "": p
        for p in inp.predictions
        if p.target.value == "AVAILABLE_TO_USE"
    }
    critical = {m.material_id: m.is_critical for m in inp.materials}

    # Ground truth of known supply.
    t, h, start = inp.as_of, cfg.horizon_days, inp.as_of.date()
    booked = {
        r["shipment_id"]: datetime.fromisoformat(r["booked_at"])
        for r in _read(dataset_dir / "truth" / "shipment_bookings.jsonl")
    }
    sl_ship = {sl.shipment_line_id: sl.shipment_id for sl in inp.shipment_lines}
    outcomes = _read(dataset_dir / "truth" / "receipt_line_outcomes.jsonl")
    # shipment lines not yet visible at t belong to the PO line's ON_ORDER quantity
    known_items = {s.item_id: s for s in pos.supply}
    actual: dict[Pair, np.ndarray] = defaultdict(lambda: np.zeros(h + 1))
    for oc in outcomes:
        avail = oc["available_at"]
        if avail is None or datetime.fromisoformat(avail) <= t:
            continue
        sl_id = oc["shipment_line_id"]
        visible = sl_id in sl_ship and booked.get(sl_ship[sl_id], t) <= t
        item = sl_id if visible else oc["po_line_id"]
        line = known_items.get(item)
        if line is None or (not visible and line.state is not SupplyState.ON_ORDER):
            continue
        offset = max(1, (datetime.fromisoformat(avail).date() - start).days)
        if offset <= h:
            actual[(line.plant_id, line.material_id)][offset] += float(oc["accepted_qty"])

    def demand_vec(pair: Pair) -> np.ndarray:
        vec = np.zeros(h + 1)
        for day, qty in plan.by_pair.get(pair, {}).items():
            off = (day - start).days
            if 1 <= off <= h:
                vec[off] += float(qty)
        return vec

    det_arrivals: dict[Pair, np.ndarray] = defaultdict(lambda: np.zeros(h + 1))
    for line in pos.supply:
        pred: EtaPrediction | None = preds.get(line.item_id)
        if pred is None or not usable(pred, t) or pred.p50 is None:
            continue
        off = max(1, (pred.p50.date() - start).days)
        if off <= h:
            det_arrivals[(line.plant_id, line.material_id)][off] += float(line.quantity)

    rows: list[PairOutcome] = []
    for scale in stock_scales:
        scaled = {
            pair: replace(p, available=p.available * Decimal(str(scale)))
            for pair, p in pos.positions.items()
        }
        forecasts = simulate(
            scaled,
            pos.supply,
            preds,
            plan,
            critical,
            inp.as_of,
            inp.data_origin,
            inp.input_version,
            cfg,
        )
        for f in forecasts:
            pair = (f.plant_id, f.material_id)
            stock0 = float(f.starting_available)
            dvec = demand_vec(pair)
            rows.append(
                PairOutcome(
                    dataset_dir.name,
                    scale,
                    f.plant_id,
                    f.material_id,
                    f.shortage_probability,
                    float(_balance_short(stock0, det_arrivals[pair], dvec)),
                    _balance_short(stock0, actual[pair], dvec),
                    band(f.shortage_probability),
                    f.unknown_supply_lines > 0,
                    f.shortage_probability_optimistic,
                )
            )
    info = {
        "dataset": dataset_dir.name,
        "as_of": t.isoformat(),
        "input_version": inp.input_version,
        "pairs": len(rows) // len(stock_scales),
        "position_problems": len(pos.problems),
        "demand_problems": len(plan.problems),
        "pairs_with_unknown_supply": sum(r.unknown_supply for r in rows) // len(stock_scales),
    }
    return info, rows


def evaluate(
    runs: list[tuple[Path, Path]],
    cfg: ShortageConfig,
    stock_scales: tuple[float, ...] = (1.0, 0.5, 0.25),
) -> ShortageEvaluation:
    result = ShortageEvaluation(
        config={
            "horizon_days": cfg.horizon_days,
            "simulations": cfg.simulations,
            "seed": cfg.seed,
            "stock_scales": list(stock_scales),
            "module_version": __version__,
        }
    )
    for dataset_dir, pred_path in runs:
        info, rows = evaluate_run(dataset_dir, pred_path, cfg, stock_scales)
        result.runs.append(info)
        result.outcomes += rows
    return result


def metrics(rows: list[PairOutcome]) -> dict[str, Any]:
    if not rows:
        return {"n": 0}
    y = np.array([float(r.actual) for r in rows])
    p = np.array([r.predicted for r in rows])
    d = np.array([r.deterministic for r in rows])
    o = np.array([r.optimistic for r in rows])
    by_band: dict[str, dict[str, float]] = {}
    for name in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
        mask = np.array([r.band == name for r in rows])
        if mask.any():
            by_band[name] = {
                "n": int(mask.sum()),
                "mean_predicted": float(p[mask].mean()),
                "observed_rate": float(y[mask].mean()),
            }
    return {
        "n": len(rows),
        "observed_rate": float(y.mean()),
        "mean_predicted": float(p.mean()),
        "brier": float(((p - y) ** 2).mean()),
        "brier_deterministic": float(((d - y) ** 2).mean()),
        "mean_optimistic": float(o.mean()),
        "brier_optimistic": float(((o - y) ** 2).mean()),
        "bands": by_band,
    }


def _section(title: str, rows: list[PairOutcome]) -> list[str]:
    m = metrics(rows)
    out = [f"### {title}", ""]
    if not m["n"]:
        return [*out, "No pairs.", ""]
    out += [
        f"- Plant x material pairs: **{m['n']}**; realised shortage rate "
        f"{100 * m['observed_rate']:.1f}%; mean predicted {100 * m['mean_predicted']:.1f}%.",
        f"- Brier score: Monte Carlo **{m['brier']:.4f}** vs deterministic P50 plan "
        f"**{m['brier_deterministic']:.4f}**.",
        "",
        "| band (illustrative) | n | mean predicted | observed rate |",
        "|---|---|---|---|",
    ]
    if any(r.unknown_supply for r in rows):
        out.insert(
            4,
            f"- Optimistic bound (unknown supply on its required date): mean "
            f"{100 * m['mean_optimistic']:.1f}%, Brier {m['brier_optimistic']:.4f}.",
        )
    for name, b in m["bands"].items():
        out.append(
            f"| {name} | {int(b['n'])} | {100 * b['mean_predicted']:.1f}% | "
            f"{100 * b['observed_rate']:.1f}% |"
        )
    return [*out, ""]


def render_markdown(ev: ShortageEvaluation, forecasts_note: str = "") -> str:
    covered = [r for r in ev.outcomes if not r.unknown_supply]
    uncovered = [r for r in ev.outcomes if r.unknown_supply]
    lines = [
        "# Shortage-risk evaluation — SYNTHETIC data",
        "",
        f"Generated by `msa-shortage evaluate` (module {__version__}). **Dataset type: "
        "SYNTHETIC.** This checks that shortage probabilities are coherent with simulated "
        "outcomes. It is **not** evidence of real-world performance, and the risk bands remain "
        "illustrative placeholders (PROJECT_SCOPE.md §7).",
        "",
        "## Run configuration",
        "",
        "```json",
        json.dumps({"evaluation": ev.config, "runs": ev.runs}, indent=2, sort_keys=True),
        "```",
        "",
        "## Method",
        "",
        "- One prediction time per dataset (its `as_of`); ETA inputs are `msa-eta predict` "
        "AVAILABLE_TO_USE predictions made at the same time.",
        "- **Truth:** realised arrivals (actual accepted quantity at actual release time) of the "
        "supply known at `as_of`, against the same demand plan. Orders placed after `as_of` are "
        "excluded on both sides.",
        "- **Stock stress:** the starting Available-to-Use stock is scaled by each factor in "
        "`stock_scales` identically in the forecast and in the truth. The unscaled world has few "
        "shortages after `as_of`. Scaling creates shortage cases while keeping supply timing — "
        "the quantity being tested — unchanged. Pairs are therefore repeated per scale, so they "
        "are not independent.",
        "- **Comparator:** deterministic plan — each line arrives at its P50 (0/1 forecast).",
        "- **Brier score:** mean (P - outcome)^2; lower is better.",
        "",
        "## Results",
        "",
        "Pairs are split by ETA coverage. When some open supply has no usable Available-to-Use "
        "prediction (UNKNOWN), the simulation **excludes** it by design (no invented arrival). "
        "The realised outcome includes it, so those pairs are expected to be over-predicted. "
        "They are reported separately and not blended into one score.",
        "",
    ]
    lines += _section("All open supply has a usable ETA — all stress levels pooled", covered)
    for scale in ev.config["stock_scales"]:
        lines += _section(
            f"ETA-covered, starting stock x {scale}", [r for r in covered if r.stock_scale == scale]
        )
    lines += _section(
        "Some open supply has an UNKNOWN ETA (conservative exclusion) — pooled", uncovered
    )
    lines += [
        "For these pairs the `*_optimistic` fields ASSUME unknown supply becomes available on "
        "its PO line required date. The primary (conservative) and optimistic values bracket "
        "the plausible range. The observed rate is expected to fall between the two means, but "
        "this is not guaranteed, because real supply can also arrive after its required date.",
        "",
    ]
    lines += [
        "",
        "## Limitations",
        "",
        "- Synthetic world; demand is a flat plan, so demand uncertainty is not tested.",
        "- Supply lines are sampled independently; shared drivers (port disruption, holiday "
        "closures) are not modelled, which can understate joint delays.",
        "- Pending inspection quantity is assumed fully accepted; rejections are not sampled.",
        "- Supply without a usable prediction is excluded (conservative) and counted.",
        "- Few datasets / one time point each: band-level rates have wide uncertainty.",
    ]
    if forecasts_note:
        lines += ["", forecasts_note]
    return "\n".join(lines) + "\n"


def forecasts_to_jsonl(forecasts: list[ShortageForecast], path: Path) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for f in forecasts:
            fh.write(f.model_dump_json() + "\n")
