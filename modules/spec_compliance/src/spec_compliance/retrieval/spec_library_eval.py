"""Context relevance of the specification library search.

Rules: docs/validation/RAG_EVALUATION_PROTOCOL.md.

Scores every combination on one question split: specification search by description, exact part
number lookup, and clause search inside the scope of a specification. Answers come from the
library's answer key. ``final`` is refused unless it is unlocked explicitly.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from spec_compliance.retrieval.bm25 import Bm25Index
from spec_compliance.retrieval.fusion import rrf
from spec_compliance.retrieval.spec_library import (
    METHODS,
    Chunk,
    Embed,
    Revision,
    SpecLibrary,
    card,
    chunks,
    rank,
)
from spec_compliance.retrieval.text import tokenize

LIBRARY_EVAL_VERSION = "spec-library-eval-0.4.0"
SPLITS = ("dev", "check", "final")
K = 5
SPEC_TEXTS = ("CARD", "CLAUSES")  # one short description, or the best clause of the document
# REQUIREMENT_GIVEN: the requirement clause of the item is known from the structured data. It is
# always handed over, so its chunk is not searched and takes no place among the first five.
SCOPES = ("ALL_STANDARDS", "ITEM_STANDARDS", "REQUIREMENT_GIVEN")
CHUNKS = ("CLAUSE", "CLAUSE_WITH_TITLE", "SECTION")
QUERIES = ("NAME", "INTENT", "SPLIT")
# One question for everything (INTENT), or one per need whose rankings are fused (SPLIT).
NEEDS = (
    "test conditions, measuring method and specimen",
    "sampling and acceptance",
    "deviation, exception or special case",
)
GATES = {"recall@5": (0.85, 0.95), "precision@5": (0.70, 0.85)}


class SplitLocked(RuntimeError):
    pass


def _load(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines()]


def context_precision(ranking: Sequence[str], relevant: set[str], k: int = K) -> float:
    """Mean of precision@i over the ranks i <= k that hold a relevant clause; 0 without any."""
    hits = 0
    total = 0.0
    for i, key in enumerate(ranking[:k], start=1):
        if key in relevant:
            hits += 1
            total += hits / i
    return total / hits if hits else 0.0


def ndcg(ranking: Sequence[str], grade: dict[str, int], k: int = K) -> float:
    """Graded order quality: 1.0 when the best grades come first. Gain 2^grade - 1."""

    def gain(grades: Sequence[int]) -> float:
        return math.fsum(float(2**g - 1) / math.log2(i + 1) for i, g in enumerate(grades, start=1))

    best = gain(sorted(grade.values(), reverse=True)[:k])
    return gain([grade.get(key, 0) for key in ranking[:k]]) / best if best else 0.0


def recall(ranking: Sequence[str], relevant: set[str], k: int = K) -> float:
    return len(set(ranking[:k]) & relevant) / len(relevant)


def reciprocal_rank(ranking: Sequence[str], relevant: set[str]) -> float:
    return next((1.0 / i for i, key in enumerate(ranking, start=1) if key in relevant), 0.0)


def bootstrap(values: Sequence[float], groups: Sequence[str], *, rounds: int = 2000) -> list[float]:
    """95 % interval of the mean; whole part groups are drawn, not single cases."""
    import numpy as np

    names, which = np.unique(np.asarray(groups), return_inverse=True)
    total = np.bincount(which, weights=np.asarray(values, dtype=float))
    count = np.bincount(which)
    drawn = np.random.default_rng(20261224).integers(0, len(names), (rounds, len(names)))
    means = np.sort(total[drawn].sum(axis=1) / count[drawn].sum(axis=1))
    return [round(float(means[int(rounds * q)]), 4) for q in (0.025, 0.975)]


def _mean(rows: Sequence[dict[str, Any]], key: str) -> float:
    return round(sum(float(r[key]) for r in rows) / len(rows), 4)


def _verdict(value: float, gate: str) -> str:
    low, target = GATES[gate]
    return "TARGET" if value >= target else "MINIMUM" if value >= low else "BELOW"


@dataclass(slots=True)
class Context:
    root: Path
    lib: SpecLibrary
    day: date
    groups: dict[str, str]  # part number -> part group (the unit of resampling)
    names: dict[str, str]  # CTQ id -> item name written in the specifications


def open_library(root: Path) -> Context:
    manifest = json.loads((root / "manifest.json").read_text("utf-8"))
    for name, digest in manifest["files"].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} differs from the manifest")
    lib = SpecLibrary.load(root)
    return Context(
        root,
        lib,
        date.fromisoformat(manifest["as_of"]),
        {
            p["part_no"]: f"{p['part_no'][:2]}{p['group']}"
            for p in _load(root / "truth/parts.jsonl")
        },
        {q["ctq_id"]: q["item"] for r in lib.revisions.values() for q in r.requirements},
    )


def _check_split(split: str, unlock_final: bool) -> None:
    if split not in SPLITS:
        raise ValueError(f"unknown split {split!r}")
    if split == "final" and not unlock_final:
        raise SplitLocked("the final questions are scored once, after the method is chosen")


def evaluate_lookup(ctx: Context) -> dict[str, Any]:
    wrong = []
    forms: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for q in _load(ctx.root / "questions/lookup.jsonl"):
        got = ctx.lib.lookup(q["text"], ctx.day)
        ok = got.revision == q["expected"] and got.status == q["reason"]
        forms[q["form"]][0] += ok
        forms[q["form"]][1] += 1
        if not ok:
            wrong.append(q["query_id"])
    total = sum(n for _, n in forms.values())
    return {
        "questions": total,
        "accuracy": round((total - len(wrong)) / total, 4),
        "by_form": {k: f"{a}/{b}" for k, (a, b) in sorted(forms.items())},
        "wrong": wrong,
    }


# --- specification search ------------------------------------------------------------------


def _spec_docs(revs: Sequence[Revision], text: str) -> list[tuple[str, str]]:
    if text == "CARD":
        return [(r.key, card(r)) for r in revs]
    return [(c.key, c.text) for r in revs for c in r.clauses]


def _documents(keys: Sequence[str]) -> list[str]:
    """Clause ranking to document ranking: a document takes the place of its best clause."""
    return list(dict.fromkeys(k.split("#")[0] for k in keys))


def search_specifications(
    ctx: Context, split: str, embed: Embed | None, *, unlock_final: bool = False
) -> list[dict[str, Any]]:
    _check_split(split, unlock_final)
    questions = _load(ctx.root / f"questions/descriptions_{split}.jsonl")
    current = ctx.lib.specifications(ctx.day)
    everything = [r for r in ctx.lib.revisions.values() if r.part_no]
    key_of = {r.part_no: r.key for r in current}
    out = []
    for text in SPEC_TEXTS:
        docs, all_docs = _spec_docs(current, text), _spec_docs(everything, text)
        index, all_index = Bm25Index(docs), Bm25Index(all_docs)
        vectors = embed([t for _, t in docs]) if embed else None
        for method in METHODS:
            if method != "bm25" and embed is None:
                continue
            rows = []
            for q in questions:
                ranking = _documents(
                    rank(q["text"], docs, method, embed, index=index, vectors=vectors)
                )
                gold = {key_of[p] for p in q["gold_parts"]}
                # What the version filter prevents; measured with BM25 only.
                unfiltered = (
                    _documents(rank(q["text"], all_docs, method, None, index=all_index))
                    if method == "bm25"
                    else []
                )
                rows.append(
                    {
                        "id": q["query_id"],
                        "language": q["language"],
                        "group": ctx.groups[q["asked_part"]],
                        "recall@5": recall(ranking, gold),
                        "hit@1": float(bool(ranking) and ranking[0] in gold),
                        "mrr": reciprocal_rank(ranking, gold),
                        "old@5": sum(
                            not ctx.lib.revisions[k].in_force(ctx.day) for k in ranking[:K]
                        ),
                        "old_without_filter@5": sum(
                            not ctx.lib.revisions[k].in_force(ctx.day) for k in unfiltered[:K]
                        ),
                        "top": ranking[:K],
                        "gold": sorted(gold),
                    }
                )
            for lang in ("en", "zh"):
                part = [r for r in rows if r["language"] == lang]
                value = _mean(part, "recall@5")
                out.append(
                    {
                        "text": text,
                        "method": method,
                        "language": lang,
                        "questions": len(part),
                        "recall@5": value,
                        "interval": bootstrap(
                            [r["recall@5"] for r in part], [r["group"] for r in part]
                        ),
                        "gate": _verdict(value, "recall@5"),
                        "hit@1": _mean(part, "hit@1"),
                        "mrr": _mean(part, "mrr"),
                        "superseded": sum(r["old@5"] for r in part),
                        "superseded_without_filter": sum(r["old_without_filter@5"] for r in part)
                        if method == "bm25"
                        else None,
                        "missed": [r["id"] for r in part if r["recall@5"] < 1],
                    }
                )
    return out


# --- clause search -------------------------------------------------------------------------


def _unranked(ctx: Context, cases: list[dict[str, Any]], scope: str) -> dict[str, Any]:
    """Everything in the scope, without a search: the size the search has to beat."""
    rows = []
    for case in cases:
        pool, _, _ = _pool(ctx, case, scope, "CLAUSE", None)
        relevant = {f"{d}#{n}" for d, n in (*case["gold"], *case["supporting"])}
        size = {c.key: len(tokenize(c.text)) for c in pool}
        total = sum(size.values())
        rows.append(
            {
                "recall": len({f"{d}#{n}" for d, n in case["gold"]} & set(size))
                / len(case["gold"]),
                "tokens": total,
                "relevant_tokens": sum(size[k] for k in relevant) / total,
            }
        )
    return {
        "scope": scope,
        "chunk": "WHOLE_SCOPE",
        "query": "-",
        "method": "none",
        "cases": len(rows),
        "recall": _mean(rows, "recall"),
        "tokens": _mean(rows, "tokens"),
        "relevant_tokens": _mean(rows, "relevant_tokens"),
    }


def _queries(ctx: Context, ctq_id: str, style: str) -> list[str]:
    name = ctx.names[ctq_id]
    if style == "NAME":
        return [name]
    if style == "INTENT":
        return [f"{name}: {', '.join(NEEDS)}"]
    return [f"{name}: {need}" for need in NEEDS]


def search_clauses(
    ctx: Context, split: str, embed: Embed | None, *, unlock_final: bool = False
) -> dict[str, Any]:
    _check_split(split, unlock_final)
    cases = [c for c in _load(ctx.root / "truth/clauses.jsonl") if c["split"] == split]
    scored = [c for c in cases if c["gold"]]
    out = []
    for scope in SCOPES:
        for kind in CHUNKS:
            pools = [_pool(ctx, c, scope, kind, embed) for c in scored]
            for query in QUERIES:
                for method in METHODS:
                    if method != "bm25" and embed is None:
                        continue
                    rows = [
                        _clause_row(ctx, c, *pool, query, method, embed)
                        for c, pool in zip(scored, pools, strict=True)
                    ]
                    out.append(_clause_summary(rows, scope, kind, query, method))
    for scope in SCOPES[:2]:
        out.append(_unranked(ctx, scored, scope))
    return {
        "cases": len(cases),
        "scored": len(scored),
        "without_basis": len(cases) - len(scored),
        "results": out,
    }


def _pool(
    ctx: Context, case: dict[str, Any], scope: str, kind: str, embed: Embed | None
) -> tuple[list[Chunk], Bm25Index, Any]:
    spec = ctx.lib.revisions[case["spec_key"]]
    requirement = next(q["clause"] for q in spec.requirements if q["ctq_id"] == case["ctq_id"])
    named = None if scope == "ALL_STANDARDS" else requirement
    pool = chunks(ctx.lib.scope(spec, ctx.day, named), kind)
    if scope == "REQUIREMENT_GIVEN":
        pool = [c for c in pool if spec.clause(requirement) not in c.clauses]
    vectors = embed([c.text for c in pool]) if embed else None
    return pool, Bm25Index([(c.key, c.text) for c in pool]), vectors


def _clause_row(
    ctx: Context,
    case: dict[str, Any],
    pool: list[Chunk],
    index: Bm25Index,
    vectors: Any,
    query: str,
    method: str,
    embed: Embed | None,
) -> dict[str, Any]:
    spec = ctx.lib.revisions[case["spec_key"]]
    docs = [(c.key, c.text) for c in pool]
    lists = [
        rank(q, docs, method, embed, index=index, vectors=vectors)
        for q in _queries(ctx, case["ctq_id"], query)
    ]
    ranking = lists[0] if len(lists) == 1 else rrf(lists)
    deciding = {f"{d}#{n}" for d, n in case["gold"]}
    relevant = deciding | {f"{d}#{n}" for d, n in case["supporting"]}
    by_key = {c.key: c for c in pool}
    top = [by_key[k] for k in ranking[:K]]
    # A chunk counts as relevant if it holds a relevant clause; recall counts the clauses.
    good = {c.key for c in pool if any(x.key in relevant for x in c.clauses)}
    strict = {c.key for c in pool if any(x.key in deciding for x in c.clauses)}
    read = [x for c in top for x in c.clauses]
    found = deciding & {x.key for x in read}
    size = sum(len(tokenize(x.text)) for x in read)
    reachable = {c.doc for c in ctx.lib.scope(spec, ctx.day)}
    return {
        "id": case["case_id"],
        "source": case["source"],
        "group": ctx.groups[str(spec.part_no)],
        "pool": len(pool),
        "recall@5": len(found) / len(deciding),
        "complete": float(found == deciding),
        "precision@5": context_precision(ranking, good),
        "strict_precision@5": context_precision(ranking, strict),
        "relevant_share": len(set(ranking[:K]) & good) / K,
        "relevant_tokens": sum(len(tokenize(x.text)) for x in read if x.key in relevant)
        / max(size, 1),
        "ndcg@5": ndcg(ranking, {k: 2 if k in strict else 1 for k in good}),
        "mrr": reciprocal_rank(ranking, strict),
        "tokens": size,
        "superseded": sum(not ctx.lib.revisions[x.doc].in_force(ctx.day) for x in read),
        "foreign": sum(x.doc not in reachable for x in read),
        "missing": sorted(deciding - found),
    }


def _clause_summary(
    rows: list[dict[str, Any]], scope: str, chunk: str, query: str, method: str
) -> dict[str, Any]:
    groups = [r["group"] for r in rows]
    out: dict[str, Any] = {
        "scope": scope,
        "chunk": chunk,
        "query": query,
        "method": method,
        "cases": len(rows),
    }
    for key in (
        "recall@5",
        "complete",
        "precision@5",
        "strict_precision@5",
        "relevant_share",
        "relevant_tokens",
        "ndcg@5",
        "mrr",
        "tokens",
        "pool",
    ):
        out[key] = _mean(rows, key)
    for key in ("recall@5", "precision@5"):
        out[f"{key}_interval"] = bootstrap([r[key] for r in rows], groups)
        out[f"{key}_gate"] = _verdict(out[key], key)
    out["superseded"] = sum(r["superseded"] for r in rows)
    out["foreign"] = sum(r["foreign"] for r in rows)
    by: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        for s in r["source"].split("+"):
            by[s].append(r)
    out["recall_by_source"] = {
        s: [round(_mean(v, "recall@5"), 4), len(v)] for s, v in sorted(by.items())
    }
    out["incomplete"] = [{"id": r["id"], "missing": r["missing"]} for r in rows if r["missing"]]
    return out


# --- embeddings ----------------------------------------------------------------------------


def texts_to_embed(ctx: Context, split: str, *, unlock_final: bool = False) -> list[str]:
    """Every distinct text the evaluation of one split needs."""
    _check_split(split, unlock_final)
    texts: dict[str, None] = {}
    for rev in ctx.lib.revisions.values():
        if not rev.in_force(ctx.day):
            continue
        if rev.part_no:
            texts.setdefault(card(rev))
        for kind in CHUNKS:
            for chunk in chunks(rev.clauses, kind):
                texts.setdefault(chunk.text)
    for q in _load(ctx.root / f"questions/descriptions_{split}.jsonl"):
        texts.setdefault(q["text"])
    for ctq_id in ctx.names:
        for style in QUERIES:
            for text in _queries(ctx, ctq_id, style):
                texts.setdefault(text)
    return list(texts)


def export_texts(ctx: Context, split: str, out: Path) -> int:
    """Files for ``scripts/kaggle_bge_m3_embed.py``; the texts are SYNTHETIC. Never ``final``."""
    texts = texts_to_embed(ctx, split)
    out.mkdir(parents=True)
    lines = [json.dumps({"i": i, "text": t}, ensure_ascii=False) for i, t in enumerate(texts)]
    data = ("\n".join(lines) + "\n").encode("utf-8")
    (out / "texts.jsonl").write_bytes(data)
    meta = {
        "eval_version": LIBRARY_EVAL_VERSION,
        "evidence_class": "SYNTHETIC",
        "split": split,
        "texts": len(texts),
        "texts_sha256": hashlib.sha256(data).hexdigest(),
    }
    (out / "export_manifest.json").write_text(json.dumps(meta, indent=1) + "\n", "utf-8")
    return len(texts)


class VectorCache:
    """Vectors on disk, one row per text. A text is computed once per model."""

    def __init__(self, path: Path, model_key: str, compute: Embed) -> None:
        import numpy as np

        self.path, self.model_key, self._compute = path, model_key, compute
        self._index: dict[str, int] = {}
        self._rows: list[Any] = []
        if path.with_suffix(".json").is_file():
            meta = json.loads(path.with_suffix(".json").read_text("utf-8"))
            if meta["model_key"] != model_key:
                raise ValueError(f"{path} holds vectors of {meta['model_key']}")
            rows = np.load(path.with_suffix(".npy"))
            if len(rows) != len(meta["texts"]):
                raise ValueError(f"{path}: {len(rows)} vectors for {len(meta['texts'])} texts")
            self._index = {t: i for i, t in enumerate(meta["texts"])}
            self._rows = list(rows)

    def prepare(self, texts: Sequence[str]) -> int:
        """Compute and store the missing texts; returns how many were new."""
        import numpy as np

        new = [t for t in dict.fromkeys(texts) if t not in self._index]
        if new:
            for t, v in zip(new, self._compute(new), strict=True):
                self._index[t] = len(self._rows)
                self._rows.append(np.asarray(v, dtype=np.float32))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            np.save(self.path.with_suffix(".npy"), np.stack(self._rows))
            meta = {"model_key": self.model_key, "texts": list(self._index)}
            self.path.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), "utf-8")
        return len(new)

    def embed(self, texts: Sequence[str]) -> Any:
        import numpy as np

        return np.stack([self._rows[self._index[t]] for t in texts])


def evaluate_library(
    root: Path, split: str, embed: Embed | None, *, model: str, unlock_final: bool = False
) -> dict[str, Any]:
    ctx = open_library(root)
    return {
        "eval_version": LIBRARY_EVAL_VERSION,
        "evidence_class": "SYNTHETIC",
        "split": split,
        "model": model,
        "manifest_sha256": hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest(),
        "as_of": ctx.day.isoformat(),
        "lookup": evaluate_lookup(ctx),
        "specifications": search_specifications(ctx, split, embed, unlock_final=unlock_final),
        "clauses": search_clauses(ctx, split, embed, unlock_final=unlock_final),
    }


# --- report --------------------------------------------------------------------------------


def _pct(x: float) -> str:
    return f"{100 * x:.1f}"


def _span(pair: Sequence[float]) -> str:
    return f"{_pct(pair[0])} to {_pct(pair[1])}"


def to_markdown(report: dict[str, Any]) -> str:
    """Full result tables of one split; every combination is listed, best or not."""
    look, clauses = report["lookup"], report["clauses"]
    out = [
        f"### Split `{report['split']}`",
        "",
        f"Model: {report['model']}. Part-number lookup: {look['questions']} questions, "
        f"{_pct(look['accuracy'])} % right.",
        "",
        "Specification search. Percent; 95 % interval by part group.",
        "",
        "| Text | Method | Language | Questions | Recall@5 | Interval | Hit@1 | MRR | "
        "Superseded | Superseded without filter |",
        "|---|---|---|---:|---:|---|---:|---:|---:|---:|",
    ]
    for r in report["specifications"]:
        old = r["superseded_without_filter"]
        out.append(
            f"| {r['text']} | {r['method']} | {r['language']} | {r['questions']} | "
            f"{_pct(r['recall@5'])} | {_span(r['interval'])} | {_pct(r['hit@1'])} | "
            f"{r['mrr']:.3f} | {r['superseded']} | {'-' if old is None else old} |"
        )
    out += [
        "",
        f"Clause search: {clauses['scored']} scored cases; {clauses['without_basis']} items "
        "without a stated condition are left out.",
        "",
        "| Scope | Chunk | Query | Method | Recall@5 | Interval | Context precision@5 | Interval | "
        "Strict precision@5 | NDCG@5 | MRR | Complete | Relevant tokens | Tokens |",
        "|---|---|---|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in clauses["results"]:
        head = f"| {r['scope']} | {r['chunk']} | {r['query']} | {r['method']} | "
        tail = f"{_pct(r['relevant_tokens'])} | {r['tokens']:.0f} |"
        if r["method"] == "none":
            out.append(f"{head}{_pct(r['recall'])} (all read) | - | - | - | - | - | - | - | {tail}")
            continue
        out.append(
            f"{head}{_pct(r['recall@5'])} | {_span(r['recall@5_interval'])} | "
            f"{_pct(r['precision@5'])} | {_span(r['precision@5_interval'])} | "
            f"{_pct(r['strict_precision@5'])} | {r['ndcg@5']:.3f} | {r['mrr']:.3f} | "
            f"{_pct(r['complete'])} | {tail}"
        )
    return "\n".join(out) + "\n"
