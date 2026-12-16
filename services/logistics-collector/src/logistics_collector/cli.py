"""``msa-logistics`` command line.

``msa-logistics profile-mpb --raw DIR --manifest FILE --report MD [--json PATH]``
``msa-logistics calibrate-mpb --raw DIR --manifest FILE --report MD [--json PATH]``
verifies every raw file against the manifest (SHA-256 and size), reads the MPB 99641
monthly files and writes the profile report. Offline; no downloads.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from logistics_collector.providers.mpb import calibration
from logistics_collector.providers.mpb.profile import ManifestError, run_profile
from logistics_collector.providers.mpb.report import render_markdown


def _profile_mpb(args: argparse.Namespace) -> int:
    try:
        profile = run_profile(args.raw, args.manifest)
    except ManifestError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_markdown(profile), encoding="utf-8")
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(profile, ensure_ascii=False, indent=1, sort_keys=False) + "\n",
            encoding="utf-8",
        )
    meta = profile["meta"]
    print(
        f"profiled {meta['files']} files, {meta['rows']} rows, "
        f"{profile['dedup']['unique_calls']} unique calls -> {args.report}"
    )
    return 0


def _calibrate_mpb(args: argparse.Namespace) -> int:
    try:
        cal = calibration.run_calibration(args.raw, args.manifest)
    except ManifestError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(calibration.render_markdown(cal), encoding="utf-8")
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(cal, ensure_ascii=False, indent=1) + "\n", "utf-8")
    tri = cal["disruption"]["proposed_triangular"]
    print(f"calibration -> {args.report}; port_disruption_length {tri}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="msa-logistics", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("profile-mpb", help="profile the MPB dataset 99641 history")
    p.add_argument("--raw", type=Path, required=True, help="directory of monthly files")
    p.add_argument("--manifest", type=Path, required=True, help="download manifest (JSON)")
    p.add_argument("--report", type=Path, required=True, help="Markdown report to write")
    p.add_argument("--json", type=Path, default=None, help="optional JSON profile to write")
    p.set_defaults(func=_profile_mpb)
    c = sub.add_parser("calibrate-mpb", help="generator calibration statistics (T2b)")
    c.add_argument("--raw", type=Path, required=True, help="directory of monthly files")
    c.add_argument("--manifest", type=Path, required=True, help="download manifest (JSON)")
    c.add_argument("--report", type=Path, required=True, help="Markdown report to write")
    c.add_argument("--json", type=Path, default=None, help="optional JSON to write")
    c.set_defaults(func=_calibrate_mpb)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
