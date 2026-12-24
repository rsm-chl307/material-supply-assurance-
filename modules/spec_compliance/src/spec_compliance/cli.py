"""``msa-spec parse <file>``: parse a SPEC / COA document offline and print the result as JSON.

No network, no LLM. Exit code 0 when the parse report has no document-level errors, 1 when
it has, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin
from spec_compliance.parsing import parse_document


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="msa-spec", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("parse", help="parse one .pdf / .xlsx SPEC or COA document")
    p.add_argument("file")
    p.add_argument(
        "--origin",
        required=True,
        choices=[o.value for o in DataOrigin],
        help="evidence class of the document (AGENTS.md §4)",
    )
    p.add_argument("--family", choices=[f.value for f in MaterialFamily], default=None)
    p.add_argument(
        "--recorded-at",
        default=None,
        help="ISO timestamp with offset for provenance (default: now, UTC)",
    )
    p.add_argument("--records", action="store_true", help="include records and chunks")
    b = sub.add_parser(
        "benchmark", help="SYNTHETIC end-to-end benchmark on a msa-synthetic documents set"
    )
    b.add_argument("--dataset", required=True, help="directory written by msa-synthetic documents")
    b.add_argument("--report", required=True, help="Markdown report path")
    b.add_argument("--json", default=None, help="optional JSON metrics path")
    b2 = sub.add_parser(
        "benchmark-v2", help="SYNTHETIC SPEC v2 + linked COA benchmark (msa-synthetic coa-v2)"
    )
    b2.add_argument("--dataset", required=True, help="directory written by msa-synthetic coa-v2")
    b2.add_argument("--report", required=True, help="Markdown report path")
    b2.add_argument("--json", default=None, help="optional JSON metrics path")
    b3 = sub.add_parser(
        "v3-benchmark", help="SYNTHETIC SPEC corpus v3 CTQ extraction baseline (Phase D)"
    )
    b3.add_argument("--corpus", required=True, help="directory written by msa-synthetic corpus-v3")
    b3.add_argument(
        "--register",
        default=None,
        help="CTQ register JSON (default: <corpus>/truth/ctq_register.json)",
    )
    b3.add_argument("--splits", default=None, help="pinned splits JSON (ADR-033)")
    b3.add_argument("--set", dest="set_name", default=None, help="split set, e.g. regression")
    b3.add_argument("--corpus-key", default=None, help="source key of this corpus in --splits")
    b3.add_argument("--report", required=True, help="Markdown report path")
    b3.add_argument("--json", default=None, help="optional JSON report path")
    b3.add_argument("--workers", type=int, default=None)
    m3 = sub.add_parser(
        "v3-material", help="SYNTHETIC material family detection on a SPEC corpus v3 (CA-061)"
    )
    m3.add_argument("--corpus", required=True)
    m3.add_argument("--register", default=None, help="default: <corpus>/truth/ctq_register.json")
    m3.add_argument("--json", default=None, help="optional JSON report path")
    m3.add_argument("--workers", type=int, default=None)
    rv = sub.add_parser(
        "v3-retrieval",
        help="SYNTHETIC SPEC v3 retrieval evaluation: chunking x retriever x query (MVP step 4)",
    )
    rv.add_argument("--corpus", required=True)
    rv.add_argument("--register", default=None, help="default: <corpus>/truth/ctq_register.json")
    rv.add_argument("--splits", default=None, help="pinned splits JSON (ADR-033)")
    rv.add_argument("--set", dest="set_name", default=None)
    rv.add_argument("--corpus-key", default=None)
    rv.add_argument("--embedder", choices=["hashing", "bge-m3", "precomputed"], default="bge-m3")
    rv.add_argument("--vectors", default=None, help="directory with texts.jsonl + vectors.npy")
    rv.add_argument("--model-dir", default="../../data/models/bge-m3", help="local BGE-M3 files")
    rv.add_argument("--report", required=True, help="Markdown report path")
    rv.add_argument("--json", default=None, help="optional JSON report path")
    rv.add_argument("--workers", type=int, default=None)
    rx = sub.add_parser(
        "v3-retrieval-export",
        help="export SYNTHETIC chunk and query texts for embedding elsewhere (free GPU notebook)",
    )
    rx.add_argument("--corpus", action="append", required=True, help="repeatable")
    rx.add_argument("--out", required=True)
    rx.add_argument("--workers", type=int, default=None)
    va = sub.add_parser(
        "v3-assess",
        help="SYNTHETIC end-to-end: extraction -> rule engine on supplier documents (MVP step 6)",
    )
    va.add_argument("--corpus", required=True)
    va.add_argument("--register", default=None, help="default: <corpus>/truth/ctq_register.json")
    va.add_argument("--report", required=True, help="Markdown report path")
    va.add_argument("--json", default=None, help="optional JSON report path")
    va.add_argument("--workers", type=int, default=None)
    rx = sub.add_parser(
        "v3-review-export",
        help="SYNTHETIC: write assessed documents for the local review page",
    )
    rx.add_argument("--corpus", required=True)
    rx.add_argument("--docs", nargs="+", required=True, help="supplier document ids")
    rx.add_argument("--out", required=True, help="output directory (git-ignored)")
    r = sub.add_parser(
        "retrieval-eval", help="SYNTHETIC retrieval baseline: BM25 / dense / hybrid (P3-WP3)"
    )
    r.add_argument("--dataset", required=True, help="directory written by msa-synthetic documents")
    r.add_argument("--report", required=True, help="Markdown report path")
    r.add_argument("--json", default=None, help="optional JSON metrics path")
    r.add_argument("--embedder", choices=["none", "hashing", "bge-m3"], default="none")
    r.add_argument("--model-dir", default="../../data/models/bge-m3", help="local BGE-M3 files")
    r.add_argument(
        "--db",
        action="store_true",
        help="store in msa_dev as the indexer login (MSA_INDEXER_DATABASE_URL)",
    )
    t = sub.add_parser("retrieval-tune", help="offline fusion tuning on held-out synthetic queries")
    t.add_argument("--dataset", required=True)
    t.add_argument("--report", required=True)
    t.add_argument("--json", default=None)
    t.add_argument("--model-dir", default="../../data/models/bge-m3")
    t.add_argument("--db", action="store_true", help="read existing synthetic BGE-M3 vectors")
    slib = sub.add_parser(
        "library-eval",
        help="context relevance of the specification library search (ADR-044, ADR-045)",
    )
    slib.add_argument("--library", required=True, help="output of msa-synthetic spec-library")
    slib.add_argument("--split", choices=("dev", "check", "final"), default="dev")
    slib.add_argument("--embedder", choices=("none", "bge-m3", "precomputed"), default="none")
    slib.add_argument("--model-dir", default="../../data/models/bge-m3")
    slib.add_argument("--cache", help="vector cache, path without extension")
    slib.add_argument("--vectors", help="directory with texts.jsonl and vectors computed on Kaggle")
    slib.add_argument("--export-texts", help="only write the texts for a Kaggle run here")
    slib.add_argument("--unlock-final", action="store_true", help="the one final run only")
    slib.add_argument("--json", help="machine-readable results")
    slib.add_argument("--report", help="result tables as Markdown")
    args = parser.parse_args(argv)
    if args.command == "library-eval":
        return _library_eval(args)
    if args.command == "benchmark-v2":
        return _benchmark_v2(args, argv)
    if args.command == "benchmark":
        return _benchmark(args, argv)
    if args.command == "v3-benchmark":
        return _v3_benchmark(args, argv)
    if args.command == "v3-material":
        return _v3_material(args)
    if args.command == "v3-retrieval-export":
        from spec_compliance.retrieval.spec_v3_eval import export_texts

        pairs = [(Path(c), Path(c) / "truth/ctq_register.json") for c in args.corpus]
        try:
            meta = export_texts(pairs, Path(args.out), workers=args.workers)
        except (FileExistsError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"wrote {meta['texts']} texts to {args.out} (sha256 {meta['texts_sha256'][:16]}…)")
        return 0
    if args.command == "v3-review-export":
        from spec_compliance.assessment.review_export import export

        corpus = Path(args.corpus)
        done = export(corpus, corpus / "truth/ctq_register.json", args.docs, Path(args.out))
        print(f"wrote {len(done['documents'])} documents to {args.out}")
        return 0
    if args.command == "v3-assess":
        return _v3_assess(args, argv)
    if args.command == "v3-retrieval":
        return _v3_retrieval(args, argv)
    if args.command == "retrieval-eval":
        return _retrieval_eval(args, argv)
    if args.command == "retrieval-tune":
        return _retrieval_tune(args)

    recorded_at = datetime.fromisoformat(args.recorded_at) if args.recorded_at else None
    if recorded_at is not None and recorded_at.tzinfo is None:
        parser.error("--recorded-at needs a UTC offset")
    result = parse_document(
        args.file,
        data_origin=DataOrigin(args.origin),
        recorded_at=recorded_at or datetime.now(UTC),
        family=MaterialFamily(args.family) if args.family else None,
    )
    out: dict[str, Any] = {"report": result.report.to_dict()}
    if args.records:
        out["measurements"] = [m.model_dump(mode="json") for m in result.measurements]
        out["requirements"] = [r.model_dump(mode="json") for r in result.requirements]
        out["chunks"] = [
            {
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "kind": c.kind.value,
                "ordinal": c.ordinal,
                "text": c.text,
                "page": c.locator.page,
                "sheet": c.locator.sheet,
                "cell": c.locator.cell,
                "row_index": c.row_index,
                "parameter": c.parameter,
            }
            for c in result.chunks
        ]
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0 if result.report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())


def _benchmark(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import shlex

    from spec_compliance.benchmark import BenchmarkInputError, run_benchmark, to_json, to_markdown

    try:
        res = run_benchmark(Path(args.dataset))
    except BenchmarkInputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    raw = list(argv) if argv is not None else sys.argv[1:]
    command = "msa-spec " + " ".join(shlex.quote(a) for a in raw)
    Path(args.report).write_text(to_markdown(res, command), "utf-8")
    metrics = to_json(res)
    if args.json:
        Path(args.json).write_text(json.dumps(metrics, indent=1, sort_keys=True) + "\n", "utf-8")
    false_pass = sum(m["verdict_false_pass"] for m in metrics["modes"].values()) + sum(
        t["false_pass"] for m in metrics["modes"].values() for t in m["checks"].values()
    )
    print(f"wrote {args.report}; false PASS total: {false_pass}")
    return 0 if false_pass == 0 else 1


def _benchmark_v2(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import shlex

    from spec_compliance.v2.benchmark import (
        V2BenchmarkInputError,
        false_pass_total,
        run_v2_benchmark,
        to_json,
        to_markdown,
    )

    try:
        res = run_v2_benchmark(Path(args.dataset))
    except V2BenchmarkInputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    raw = list(argv) if argv is not None else sys.argv[1:]
    command = "msa-spec " + " ".join(shlex.quote(a) for a in raw)
    Path(args.report).write_text(to_markdown(res, command), "utf-8")
    metrics = to_json(res)
    if args.json:
        Path(args.json).write_text(json.dumps(metrics, indent=1, sort_keys=True) + "\n", "utf-8")
    false_pass = false_pass_total(metrics)
    print(f"wrote {args.report}; false PASS total: {false_pass}")
    return 0 if false_pass == 0 and not metrics["read_errors"] else 1


def _v3_material(args: argparse.Namespace) -> int:
    import json

    from spec_compliance.v3.material import evaluate

    corpus = Path(args.corpus)
    register = Path(args.register) if args.register else corpus / "truth/ctq_register.json"
    if not register.is_file():
        print(f"error: register not found: {register}; pass --register", file=sys.stderr)
        return 2
    result = evaluate(corpus, register, workers=args.workers)
    for key, t in result["groups"].items():
        print(
            f"{key:18} n={t['n']:4} exact={t['exact']:4} top1={t['top1']:4} "
            f"none={t['none']:4} wrong={t['wrong']:4}"
        )
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return 0


def _v3_assess(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import shlex

    from spec_compliance.assessment.benchmark import run, to_markdown

    corpus = Path(args.corpus)
    register = Path(args.register) if args.register else corpus / "truth/ctq_register.json"
    if not register.is_file():
        print(f"error: register not found: {register}; pass --register", file=sys.stderr)
        return 2
    report = run(corpus, register, workers=args.workers)
    command = "msa-spec " + shlex.join(argv if argv is not None else sys.argv[1:])
    Path(args.report).write_text(to_markdown(report, command), "utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")
    total = report["results"]["overall"]["all"]
    print(
        f"wrote {args.report}; false PASS {total['false_pass']}, false FAIL "
        f"{total['false_fail']}, decided correctly {total['decided_correctly']} of "
        f"{total['decidable']}"
    )
    return 0 if total["false_pass"] == 0 else 1


def _v3_retrieval(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import json
    import shlex

    from spec_compliance.retrieval.embedding import BgeM3Embedder, HashingEmbedder
    from spec_compliance.retrieval.spec_v3_eval import evaluate, to_markdown
    from spec_compliance.v3.benchmark import BenchmarkError, select

    corpus = Path(args.corpus)
    register = Path(args.register) if args.register else corpus / "truth/ctq_register.json"
    if not register.is_file():
        print(f"error: register not found: {register}; pass --register", file=sys.stderr)
        return 2
    only = None
    if args.splits or args.set_name or args.corpus_key:
        if not (args.splits and args.set_name and args.corpus_key):
            print("error: --splits, --set and --corpus-key go together", file=sys.stderr)
            return 2
        try:
            only = select(corpus, Path(args.splits), args.set_name, args.corpus_key)
        except BenchmarkError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.embedder == "precomputed":
        from spec_compliance.retrieval.spec_v3_eval import PrecomputedEmbedder

        if not args.vectors:
            print("error: --embedder precomputed needs --vectors", file=sys.stderr)
            return 2
        pre = PrecomputedEmbedder(Path(args.vectors))
        embed, model_key = pre.embed, pre.model_key
    else:
        embedder = (
            HashingEmbedder(256)
            if args.embedder == "hashing"
            else BgeM3Embedder(Path(args.model_dir))
        )
        embed, model_key = embedder.embed, embedder.info.model_key
    report = evaluate(
        corpus,
        register,
        embed,
        model=model_key,
        only=only,
        workers=args.workers,
    )
    command = "msa-spec " + shlex.join(list(argv) if argv is not None else sys.argv[1:])
    Path(args.report).write_text(to_markdown(report, command), "utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1) + "\n", "utf-8")
    best = max(report["results"], key=lambda r: r["groups"]["overall=all"]["mrr"])
    print(
        f"wrote {args.report}; labelled {report['labelled_facts']} of "
        f"{report['located_facts']} facts; best MRR {best['groups']['overall=all']['mrr']} "
        f"({best['strategy']} / {best['method']} / {best['query']})"
    )
    return 0


def _v3_benchmark(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import shlex

    from spec_compliance.v3.benchmark import BenchmarkError, run, select, to_markdown

    corpus = Path(args.corpus)
    only = None
    selection = None
    if args.splits or args.set_name or args.corpus_key:
        if not (args.splits and args.set_name and args.corpus_key):
            print("error: --splits, --set and --corpus-key go together", file=sys.stderr)
            return 2
        try:
            only = select(corpus, Path(args.splits), args.set_name, args.corpus_key)
        except BenchmarkError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 3
        selection = f"{args.set_name} of {Path(args.splits).name} ({args.corpus_key})"
    try:
        register = Path(args.register) if args.register else corpus / "truth/ctq_register.json"
        if not register.is_file():
            # Scan corpora carry no register copy: pass the source corpus's register.
            print(f"error: register not found: {register}; pass --register", file=sys.stderr)
            return 2
        report = run(corpus, register, only=only, workers=args.workers)
    except BenchmarkError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    raw = list(argv) if argv is not None else sys.argv[1:]
    command = "msa-spec " + " ".join(shlex.quote(a) for a in raw)
    if selection:
        report["selection"] = selection
    Path(args.report).write_text(to_markdown(report, command, selection), "utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8")
    o = report["results"]["overall"]["all"]
    print(
        f"wrote {args.report}; facts {o['facts']}, status {o['status_accuracy']}, "
        f"value {o['value_accuracy']}, wrong values {o['wrong_value']}"
    )
    return 0


def _library_eval(args: argparse.Namespace) -> int:
    from spec_compliance.retrieval.embedding import BgeM3Embedder
    from spec_compliance.retrieval.spec_library import Embed
    from spec_compliance.retrieval.spec_library_eval import (
        SplitLocked,
        VectorCache,
        evaluate_library,
        export_texts,
        open_library,
        texts_to_embed,
        to_markdown,
    )
    from spec_compliance.retrieval.spec_v3_eval import PrecomputedEmbedder

    root = Path(args.library)
    embed: Embed | None = None
    model = "none"
    try:
        if args.export_texts:
            n = export_texts(open_library(root), args.split, Path(args.export_texts))
            print(f"wrote {n} texts to {args.export_texts}; run scripts/kaggle_bge_m3_embed.py")
            return 0
        if not args.json:
            print("error: --json is required", file=sys.stderr)
            return 2
        if args.embedder == "precomputed":
            if not args.vectors:
                print("error: --embedder precomputed needs --vectors", file=sys.stderr)
                return 2
            stored = PrecomputedEmbedder(Path(args.vectors))
            embed, model = stored.embed, stored.model_key
        if args.embedder == "bge-m3":
            if not args.cache:
                print("error: --embedder bge-m3 needs --cache", file=sys.stderr)
                return 2
            texts = texts_to_embed(open_library(root), args.split, unlock_final=args.unlock_final)
            embedder = BgeM3Embedder(Path(args.model_dir))
            cache = VectorCache(Path(args.cache), embedder.info.model_key, embedder.embed)
            print(f"{cache.prepare(texts)} of {len(texts)} texts embedded", file=sys.stderr)
            embed, model = cache.embed, embedder.info.model_key
        report = evaluate_library(
            root, args.split, embed, model=model, unlock_final=args.unlock_final
        )
    except SplitLocked as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3
    Path(args.json).write_text(json.dumps(report, indent=1) + "\n", "utf-8")
    if args.report:
        Path(args.report).write_text(to_markdown(report), "utf-8")
    print(f"wrote {args.json}; lookup accuracy {report['lookup']['accuracy']}")
    return 0


def _retrieval_eval(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import os
    import shlex
    from dataclasses import asdict

    from spec_compliance.retrieval import pipeline
    from spec_compliance.retrieval.embedding import (
        BgeM3Embedder,
        EmbeddingProvider,
        HashingEmbedder,
    )
    from spec_compliance.retrieval.store import RetrievalStore

    embedder: EmbeddingProvider | None = None
    if args.embedder == "hashing":
        embedder = HashingEmbedder(1024)
    elif args.embedder == "bge-m3":
        embedder = BgeM3Embedder(Path(args.model_dir))
    if args.db and isinstance(embedder, HashingEmbedder):
        print("error: the hashing stub is for tests and is never stored", file=sys.stderr)
        return 2

    def log(msg: str) -> None:
        print(msg, file=sys.stderr, flush=True)

    def now() -> datetime:
        return datetime.now(UTC)

    store = None
    if args.db:
        import psycopg

        url = os.environ.get("MSA_INDEXER_DATABASE_URL", "").strip()
        if not url:
            print("error: MSA_INDEXER_DATABASE_URL is not set", file=sys.stderr)
            return 2
        store = RetrievalStore(psycopg.connect(url, connect_timeout=5))
    try:
        res = pipeline.run(Path(args.dataset), embedder, store=store, now=now, log=log)
    finally:
        if store is not None:
            store.conn.close()
    raw = list(argv) if argv is not None else sys.argv[1:]
    command = "msa-spec " + " ".join(shlex.quote(a) for a in raw)
    Path(args.report).write_text(pipeline.to_markdown(res, command), "utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(asdict(res), indent=1) + "\n", "utf-8")
    print(f"wrote {args.report}; run {res.run_id}")
    return 0 if not res.parse_errors else 1


def _retrieval_tune(args: argparse.Namespace) -> int:
    import os

    import psycopg

    from spec_compliance import __version__
    from spec_compliance.retrieval.embedding import BgeM3Embedder
    from spec_compliance.retrieval.evaluation import Rankers, all_query_texts, load_corpus
    from spec_compliance.retrieval.store import RetrievalStore
    from spec_compliance.retrieval.tuning import report, to_json, tune

    if not args.db:
        print("error: --db is required to reuse stored synthetic vectors", file=sys.stderr)
        return 2
    url = os.environ.get("MSA_INDEXER_DATABASE_URL", "").strip()
    if not url:
        print("error: MSA_INDEXER_DATABASE_URL is not set", file=sys.stderr)
        return 2
    dataset = Path(args.dataset)
    corpus = load_corpus(dataset, f"spec_compliance {__version__}")
    if corpus.parse_errors:
        print(f"error: {len(corpus.parse_errors)} parse errors", file=sys.stderr)
        return 1
    embedder = BgeM3Embedder(Path(args.model_dir))
    with psycopg.connect(url, connect_timeout=5) as conn:
        vectors = RetrievalStore(conn).embeddings(embedder.info, corpus.chunk_ids)
    if len(vectors) != len(corpus.chunk_ids):
        print(
            f"error: only {len(vectors)}/{len(corpus.chunk_ids)} chunk vectors are stored; "
            "run retrieval-eval --db first",
            file=sys.stderr,
        )
        return 2
    queries = all_query_texts()
    query_vectors = dict(zip(queries, embedder.embed(queries), strict=True))
    result = tune(corpus, Rankers(corpus, vectors, query_vectors))
    Path(args.report).write_text(report(result, dataset, embedder.info.model_key), "utf-8")
    if args.json:
        Path(args.json).write_text(to_json(result), "utf-8")
    print(f"wrote {args.report}; selected {result['selected']}")
    return 0
