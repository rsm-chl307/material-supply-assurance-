"""ETA evaluation harness (PROJECT_SCOPE.md §6.6, AGENTS.md §6).

Split: **chronological rolling origin**. At each cutoff T the model is fitted only on what was
knowable at T (completed stages; in-progress stages right-censored) and predicts every item open
at T; actual outcomes come from ground truth after T. An item's own completed stages are known
facts at T and are conditioned on, never predicted; its future is never in training data.
Items are evaluated per cutoff, so no item's target can appear in its own training set.

**Unseen-supplier** evaluation: a deterministic share of suppliers is held out — their history
is removed at fitting time, and only their open items are scored, so every estimate for them must
come from borrowed levels.

Metrics (days): MAE of P50; P80 and P90 coverage (share of actuals <= quantile); mean P50-P90
width; bias (mean P50 - actual); UNKNOWN share. Physical Arrival and Available-to-Use are
reported separately. The naive comparator is the PO line required date (planner date).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

from domain_contracts.logistics import EtaStage
from domain_contracts.prediction import (
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from eta_prediction import __version__
from eta_prediction.history import build_snapshot, open_dataset, targets
from eta_prediction.montecarlo import McConfig, fit_model, predict

SCOPES = ("all", "unseen_supplier")


@dataclass(frozen=True, slots=True)
class EvalConfig:
    cutoffs: tuple[datetime, ...]
    estimators: tuple[str, ...] = ("empirical", "kaplan_meier")
    simulations: int = 2000
    seed: int = 20261215
    holdout_supplier_share: float = 0.2


@dataclass(frozen=True, slots=True)
class Row:
    scope: str
    estimator: str
    cutoff: str
    item_id: str
    kind: str
    mode: str
    target: str
    available: bool
    p50: float | None
    p80: float | None
    p90: float | None
    actual: float
    naive: float | None
    mfg_level: str | None


@dataclass(slots=True)
class EvalResult:
    config: dict[str, Any]
    dataset: dict[str, Any]
    rows: list[Row] = field(default_factory=list)


def default_cutoffs(
    dataset_dir: Path, count: int = 4, spacing_days: int = 30
) -> tuple[datetime, ...]:
    ds = open_dataset(dataset_dir)
    end = ds.observed_until
    return tuple(end - timedelta(days=spacing_days * k) for k in reversed(range(count)))


def holdout_suppliers(supplier_ids: list[str], share: float, seed: int) -> frozenset[str]:
    if share <= 0:
        return frozenset()
    ranked = sorted(supplier_ids, key=lambda s: hashlib.sha256(f"{seed}|{s}".encode()).digest())
    return frozenset(ranked[: max(1, round(share * len(ranked)))])


def _rel(t: datetime, value: datetime | None) -> float | None:
    return None if value is None else (value - t).total_seconds() / 86400


def _rows(
    scope: str,
    est: str,
    t: datetime,
    preds: list[tuple[EtaPrediction, Any]],
    truth: dict[str, tuple[datetime, datetime | None]],
) -> list[Row]:
    out: list[Row] = []
    for pred, item in preds:
        target = pred.target
        actual_pair = truth.get(item.item_id)
        if actual_pair is None:
            continue
        actual = actual_pair[0] if target is PredictionTarget.PHYSICAL_ARRIVAL else actual_pair[1]
        if actual is None:
            continue
        naive = None
        if item.required_date is not None:
            naive = _rel(t, datetime.combine(item.required_date, time(0, 0), tzinfo=UTC))
        mfg = pred.borrowing_levels.get(EtaStage.SUPPLIER_MANUFACTURING)
        out.append(
            Row(
                scope,
                est,
                t.isoformat(),
                item.item_id,
                item.kind.value,
                item.lane.mode.value if item.lane.mode else "UNKNOWN",
                target.value,
                pred.availability is PredictionAvailability.AVAILABLE,
                _rel(t, pred.p50),
                _rel(t, pred.p80),
                _rel(t, pred.p90),
                float(_rel(t, actual) or 0.0),
                naive,
                mfg.value if mfg else None,
            )
        )
    return out


def run(dataset_dir: Path, cfg: EvalConfig) -> EvalResult:
    ds = open_dataset(dataset_dir)
    holdout = holdout_suppliers(sorted(ds.suppliers), cfg.holdout_supplier_share, cfg.seed)
    result = EvalResult(
        config={
            **asdict(cfg),
            "cutoffs": [c.isoformat() for c in cfg.cutoffs],
            "module_version": __version__,
            "holdout_suppliers": sorted(holdout),
        },
        dataset={
            "path_name": dataset_dir.name,
            "data_origin": ds.manifest["data_origin"],
            "generator": ds.manifest["generator"],
            "generator_version": ds.manifest["generator_version"],
            "seed": ds.manifest["seed"],
            "config_sha256": ds.manifest["config_sha256"],
            "observed_until": ds.manifest["as_of"],
        },
    )
    for t in cfg.cutoffs:
        for scope in SCOPES:
            excluded = holdout if scope == "unseen_supplier" else frozenset()
            snap = build_snapshot(ds, t, exclude_suppliers=excluded)
            if scope == "unseen_supplier":
                snap = replace(snap, items=[i for i in snap.items if i.lane.supplier_id in holdout])
            truth = targets(ds, snap)
            for est in cfg.estimators:
                mc = McConfig(seed=cfg.seed, simulations=cfg.simulations, estimator=est)
                forecasts = predict(snap, fit_model(snap, mc), mc)
                preds: list[tuple[EtaPrediction, Any]] = []
                for f in forecasts:
                    if f.physical is not None:
                        preds.append((f.physical, f.item))
                    preds.append((f.available, f.item))
                result.rows += _rows(scope, est, t, preds, truth)
    return result


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def summarize(rows: list[Row]) -> dict[str, Any]:
    avail = [r for r in rows if r.available and r.p50 is not None]
    errs = [abs(r.p50 - r.actual) for r in avail if r.p50 is not None]
    naive = [abs(r.naive - r.actual) for r in rows if r.naive is not None]
    return {
        "n": len(rows),
        "unknown_share": (len(rows) - len(avail)) / len(rows) if rows else None,
        "mae_p50": _mean(errs),
        "bias_p50": _mean([r.p50 - r.actual for r in avail if r.p50 is not None]),
        "p80_coverage": _mean([float(r.actual <= r.p80) for r in avail if r.p80 is not None]),
        "p90_coverage": _mean([float(r.actual <= r.p90) for r in avail if r.p90 is not None]),
        "width_p50_p90": _mean(
            [r.p90 - r.p50 for r in avail if r.p90 is not None and r.p50 is not None]
        ),
        "naive_mae": _mean(naive),
    }


def tables(result: EvalResult) -> dict[str, dict[str, Any]]:
    groups: dict[tuple[str, ...], list[Row]] = defaultdict(list)
    for r in result.rows:
        groups[(r.scope, r.target, r.estimator, "ALL")].append(r)
        groups[(r.scope, r.target, r.estimator, f"kind={r.kind}")].append(r)
        groups[(r.scope, r.target, r.estimator, f"mode={r.mode}")].append(r)
    return {" | ".join(k): summarize(v) for k, v in sorted(groups.items())}


def _fmt(v: Any, pct: bool = False) -> str:
    if v is None:
        return "—"
    return f"{100 * v:.1f}%" if pct else f"{v:.2f}"


def render_markdown(result: EvalResult) -> str:
    summary = tables(result)
    lines = [
        "# ETA baseline evaluation — SYNTHETIC data",
        "",
        f"Generated by `msa-eta evaluate` (module {__version__}). **Dataset type: "
        f"{result.dataset['data_origin']}.** These numbers validate the pipeline and compare "
        "estimators on a simulated world; they are **not** real-world accuracy and must not be "
        "used to set Critical / Target / Stretch thresholds (PROJECT_SCOPE.md §6.6).",
        "",
        "## Run configuration",
        "",
        "```json",
        json.dumps(
            {"dataset": result.dataset, "evaluation": result.config}, indent=2, sort_keys=True
        ),
        "```",
        "",
        "## Method",
        "",
        "- **Split:** chronological rolling origin over the cutoffs above. At each cutoff the "
        "model sees only completed stages and right-censored in-progress stages; open items are "
        "predicted and scored against ground truth after the cutoff.",
        "- **Unseen supplier:** held-out suppliers' history is removed at fitting time; only "
        "their items are scored, so all their estimates come from borrowed levels.",
        "- **Targets:** Physical Arrival (last receipt of the item's full quantity) and "
        "Available-to-Use (last QA release), evaluated separately. Items already arrived have "
        "no Physical Arrival prediction.",
        "- **Estimators:** `empirical` = baseline, bootstrap of complete observations "
        "(§6.5); `kaplan_meier` = survival-analysis candidate using censored observations.",
        "- **Naive comparator:** PO line required date (planner date) as a point estimate.",
        "- **Metrics (days):** MAE of P50; P80 / P90 coverage; mean P50-P90 width; bias = mean "
        "(P50 - actual); UNKNOWN share (no defensible basis -> no number).",
        "",
        "## Results",
        "",
        "| scope | target | estimator | group | n | UNKNOWN | MAE P50 | bias | P80 cov | "
        "P90 cov | width P50-P90 | naive MAE |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, m in summary.items():
        scope, target, est, group = key.split(" | ")
        lines.append(
            f"| {scope} | {target} | {est} | {group} | {m['n']} | "
            f"{_fmt(m['unknown_share'], True)} | {_fmt(m['mae_p50'])} | {_fmt(m['bias_p50'])} | "
            f"{_fmt(m['p80_coverage'], True)} | {_fmt(m['p90_coverage'], True)} | "
            f"{_fmt(m['width_p50_p90'])} | {_fmt(m['naive_mae'])} |"
        )
    levels = Counter(
        (r.estimator, r.mfg_level)
        for r in result.rows
        if r.scope == "unseen_supplier" and r.target == "AVAILABLE_TO_USE"
    )
    lines += [
        "",
        "## Borrowing level used for manufacturing (unseen suppliers, AU)",
        "",
        "| estimator | level | predictions |",
        "|---|---|---|",
    ]
    lines += [
        f"| {e} | {lv or '— (stage complete / UNKNOWN)'} | {c} |"
        for (e, lv), c in sorted(levels.items(), key=lambda kv: (kv[0][0], str(kv[0][1])))
    ]
    lines += [
        "",
        "## Limitations",
        "",
        "- Synthetic data generated from assumption-based durations; the model partly "
        "re-learns those assumptions. Real-world performance is unknown.",
        "- Stages are combined as independent; shared drivers in the generator (holiday "
        "closures, port disruptions) are not modelled explicitly, which can under-cover.",
        "- Rolling-origin cutoffs overlap in time; per-cutoff samples are not independent.",
        "- A PO line's unshipped quantity is predicted as one chain; split remainders shipped "
        "later make the full-quantity target later than a single chain suggests.",
        "- No Critical / Target / Stretch thresholds are set from these results.",
    ]
    return "\n".join(lines) + "\n"
