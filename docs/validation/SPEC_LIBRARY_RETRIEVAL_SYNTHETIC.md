# Specification library search — context relevance (SYNTHETIC)

- **Evidence class:** SYNTHETIC. One generator wrote library, questions and answers; the figures compare methods and do not estimate quality on real documents.
- **Task:** CA-101, stage R2 (ADR-044, ADR-045). Rules: `RAG_EVALUATION_PROTOCOL.md`. No LLM, no paid API.
- **Data:** library 1.0.0, seed 1, manifest SHA-256 `493ebcb6…`. Model BGE-M3 (`5617a9f61b02`), local CPU. Evaluator `spec-library-eval-0.4.0` (0.3.0 plus NDCG; every other figure is unchanged, compared field by field). Machine-readable: `SPEC_LIBRARY_RETRIEVAL_RESULTS.json`.
- **Splits:** the method was chosen on `dev` and then scored once on `check`. `final` has not been read or scored.

## 1. Result of the chosen method

| Measure | Gate (minimum / target) | dev | check | Verdict on check |
|---|---|---:|---:|---|
| Part-number lookup (540 questions, all splits) | 100 % | 100 | 100 | pass |
| Description, English, Recall@5 | 85 / 95 | 97.6 | 95.0 | target |
| Description, Chinese, Recall@5 | 85 / 95 | 93.5 | 98.0 | target |
| Superseded revisions returned | 0 | 0 | 0 | pass |
| Clauses, Recall@5 | 85 / 95 | 89.5 | 91.8 | minimum |
| Clauses, context precision@5 | 70 / 85 | **69.9** | 70.9 | minimum, on the edge |
| Clauses, foreign or superseded | 0 | 0 | 0 | pass |
| Clauses, NDCG@5 (reported only) | - | 0.739 | 0.758 | - |
| Clauses, MRR of the first deciding clause (reported only) | - | 0.728 | 0.730 | - |

Description search: short description of the part (`CARD`), BM25 and BGE-M3 fused. Clause search: standards named in the requirement clause only, whole sections, one question with all needs, BM25 and BGE-M3 fused, requirement clause always handed over (`REQUIREMENT_GIVEN`).

## 2. Findings

1. **The rules do more than the search.** Without the version filter, BM25 would have put 298 (English) and 304 (Chinese) superseded or future revisions among the first five of 111 `dev` questions each. With it: none.
2. **Fusion helps on `dev`, but BM25 alone is strong.** Chinese questions on `dev`: BM25 86.6, BGE-M3 84.4, fused 93.5. On `check` BM25 alone is as good or better (English 100.0, Chinese 98.2). Part numbers, sizes and codes are the same in both languages, which favours BM25.
3. **Single clauses are the wrong unit.** The best single-clause method reaches 66.8 % recall on `dev` (exploration, section 4). A line such as "Wavelength range: 300 nm to 1200 nm" does not name the item it belongs to. Whole sections keep that link.
4. **One item in five still misses a deciding clause** (complete cases: `dev` 74.1 %, `check` 80.4 %), mostly conditions in a second standard, special cases and deviations. These are the cases where a wrong "same" would be dangerous.
5. **Reading everything is cheap here.** All clauses of the specification and of the standards of one item are 679 words on average, against 191 for the search result, and nothing is missing. So the baseline without search is a serious competitor for R4, not a formality.

## 3. Limits

- `check` has five part groups, so its intervals are unreliable; `dev` has ten.
- Precision is on the edge of the minimum and its interval crosses it on both splits.
- The words of the question ("test conditions", "sampling and acceptance", "deviation") resemble the section headings of our documents. Real documents will use other headings.
- Exploration on `dev` beyond the listed combinations: ranking specification and standards separately and interleaving them, 24 variants, recall at most 71.4 %; dropping the requirement clause from the search, 24 variants (some overlap), which gave the chosen scope. Values in section 4.
- Items without a stated condition (24 on `dev`, 13 on `check`) are tested in R4.
- Tokens are counted with the project tokenizer, about words, not LLM tokens.

## 4. Exploration on `dev`

Recall@5 / context precision@5, scope "standards of the item". `drop`: requirement clause not searched. `by document`: specification and standards ranked separately, then interleaved.

| Chunk | Variant | Query | BM25 | BGE-M3 | Fused |
|---|---|---|---|---|---|
| Clause | drop | INTENT | 57.5 / 56.0 | 60.6 / 69.1 | 66.7 / 68.1 |
| Clause | drop | SPLIT | 60.1 / 57.8 | 64.4 / 69.6 | 66.8 / 64.8 |
| Clause | by document | INTENT | 62.0 / 71.7 | 50.4 / 92.4 | 63.0 / 83.3 |
| Clause | by document | SPLIT | 50.1 / 85.3 | 56.3 / 89.8 | 58.0 / 84.8 |
| Clause | drop, by document | INTENT | 63.7 / 61.7 | 50.6 / 56.8 | 64.1 / 61.5 |
| Clause | drop, by document | SPLIT | 50.5 / 53.2 | 56.3 / 60.2 | 58.0 / 54.6 |
| Section | drop | INTENT | 80.3 / 71.4 | 83.0 / 71.2 | **89.5 / 69.9** |
| Section | drop | SPLIT | 73.0 / 57.3 | 81.9 / 67.8 | 80.5 / 62.4 |
| Section | by document | INTENT | 69.7 / 70.8 | 60.7 / 70.1 | 67.9 / 69.5 |
| Section | by document | SPLIT | 60.7 / 72.9 | 59.0 / 73.5 | 62.4 / 75.9 |
| Section | drop, by document | INTENT | 71.4 / 65.2 | 60.7 / 60.4 | 68.4 / 58.2 |
| Section | drop, by document | SPLIT | 61.3 / 53.0 | 59.0 / 57.1 | 62.4 / 55.9 |

## 5. Commands

```bash
cd modules/spec_compliance && uv sync --extra local-embeddings
uv run --no-sync msa-spec library-eval --library ../../data/synthetic/spec-library-1.0.0 --embedder bge-m3 \
  --cache ../../data/processed/spec-library/bge-m3 --split dev --json dev.json --report dev.md   # then --split check
```

