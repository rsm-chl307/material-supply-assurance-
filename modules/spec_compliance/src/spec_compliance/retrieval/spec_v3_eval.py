"""Retrieval evaluation for SPEC documents: chunking x retriever x query (MVP step 4, ADR-034).

For every CTQ fact with a truth location (corpus v3.2 ``locations``), rank the chunks of *the
same document* (the product case: one uploaded document, find where each CTQ is stated) and
measure whether a chunk holding the truth row is ranked high. No LLM is involved.

Chunking strategies over the v3 reader rows (headings carry the section path):

* ``A_ROW``: one chunk per table row or text line, prefixed by the section path, the table
  caption and the table header (structure-aware, smallest units);
* ``B_SECTION``: consecutive rows of one section, split at row boundaries at
  ``SECTION_MAX_TOKENS`` (the dense model reads at most 512 tokens);
* ``C_WINDOW``: fixed windows of ``WINDOW_TOKENS`` over the reading-order text with
  ``WINDOW_OVERLAP`` overlap, ignoring structure (baseline).

Retrievers: ``bm25`` (Okapi, existing tokenizer), ``dense`` (embedding cosine; BGE-M3 local in
runs, a hashing stub in tests) and ``hybrid`` (reciprocal-rank fusion, k0 = 60). Queries:
``name`` (register CTQ name) and ``register`` (name plus English and Chinese aliases).

Gold rows: rows on a truth page (or cell row), under the truth section heading, that carry the
truth anchor label (table-row label, clause or note number) or the fact's value text. A fact
without any gold row is counted as unlabelled, never silently dropped. All parameters are fixed
before the run; nothing is tuned on the scored data.
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from spec_compliance.retrieval.bm25 import Bm25Index
from spec_compliance.retrieval.fusion import rrf
from spec_compliance.retrieval.text import tokenize
from spec_compliance.v3.reader import Document, Row, read_document
from spec_compliance.v3.register import FamilySpec, load_register, skeleton
from spec_compliance.v3.score import _rows_of, _tokens

# 0.1.1: value tokens in gold labelling must match on number boundaries ("2" no longer matches
# "29848"); adds the gold-basis and page-count slices. Chunking and queries are unchanged, so
# texts exported by 0.1.0 (and their vectors) stay valid.
RAG_EVAL_VERSION = "spec-v3-retrieval-eval-0.1.1"
STRATEGIES = ("A_ROW", "B_SECTION", "C_WINDOW")
METHODS = ("bm25", "dense", "hybrid")
STYLES = ("name", "register")
KS = (1, 3, 5, 10)
BUDGETS = (512, 1024, 2048)  # context tokens an LLM would read: compares chunk sizes fairly
SECTION_MAX_TOKENS = 512
WINDOW_TOKENS = 400
WINDOW_OVERLAP = 100
LOCATED = ("STATED", "DELEGATED", "CONFLICT", "PLACEHOLDER")


@dataclass(slots=True)
class Chunk:
    key: str
    text: str
    rows: frozenset[int]
    tokens: int


@dataclass(slots=True)
class Case:
    doc_id: str
    fact_id: str
    ctq_id: str
    gold: frozenset[int]
    groups: dict[str, str] = field(default_factory=dict)


# --- chunking ------------------------------------------------------------------------------


def _path(row: Row) -> str:
    return " > ".join(row.section)


def _body(rows: Sequence[Row]) -> list[Row]:
    return [r for r in rows if r.kind != "heading"]


def chunk_rows(doc: Document, strategy: str) -> list[Chunk]:
    rows = _body(doc.rows)
    out: list[Chunk] = []
    if strategy == "A_ROW":
        for r in rows:
            parts = [_path(r)]
            if r.caption:
                parts.append(r.caption)
            if r.header and not r.is_header and r.header != r.cells:
                parts.append(" | ".join(r.header))
            parts.append(" | ".join(c for c in r.cells if c))
            text = "\n".join(p for p in parts if p)
            out.append(Chunk(f"A{r.index}", text, frozenset({r.index}), len(tokenize(text))))
        return out
    if strategy == "B_SECTION":
        groups: list[list[Row]] = []
        for r in rows:
            if groups and groups[-1][0].section == r.section:
                groups[-1].append(r)
            else:
                groups.append([r])
        for g in groups:
            head = _path(g[0])
            buf: list[Row] = []
            size = len(tokenize(head))
            for r in g:
                n = len(tokenize(r.text))
                if buf and size + n > SECTION_MAX_TOKENS:
                    out.append(_join(f"B{len(out)}", head, buf))
                    buf, size = [], len(tokenize(head))
                buf.append(r)
                size += n
            if buf:
                out.append(_join(f"B{len(out)}", head, buf))
        return out
    if strategy == "C_WINDOW":
        stream: list[tuple[str, int]] = []  # (token, row index)
        for r in rows:
            stream += [(t, r.index) for t in r.text.split()]
        step = WINDOW_TOKENS - WINDOW_OVERLAP
        start = 0
        while start < len(stream):
            win = stream[start : start + WINDOW_TOKENS]
            text = " ".join(t for t, _ in win)
            out.append(
                Chunk(f"C{len(out)}", text, frozenset(i for _, i in win), len(tokenize(text)))
            )
            if start + WINDOW_TOKENS >= len(stream):
                break
            start += step
        return out
    raise ValueError(f"unknown strategy {strategy!r}")


def _join(key: str, head: str, rows: list[Row]) -> Chunk:
    text = "\n".join([head, *(" | ".join(c for c in r.cells if c) for r in rows)]).strip()
    return Chunk(key, text, frozenset(r.index for r in rows), len(tokenize(text)))


# --- gold rows -----------------------------------------------------------------------------


def _on_location(row: Row, fact: dict[str, Any]) -> bool:
    if row.page is not None and fact.get("pages"):
        return row.page in fact["pages"]
    if row.ref and fact.get("cells"):
        return bool(_rows_of([row.ref]) & _rows_of(fact["cells"]))
    return False


def _value_in(token: str, text: str) -> bool:
    """Value token in row text, on number boundaries: whitespace collapsed, decimal comma
    folded; a token never matches inside a longer number ("2" in "29848", "62" in "62790")."""
    tok = re.sub(r"\s+", " ", token.replace(",", ".")).strip().lower()
    if not tok:
        return False
    txt = re.sub(r"\s+", " ", text.replace(",", ".")).lower()
    return re.search(rf"(?<![\w.]){re.escape(tok)}(?![\d])", txt) is not None


def gold_rows(doc: Document, fact: dict[str, Any], aliases: Sequence[str]) -> frozenset[int]:
    return gold_with_basis(doc, fact, aliases)[0]


def gold_with_basis(
    doc: Document, fact: dict[str, Any], aliases: Sequence[str]
) -> tuple[frozenset[int], str]:
    """Gold rows of a fact and how its first location was labelled: ``label`` (anchor label
    or row label), ``value`` (value / delegation target text) or ``alias`` (CTQ alias in the
    truth section; weakest)."""
    rows = [r for r in _body(doc.rows) if _on_location(r, fact)]
    gold: set[int] = set()
    basis = "none"
    for loc in fact.get("locations", []):
        sec = skeleton(loc["section"][-1]) if loc.get("section") else None
        cand = [r for r in rows if sec is None or (r.section and skeleton(r.section[-1]) == sec)]
        anchor = loc.get("anchor", {})
        label = anchor.get("row") if anchor.get("kind") == "table_row" else anchor.get("label")
        hit: list[Row] = []
        how = "label"
        if label:
            lab = skeleton(label)
            hit = [r for r in cand if lab and lab in skeleton(r.text)]
        if not hit:
            how = "value"
            toks = [t for t in _tokens(fact) if t]
            if fact.get("delegated_to"):
                toks.append(str(fact["delegated_to"]))
            hit = [r for r in cand if any(_value_in(t, r.text) for t in toks)]
        if not hit:
            how = "alias"
            al = [skeleton(a) for a in aliases if len(skeleton(a)) > 2]
            hit = [r for r in cand if any(a in skeleton(r.text) for a in al)]
        if basis == "none" and hit:
            basis = how
        gold.update(r.index for r in hit)
    return frozenset(gold), basis


# --- per-document preparation (parallel) ---------------------------------------------------


def _page_bucket(pages: int) -> str:
    """Document length slice; per-document ranking gets harder as chunks per document grow."""
    if pages <= 0:
        return "unknown"  # DOCX / CSV twins record no page count
    if pages >= 20:
        return "20+"
    if pages >= 10:
        return "10-19"
    if pages >= 3:
        return "3-9"
    return "1-2"


def _prepare(args: tuple[str, str, dict[str, Any]]) -> dict[str, Any]:
    corpus, register, rec = args
    reg = load_register(register)
    ctqs = {c.ctq_id: c for f in reg.values() for c in f.ctqs}
    doc = read_document(Path(corpus) / rec["file"])
    chunks = {s: chunk_rows(doc, s) for s in STRATEGIES} if doc.text_layer else {}
    cases = []
    unlabelled = []
    for fact in rec["facts"]:
        if fact["status"] not in LOCATED or not fact.get("locations"):
            continue
        c = ctqs.get(fact["ctq_id"])
        gold, basis = (
            gold_with_basis(doc, fact, c.aliases if c else ())
            if doc.text_layer
            else (frozenset(), "none")
        )
        groups = {
            "format": rec["format"],
            "genre": rec["genre"],
            "layout_seen": "unseen" if rec.get("layout_holdout") else "seen",
            "anchor": fact["locations"][0]["anchor"]["kind"],
            "pages": _page_bucket(int(rec.get("pages") or 0)),
            "gold": basis,
            "truth_status": fact["status"],
        }
        if fact["status"] == "STATED":  # length effect without the delegation confound
            groups["pages_stated"] = groups["pages"]
        if gold:
            cases.append(Case(rec["doc_id"], fact["fact_id"], fact["ctq_id"], gold, groups))
        else:
            unlabelled.append({"fact_id": fact["fact_id"], **groups})
    return {"doc_id": rec["doc_id"], "chunks": chunks, "cases": cases, "unlabelled": unlabelled}


# --- queries and ranking -------------------------------------------------------------------


def query_texts(register: dict[str, FamilySpec]) -> dict[tuple[str, str], str]:
    out = {}
    for fam in register.values():
        for c in fam.ctqs:
            out[(c.ctq_id, "name")] = c.name
            out[(c.ctq_id, "register")] = " ; ".join(dict.fromkeys(c.aliases))
    return out


Embedder = Callable[[Sequence[str]], list[list[float]]]


def _prepare_all(
    corpus: Path, register_path: Path, only: set[str] | None, workers: int | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records = [
        json.loads(line) for line in (corpus / "truth/documents.jsonl").open(encoding="utf-8")
    ]
    if only is not None:
        records = [r for r in records if r["doc_id"] in only]
    n = workers or max(1, (os.cpu_count() or 2) - 1)
    jobs = [(str(corpus), str(register_path), r) for r in records]
    with ProcessPoolExecutor(n) as pool:
        prepared = list(pool.map(_prepare, jobs, chunksize=2))
    return records, prepared


def export_texts(
    corpora: Sequence[tuple[Path, Path]], out: Path, *, workers: int | None = None
) -> dict[str, Any]:
    """Write every distinct chunk and query text of the given corpora to ``out/texts.jsonl``
    so that embeddings can be computed elsewhere (e.g. a free GPU notebook) and read back with
    :class:`PrecomputedEmbedder`. Only SYNTHETIC corpus text is exported."""
    import hashlib

    if out.exists():
        raise FileExistsError(f"{out} exists; use a new directory")
    texts: dict[str, None] = {}
    sources = []
    for corpus, register_path in corpora:
        manifest = json.loads((corpus / "manifest.json").read_text("utf-8"))
        if manifest.get("evidence_class") != "SYNTHETIC":
            raise ValueError(f"{corpus} is not a SYNTHETIC corpus; refusing to export")
        _, prepared = _prepare_all(corpus, register_path, None, workers)
        for p in prepared:
            for strategy in STRATEGIES:
                for ch in p["chunks"].get(strategy, []):
                    texts.setdefault(ch.text, None)
        for q in query_texts(load_register(register_path)).values():
            texts.setdefault(q, None)
        sources.append(
            {
                "corpus": corpus.name,
                "manifest_sha256": hashlib.sha256(
                    (corpus / "manifest.json").read_bytes()
                ).hexdigest(),
            }
        )
    out.mkdir(parents=True)
    lines = [json.dumps({"i": i, "text": t}, ensure_ascii=False) for i, t in enumerate(texts)]
    data = ("\n".join(lines) + "\n").encode("utf-8")
    (out / "texts.jsonl").write_bytes(data)
    meta = {
        "eval_version": RAG_EVAL_VERSION,
        "evidence_class": "SYNTHETIC",
        "texts": len(lines),
        "texts_sha256": hashlib.sha256(data).hexdigest(),
        "sources": sources,
        "strategies": list(STRATEGIES),
    }
    (out / "export_manifest.json").write_text(json.dumps(meta, indent=1) + "\n", "utf-8")
    return meta


class PrecomputedEmbedder:
    """Vectors computed elsewhere for ``texts.jsonl`` (row i of ``vectors.npy`` = text i).
    Checks the texts hash recorded by the notebook and the vector shape; an unknown text raises
    (a mismatch between export and evaluation is never silently embedded differently)."""

    def __init__(self, directory: Path) -> None:
        import hashlib

        import numpy as np

        data = (directory / "texts.jsonl").read_bytes()
        meta = json.loads((directory / "vectors_meta.json").read_text("utf-8"))
        if meta.get("texts_sha256") != hashlib.sha256(data).hexdigest():
            raise ValueError("vectors were computed for a different texts.jsonl")
        texts = [json.loads(line)["text"] for line in data.decode("utf-8").splitlines()]
        vecs = np.load(directory / "vectors.npy")
        if vecs.shape != (len(texts), meta["dimensions"]):
            raise ValueError(f"vectors.npy shape {vecs.shape} does not match {len(texts)} texts")
        norms = np.linalg.norm(vecs, axis=1)
        if not np.allclose(norms, 1.0, atol=1e-2):
            raise ValueError("vectors are not L2-normalised")
        self.meta = meta
        self.model_key = f"{meta['model']}@{str(meta['revision'])[:12]} ({meta['device']})"
        self._index = {t: i for i, t in enumerate(texts)}
        self._vecs = vecs.astype(np.float32)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        missing = [t for t in texts if t not in self._index]
        if missing:
            raise KeyError(f"{len(missing)} texts were not exported, e.g. {missing[0][:60]!r}")
        return [self._vecs[self._index[t]].tolist() for t in texts]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _rank_dense(qv: Sequence[float], keys: list[str], vecs: Any) -> list[str]:
    try:
        import numpy as np

        scores = np.asarray(vecs) @ np.asarray(qv)
        order = sorted(range(len(keys)), key=lambda i: (-float(scores[i]), keys[i]))
    except ImportError:  # pragma: no cover - numpy comes with the embedding extra
        sc = [_dot(qv, v) for v in vecs]
        order = sorted(range(len(keys)), key=lambda i: (-sc[i], keys[i]))
    return [keys[i] for i in order]


def _metrics(ranking: list[str], relevant: set[str], size: dict[str, int]) -> dict[str, float]:
    """Rank metrics plus budget metrics: chunks are read in rank order while the running token
    total stays within the budget; ``tokens_to_hit`` counts tokens read up to and including the
    first relevant chunk."""
    out: dict[str, float] = {}
    for k in KS:
        top = set(ranking[:k])
        out[f"hit@{k}"] = float(bool(top & relevant))
        out[f"recall@{k}"] = len(top & relevant) / len(relevant)
    rr = 0.0
    read = 0
    to_hit = 0.0
    for i, key in enumerate(ranking, start=1):
        read += size[key]
        if key in relevant:
            rr = 1.0 / i
            to_hit = float(read)
            break
    out["mrr"] = rr
    out["tokens_to_hit"] = to_hit
    for budget in BUDGETS:
        total = 0
        hit = False
        for key in ranking:
            total += size[key]
            if total > budget:
                break
            if key in relevant:
                hit = True
                break
        out[f"hit@{budget}tok"] = float(hit)
    return out


def evaluate(
    corpus: Path,
    register_path: Path,
    embed: Embedder,
    *,
    model: str,
    only: set[str] | None = None,
    workers: int | None = None,
    batch: int = 64,
) -> dict[str, Any]:
    records, prepared = _prepare_all(corpus, register_path, only, workers)
    register = load_register(register_path)
    queries = query_texts(register)
    qkeys = sorted({k for p in prepared for c in p["cases"] for k in queries if k[0] == c.ctq_id})
    qvec = dict(zip(qkeys, embed([queries[k] for k in qkeys]), strict=True))
    sums: defaultdict[tuple[str, str, str], defaultdict[str, defaultdict[str, list[float]]]]
    sums = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    chunk_stats: dict[str, dict[str, float]] = {}
    for strategy in STRATEGIES:
        all_chunks = [(p["doc_id"], ch) for p in prepared for ch in p["chunks"].get(strategy, [])]
        # Embed each distinct text once and keep vectors as float32 rows (memory: the 7.8 GB
        # host swapped with Python float lists).
        import numpy as np

        distinct = list(dict.fromkeys(ch.text for _, ch in all_chunks))
        index = {t: i for i, t in enumerate(distinct)}
        matrix = np.zeros((len(distinct), 0), dtype=np.float32)
        parts = []
        for i in range(0, len(distinct), batch):
            parts.append(np.asarray(embed(distinct[i : i + batch]), dtype=np.float32))
        if parts:
            matrix = np.vstack(parts)
        by_doc: dict[str, tuple[list[Chunk], list[int]]] = defaultdict(lambda: ([], []))
        for doc_id, ch in all_chunks:
            by_doc[doc_id][0].append(ch)
            by_doc[doc_id][1].append(index[ch.text])
        sizes = [ch.tokens for _, ch in all_chunks]
        chunk_stats[strategy] = {
            "chunks": len(sizes),
            "chunks_per_document": round(len(sizes) / max(1, len(by_doc)), 1),
            "mean_tokens": round(sum(sizes) / len(sizes), 1) if sizes else 0.0,
            "max_tokens": max(sizes) if sizes else 0,
        }
        for p in prepared:
            chunks, rows_ix = by_doc.get(p["doc_id"], ([], []))
            if not chunks:
                continue
            vecs = matrix[rows_ix]
            keys = [c.key for c in chunks]
            size = {c.key: c.tokens for c in chunks}
            bm25 = Bm25Index([(c.key, c.text) for c in chunks])
            for case in p["cases"]:
                relevant = {c.key for c in chunks if c.rows & case.gold}
                if not relevant:
                    continue
                for style in STYLES:
                    q = queries[(case.ctq_id, style)]
                    lex = [s.key for s in bm25.search(q)]
                    scored = set(lex)
                    lex += [k for k in keys if k not in scored]  # unscored chunks last
                    dense = _rank_dense(qvec[(case.ctq_id, style)], keys, vecs)
                    ranks = {"bm25": lex, "dense": dense, "hybrid": rrf([lex, dense])}
                    for method, ranking in ranks.items():
                        m = _metrics(ranking, relevant, size)
                        slot = sums[(strategy, method, style)]
                        for axis, key in [("overall", "all"), *case.groups.items()]:
                            for name, val in m.items():
                                slot[f"{axis}={key}"][name].append(val)
    results = []
    for (strategy, method, style), slot in sorted(sums.items()):
        groups = {}
        for g, ms in sorted(slot.items()):
            groups[g] = {"queries": len(ms["mrr"])} | {
                name: round(sum(v) / len(v), 4) for name, v in ms.items()
            }
        results.append({"strategy": strategy, "method": method, "query": style, "groups": groups})
    unlabelled = [u for p in prepared for u in p["unlabelled"]]
    cases = sum(len(p["cases"]) for p in prepared)
    return {
        "eval_version": RAG_EVAL_VERSION,
        "evidence_class": "SYNTHETIC",
        "status": "DRAFT_SYNTHETIC_NOT_APPROVED",
        "corpus": corpus.name,
        "documents": len(records),
        "embedding_model": model,
        "parameters": {
            "section_max_tokens": SECTION_MAX_TOKENS,
            "window_tokens": WINDOW_TOKENS,
            "window_overlap": WINDOW_OVERLAP,
            "rrf_k0": 60,
            "bm25": {"k1": 1.5, "b": 0.75},
            "scope": "chunks of the same document",
        },
        "located_facts": cases + len(unlabelled),
        "labelled_facts": cases,
        "unlabelled_facts": len(unlabelled),
        "unlabelled_by_anchor": _count(unlabelled, "anchor"),
        "chunks": chunk_stats,
        "budgets_tokens": list(BUDGETS),
        "results": results,
    }


def _count(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for it in items:
        out[str(it[key])] += 1
    return dict(sorted(out.items()))


def to_markdown(report: dict[str, Any], command: str) -> str:
    lines = [
        f"# SPEC retrieval evaluation ({report['corpus']})",
        "",
        f"- Evidence class: **{report['evidence_class']}**; status `{report['status']}`.",
        f"- `{report['eval_version']}`; embedding `{report['embedding_model']}`; documents "
        f"{report['documents']}; facts labelled {report['labelled_facts']} of "
        f"{report['located_facts']} located (unlabelled by anchor: "
        f"{report['unlabelled_by_anchor']}).",
        f"- Command: `{command}`",
        "",
        "| strategy | chunks | per document | mean tokens | max tokens |",
        "|---|---:|---:|---:|---:|",
    ]
    for s, c in report["chunks"].items():
        lines.append(
            f"| {s} | {c['chunks']} | {c['chunks_per_document']} | {c['mean_tokens']} "
            f"| {c['max_tokens']} |"
        )
    cols = ["hit@1", "hit@5", "recall@5", "hit@512tok", "hit@1024tok", "hit@2048tok"]
    lines += [
        "",
        "| strategy | method | query | queries | " + " | ".join(cols) + " | MRR | tokens to hit |",
        "|---|---|---|---:|" + "---:|" * (len(cols) + 2),
    ]
    for r in report["results"]:
        g = r["groups"]["overall=all"]
        lines.append(
            f"| {r['strategy']} | {r['method']} | {r['query']} | {g['queries']} | "
            + " | ".join(f"{100 * g[k]:.1f}%" for k in cols)
            + f" | {g['mrr']:.3f} | {g['tokens_to_hit']:.0f} |"
        )
    return "\n".join(lines) + "\n"
