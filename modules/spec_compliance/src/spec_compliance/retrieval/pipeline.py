"""Index → embed → evaluate, and the Markdown report (``msa-spec retrieval-eval``).

With ``--db`` the corpus is stored in ``msa_dev`` as the indexer login
(``MSA_INDEXER_DATABASE_URL``): documents and chunks once, embeddings incrementally (committed
per batch, so an interrupted run resumes), and the run is recorded in ``retrieval.eval_run``.
Dense evaluation scores are exact cosine over the stored vectors; the HNSW index is checked
separately against the exact ranking (``ann_agreement``).
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from spec_compliance import __version__
from spec_compliance.retrieval.embedding import EmbeddingProvider
from spec_compliance.retrieval.evaluation import (
    DOC_K,
    FAMILY_K,
    STYLES,
    Corpus,
    Rankers,
    all_query_texts,
    evaluate,
    load_corpus,
    query_text,
)
from spec_compliance.retrieval.fusion import RRF_K0
from spec_compliance.retrieval.store import RetrievalStore

EMBED_BATCH = 32


@dataclass(slots=True)
class RunResult:
    dataset: str
    manifest_sha256: str
    corpus_docs: int
    corpus_chunks: int
    relevant_rows: int
    parse_errors: list[str]
    model: dict[str, Any] | None
    embed_seconds: float | None
    newly_embedded: int
    indexed_documents: int
    ann_agreement: dict[str, Any] | None
    metrics: dict[str, Any]
    run_id: str


def _embed_all(
    embedder: EmbeddingProvider,
    items: Sequence[tuple[str, str]],
    sink: Callable[[list[tuple[str, list[float]]]], None],
    log: Callable[[str], None],
) -> None:
    for i in range(0, len(items), EMBED_BATCH):
        batch = items[i : i + EMBED_BATCH]
        vecs = embedder.embed([t for _, t in batch])
        sink([(cid, v) for (cid, _), v in zip(batch, vecs, strict=True)])
        if (i // EMBED_BATCH) % 10 == 0:
            log(f"embedded {min(i + EMBED_BATCH, len(items))}/{len(items)}")


def run(
    dataset: Path,
    embedder: EmbeddingProvider | None,
    *,
    store: RetrievalStore | None = None,
    now: Callable[[], datetime],
    log: Callable[[str], None] = lambda _m: None,
) -> RunResult:
    manifest = (dataset / "manifest.json").read_bytes()
    corpus: Corpus = load_corpus(dataset, f"spec_compliance {__version__}")
    log(f"parsed {len(corpus.docs)} documents, {len(corpus.texts)} chunks")
    indexed = newly = 0
    chunk_vecs: dict[str, list[float]] | None = None
    query_vecs: dict[str, list[float]] | None = None
    seconds: float | None = None
    ann: dict[str, Any] | None = None
    queries = all_query_texts()

    if store is not None:
        for pd in corpus.docs:
            indexed += store.index_document(pd.doc, pd.chunks)
        store.conn.commit()
        log(f"indexed {indexed} new document versions")

    if embedder is not None:
        t0 = time.perf_counter()
        if store is not None:
            store.register_model(embedder.info, now())
            store.conn.commit()
            todo = [(c, t) for c, t in store.missing_embeddings(embedder.info) if c in corpus.texts]
            newly = len(todo)

            def sink(rows: list[tuple[str, list[float]]]) -> None:
                assert store is not None
                store.insert_embeddings(embedder.info, rows, now())
                store.conn.commit()

            _embed_all(embedder, todo, sink, log)
            chunk_vecs = store.embeddings(embedder.info, corpus.chunk_ids)
        else:
            chunk_vecs = {}
            items = list(corpus.texts.items())
            newly = len(items)
            _embed_all(embedder, items, lambda rows: chunk_vecs.update(rows), log)
        query_vecs = dict(zip(queries, embedder.embed(queries), strict=True))
        seconds = round(time.perf_counter() - t0, 1)
        if store is not None:
            ann = _ann_agreement(store, embedder, corpus, query_vecs)

    rankers = Rankers(corpus, chunk_vecs, query_vecs)
    methods = ["bm25"] + (["dense", "hybrid"] if embedder is not None else [])
    metrics = evaluate(corpus, rankers, methods)
    config = {
        "methods": methods,
        "styles": list(STYLES),
        "document_k": list(DOC_K),
        "family_k": list(FAMILY_K),
        "rrf_k0": RRF_K0,
        "bm25": {"k1": 1.5, "b": 0.75},
        "model": None if embedder is None else embedder.info.model_key,
        "module_version": __version__,
    }
    run_id = (
        "RUN-"
        + hashlib.sha256(
            json.dumps(
                {"manifest": hashlib.sha256(manifest).hexdigest(), **config}, sort_keys=True
            ).encode()
        ).hexdigest()[:16]
    )
    if store is not None:
        exists = store.conn.execute(
            "SELECT 1 FROM retrieval.eval_run WHERE run_id = %s", (run_id,)
        ).fetchone()
        if not exists:
            store.record_eval_run(run_id, now(), dataset.name, "+".join(methods), config, metrics)
        store.conn.commit()
    return RunResult(
        dataset=dataset.name,
        manifest_sha256=hashlib.sha256(manifest).hexdigest(),
        corpus_docs=len(corpus.docs),
        corpus_chunks=len(corpus.texts),
        relevant_rows=len(corpus.relevant_param),
        parse_errors=corpus.parse_errors,
        model=None
        if embedder is None
        else {
            "model_key": embedder.info.model_key,
            "model_name": embedder.info.model_name,
            "revision": embedder.info.revision,
            "dimensions": embedder.info.dimensions,
            "settings": embedder.info.settings,
        },
        embed_seconds=seconds,
        newly_embedded=newly,
        indexed_documents=indexed,
        ann_agreement=ann,
        metrics=metrics,
        run_id=run_id,
    )


def _ann_agreement(
    store: RetrievalStore,
    embedder: EmbeddingProvider,
    corpus: Corpus,
    query_vecs: dict[str, list[float]],
    k: int = 10,
) -> dict[str, Any]:
    """Overlap of pgvector HNSW top-k with the exact top-k, per family, English queries."""
    families = sorted(set(corpus.chunk_family.values()))
    params = sorted(set(corpus.relevant_param.values()))
    rankers = Rankers(corpus, store.embeddings(embedder.info, corpus.chunk_ids), query_vecs)
    overlaps = []
    for fam in families:
        cands = [c for c in corpus.chunk_ids if corpus.chunk_family[c] == fam]
        for p in params:
            if not p.startswith(_PREFIX[fam]):
                continue
            q = query_text(p, "en")
            exact = rankers.dense(q, cands)[:k]
            approx = [
                c
                for c, _ in store.dense_search(embedder.info, query_vecs[q], k, material_family=fam)
            ]
            overlaps.append(len(set(exact) & set(approx)) / k)
    store.conn.commit()
    return {
        "k": k,
        "queries": len(overlaps),
        "mean_overlap": round(sum(overlaps) / len(overlaps), 4),
    }


_PREFIX = {
    "SOLAR_GLASS": "glass.",
    "ENCAPSULANT_FILM": "encapsulant.",
    "ALUMINUM_FRAME": "frame.",
    "TOPCON_CELL": "cell.",
    "JUNCTION_BOX": "jbox.",
}


def environment() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "cpu_count": str(os.cpu_count()),
    }


def to_markdown(res: RunResult, command: str) -> str:
    m = res.metrics
    lines = [
        "# Retrieval baseline on SYNTHETIC documents (P3-WP3)",
        "",
        "> **Evidence class: SYNTHETIC.** These numbers compare methods on generator-made "
        "documents with known answers. They are **not** real-world retrieval quality and not "
        "the V9 benchmark (which adds the gated OpenAI model and public documents).",
        "",
        "## 1. Run",
        "",
        "```bash",
        command,
        "```",
        "",
        f"- **Dataset:** `{res.dataset}` (manifest SHA-256 `{res.manifest_sha256[:16]}…`): "
        f"{res.corpus_docs} documents, {res.corpus_chunks:,} chunks, {res.relevant_rows:,} "
        "table rows with a truth parameter. Parse errors: "
        f"{len(res.parse_errors)}.",
        f"- **Run id:** `{res.run_id}` (recorded in `retrieval.eval_run` when run with `--db`).",
    ]
    if res.model:
        lines.append(
            f"- **Embedding model:** `{res.model['model_name']}` revision "
            f"`{res.model['revision'][:12]}`, {res.model['dimensions']} d, settings "
            f"`{json.dumps(res.model['settings'], sort_keys=True)}`; "
            f"{res.newly_embedded:,} chunks embedded in this run, {res.embed_seconds} s "
            "(embedding + queries)."
        )
    lines += [
        f"- **Methods:** BM25 (k1 1.5, b 0.75, tokenizer: Latin words + CJK uni/bigrams); "
        "dense = exact cosine; hybrid = reciprocal-rank fusion (k0 "
        f"{RRF_K0}) of the top {50} of each.",
        "- **Relevance:** from generator truth (document id + row index), not from the "
        "parser's label mapping.",
        "- **Query styles:** `en` (common English term), `en_paraphrase` (different wording), "
        "`zh_tw` (Traditional Chinese). The wording table is in "
        "`spec_compliance/retrieval/evaluation.py`.",
        "",
        "## 2. Task `document`: find the row in one document",
        "",
        "| Method / style | Queries | " + " | ".join(f"Recall@{k}" for k in DOC_K) + " | MRR |",
        "|---|---|" + "---|" * (len(DOC_K) + 1),
    ]
    for key, v in m["document"].items():
        lines.append(
            f"| {key} | {v['queries']} | "
            + " | ".join(f"{v[f'recall@{k}']:.3f}" for k in DOC_K)
            + f" | {v['mrr']:.3f} |"
        )
    lines += [
        "",
        "## 3. Task `family`: find rows across all documents of a material family",
        "",
        "| Method / style | Queries | "
        + " | ".join(f"Precision@{k}" for k in FAMILY_K)
        + " | Hit@1 |",
        "|---|---|" + "---|" * (len(FAMILY_K) + 1),
    ]
    for key, v in m["family"].items():
        lines.append(
            f"| {key} | {v['queries']} | "
            + " | ".join(f"{v[f'precision@{k}']:.3f}" for k in FAMILY_K)
            + f" | {v['hit@1']:.3f} |"
        )
    if res.ann_agreement:
        a = res.ann_agreement
        lines += [
            "",
            "## 4. pgvector HNSW vs exact search",
            "",
            f"Mean overlap of HNSW top-{a['k']} with the exact top-{a['k']} over "
            f"{a['queries']} family-filtered English queries: **{a['mean_overlap']:.3f}** "
            "(iterative scan enabled).",
        ]
    lines += [
        "",
        "## 5. Limitations",
        "",
        "- Synthetic documents use a small, fixed vocabulary of label variants; real supplier "
        "documents are more varied, so absolute numbers will be lower on real data.",
        "- The query wording was written by the agent, not collected from users; the "
        "Traditional Chinese queries are single terms.",
        "- Task `family` counts any row of the right parameter as relevant; it does not test "
        "picking the right supplier or document.",
        "- The primary k for the V9 gate is not decided (OPEN_QUESTIONS C7).",
        "",
    ]
    return "\n".join(lines)
