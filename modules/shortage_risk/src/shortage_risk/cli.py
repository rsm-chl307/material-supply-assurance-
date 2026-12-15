"""``msa-shortage simulate`` and ``msa-shortage evaluate``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from shortage_risk.demand import build_demand
from shortage_risk.evaluation import evaluate, forecasts_to_jsonl, metrics, render_markdown
from shortage_risk.inputs import load_dataset
from shortage_risk.positions import build_positions
from shortage_risk.simulation import ShortageConfig, scenario_impact, simulate


def _simulate(args: argparse.Namespace) -> int:
    inp = load_dataset(args.dataset, args.predictions)
    cfg = ShortageConfig(horizon_days=args.horizon, simulations=args.simulations, seed=args.seed)
    pos = build_positions(inp)
    plan = build_demand(inp.demand, inp.materials, args.scenario)
    problems = [*pos.problems, *plan.problems]
    if problems and not args.allow_problems:
        for p in problems[:20]:
            print(p, file=sys.stderr)
        print(
            f"refused: {len(problems)} integrity problem(s) (use --allow-problems)", file=sys.stderr
        )
        return 3
    preds = {
        p.po_line_id or p.shipment_line_id or "": p
        for p in inp.predictions
        if p.target.value == "AVAILABLE_TO_USE"
    }
    critical = {m.material_id: m.is_critical for m in inp.materials}
    forecasts = simulate(
        pos.positions,
        pos.supply,
        preds,
        plan,
        critical,
        inp.as_of,
        inp.data_origin,
        inp.input_version,
        cfg,
    )
    if args.out.exists() and not args.overwrite:
        print(f"refused: {args.out} exists (use --overwrite)", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    forecasts_to_jsonl(forecasts, args.out)
    bands: dict[str, int] = {}
    for f in forecasts:
        bands[f.risk_band] = bands.get(f.risk_band, 0) + 1
    print(
        f"wrote {len(forecasts)} shortage forecasts (scenario {args.scenario or 'base'}) "
        f"-> {args.out}; illustrative bands {dict(sorted(bands.items()))}"
    )
    if args.scenario:
        base = simulate(
            pos.positions,
            pos.supply,
            preds,
            build_demand(inp.demand, inp.materials),
            critical,
            inp.as_of,
            inp.data_origin,
            inp.input_version,
            cfg,
        )
        impact = scenario_impact(base, forecasts)
        top = sorted(impact.items(), key=lambda kv: -abs(kv[1]))[:10]
        for pair, delta in top:
            print(f"  impact {pair}: {delta:+.3f}")
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    cfg = ShortageConfig(horizon_days=args.horizon, simulations=args.simulations, seed=args.seed)
    runs = [(Path(d), Path(p)) for d, p in args.run]
    ev = evaluate(runs, cfg, tuple(args.stock_scales))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_markdown(ev), encoding="utf-8")
    m = metrics([r for r in ev.outcomes if not r.unknown_supply])
    print(
        f"evaluated {len(ev.outcomes)} pairs; ETA-covered {m['n']}: "
        f"brier {m.get('brier', 0):.4f} vs deterministic "
        f"{m.get('brier_deterministic', 0):.4f} -> {args.report}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="msa-shortage")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("simulate", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--horizon", type=int, default=56)
        p.add_argument("--simulations", type=int, default=2000)
        p.add_argument("--seed", type=int, default=20261215)
        if name == "simulate":
            p.add_argument("--dataset", type=Path, required=True)
            p.add_argument("--predictions", type=Path, required=True)
            p.add_argument("--scenario")
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--overwrite", action="store_true")
            p.add_argument("--allow-problems", action="store_true")
        else:
            p.add_argument(
                "--run", nargs=2, action="append", required=True, metavar=("DATASET", "PREDICTIONS")
            )
            p.add_argument("--report", type=Path, required=True)
            p.add_argument("--stock-scales", type=float, nargs="+", default=[1.0, 0.5, 0.25])
    args = parser.parse_args(argv)
    return _simulate(args) if args.command == "simulate" else _evaluate(args)


if __name__ == "__main__":
    raise SystemExit(main())
