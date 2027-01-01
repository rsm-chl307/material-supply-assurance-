"""Command line.

``msa-synthetic generate --preset small --out data/synthetic/small`` (supply-chain dataset)
``msa-synthetic documents --preset standard --seed 1 --out data/synthetic/documents``
    (historical v1 SPEC/COA)
``msa-synthetic specs-v2 --seed 1 --out data/synthetic/specs-v2-2.0.0``
    (current synthetic SPEC drafts)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.documents import (
    DEFAULT_PRESET as DOCUMENT_DEFAULT_PRESET,
)
from synthetic_data.documents import (
    PRESETS as DOCUMENT_PRESETS,
)
from synthetic_data.documents import (
    DocumentConfig,
    DocumentConfigError,
    DocumentsInvalidError,
    build_document_set,
    write_documents,
)
from synthetic_data.enterprise_coa_v2 import build_coa_benchmark
from synthetic_data.enterprise_specs import build_enterprise_specs
from synthetic_data.erp_demo import write_erp
from synthetic_data.factory_month import build_month
from synthetic_data.followup import write_followup
from synthetic_data.spec_v3.build import PRESETS as V3_PRESETS
from synthetic_data.spec_v3.build import CorpusError, build_corpus
from synthetic_data.world import build_world
from synthetic_data.writer import DatasetInvalidError, write_dataset


def _config(args: argparse.Namespace) -> GeneratorConfig:
    cfg = GeneratorConfig.from_toml(args.config) if args.config else PRESETS[args.preset]
    if args.seed is not None:
        cfg = GeneratorConfig.model_validate({**cfg.model_dump(), "seed": args.seed})
    return cfg


def _documents(args: argparse.Namespace) -> int:
    try:
        if args.config:
            cfg = DocumentConfig.from_toml(args.config)
        else:
            cfg = DOCUMENT_PRESETS[args.preset or DOCUMENT_DEFAULT_PRESET]
        if args.seed is not None:
            cfg = DocumentConfig.model_validate({**cfg.model_dump(), "seed": args.seed})
        started = time.perf_counter()
        ds = build_document_set(cfg)
        built = time.perf_counter()
        manifest = write_documents(ds, args.out, overwrite=args.overwrite)
    except (ValueError, DocumentConfigError, DocumentsInvalidError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except FileExistsError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    done = time.perf_counter()
    counts = manifest["counts"]
    print(
        f"wrote {sum(sum(v.values()) for v in counts['documents'].values())} documents to "
        f"{args.out} (build {built - started:.1f}s, validate+render+write {done - built:.1f}s)"
    )
    for doc_type, by_fmt in counts["documents"].items():
        print(f"  {doc_type}: " + ", ".join(f"{k}={v}" for k, v in by_fmt.items()))
    print("  defects: " + ", ".join(f"{k}={v}" for k, v in counts["defects"].items()))
    print(f"  expected verdicts: {counts['expected_verdicts']}")
    print(f"  multi-page PDFs: {counts['multipage_pdfs']}")
    return 0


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
    docs = sub.add_parser("documents", help="generate historical v1 SPEC / COA benchmark")
    dsrc = docs.add_mutually_exclusive_group()
    dsrc.add_argument("--preset", choices=sorted(DOCUMENT_PRESETS))
    dsrc.add_argument("--config", type=Path, help="TOML config (may name a base 'preset')")
    docs.add_argument("--seed", type=int)
    docs.add_argument("--out", type=Path, required=True)
    docs.add_argument("--overwrite", action="store_true")
    follow = sub.add_parser("followup", help="generate ERP exports and supplier messages (ADR-071)")
    follow.add_argument("--seed", type=int, default=1)
    follow.add_argument("--first-day", type=date.fromisoformat, default=date(2027, 1, 4))
    follow.add_argument("--out", type=Path, required=True)
    follow.add_argument("--answers", type=Path, required=True, help="for QA only")
    erp = sub.add_parser("erp-demo", help="tables of the simulated ERP per morning (ADR-072)")
    erp.add_argument("--example", type=Path, required=True, help="folder made by followup")
    erp.add_argument("--out", type=Path, required=True)
    month = sub.add_parser("factory-month", help="a realistic month: ERP and messages (ADR-073)")
    month.add_argument("--example", type=Path, required=True, help="messages, contacts, parts")
    month.add_argument("--erp", type=Path, required=True, help="tables of the ERP per morning")
    month.add_argument("--causes", type=Path, required=True, help="what was planted, for tests")
    month.add_argument("--seed", type=int, default=1)
    month.add_argument("--first-day", type=date.fromisoformat, default=date(2027, 1, 4))
    v2 = sub.add_parser("specs-v2", help="generate controlled English synthetic SPEC drafts")
    v2.add_argument("--seed", type=int, default=1)
    v2.add_argument("--out", type=Path, required=True)
    coa2 = sub.add_parser("coa-v2", help="generate the SPEC v2 + linked lot COA benchmark set")
    coa2.add_argument("--seed", type=int, default=1)
    coa2.add_argument("--out", type=Path, required=True)
    v3 = sub.add_parser("corpus-v3", help="generate the realistic multi-genre SPEC corpus v3")
    v3.add_argument("--seed", type=int, default=None, help="default 1 (dev) or 1001 (holdout)")
    v3.add_argument("--preset", choices=sorted(V3_PRESETS), default="small")
    v3.add_argument(
        "--split",
        choices=(
            "dev",
            "holdout",
            "holdout2",
            "holdout3",
            "holdout4",
            "holdout5",
            "holdout6",
            "holdout7",
            "demo",
        ),
        default="dev",
        help="holdout adds unseen layout families; keep it out of extractor development",
    )
    v3.add_argument("--out", type=Path, required=True)
    v3s = sub.add_parser(
        "corpus-v3-scan",
        help="add scanned (image-only and OCR text layer) variants to a corpus v3 "
        "(needs `uv sync --extra scan` and the tesseract-ocr system package)",
    )
    v3s.add_argument("--source", type=Path, required=True)
    v3s.add_argument("--seed", type=int, default=1)
    v3s.add_argument("--out", type=Path, required=True)
    v3f = sub.add_parser(
        "corpus-v3-formats",
        help="write Word (DOCX) and CSV twins of a corpus v3 into a new directory "
        "(rebuilt from the source seed; the source is verified and not touched)",
    )
    v3f.add_argument("--source", type=Path, required=True)
    v3f.add_argument("--out", type=Path, required=True)
    v3c = sub.add_parser(
        "corpus-v3-challenge",
        help="generate a targeted challenge batch (placeholders, missing attachments, "
        "missing units, XLSX) into a new directory; existing corpora are not touched",
    )
    v3c.add_argument("--split", choices=("dev", "holdout"), default="dev")
    v3c.add_argument("--seed", type=int, default=None, help="default 2001 (dev) or 3001 (holdout)")
    v3c.add_argument("--out", type=Path, required=True)
    v3p = sub.add_parser(
        "corpus-v3-splits",
        help="select the pinned regression set and fixed synthetic holdout from built corpora",
    )
    for name in ("dev", "std-dev", "holdout", "std-holdout", "challenge-dev", "challenge-holdout"):
        v3p.add_argument(f"--{name}", type=Path, required=True)
    v3p.add_argument("--holdout-scan", type=Path, default=None)
    v3p.add_argument("--holdout-formats", type=Path, default=None)
    v3p.add_argument("--out", type=Path, required=True)
    lib = sub.add_parser(
        "spec-library",
        help="generate the synthetic internal specification library with supplier documents, "
        "questions and answer key (ADR-044)",
    )
    lib.add_argument("--seed", type=int, default=1)
    lib.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "followup":
        try:
            count = write_followup(args.out, args.answers, args.seed, args.first_day)
        except FileExistsError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(f"wrote {count} files to {args.out}; answers to {args.answers}")
        return 0

    if args.command == "factory-month":
        for folder in (args.example, args.erp):
            if folder.exists() and any(folder.iterdir()):
                print(f"{folder} is not empty", file=sys.stderr)
                return 1
        example, tables, causes = build_month(args.seed, args.first_day)
        for folder, files in ((args.example, example), (args.erp, tables)):
            for name, body in files.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
        args.causes.parent.mkdir(parents=True, exist_ok=True)
        args.causes.write_text(json.dumps(causes, indent=1) + "\n", "utf-8")
        print(f"{len(example)} files of the example, {len(tables)} of the ERP")
        return 0
    if args.command == "erp-demo":
        try:
            count = write_erp(args.example, args.out)
        except FileExistsError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(f"wrote {count} files to {args.out}")
        return 0

    if args.command == "spec-library":
        from synthetic_data.spec_library.build import LibraryError, build

        try:
            lm = build(args.out, seed=args.seed)
        except (LibraryError, ValueError, FileExistsError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        lc = lm["counts"]
        print(
            f"wrote {lc['parts']} parts, {lc['specification_revisions']} specification revisions, "
            f"{lc['standards']} standards ({lc['clauses']} clauses) and "
            f"{lc['supplier_documents']} supplier documents to {args.out}"
        )
        return 0

    if args.command == "corpus-v3-challenge":
        from synthetic_data.spec_v3.challenge import build_challenge

        try:
            ch = build_challenge(args.out, split=args.split, seed=args.seed)
        except CorpusError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote challenge batch {ch['batch_id']}: {ch['documents']} documents "
            f"{ch['by_format']} to {args.out}; challenge facts {ch['challenge_facts']}"
        )
        return 0

    if args.command == "corpus-v3-splits":
        from synthetic_data.spec_v3.splits import SplitError, write_splits

        try:
            sp = write_splits(
                args.out,
                dev=args.dev,
                std_dev=args.std_dev,
                holdout=args.holdout,
                std_holdout=args.std_holdout,
                challenge_dev=args.challenge_dev,
                challenge_holdout=args.challenge_holdout,
                holdout_scan=args.holdout_scan,
                holdout_formats=args.holdout_formats,
            )
        except SplitError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"wrote {args.out}: " + ", ".join(f"{k} {v}" for k, v in sp["counts"].items()))
        return 0

    if args.command == "corpus-v3-formats":
        from synthetic_data.spec_v3.formats import FormatsError, build_format_twins

        try:
            fm = build_format_twins(args.source, args.out)
        except FormatsError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote {fm['documents']} twins {fm['by_format']} from {fm['source_documents']} "
            f"sources to {args.out}; CSV encodings {fm['csv_encodings']}"
        )
        return 0
    if args.command == "corpus-v3-scan":
        from synthetic_data.spec_v3.scan import ScanError, build_scan_corpus

        try:
            scan_manifest = build_scan_corpus(args.source, args.out, seed=args.seed)
        except ScanError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote {scan_manifest['documents']} scanned documents from "
            f"{scan_manifest['source_documents']} sources to {args.out}; OCR value intact "
            f"{scan_manifest['ocr_value_intact_rate']}"
        )
        return 0

    if args.command == "corpus-v3":
        try:
            seed = args.seed if args.seed is not None else (1001 if args.split == "holdout" else 1)
            v3_manifest = build_corpus(args.out, seed=seed, preset=args.preset, split=args.split)
        except CorpusError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote {v3_manifest['documents']} synthetic documents "
            f"({v3_manifest['pdf_pages']['total']} PDF pages, {v3_manifest['facts']} CTQ facts) "
            f"to {args.out} (split {args.split}, seed {seed}); "
            f"fact status {v3_manifest['fact_status']}"
        )
        return 0

    if args.command == "coa-v2":
        try:
            coa_manifest = build_coa_benchmark(args.out, seed=args.seed)
        except (ValueError, FileExistsError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote {coa_manifest['coas']} synthetic COAs against "
            f"{coa_manifest['structured_requirements']} structured requirements to {args.out}; "
            f"expected verdicts {coa_manifest['expected_verdicts']}"
        )
        return 0

    if args.command == "specs-v2":
        try:
            v2_manifest = build_enterprise_specs(args.out, seed=args.seed)
        except (ValueError, FileExistsError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote {v2_manifest['profiles']} synthetic SPEC profiles, "
            f"{v2_manifest['controls']} controls to {args.out}"
        )
        return 0

    if args.command == "documents":
        return _documents(args)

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