The vectors took about 30 minutes on the local CPU. To use a free Kaggle GPU instead: `--split dev --export-texts <dir>` (texts are SYNTHETIC; `final` is refused without `--unlock-final`), run `scripts/kaggle_bge_m3_embed.py` there, put `vectors.npy` and `vectors_meta.json` next to `texts.jsonl`, then `--embedder precomputed --vectors <dir>`. The import was checked with the local vectors: same scores. A run on Kaggle itself has not been made for this library.

## 6. All combinations

### Split `dev`

Model: bge-m3@5617a9f61b02. Part-number lookup: 540 questions, 100.0 % right.

Specification search. Percent; 95 % interval by part group.

| Text | Method | Language | Questions | Recall@5 | Interval | Hit@1 | MRR | Superseded | Superseded without filter |
|---|---|---|---:|---:|---|---:|---:|---:|---:|
| CARD | bm25 | en | 111 | 96.9 | 93.2 to 99.2 | 82.0 | 0.891 | 0 | 298 |
| CARD | bm25 | zh | 111 | 86.6 | 70.0 to 98.3 | 56.8 | 0.710 | 0 | 304 |
| CARD | dense | en | 111 | 89.3 | 79.2 to 97.3 | 79.3 | 0.851 | 0 | - |
| CARD | dense | zh | 111 | 84.4 | 71.5 to 94.6 | 68.5 | 0.771 | 0 | - |
| CARD | hybrid | en | 111 | 97.6 | 94.1 to 100.0 | 87.4 | 0.925 | 0 | - |
| CARD | hybrid | zh | 111 | 93.5 | 85.2 to 99.2 | 82.9 | 0.880 | 0 | - |
| CLAUSES | bm25 | en | 111 | 95.3 | 90.8 to 99.1 | 73.9 | 0.833 | 0 | 300 |
| CLAUSES | bm25 | zh | 111 | 88.4 | 74.7 to 98.5 | 54.9 | 0.699 | 0 | 316 |
| CLAUSES | dense | en | 111 | 86.8 | 80.1 to 93.1 | 59.5 | 0.717 | 0 | - |
| CLAUSES | dense | zh | 111 | 78.4 | 65.9 to 89.3 | 47.8 | 0.624 | 0 | - |
| CLAUSES | hybrid | en | 111 | 96.7 | 92.3 to 100.0 | 80.2 | 0.885 | 0 | - |
| CLAUSES | hybrid | zh | 111 | 89.6 | 81.0 to 96.2 | 63.1 | 0.739 | 0 | - |

Clause search: 197 scored cases; 24 items without a stated condition are left out.

