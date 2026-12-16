"""Offline hybrid-fusion tuning with a held-out parameter-group test split (T6).

All documents for one (material family, parameter) share a split. This prevents the same
question wording from appearing in tuning and test through different supplier documents.
Only tuning scores choose the method; test scores are computed once after selection.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from spec_compliance.retrieval.evaluation import (
    Corpus,
    Rankers,
    precision_at,
    query_text,
    recall_at,
)
from spec_compliance.retrieval.fusion import RRF_K0

SEED = 20261215
STYLES = ("en", "en_paraphrase", "zh_tw")
# Fixed before looking at the held-out scores. Dense is the tie-break preference.
CANDIDATES: dict[str, tuple[float, bool]] = {
    "dense": (0.0, False),
    "rrf_equal": (1.0, False),
    "rrf_bm25_025": (0.25, False),
    "rrf_bm25_050": (0.5, False),
    "rrf_bm25_200": (2.0, False),
    "rrf_latin_only": (1.0, True),
    "rrf_latin_only_bm25_050": (0.5, True),
}


@dataclass(frozen=True)
class Case:
    task: str
    group: tuple[str, str]  # material family, parameter
    style: str
    query: str
    candidates: tuple[str, ...]
    relevant: frozenset[str]


def split_groups(
    groups: set[tuple[str, str]], seed: int = SEED
) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Stratify by family; reserve about 30% of parameter groups for final test."""
    by_family: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for group in sorted(groups):
        by_family[group[0]].append(group)
    tune: set[tuple[str, str]] = set()
    test: set[tuple[str, str]] = set()
    for family, rows in sorted(by_family.items()):
        if len(rows) < 2:
            raise ValueError(f"{family}: at least two parameter groups required")
        random.Random(f"{seed}:{family}").shuffle(rows)
        n_test = min(len(rows) - 1, max(1, round(len(rows) * 0.3)))
        test.update(rows[:n_test])
        tune.update(rows[n_test:])
    return tune, test


def make_cases(corpus: Corpus) -> list[Case]:
    by_doc: dict[str, list[str]] = defaultdict(list)
    by_family: dict[str, list[str]] = defaultdict(list)
    doc_family: dict[str, str] = {}
    rel_doc: dict[tuple[str, str], set[str]] = defaultdict(set)
    rel_family: dict[tuple[str, str], set[str]] = defaultdict(set)
    for cid in corpus.chunk_ids:
        doc = corpus.chunk_doc[cid]
        family = corpus.chunk_family[cid]
        by_doc[doc].append(cid)
        by_family[family].append(cid)
        doc_family[doc] = family
    for cid, parameter in corpus.relevant_param.items():
        doc = corpus.chunk_doc[cid]
        family = corpus.chunk_family[cid]
        rel_doc[(doc, parameter)].add(cid)
        rel_family[(family, parameter)].add(cid)
    cases: list[Case] = []
    for task, relevance in (("document", rel_doc), ("family", rel_family)):
        for (entity, parameter), relevant in sorted(relevance.items()):
            family = doc_family[entity] if task == "document" else entity
            candidates = tuple(by_doc[entity] if task == "document" else by_family[entity])
            for style in STYLES:
                cases.append(
                    Case(
                        task,
                        (family, parameter),
                        style,
                        query_text(parameter, style),
                        candidates,
                        frozenset(relevant),
                    )
                )
    return cases


def weighted_rrf(bm25: Sequence[str], dense: Sequence[str], weight: float) -> list[str]:
    scores: dict[str, float] = defaultdict(float)
    for rank, key in enumerate(dense, 1):
        scores[key] += 1 / (RRF_K0 + rank)
    for rank, key in enumerate(bm25, 1):
        scores[key] += weight / (RRF_K0 + rank)
    return sorted(scores, key=lambda key: (-scores[key], key))


def _rank(case: Case, method: str, bm25: Sequence[str], dense: Sequence[str]) -> list[str]:
    if method == "dense":
        return list(dense)
    weight, latin_only = CANDIDATES[method]
    lexical = bm25 if not latin_only or re.search(r"[A-Za-z]", case.query) else ()
    return weighted_rrf(lexical, dense, weight)


def _scores(cases: Sequence[Case], rankers: Rankers) -> dict[str, dict[str, dict[str, float]]]:
    values: dict[str, dict[str, list[float]]] = {method: defaultdict(list) for method in CANDIDATES}
    for case in cases:
        bm25 = rankers.bm25(case.query, case.candidates)
        dense = rankers.dense(case.query, case.candidates)
        cell = f"{case.task}/{case.style}"
        for method in CANDIDATES:
            ranking = _rank(case, method, bm25, dense)
            metric = (
                recall_at(ranking, set(case.relevant), 5)
                if case.task == "document"
                else precision_at(ranking, set(case.relevant), 5)
            )
            values[method][cell].append(metric)
    return {
        method: {
            cell: {"n": float(len(xs)), "score": sum(xs) / len(xs)} for cell, xs in cells.items()
        }
        for method, cells in values.items()
    }


