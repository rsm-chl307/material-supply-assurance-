"""``msa-recommend generate`` and ``msa-recommend evaluate``."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from action_recommendation.evaluation import evaluate, render_markdown
from action_recommendation.inputs import load_inputs
from action_recommendation.rules import GenerationResult, RuleConfig, generate
from domain_contracts.shortage import RiskBand


def _config(args: argparse.Namespace) -> RuleConfig:
    return RuleConfig(
        min_band=RiskBand(args.min_band),
        commercial_min_band=RiskBand(args.commercial_min_band),
        alternate_min_optimistic_band=RiskBand(args.alternate_min_optimistic_band),
        probability_gap_threshold=args.gap_threshold,
        late_tolerance_days=args.late_tolerance_days,
    )


def _refuse_on_problems(result: GenerationResult, allow: bool) -> bool:
    if result.problems and not allow:
        for p in result.problems[:20]:
            print(p, file=sys.stderr)
        print(
            f"refused: {len(result.problems)} input problem(s) (use --allow-problems)",
            file=sys.stderr,
        )
        return True
    return False


def _generate(args: argparse.Namespace) -> int:
    inp = load_inputs(args.dataset, args.forecasts, args.predictions)
    result = generate(inp, _config(args))
    if _refuse_on_problems(result, args.allow_problems):
        return 3
    if args.out.exists() and not args.overwrite:
        print(f"refused: {args.out} exists (use --overwrite)", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in result.recommendations:
            fh.write(r.model_dump_json() + "\n")
    counts = Counter(r.action_type.value for r in result.recommendations)
    print(
        f"wrote {len(result.recommendations)} advisory recommendations for "
        f"{result.pairs_at_risk}/{result.pairs_considered} at-risk pairs -> {args.out}; "
        f"{dict(sorted(counts.items()))}"
    )
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    inp = load_inputs(args.dataset, args.forecasts, args.predictions)
    cfg = _config(args)
    result = generate(inp, cfg)
    if _refuse_on_problems(result, args.allow_problems):
        return 3
    ev = evaluate(args.dataset, inp, result, cfg)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_markdown(ev), encoding="utf-8")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        payload = {"config": ev.config, "dataset": ev.dataset, "metrics": ev.metrics}
        args.json.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", "utf-8")
    m = ev.metrics
    recall = m["recall_any_recommendation"]
    print(
        f"evaluated {m['recommendations']} recommendations over {m['pairs']} pairs (SYNTHETIC); "
        f"recall {'n/a' if recall is None else f'{recall:.3f}'} on "
        f"{m['truth_positive_pairs']} truth-positive pairs; governance violations "
        f"{len(m['governance_violations'])} -> {args.report}"
    )
    return 1 if m["governance_violations"] or m["unresolved_evidence_ids"] else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="msa-recommend",
        description="Deterministic, advisory action recommendations. Nothing is executed.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    bands = [b.value for b in RiskBand]
    for name in ("generate", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--dataset", type=Path, required=True)
        p.add_argument("--forecasts", type=Path, required=True, help="ShortageForecast JSONL")
        p.add_argument("--predictions", type=Path, required=True, help="EtaPrediction JSONL")
        p.add_argument("--min-band", choices=bands, default=RiskBand.MEDIUM.value)
        p.add_argument("--commercial-min-band", choices=bands, default=RiskBand.HIGH.value)
        p.add_argument(
            "--alternate-min-optimistic-band", choices=bands, default=RiskBand.MEDIUM.value
        )
        p.add_argument("--gap-threshold", type=float, default=0.20)
        p.add_argument("--late-tolerance-days", type=int, default=0)
        p.add_argument("--allow-problems", action="store_true")
        if name == "generate":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--overwrite", action="store_true")
        else:
            p.add_argument("--report", type=Path, required=True)
            p.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    return _generate(args) if args.command == "generate" else _evaluate(args)


if __name__ == "__main__":
    raise SystemExit(main())