| Scope | Chunk | Query | Method | Recall@5 | Interval | Context precision@5 | Interval | Strict precision@5 | NDCG@5 | MRR | Complete | Relevant tokens | Tokens |
|---|---|---|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|
| ALL_STANDARDS | CLAUSE | NAME | bm25 | 42.9 | 39.0 to 47.8 | 89.1 | 86.1 to 91.3 | 38.3 | 0.443 | 0.392 | 24.9 | 39.8 | 92 |
| ALL_STANDARDS | CLAUSE | NAME | dense | 43.1 | 39.1 to 47.7 | 91.0 | 88.9 to 92.8 | 32.5 | 0.433 | 0.344 | 24.4 | 41.7 | 81 |
| ALL_STANDARDS | CLAUSE | NAME | hybrid | 42.7 | 38.5 to 47.7 | 90.8 | 89.1 to 92.4 | 33.0 | 0.430 | 0.340 | 24.9 | 37.5 | 96 |
| ALL_STANDARDS | CLAUSE | INTENT | bm25 | 27.8 | 21.9 to 33.5 | 73.5 | 66.1 to 80.1 | 24.1 | 0.311 | 0.273 | 11.2 | 31.3 | 84 |
| ALL_STANDARDS | CLAUSE | INTENT | dense | 45.4 | 40.1 to 51.1 | 93.6 | 91.3 to 96.0 | 40.8 | 0.476 | 0.431 | 25.9 | 39.3 | 95 |
| ALL_STANDARDS | CLAUSE | INTENT | hybrid | 42.3 | 36.2 to 48.8 | 88.5 | 85.1 to 91.2 | 33.4 | 0.426 | 0.345 | 24.9 | 37.9 | 92 |
| ALL_STANDARDS | CLAUSE | SPLIT | bm25 | 43.1 | 39.2 to 47.8 | 88.0 | 85.1 to 90.5 | 36.8 | 0.438 | 0.380 | 24.9 | 35.0 | 103 |
| ALL_STANDARDS | CLAUSE | SPLIT | dense | 46.0 | 42.4 to 49.3 | 93.7 | 91.0 to 95.9 | 39.0 | 0.475 | 0.424 | 27.9 | 42.0 | 88 |
| ALL_STANDARDS | CLAUSE | SPLIT | hybrid | 45.4 | 42.4 to 49.1 | 92.4 | 89.6 to 94.8 | 36.5 | 0.456 | 0.362 | 25.9 | 38.0 | 100 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | NAME | bm25 | 46.3 | 43.1 to 50.2 | 83.5 | 81.5 to 85.5 | 35.7 | 0.443 | 0.358 | 24.9 | 44.8 | 76 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | NAME | dense | 53.9 | 48.9 to 58.9 | 88.1 | 86.2 to 89.7 | 35.8 | 0.488 | 0.348 | 31.0 | 48.3 | 81 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | NAME | hybrid | 48.6 | 44.9 to 53.6 | 86.8 | 84.3 to 88.9 | 34.0 | 0.457 | 0.336 | 25.4 | 43.9 | 81 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | INTENT | bm25 | 49.3 | 44.1 to 54.2 | 68.8 | 61.8 to 75.9 | 48.5 | 0.464 | 0.534 | 26.9 | 39.3 | 84 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | INTENT | dense | 55.0 | 51.6 to 58.7 | 90.5 | 84.8 to 95.5 | 49.3 | 0.549 | 0.535 | 32.0 | 47.5 | 86 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | INTENT | hybrid | 60.5 | 56.9 to 64.8 | 84.2 | 79.3 to 88.6 | 56.2 | 0.582 | 0.610 | 32.0 | 48.1 | 87 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | bm25 | 52.8 | 48.7 to 57.0 | 88.5 | 86.2 to 90.7 | 42.8 | 0.506 | 0.452 | 32.5 | 43.9 | 84 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | dense | 58.3 | 54.6 to 62.5 | 93.2 | 91.8 to 94.8 | 46.3 | 0.552 | 0.466 | 34.0 | 49.4 | 85 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | hybrid | 60.2 | 57.2 to 64.2 | 90.1 | 88.5 to 91.7 | 43.1 | 0.549 | 0.437 | 37.1 | 49.2 | 86 |
| ALL_STANDARDS | SECTION | NAME | bm25 | 50.2 | 45.7 to 55.6 | 56.1 | 53.4 to 59.5 | 39.7 | 0.432 | 0.412 | 28.4 | 15.2 | 235 |
| ALL_STANDARDS | SECTION | NAME | dense | 68.2 | 63.2 to 73.0 | 62.5 | 60.6 to 64.9 | 49.3 | 0.533 | 0.497 | 45.2 | 18.9 | 250 |
| ALL_STANDARDS | SECTION | NAME | hybrid | 62.7 | 59.3 to 66.4 | 59.3 | 57.2 to 62.0 | 44.7 | 0.500 | 0.462 | 39.6 | 18.0 | 250 |
| ALL_STANDARDS | SECTION | INTENT | bm25 | 56.7 | 48.1 to 64.4 | 66.1 | 58.0 to 72.7 | 63.6 | 0.517 | 0.674 | 32.0 | 18.5 | 177 |
| ALL_STANDARDS | SECTION | INTENT | dense | 71.6 | 68.6 to 75.1 | 72.2 | 67.6 to 76.8 | 68.9 | 0.628 | 0.737 | 48.7 | 20.2 | 212 |
| ALL_STANDARDS | SECTION | INTENT | hybrid | 70.9 | 65.7 to 75.8 | 67.4 | 64.9 to 70.2 | 62.7 | 0.607 | 0.665 | 47.7 | 20.6 | 213 |
| ALL_STANDARDS | SECTION | SPLIT | bm25 | 64.5 | 58.9 to 70.8 | 61.4 | 58.2 to 64.6 | 48.2 | 0.534 | 0.488 | 46.7 | 18.6 | 250 |
| ALL_STANDARDS | SECTION | SPLIT | dense | 72.8 | 69.5 to 76.6 | 70.9 | 66.1 to 76.0 | 65.4 | 0.620 | 0.684 | 53.3 | 21.3 | 222 |
| ALL_STANDARDS | SECTION | SPLIT | hybrid | 72.5 | 69.3 to 76.0 | 64.6 | 62.2 to 67.3 | 55.6 | 0.593 | 0.563 | 55.8 | 20.9 | 242 |
| ITEM_STANDARDS | CLAUSE | NAME | bm25 | 42.8 | 38.8 to 47.7 | 89.5 | 86.6 to 91.8 | 38.5 | 0.444 | 0.395 | 24.9 | 38.0 | 97 |
| ITEM_STANDARDS | CLAUSE | NAME | dense | 44.8 | 39.8 to 50.9 | 90.5 | 88.7 to 92.2 | 33.6 | 0.443 | 0.359 | 24.4 | 41.6 | 82 |
| ITEM_STANDARDS | CLAUSE | NAME | hybrid | 43.7 | 38.6 to 50.2 | 90.3 | 88.6 to 91.9 | 33.6 | 0.435 | 0.354 | 24.9 | 36.2 | 100 |
| ITEM_STANDARDS | CLAUSE | INTENT | bm25 | 29.0 | 23.1 to 34.8 | 63.7 | 56.8 to 69.9 | 23.6 | 0.301 | 0.274 | 14.2 | 27.3 | 103 |
| ITEM_STANDARDS | CLAUSE | INTENT | dense | 48.0 | 43.0 to 53.0 | 92.5 | 91.0 to 94.1 | 41.7 | 0.488 | 0.445 | 27.9 | 41.2 | 93 |
| ITEM_STANDARDS | CLAUSE | INTENT | hybrid | 41.3 | 35.5 to 47.6 | 78.7 | 75.7 to 81.8 | 32.2 | 0.403 | 0.343 | 23.9 | 34.8 | 103 |
| ITEM_STANDARDS | CLAUSE | SPLIT | bm25 | 43.1 | 39.3 to 47.8 | 82.7 | 79.1 to 86.4 | 36.3 | 0.429 | 0.383 | 24.9 | 32.6 | 111 |
| ITEM_STANDARDS | CLAUSE | SPLIT | dense | 49.8 | 46.6 to 53.4 | 91.9 | 88.5 to 94.5 | 41.3 | 0.496 | 0.442 | 28.4 | 43.6 | 88 |
| ITEM_STANDARDS | CLAUSE | SPLIT | hybrid | 45.8 | 42.5 to 49.9 | 90.7 | 87.7 to 93.4 | 36.2 | 0.456 | 0.374 | 25.9 | 36.6 | 105 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | NAME | bm25 | 47.1 | 43.4 to 51.1 | 83.6 | 81.6 to 85.6 | 36.4 | 0.448 | 0.367 | 24.9 | 42.9 | 82 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | NAME | dense | 53.9 | 48.9 to 58.9 | 88.0 | 86.1 to 89.7 | 35.8 | 0.489 | 0.350 | 31.0 | 48.5 | 80 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | NAME | hybrid | 50.7 | 47.1 to 54.8 | 86.0 | 83.4 to 88.8 | 34.5 | 0.467 | 0.339 | 25.4 | 44.3 | 83 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | INTENT | bm25 | 55.3 | 51.2 to 59.6 | 61.2 | 55.1 to 66.5 | 49.5 | 0.468 | 0.534 | 26.4 | 40.4 | 87 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | INTENT | dense | 55.9 | 52.6 to 59.6 | 90.0 | 84.2 to 94.8 | 50.0 | 0.554 | 0.543 | 32.0 | 48.3 | 86 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | INTENT | hybrid | 62.8 | 58.6 to 67.7 | 79.4 | 74.5 to 83.8 | 56.8 | 0.586 | 0.610 | 31.5 | 49.9 | 89 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | bm25 | 53.4 | 49.3 to 58.0 | 85.8 | 83.3 to 88.1 | 42.8 | 0.506 | 0.471 | 32.0 | 42.1 | 89 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | dense | 58.8 | 55.0 to 63.1 | 93.4 | 92.0 to 94.8 | 46.1 | 0.553 | 0.472 | 34.5 | 49.9 | 84 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | hybrid | 61.3 | 58.6 to 64.4 | 89.7 | 88.1 to 91.3 | 44.3 | 0.554 | 0.447 | 37.6 | 49.3 | 87 |
| ITEM_STANDARDS | SECTION | NAME | bm25 | 50.8 | 46.2 to 56.2 | 58.0 | 55.6 to 61.0 | 40.0 | 0.442 | 0.415 | 28.4 | 14.5 | 261 |
| ITEM_STANDARDS | SECTION | NAME | dense | 70.9 | 66.1 to 75.6 | 63.5 | 61.3 to 66.0 | 50.6 | 0.554 | 0.512 | 47.2 | 18.8 | 269 |
| ITEM_STANDARDS | SECTION | NAME | hybrid | 63.8 | 60.2 to 67.6 | 60.9 | 58.8 to 63.4 | 45.0 | 0.509 | 0.468 | 39.6 | 16.8 | 275 |
| ITEM_STANDARDS | SECTION | INTENT | bm25 | 75.2 | 70.3 to 79.9 | 72.2 | 67.9 to 75.6 | 70.0 | 0.659 | 0.736 | 51.8 | 19.1 | 248 |
| ITEM_STANDARDS | SECTION | INTENT | dense | 75.8 | 73.0 to 79.2 | 73.4 | 69.7 to 77.4 | 70.1 | 0.667 | 0.751 | 52.8 | 20.6 | 247 |
| ITEM_STANDARDS | SECTION | INTENT | hybrid | 81.6 | 77.7 to 85.7 | 72.9 | 70.4 to 75.7 | 68.0 | 0.693 | 0.717 | 62.9 | 22.1 | 242 |
| ITEM_STANDARDS | SECTION | SPLIT | bm25 | 66.4 | 61.7 to 72.0 | 64.9 | 60.9 to 68.2 | 55.0 | 0.571 | 0.565 | 40.1 | 16.3 | 283 |
| ITEM_STANDARDS | SECTION | SPLIT | dense | 77.9 | 75.0 to 81.4 | 71.5 | 67.4 to 76.2 | 65.3 | 0.653 | 0.683 | 57.9 | 21.7 | 247 |
| ITEM_STANDARDS | SECTION | SPLIT | hybrid | 75.7 | 71.9 to 80.0 | 68.3 | 66.3 to 70.3 | 60.4 | 0.633 | 0.607 | 56.4 | 19.9 | 270 |
| REQUIREMENT_GIVEN | CLAUSE | NAME | bm25 | 44.0 | 40.3 to 48.7 | 51.7 | 46.6 to 57.3 | 52.2 | 0.406 | 0.536 | 25.4 | 25.5 | 92 |
| REQUIREMENT_GIVEN | CLAUSE | NAME | dense | 47.7 | 42.7 to 53.3 | 53.1 | 48.1 to 58.6 | 53.7 | 0.429 | 0.575 | 25.4 | 26.1 | 80 |
| REQUIREMENT_GIVEN | CLAUSE | NAME | hybrid | 46.0 | 41.3 to 52.0 | 52.7 | 47.7 to 58.1 | 52.9 | 0.419 | 0.572 | 25.4 | 22.2 | 103 |
| REQUIREMENT_GIVEN | CLAUSE | INTENT | bm25 | 34.1 | 27.8 to 40.0 | 35.3 | 25.6 to 45.8 | 35.1 | 0.288 | 0.395 | 16.8 | 14.0 | 117 |
| REQUIREMENT_GIVEN | CLAUSE | INTENT | dense | 50.6 | 45.3 to 55.9 | 59.1 | 54.6 to 64.0 | 58.8 | 0.473 | 0.622 | 29.4 | 26.1 | 96 |
| REQUIREMENT_GIVEN | CLAUSE | INTENT | hybrid | 44.4 | 39.2 to 49.9 | 48.2 | 41.8 to 54.7 | 47.7 | 0.398 | 0.522 | 24.9 | 20.1 | 111 |
| REQUIREMENT_GIVEN | CLAUSE | SPLIT | bm25 | 44.4 | 41.0 to 48.7 | 46.9 | 42.6 to 51.7 | 47.2 | 0.387 | 0.490 | 25.4 | 19.3 | 114 |
| REQUIREMENT_GIVEN | CLAUSE | SPLIT | dense | 53.0 | 49.5 to 57.6 | 63.1 | 57.5 to 69.0 | 63.0 | 0.503 | 0.672 | 32.0 | 28.0 | 90 |
| REQUIREMENT_GIVEN | CLAUSE | SPLIT | hybrid | 46.3 | 42.6 to 50.9 | 55.0 | 49.7 to 60.2 | 55.0 | 0.433 | 0.587 | 26.4 | 21.5 | 111 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | NAME | bm25 | 49.6 | 46.4 to 52.8 | 52.2 | 48.3 to 56.6 | 51.3 | 0.430 | 0.527 | 25.9 | 29.2 | 78 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | NAME | dense | 61.6 | 55.4 to 68.0 | 57.2 | 53.4 to 61.3 | 57.2 | 0.517 | 0.600 | 41.1 | 35.7 | 80 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | NAME | hybrid | 52.9 | 49.0 to 56.8 | 55.6 | 51.6 to 59.9 | 55.0 | 0.462 | 0.568 | 26.4 | 28.2 | 82 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | INTENT | bm25 | 57.5 | 53.1 to 62.4 | 56.0 | 49.7 to 62.3 | 55.3 | 0.482 | 0.579 | 28.4 | 30.8 | 89 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | INTENT | dense | 60.6 | 57.9 to 64.1 | 69.1 | 63.4 to 75.3 | 68.1 | 0.571 | 0.719 | 36.0 | 34.3 | 88 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | INTENT | hybrid | 66.7 | 63.0 to 71.0 | 68.1 | 62.9 to 73.8 | 68.3 | 0.603 | 0.717 | 34.5 | 37.5 | 91 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | SPLIT | bm25 | 60.1 | 56.3 to 64.2 | 57.8 | 54.2 to 61.6 | 57.5 | 0.516 | 0.617 | 34.0 | 28.9 | 92 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | SPLIT | dense | 64.4 | 60.1 to 69.6 | 69.6 | 66.5 to 72.9 | 70.7 | 0.597 | 0.738 | 39.1 | 37.4 | 85 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | SPLIT | hybrid | 66.8 | 63.8 to 70.5 | 64.8 | 61.1 to 68.6 | 65.0 | 0.583 | 0.684 | 39.6 | 36.0 | 88 |
| REQUIREMENT_GIVEN | SECTION | NAME | bm25 | 54.3 | 49.7 to 59.8 | 45.0 | 41.9 to 49.2 | 44.6 | 0.427 | 0.451 | 28.9 | 16.3 | 164 |
| REQUIREMENT_GIVEN | SECTION | NAME | dense | 74.7 | 69.4 to 79.0 | 56.9 | 54.5 to 59.7 | 56.2 | 0.571 | 0.555 | 51.8 | 19.9 | 204 |
| REQUIREMENT_GIVEN | SECTION | NAME | hybrid | 67.9 | 64.9 to 70.8 | 52.1 | 50.0 to 54.7 | 51.5 | 0.516 | 0.514 | 42.1 | 17.6 | 203 |
| REQUIREMENT_GIVEN | SECTION | INTENT | bm25 | 80.3 | 76.0 to 84.3 | 71.4 | 66.7 to 75.4 | 69.4 | 0.688 | 0.712 | 59.9 | 20.0 | 204 |
| REQUIREMENT_GIVEN | SECTION | INTENT | dense | 83.0 | 79.8 to 86.5 | 71.2 | 68.2 to 74.4 | 70.8 | 0.705 | 0.756 | 61.9 | 22.5 | 195 |
| REQUIREMENT_GIVEN | SECTION | INTENT | hybrid | 89.5 | 87.4 to 91.3 | 69.9 | 66.5 to 73.7 | 68.4 | 0.739 | 0.728 | 74.1 | 24.2 | 196 |
| REQUIREMENT_GIVEN | SECTION | SPLIT | bm25 | 73.0 | 68.0 to 78.5 | 57.3 | 53.4 to 60.8 | 56.9 | 0.580 | 0.575 | 49.2 | 17.8 | 212 |
| REQUIREMENT_GIVEN | SECTION | SPLIT | dense | 81.9 | 79.1 to 84.9 | 67.8 | 65.5 to 70.5 | 67.3 | 0.682 | 0.702 | 65.0 | 23.1 | 197 |
| REQUIREMENT_GIVEN | SECTION | SPLIT | hybrid | 80.5 | 76.0 to 85.4 | 62.4 | 60.6 to 64.1 | 62.0 | 0.647 | 0.616 | 64.0 | 21.8 | 204 |
| ALL_STANDARDS | WHOLE_SCOPE | - | none | 100.0 (all read) | - | - | - | - | - | - | - | 3.9 | 1706 |
| ITEM_STANDARDS | WHOLE_SCOPE | - | none | 100.0 (all read) | - | - | - | - | - | - | - | 9.5 | 686 |