def _objective(scores: Mapping[str, Mapping[str, float]]) -> float:
    return sum(v["score"] for v in scores.values()) / len(scores)


def tune(corpus: Corpus, rankers: Rankers, seed: int = SEED) -> dict[str, Any]:
    cases = make_cases(corpus)
    tune_groups, test_groups = split_groups({case.group for case in cases}, seed)
    tune_cases = [case for case in cases if case.group in tune_groups]
    test_cases = [case for case in cases if case.group in test_groups]
    tune_scores = _scores(tune_cases, rankers)
    selected = max(CANDIDATES, key=lambda method: _objective(tune_scores[method]))
    # No test statistic participates in selection. Show baselines, the chosen weight,
    # and the Latin-only alternative requested by T6.
    test_scores = _scores(test_cases, rankers)
    shown = dict.fromkeys(
        ("dense", "rrf_equal", selected, "rrf_latin_only", "rrf_latin_only_bm25_050")
    )
    return {
        "seed": seed,
        "tune_groups": sorted(tune_groups),
        "test_groups": sorted(test_groups),
        "tune_cases": len(tune_cases),
        "test_cases": len(test_cases),
        "candidates": CANDIDATES,
        "selection_metric": (
            "unweighted mean of document Recall@5 and family Precision@5 across three query styles"
        ),
        "selected": selected,
        "test_scores": {method: test_scores[method] for method in shown},
    }


def report(result: Mapping[str, Any], dataset: Path, model_key: str) -> str:
    manifest_sha = hashlib.sha256((dataset / "manifest.json").read_bytes()).hexdigest()
    lines = [
        "# Hybrid retrieval tuning — SYNTHETIC held-out test (T6)",
        "",
        "> Evidence class: SYNTHETIC. This compares local methods on generated documents; "
        "it is not V9 or real-world retrieval quality.",
        "",
        f"- Dataset: `{dataset.name}`; manifest SHA-256 `{manifest_sha}`; model `{model_key}`.",
        f"- Split seed: {result['seed']}; parameter groups: "
        f"{len(result['tune_groups'])} tuning / {len(result['test_groups'])} test.",
        f"- Query cases: {result['tune_cases']} tuning / {result['test_cases']} test. "
        "All documents for a material-family/parameter group stay together.",
        "- Candidates fixed before testing: " + ", ".join(result["candidates"]) + ".",
        f"- Selection uses tuning cases only: {result['selection_metric']}.",
        f"- Selected: **{result['selected']}**. The table below contains **test results only**.",
        "",
        "| Method | Task / query style | n | Primary metric | Score |",
        "|---|---|---:|---|---:|",
    ]
    for method, cells in result["test_scores"].items():
        for cell, stats in sorted(cells.items()):
            metric = "Recall@5" if cell.startswith("document/") else "Precision@5"
            lines.append(
                f"| {method} | {cell} | {int(stats['n'])} | {metric} | {stats['score']:.3f} |"
            )
    selected_score = _objective(result["test_scores"][result["selected"]])
    baseline_score = _objective(result["test_scores"]["rrf_equal"])
    lines += [
        "",
        f"Held-out six-cell mean: selected {selected_score:.3f}; equal RRF "
        f"{baseline_score:.3f}. This comparison is diagnostic, not a new A8 gate.",
    ]
    if selected_score <= baseline_score:
        lines.append(
            "The tuning-selected method did not beat equal RRF on the held-out split. "
            "Keep the existing retrieval default; do not promote the tuned weight."
        )
    lines += [
        "",
        "## Limitations",
        "",
        "- The query wording was authored for the synthetic set; no public-document "
        "or user-query test is included.",
        "- The family task has few distinct parameter groups. Test estimates are "
        "sensitive to which groups are held out.",
        "- This comparison changes only fusion strategy; it does not calibrate A8 "
        "quality thresholds or authorize a paid embedding call.",
        "",
        "## Reproduction",
        "",
        "From `modules/spec_compliance`, with the local indexer URL set:",
        "",
        "```bash",
        "uv run --no-sync msa-spec retrieval-tune --dataset ../../data/synthetic/docs_standard \\",
        "  --report ../../docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md \\",
        "  --json ../../data/processed/retrieval_tuning_standard.json --db",
        "```",
        "The command reads stored SYNTHETIC BGE-M3 chunk vectors and embeds "
        "the fixed query list locally.",
    ]
    return "\n".join(lines) + "\n"


def to_json(result: Mapping[str, Any]) -> str:
    return json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
