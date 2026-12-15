"""``msa-eta predict`` (EtaPrediction JSONL) and ``msa-eta evaluate`` (report)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from eta_prediction.evaluation import EvalConfig, default_cutoffs, render_markdown, run, tables
from eta_prediction.history import build_snapshot, open_dataset
from eta_prediction.montecarlo import McConfig, fit_model, predict


def _predict(args: argparse.Namespace) -> int:
    ds = open_dataset(args.dataset)
    as_of = datetime.fromisoformat(args.as_of) if args.as_of else None
    snap = build_snapshot(ds, as_of)
    cfg = McConfig(seed=args.seed, simulations=args.simulations, estimator=args.estimator)
    forecasts = predict(snap, fit_model(snap, cfg), cfg)
    if args.out.exists() and not args.overwrite:
        print(f"refused: {args.out} exists (use --overwrite)", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with args.out.open("w", encoding="utf-8") as fh:
        for f in forecasts:
            for pred in (f.physical, f.available):
                if pred is not None:
                    fh.write(pred.model_dump_json() + "\n")
                    count += 1
    print(
        f"wrote {count} predictions for {len(forecasts)} open items at {snap.as_of} "
        f"(input {snap.input_version}, config {cfg.version}) -> {args.out}"
    )
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    cutoffs = default_cutoffs(args.dataset, args.cutoffs, args.spacing_days)
    cfg = EvalConfig(cutoffs=cutoffs, simulations=args.simulations, seed=args.seed)
    started = time.perf_counter()
    result = run(args.dataset, cfg)
    elapsed = time.perf_counter() - started
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_markdown(result), encoding="utf-8")
    if args.json:
        args.json.write_text(
            json.dumps(tables(result), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print(f"evaluated {len(result.rows)} predictions in {elapsed:.1f}s -> {args.report}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="msa-eta")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("predict", help="predict open items of a dataset at a cutoff")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--as-of")
    p.add_argument("--estimator", default="empirical", choices=["empirical", "kaplan_meier"])
    p.add_argument("--simulations", type=int, default=2000)
    p.add_argument("--seed", type=int, default=20261215)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--overwrite", action="store_true")
    e = sub.add_parser("evaluate", help="rolling-origin evaluation report")
    e.add_argument("--dataset", type=Path, required=True)
    e.add_argument("--cutoffs", type=int, default=4)
    e.add_argument("--spacing-days", type=int, default=30)
    e.add_argument("--simulations", type=int, default=2000)
    e.add_argument("--seed", type=int, default=20261215)
    e.add_argument("--report", type=Path, required=True)
    e.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    return _predict(args) if args.command == "predict" else _evaluate(args)


if __name__ == "__main__":
    raise SystemExit(main())