### Split `check`

Model: bge-m3@5617a9f61b02. Part-number lookup: 540 questions, 100.0 % right.

Specification search. Percent; 95 % interval by part group.

| Text | Method | Language | Questions | Recall@5 | Interval | Hit@1 | MRR | Superseded | Superseded without filter |
|---|---|---|---:|---:|---|---:|---:|---:|---:|
| CARD | bm25 | en | 57 | 100.0 | 100.0 to 100.0 | 93.0 | 0.962 | 0 | 163 |
| CARD | bm25 | zh | 57 | 98.2 | 94.7 to 100.0 | 82.5 | 0.899 | 0 | 170 |
| CARD | dense | en | 57 | 82.5 | 66.7 to 94.2 | 54.4 | 0.673 | 0 | - |
| CARD | dense | zh | 57 | 71.9 | 49.4 to 90.1 | 47.4 | 0.598 | 0 | - |
| CARD | hybrid | en | 57 | 95.0 | 85.1 to 100.0 | 73.7 | 0.835 | 0 | - |
| CARD | hybrid | zh | 57 | 98.0 | 95.8 to 100.0 | 66.7 | 0.798 | 0 | - |
| CLAUSES | bm25 | en | 57 | 98.8 | 96.5 to 100.0 | 91.2 | 0.947 | 0 | 161 |
| CLAUSES | bm25 | zh | 57 | 94.2 | 88.3 to 99.4 | 57.9 | 0.752 | 0 | 167 |
| CLAUSES | dense | en | 57 | 67.2 | 55.9 to 84.7 | 33.3 | 0.499 | 0 | - |
| CLAUSES | dense | zh | 57 | 55.3 | 42.8 to 64.8 | 22.8 | 0.402 | 0 | - |
| CLAUSES | hybrid | en | 57 | 98.2 | 94.7 to 100.0 | 75.4 | 0.861 | 0 | - |
| CLAUSES | hybrid | zh | 57 | 94.2 | 85.6 to 99.4 | 56.1 | 0.740 | 0 | - |

