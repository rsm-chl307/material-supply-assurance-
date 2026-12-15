"""Command line: ``msa-synthetic generate --preset small --out data/synthetic/small``."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.world import build_world
from synthetic_data.writer import DatasetInvalidError, write_dataset


def _config(args: argparse.Namespace) -> GeneratorConfig:
    cfg = GeneratorConfig.from_toml(args.config) if args.config else PRESETS[args.preset]
    if args.seed is not None:
        cfg = GeneratorConfig.model_validate({**cfg.model_dump(), "seed": args.seed})
    return cfg


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="msa-synthetic", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate a dataset")
    src = gen.add_mutually_exclusive_group(required=True)
    src.add_argument("--preset", choices=sorted(PRESETS))
    src.add_argument("--config", type=Path, help="TOML config (may name a base 'preset')")
    gen.add_argument("--seed", type=int)
    gen.add_argument("--out", type=Path, required=True)
    gen.add_argument("--overwrite", action="store_true")
    sub.add_parser("presets", help="list presets")
    args = parser.parse_args(argv)

    if args.command == "presets":
        for name, cfg in PRESETS.items():
            print(
                f"{name}: plants={cfg.n_plants} suppliers/family={cfg.suppliers_per_family} "
                f"skus/family={cfg.skus_per_family} horizon_days={cfg.horizon_days}"
            )
        return 0

    cfg = _config(args)
    started = time.perf_counter()
    world = build_world(cfg)
    built = time.perf_counter()
    try:
        manifest = write_dataset(world, args.out, overwrite=args.overwrite)
    except DatasetInvalidError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except FileExistsError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    done = time.perf_counter()
    total = sum(f["records"] for f in manifest["files"].values())
    print(
        f"wrote {total} records to {args.out} (simulate {built - started:.1f}s, "
        f"observe+validate+write {done - built:.1f}s)"
    )
    for path, meta in manifest["files"].items():
        print(f"  {path}: {meta['records']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