Clause search: 97 scored cases; 13 items without a stated condition are left out.

| Scope | Chunk | Query | Method | Recall@5 | Interval | Context precision@5 | Interval | Strict precision@5 | NDCG@5 | MRR | Complete | Relevant tokens | Tokens |
|---|---|---|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|
| ALL_STANDARDS | CLAUSE | NAME | bm25 | 43.7 | 35.3 to 53.9 | 86.2 | 79.7 to 90.1 | 36.4 | 0.442 | 0.371 | 24.7 | 41.5 | 89 |
| ALL_STANDARDS | CLAUSE | NAME | dense | 42.4 | 32.1 to 53.8 | 91.3 | 89.5 to 92.8 | 31.6 | 0.431 | 0.330 | 24.7 | 40.9 | 82 |
| ALL_STANDARDS | CLAUSE | NAME | hybrid | 43.0 | 32.4 to 55.3 | 90.0 | 87.0 to 92.5 | 31.8 | 0.429 | 0.321 | 24.7 | 37.8 | 95 |
| ALL_STANDARDS | CLAUSE | INTENT | bm25 | 30.7 | 18.5 to 44.3 | 69.8 | 58.7 to 79.1 | 25.6 | 0.328 | 0.286 | 11.3 | 32.6 | 87 |
| ALL_STANDARDS | CLAUSE | INTENT | dense | 49.0 | 40.9 to 59.8 | 93.0 | 91.2 to 96.0 | 43.0 | 0.503 | 0.453 | 27.8 | 41.9 | 94 |
| ALL_STANDARDS | CLAUSE | INTENT | hybrid | 43.3 | 32.6 to 56.4 | 86.9 | 83.8 to 91.1 | 34.6 | 0.438 | 0.356 | 25.8 | 38.4 | 93 |
| ALL_STANDARDS | CLAUSE | SPLIT | bm25 | 43.7 | 35.3 to 53.9 | 84.8 | 75.1 to 89.7 | 34.8 | 0.436 | 0.358 | 24.7 | 35.0 | 103 |
| ALL_STANDARDS | CLAUSE | SPLIT | dense | 48.0 | 38.2 to 63.1 | 94.2 | 89.9 to 97.2 | 39.9 | 0.492 | 0.423 | 28.9 | 42.4 | 90 |
| ALL_STANDARDS | CLAUSE | SPLIT | hybrid | 46.0 | 37.1 to 57.8 | 90.9 | 84.5 to 95.1 | 36.7 | 0.462 | 0.361 | 25.8 | 38.3 | 99 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | NAME | bm25 | 47.3 | 43.0 to 54.6 | 79.6 | 74.0 to 82.7 | 34.2 | 0.440 | 0.336 | 24.7 | 46.1 | 76 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | NAME | dense | 55.4 | 44.6 to 63.8 | 88.7 | 87.0 to 90.0 | 34.9 | 0.497 | 0.342 | 35.0 | 48.2 | 81 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | NAME | hybrid | 47.3 | 41.7 to 55.2 | 84.8 | 81.8 to 87.1 | 32.1 | 0.446 | 0.319 | 24.7 | 43.6 | 82 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | INTENT | bm25 | 53.9 | 40.9 to 68.8 | 71.3 | 62.7 to 79.3 | 52.5 | 0.506 | 0.567 | 33.0 | 40.4 | 86 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | INTENT | dense | 57.1 | 49.0 to 69.5 | 90.8 | 83.3 to 96.7 | 50.0 | 0.566 | 0.550 | 34.0 | 48.3 | 87 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | INTENT | hybrid | 63.5 | 56.2 to 74.1 | 84.7 | 75.9 to 91.8 | 55.9 | 0.606 | 0.628 | 36.1 | 49.4 | 90 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | bm25 | 55.5 | 45.2 to 67.2 | 85.6 | 81.7 to 88.4 | 41.2 | 0.517 | 0.450 | 33.0 | 45.3 | 86 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | dense | 55.9 | 49.0 to 64.3 | 95.1 | 92.6 to 98.0 | 46.4 | 0.547 | 0.479 | 32.0 | 47.9 | 87 |
| ALL_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | hybrid | 61.2 | 51.6 to 74.4 | 89.8 | 86.7 to 91.9 | 42.2 | 0.556 | 0.439 | 35.0 | 49.9 | 88 |
| ALL_STANDARDS | SECTION | NAME | bm25 | 53.3 | 44.8 to 64.2 | 56.7 | 52.9 to 60.7 | 42.4 | 0.456 | 0.435 | 28.9 | 16.0 | 239 |
| ALL_STANDARDS | SECTION | NAME | dense | 72.1 | 65.8 to 77.6 | 63.0 | 58.1 to 69.4 | 51.2 | 0.551 | 0.515 | 46.4 | 19.0 | 252 |
| ALL_STANDARDS | SECTION | NAME | hybrid | 64.3 | 59.4 to 70.0 | 60.6 | 56.9 to 65.6 | 46.9 | 0.517 | 0.492 | 43.3 | 18.4 | 252 |
| ALL_STANDARDS | SECTION | INTENT | bm25 | 63.7 | 56.5 to 72.6 | 67.0 | 50.3 to 76.9 | 67.8 | 0.564 | 0.714 | 41.2 | 19.2 | 174 |
| ALL_STANDARDS | SECTION | INTENT | dense | 74.7 | 68.0 to 84.0 | 75.0 | 64.1 to 88.8 | 71.0 | 0.647 | 0.751 | 51.5 | 20.5 | 206 |
| ALL_STANDARDS | SECTION | INTENT | hybrid | 77.1 | 68.0 to 85.5 | 68.3 | 60.1 to 76.6 | 64.6 | 0.638 | 0.672 | 58.8 | 20.8 | 214 |
| ALL_STANDARDS | SECTION | SPLIT | bm25 | 66.5 | 56.1 to 77.4 | 62.1 | 55.1 to 65.8 | 50.0 | 0.550 | 0.511 | 51.5 | 18.1 | 255 |
| ALL_STANDARDS | SECTION | SPLIT | dense | 75.7 | 69.9 to 83.2 | 69.4 | 61.5 to 78.7 | 65.9 | 0.630 | 0.688 | 54.6 | 21.7 | 219 |
| ALL_STANDARDS | SECTION | SPLIT | hybrid | 74.7 | 68.8 to 82.5 | 65.8 | 60.4 to 71.0 | 56.9 | 0.610 | 0.579 | 60.8 | 21.1 | 242 |
| ITEM_STANDARDS | CLAUSE | NAME | bm25 | 43.7 | 35.3 to 53.9 | 85.5 | 76.1 to 90.5 | 36.7 | 0.442 | 0.374 | 24.7 | 39.3 | 96 |
| ITEM_STANDARDS | CLAUSE | NAME | dense | 44.8 | 35.2 to 55.2 | 90.4 | 88.9 to 92.2 | 33.0 | 0.446 | 0.347 | 24.7 | 42.4 | 81 |
| ITEM_STANDARDS | CLAUSE | NAME | hybrid | 44.1 | 33.5 to 55.6 | 88.3 | 83.3 to 92.2 | 32.5 | 0.435 | 0.339 | 24.7 | 37.5 | 97 |
| ITEM_STANDARDS | CLAUSE | INTENT | bm25 | 30.0 | 18.5 to 41.7 | 58.7 | 48.0 to 69.9 | 23.9 | 0.306 | 0.279 | 13.4 | 27.3 | 107 |
| ITEM_STANDARDS | CLAUSE | INTENT | dense | 52.0 | 43.9 to 63.7 | 92.2 | 89.8 to 95.2 | 44.0 | 0.518 | 0.468 | 29.9 | 44.0 | 91 |
| ITEM_STANDARDS | CLAUSE | INTENT | hybrid | 42.9 | 31.0 to 56.4 | 77.4 | 73.6 to 82.7 | 32.6 | 0.418 | 0.360 | 24.7 | 34.2 | 107 |
| ITEM_STANDARDS | CLAUSE | SPLIT | bm25 | 43.7 | 35.3 to 53.9 | 77.9 | 70.0 to 81.6 | 35.4 | 0.428 | 0.370 | 24.7 | 32.4 | 111 |
| ITEM_STANDARDS | CLAUSE | SPLIT | dense | 51.5 | 44.8 to 63.0 | 92.5 | 86.5 to 96.2 | 42.0 | 0.510 | 0.438 | 27.8 | 43.9 | 89 |
| ITEM_STANDARDS | CLAUSE | SPLIT | hybrid | 45.6 | 36.8 to 57.8 | 89.4 | 82.7 to 94.8 | 37.6 | 0.460 | 0.384 | 25.8 | 36.2 | 105 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | NAME | bm25 | 49.2 | 46.0 to 55.4 | 79.2 | 73.6 to 82.0 | 34.6 | 0.449 | 0.342 | 24.7 | 44.3 | 82 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | NAME | dense | 55.4 | 44.6 to 63.8 | 88.5 | 86.8 to 90.0 | 34.9 | 0.499 | 0.344 | 35.0 | 48.4 | 80 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | NAME | hybrid | 49.4 | 45.4 to 55.5 | 84.2 | 80.9 to 86.7 | 32.7 | 0.457 | 0.322 | 24.7 | 43.8 | 82 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | INTENT | bm25 | 55.8 | 48.5 to 65.6 | 62.1 | 53.2 to 69.6 | 53.1 | 0.482 | 0.579 | 26.8 | 38.6 | 90 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | INTENT | dense | 57.8 | 50.5 to 69.5 | 90.5 | 83.1 to 95.9 | 50.7 | 0.571 | 0.557 | 34.0 | 48.9 | 87 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | INTENT | hybrid | 64.3 | 57.6 to 75.0 | 80.9 | 71.6 to 88.6 | 59.5 | 0.607 | 0.639 | 35.0 | 50.3 | 90 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | bm25 | 57.3 | 49.2 to 65.9 | 83.0 | 78.5 to 86.6 | 42.9 | 0.525 | 0.484 | 33.0 | 43.8 | 89 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | dense | 55.9 | 49.0 to 64.3 | 95.4 | 93.0 to 98.0 | 46.4 | 0.547 | 0.482 | 32.0 | 48.9 | 86 |
| ITEM_STANDARDS | CLAUSE_WITH_TITLE | SPLIT | hybrid | 63.0 | 56.4 to 73.7 | 88.2 | 85.4 to 90.9 | 43.8 | 0.562 | 0.443 | 35.0 | 49.9 | 88 |
| ITEM_STANDARDS | SECTION | NAME | bm25 | 54.5 | 46.8 to 64.2 | 58.2 | 53.6 to 63.0 | 42.6 | 0.466 | 0.441 | 29.9 | 15.5 | 260 |
| ITEM_STANDARDS | SECTION | NAME | dense | 73.5 | 68.7 to 77.9 | 64.5 | 60.2 to 69.3 | 52.9 | 0.570 | 0.526 | 48.4 | 18.8 | 270 |
| ITEM_STANDARDS | SECTION | NAME | hybrid | 68.8 | 63.9 to 72.4 | 61.5 | 58.0 to 66.4 | 47.9 | 0.538 | 0.495 | 43.3 | 17.8 | 277 |
| ITEM_STANDARDS | SECTION | INTENT | bm25 | 74.2 | 65.6 to 83.5 | 73.8 | 61.8 to 81.3 | 71.9 | 0.670 | 0.761 | 52.6 | 18.0 | 254 |
| ITEM_STANDARDS | SECTION | INTENT | dense | 81.9 | 78.5 to 86.4 | 75.6 | 65.9 to 88.4 | 71.6 | 0.698 | 0.762 | 60.8 | 21.6 | 240 |
| ITEM_STANDARDS | SECTION | INTENT | hybrid | 86.0 | 82.1 to 90.4 | 73.9 | 68.2 to 81.7 | 69.9 | 0.721 | 0.736 | 72.2 | 22.3 | 242 |
| ITEM_STANDARDS | SECTION | SPLIT | bm25 | 68.7 | 58.1 to 79.8 | 63.3 | 52.7 to 68.5 | 54.1 | 0.579 | 0.559 | 47.4 | 16.7 | 286 |
| ITEM_STANDARDS | SECTION | SPLIT | dense | 78.5 | 74.7 to 83.7 | 71.0 | 64.0 to 79.6 | 65.3 | 0.656 | 0.695 | 58.8 | 21.4 | 246 |
| ITEM_STANDARDS | SECTION | SPLIT | hybrid | 77.7 | 72.1 to 83.7 | 67.6 | 63.4 to 71.1 | 59.8 | 0.635 | 0.610 | 58.8 | 19.4 | 272 |
| REQUIREMENT_GIVEN | CLAUSE | NAME | bm25 | 44.6 | 35.3 to 57.3 | 52.6 | 38.6 to 69.4 | 53.6 | 0.416 | 0.540 | 25.8 | 25.9 | 90 |
| REQUIREMENT_GIVEN | CLAUSE | NAME | dense | 49.3 | 38.7 to 59.6 | 53.0 | 41.9 to 67.3 | 53.6 | 0.443 | 0.564 | 25.8 | 26.9 | 80 |
| REQUIREMENT_GIVEN | CLAUSE | NAME | hybrid | 47.2 | 37.4 to 58.0 | 52.8 | 39.1 to 68.2 | 53.8 | 0.431 | 0.571 | 25.8 | 22.2 | 103 |
| REQUIREMENT_GIVEN | CLAUSE | INTENT | bm25 | 34.4 | 20.5 to 48.5 | 37.4 | 20.1 to 58.3 | 37.0 | 0.307 | 0.424 | 17.5 | 14.2 | 118 |
| REQUIREMENT_GIVEN | CLAUSE | INTENT | dense | 54.5 | 46.9 to 65.4 | 60.8 | 49.9 to 79.4 | 60.0 | 0.512 | 0.646 | 33.0 | 28.1 | 93 |
| REQUIREMENT_GIVEN | CLAUSE | INTENT | hybrid | 45.3 | 33.8 to 58.2 | 49.1 | 33.2 to 69.0 | 48.9 | 0.420 | 0.542 | 25.8 | 19.6 | 113 |
| REQUIREMENT_GIVEN | CLAUSE | SPLIT | bm25 | 44.9 | 35.9 to 57.6 | 47.2 | 36.9 to 61.0 | 47.3 | 0.396 | 0.490 | 25.8 | 18.1 | 116 |
| REQUIREMENT_GIVEN | CLAUSE | SPLIT | dense | 56.3 | 47.1 to 70.6 | 63.5 | 52.9 to 79.1 | 62.5 | 0.531 | 0.680 | 33.0 | 28.6 | 91 |
| REQUIREMENT_GIVEN | CLAUSE | SPLIT | hybrid | 46.8 | 37.5 to 57.8 | 56.2 | 43.1 to 72.0 | 56.6 | 0.446 | 0.590 | 25.8 | 21.4 | 112 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | NAME | bm25 | 50.8 | 46.5 to 58.1 | 50.6 | 42.3 to 62.3 | 50.5 | 0.433 | 0.505 | 25.8 | 29.7 | 77 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | NAME | dense | 63.2 | 53.4 to 71.7 | 56.4 | 48.7 to 67.5 | 56.6 | 0.529 | 0.586 | 41.2 | 35.3 | 80 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | NAME | hybrid | 52.2 | 46.4 to 60.0 | 52.2 | 44.3 to 64.6 | 51.9 | 0.451 | 0.533 | 25.8 | 27.8 | 82 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | INTENT | bm25 | 59.5 | 53.2 to 68.6 | 55.9 | 46.7 to 66.1 | 56.2 | 0.500 | 0.597 | 29.9 | 30.5 | 90 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | INTENT | dense | 63.7 | 57.5 to 72.0 | 68.5 | 57.0 to 84.9 | 68.2 | 0.597 | 0.733 | 38.1 | 35.5 | 88 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | INTENT | hybrid | 68.4 | 60.3 to 80.2 | 67.1 | 58.5 to 78.0 | 66.6 | 0.610 | 0.704 | 40.2 | 37.2 | 91 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | SPLIT | bm25 | 62.3 | 55.0 to 70.1 | 55.6 | 46.9 to 65.5 | 56.4 | 0.524 | 0.610 | 34.0 | 29.4 | 93 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | SPLIT | dense | 64.0 | 56.6 to 74.6 | 70.2 | 62.6 to 80.4 | 71.6 | 0.612 | 0.778 | 39.2 | 36.5 | 86 |
| REQUIREMENT_GIVEN | CLAUSE_WITH_TITLE | SPLIT | hybrid | 65.7 | 60.4 to 75.5 | 65.1 | 57.0 to 74.9 | 65.7 | 0.589 | 0.693 | 35.0 | 34.7 | 88 |
| REQUIREMENT_GIVEN | SECTION | NAME | bm25 | 56.8 | 47.7 to 66.3 | 46.1 | 40.3 to 54.7 | 45.7 | 0.442 | 0.464 | 30.9 | 17.5 | 159 |
| REQUIREMENT_GIVEN | SECTION | NAME | dense | 76.5 | 71.2 to 80.8 | 58.6 | 54.6 to 63.8 | 58.5 | 0.583 | 0.570 | 55.7 | 19.8 | 197 |
| REQUIREMENT_GIVEN | SECTION | NAME | hybrid | 70.9 | 69.3 to 72.7 | 52.7 | 48.6 to 59.5 | 52.2 | 0.536 | 0.521 | 49.5 | 18.5 | 195 |
| REQUIREMENT_GIVEN | SECTION | INTENT | bm25 | 84.2 | 79.5 to 87.2 | 74.0 | 61.4 to 81.7 | 73.2 | 0.722 | 0.752 | 67.0 | 20.0 | 202 |
| REQUIREMENT_GIVEN | SECTION | INTENT | dense | 85.0 | 80.8 to 89.6 | 72.3 | 63.5 to 84.4 | 72.4 | 0.725 | 0.773 | 67.0 | 22.0 | 193 |
| REQUIREMENT_GIVEN | SECTION | INTENT | hybrid | 91.8 | 90.3 to 93.3 | 70.9 | 63.7 to 79.6 | 70.5 | 0.758 | 0.730 | 80.4 | 24.3 | 191 |
| REQUIREMENT_GIVEN | SECTION | SPLIT | bm25 | 75.8 | 64.4 to 87.4 | 58.2 | 48.0 to 65.6 | 57.4 | 0.602 | 0.585 | 57.7 | 18.1 | 210 |
| REQUIREMENT_GIVEN | SECTION | SPLIT | dense | 82.2 | 78.4 to 87.1 | 68.0 | 60.2 to 78.3 | 67.6 | 0.687 | 0.708 | 67.0 | 22.9 | 190 |
| REQUIREMENT_GIVEN | SECTION | SPLIT | hybrid | 84.5 | 80.4 to 89.9 | 62.1 | 56.6 to 67.3 | 61.5 | 0.666 | 0.619 | 69.1 | 22.4 | 198 |
| ALL_STANDARDS | WHOLE_SCOPE | - | none | 100.0 (all read) | - | - | - | - | - | - | - | 3.9 | 1649 |
| ITEM_STANDARDS | WHOLE_SCOPE | - | none | 100.0 (all read) | - | - | - | - | - | - | - | 9.4 | 679 |
