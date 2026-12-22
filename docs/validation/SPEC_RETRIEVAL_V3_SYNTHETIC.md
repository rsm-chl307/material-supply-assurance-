# SPEC v3 retrieval evaluation — chunking x retriever x query (SYNTHETIC)

- **Evidence class:** SYNTHETIC; status `DRAFT_SYNTHETIC_NOT_APPROVED`. Documents come from our own generator and are development corpora, not a holdout. The scores compare methods on our templates; they are **not** retrieval-quality estimates for real supplier documents.
- **Task:** CA-063 and CA-064, SPEC MVP step 4 (ADR-034). No LLM, no paid API.
- **Status: complete.** All 18 combinations are scored on `small` dev, its DOCX / CSV twins and `standard` dev (54 in total).
- **Evaluator:** `spec-v3-retrieval-eval-0.1.1` (`modules/spec_compliance/src/spec_compliance/retrieval/spec_v3_eval.py`).
- **Machine-readable results:** `SPEC_RETRIEVAL_V3_RESULTS.json`: every combination, metric and slice, for both query styles, plus the superseded 0.1.0 overall scores.

## 1. Method

| Item | Setting |
|---|---|
| Task | For one CTQ, rank the chunks **of the same document**. This is not a search across documents. |
| Chunking | `A_ROW`: one table row or text line with section path, caption and header. `B_SECTION`: consecutive rows of one section, target limit 512 tokens. `C_WINDOW`: fixed 400 whitespace-token window, overlap 100 (baseline). |
| Retrievers | BM25 (k1 1.5, b 0.75); dense BGE-M3 cosine; hybrid = RRF of both (k0 60) |
| Queries | `name`: CTQ name only. `register`: all register aliases of the CTQ joined. |
| Relevance | A chunk is relevant if it contains a gold row. Gold rows come from the v3.2 truth locations, not from any retriever. |
| Rank metrics | hit@k, recall@k, MRR |
| Reading-budget metrics | hit within 512 / 1,024 / 2,048 tokens read in rank order. Top-5 means about 135 tokens for A_ROW and about 2,000 for C_WINDOW, so rank metrics alone favour large chunks. |
| Tokens | Counted with the project's lexical tokenizer; **not** LLM tokens. |
| Split | None: nothing is trained or tuned. Repeated CTQs and templates make facts within a corpus correlated; no confidence intervals are given. |

**Embeddings.** BGE-M3 revision `5617a9f6…`, computed on a free Kaggle Tesla T4 (float16 compute) from exported SYNTHETIC text. The evaluator checks the text hash, shape and normalisation. A 50-text sample recomputed on the local CPU gave a minimum cosine of 0.99976.

**Gold labelling fix (0.1.1).** Short value tokens could match inside longer numbers ("2" in "29848"). Matching now respects number boundaries. No overall hit, recall or MRR value moved by more than 0.0014.

**Second vector batch.** The `standard` vectors come from a second Kaggle run (same revision and GPU type, stored as float16). 45,076 texts occur in both batches; on a random sample of 5,000 the minimum cosine was 0.99994. The BM25 rows equal those of an earlier BM25-only run in every slice.

## 2. Findings

`register` queries; percent.

| Corpus | Facts | Combination | STATED recall@5 | STATED hit in 1,024 tokens | DELEGATED recall@5 | DELEGATED hit in 1,024 tokens |
|---|---|---|---:|---:|---:|---:|
| small | 1,448 / 451 | A_ROW + BM25 | 91.7 | 96.2 | 13.3 | 18.2 |
| small | | B_SECTION + BM25 | 97.8 | **99.2** | 31.0 | 33.9 |
| small | | B_SECTION + dense | 89.2 | 94.7 | 46.6 | 56.1 |
| small | | B_SECTION + hybrid | 95.8 | 99.0 | 32.8 | 36.4 |
| small | | C_WINDOW + BM25 | **98.3** | 95.8 | **53.2** | **57.9** |
| standard | 6,216 / 1,948 | A_ROW + BM25 | 91.0 | 96.2 | 13.1 | 18.4 |
| standard | | B_SECTION + BM25 | 97.5 | 98.5 | 31.5 | 34.1 |
| standard | | B_SECTION + dense | 90.4 | 94.4 | 46.9 | 55.3 |
| standard | | B_SECTION + hybrid | 95.7 | 97.8 | 32.9 | 35.8 |
| standard | | C_WINDOW + BM25 | 98.3 | 94.9 | 55.1 | 56.5 |

1. **Stated values are easy to locate.** Section chunks with BM25 find 98.5–99.2 % within 1,024 tokens, and 98.6–98.9 % in documents of 20 pages or more.
2. **Delegated requirements are the weak point.** A sentence such as "remaining requirements per SYN-PS-AF-001" often does not name the CTQ, so there is little for a CTQ query to match. No combination exceeds 58.3 % within 1,024 tokens.
3. **Long documents look worse mainly because they hold more delegated facts.** On `standard`, B_SECTION + BM25 falls to 71.9 % for 20+ pages over all facts, but is 98.6 % on stated facts only.
4. **Hybrid is not automatically better.** For section chunks, hybrid is below BM25 on recall@5 for stated facts and below dense on delegated facts. Equal-weight RRF averages the two behaviours.
5. **The richer `register` query helps BM25 in every chunking strategy and corpus.** It also helps dense and hybrid, except dense with C_WINDOW, where it lowers MRR by about 0.02.
6. **`standard` confirms `small` for every combination.** Overall MRR differs by at most 0.012 and hit within 1,024 tokens by at most 1.2 points; the order of the methods named above is the same.
7. **Dense retrieval with section chunks is the best option for delegated facts if more text may be read:** 62.8 % within 2,048 tokens on `standard`, against 60.8 % for C_WINDOW + BM25 and 36.6 % for B_SECTION + BM25.

**Against the A8 gate** (Retrieval Recall@k: critical 85 / target 95 / stretch 98 %; k = 5, provisional). Over all located facts only C_WINDOW + BM25 + `register` passes critical (87.6 small, 88.1 standard, 88.6 twins). On stated facts B_SECTION + BM25 passes target (97.1–97.8). The gate is defined over retrieval as a whole, so the stated-only figure does not replace the overall one.

**Recommendation (not a decision).** Use B_SECTION + BM25 + `register` to find evidence for stated values, and handle delegation clauses with the deterministic reference rules already in the extractor instead of expecting CTQ retrieval to find them. The `standard` scores support this. Keep the dense retriever available for Chinese queries and unlisted supplier wording, which these corpora do not test, and decide its default with real documents (MVP step 12).

## 3. Limitations

- SYNTHETIC development corpora only; no holdout and no public documents scored.
- English queries only. Chinese queries against English text, where BM25 is known to fail (`RETRIEVAL_BASELINE_SYNTHETIC.md`), are not tested; the BM25 advantage must not be extended to them.
- Queries and documents draw CTQ names from the same register vocabulary, which favours BM25.
- 130 of 2,313 twin facts (121 table rows, 9 paragraphs) and 1 of 8,197 `standard` facts could not be labelled and are excluded. For CSV the cause is a missing section level. The twin scores may therefore be slightly optimistic.
- For 29–31 % of the facts the gold rows are labelled by value or delegation-target text rather than by a label; see the `gold` slice.
- DOCX / CSV twins have no page count, so their `pages` slices are `unknown`.

## 4. How to reproduce

Run from `modules/spec_compliance`. Corpus commands: stage 26 §4 and stage 27 §4. Exact evaluation commands are in each table heading of §6 and in the JSON.

```bash
uv run msa-spec v3-retrieval-export --corpus ../../data/synthetic/spec-corpus-v3-small-3.2.0 \
  --corpus ../../data/synthetic/spec-corpus-v3-small-formats-3.2.0 --out <new dir>
# run scripts/kaggle_bge_m3_embed.py on a GPU; put vectors.npy and vectors_meta.json in <new dir>
```

## 5. Vector batches and local files

| Batch | Texts | texts.jsonl SHA-256 | Vectors |
|---|---:|---|---|
| `data/processed/spec-retrieval-kaggle-20261222/` (small, twins) | 60,218 | `801096e6…` | float32, 246,653,056 bytes |
| `data/processed/spec-retrieval-kaggle-standard-20261222/` | 205,453 | `83081834…` | float16, 420,767,872 bytes |

Run JSON files and `build_report.py`, which generates the results JSON and §6, are in `data/processed/spec-retrieval-runs-20261222/`. All are git-ignored. Do not compute the embeddings on the development host: the 60,218-text run stalled there (7.6 GB RAM). Scoring `standard` with precomputed vectors takes about 6 minutes with 3 workers.

## 6. All scores

### small dev (PDF / XLSX): `spec-corpus-v3-small-3.2.0`

Documents 150; located facts 1906; labelled 1906; unlabelled 0 . Command: `msa-spec v3-retrieval --corpus ../../data/synthetic/spec-corpus-v3-small-3.2.0 --embedder precomputed --vectors ../../data/processed/spec-retrieval-kaggle-20261222 --report <md> --json <json> --workers 3`.

| strategy | chunks | chunks / document | mean tokens | max tokens |
|---|---:|---:|---:|---:|
| A_ROW | 36688 | 244.6 | 26.7 | 63 |
| B_SECTION | 8394 | 56.0 | 79.3 | 512 |
| C_WINDOW | 1816 | 12.1 | 409.3 | 656 |

All 18 combinations scored (percent except MRR and tokens):

| strategy | method | query | facts | hit@1 | hit@3 | hit@5 | hit@10 | recall@5 | mrr | hit@512tok | hit@1024tok | hit@2048tok | tokens_to_hit |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | name | 1906 | 42.4 | 59.9 | 64.0 | 67.4 | 62.6 | 0.520 | 69.6 | 70.8 | 71.3 | 4919 |
| A_ROW | bm25 | register | 1906 | 51.3 | 68.7 | 74.7 | 76.5 | 73.2 | 0.610 | 77.2 | 77.8 | 77.9 | 4057 |
| A_ROW | dense | name | 1906 | 47.9 | 63.4 | 67.2 | 70.0 | 65.7 | 0.565 | 72.0 | 73.6 | 75.7 | 4202 |
| A_ROW | dense | register | 1906 | 51.0 | 66.3 | 71.1 | 73.4 | 69.7 | 0.597 | 75.3 | 77.1 | 78.3 | 3498 |
| A_ROW | hybrid | name | 1906 | 44.0 | 60.7 | 64.8 | 69.3 | 63.4 | 0.535 | 73.6 | 75.4 | 76.6 | 4571 |
| A_ROW | hybrid | register | 1906 | 51.8 | 68.8 | 72.6 | 74.4 | 71.2 | 0.609 | 77.3 | 79.2 | 79.8 | 3960 |
| B_SECTION | bm25 | name | 1906 | 52.6 | 72.0 | 74.9 | 77.3 | 74.9 | 0.630 | 73.9 | 77.0 | 77.9 | 2791 |
| B_SECTION | bm25 | register | 1906 | 62.7 | 79.0 | 82.0 | 83.9 | 82.0 | 0.714 | 81.2 | 83.8 | 85.0 | 2104 |
| B_SECTION | dense | name | 1906 | 51.8 | 70.0 | 75.5 | 80.3 | 75.5 | 0.626 | 73.7 | 80.7 | 86.6 | 1209 |
| B_SECTION | dense | register | 1906 | 54.2 | 74.5 | 79.1 | 85.1 | 79.1 | 0.658 | 77.8 | 85.6 | 89.9 | 1077 |
| B_SECTION | hybrid | name | 1906 | 54.4 | 72.1 | 75.3 | 78.6 | 75.3 | 0.644 | 74.0 | 78.8 | 84.3 | 1575 |
| B_SECTION | hybrid | register | 1906 | 58.4 | 77.0 | 80.9 | 84.0 | 80.9 | 0.688 | 79.9 | 84.2 | 88.7 | 1258 |
| C_WINDOW | bm25 | name | 1906 | 71.8 | 84.1 | 84.7 | 86.8 | 82.2 | 0.785 | 70.6 | 81.6 | 84.5 | 2265 |
| C_WINDOW | bm25 | register | 1906 | 77.9 | 89.4 | 89.9 | 90.8 | 87.6 | 0.839 | 76.6 | 86.8 | 89.7 | 1667 |
| C_WINDOW | dense | name | 1906 | 60.0 | 77.5 | 81.2 | 87.4 | 76.9 | 0.702 | 59.2 | 72.3 | 79.6 | 2003 |
| C_WINDOW | dense | register | 1906 | 58.4 | 74.8 | 79.1 | 84.4 | 74.4 | 0.683 | 57.5 | 70.2 | 77.4 | 2472 |
| C_WINDOW | hybrid | name | 1906 | 65.8 | 80.3 | 83.3 | 87.6 | 79.8 | 0.742 | 64.7 | 75.5 | 82.0 | 1910 |
| C_WINDOW | hybrid | register | 1906 | 68.0 | 80.7 | 83.8 | 89.1 | 80.1 | 0.759 | 66.7 | 77.2 | 83.0 | 1758 |

Slices, `register` queries, hit within 1,024 context tokens (percent); `name`-query slices and every other metric are in the JSON file.

**By truth_status**

| strategy | method | CONFLICT (n=6) | DELEGATED (n=451) | PLACEHOLDER (n=1) | STATED (n=1448) |
|---|---|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 18.2 | 100.0 | 96.2 |
| A_ROW | dense | 100.0 | 7.3 | 100.0 | 98.7 |
| A_ROW | hybrid | 100.0 | 18.2 | 100.0 | 98.1 |
| B_SECTION | bm25 | 100.0 | 33.9 | 100.0 | 99.2 |
| B_SECTION | dense | 100.0 | 56.1 | 100.0 | 94.7 |
| B_SECTION | hybrid | 100.0 | 36.4 | 100.0 | 99.0 |
| C_WINDOW | bm25 | 100.0 | 57.9 | 100.0 | 95.8 |
| C_WINDOW | dense | 100.0 | 37.7 | 100.0 | 80.2 |
| C_WINDOW | hybrid | 100.0 | 39.5 | 100.0 | 88.8 |

**By pages**

| strategy | method | 1-2 (n=435) | 3-9 (n=188) | 10-19 (n=337) | 20+ (n=917) | unknown (n=29) |
|---|---|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 89.9 | 84.6 | 61.5 | 100.0 |
| A_ROW | dense | 100.0 | 97.9 | 84.3 | 58.6 | 100.0 |
| A_ROW | hybrid | 100.0 | 93.6 | 85.5 | 63.4 | 100.0 |
| B_SECTION | bm25 | 100.0 | 100.0 | 87.2 | 71.0 | 100.0 |
| B_SECTION | dense | 100.0 | 97.9 | 89.3 | 74.4 | 100.0 |
| B_SECTION | hybrid | 100.0 | 100.0 | 89.0 | 71.2 | 100.0 |
| C_WINDOW | bm25 | 100.0 | 95.2 | 84.9 | 79.2 | 100.0 |
| C_WINDOW | dense | 98.4 | 89.4 | 71.2 | 51.6 | 100.0 |
| C_WINDOW | hybrid | 100.0 | 95.2 | 78.6 | 61.4 | 100.0 |

**By pages_stated**

| strategy | method | 1-2 (n=427) | 3-9 (n=188) | 10-19 (n=271) | 20+ (n=533) | unknown (n=29) |
|---|---|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 89.9 | 98.9 | 93.8 | 100.0 |
| A_ROW | dense | 100.0 | 97.9 | 100.0 | 97.2 | 100.0 |
| A_ROW | hybrid | 100.0 | 93.6 | 100.0 | 97.0 | 100.0 |
| B_SECTION | bm25 | 100.0 | 100.0 | 98.2 | 98.9 | 100.0 |
| B_SECTION | dense | 100.0 | 97.9 | 94.5 | 89.1 | 100.0 |
| B_SECTION | hybrid | 100.0 | 100.0 | 98.9 | 97.9 | 100.0 |
| C_WINDOW | bm25 | 100.0 | 95.2 | 90.0 | 95.3 | 100.0 |
| C_WINDOW | dense | 98.4 | 89.4 | 75.3 | 63.8 | 100.0 |
| C_WINDOW | hybrid | 100.0 | 95.2 | 85.2 | 78.8 | 100.0 |

**By gold**

| strategy | method | alias (n=17) | label (n=1312) | value (n=577) |
|---|---|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 95.8 | 36.0 |
| A_ROW | dense | 100.0 | 98.6 | 27.6 |
| A_ROW | hybrid | 100.0 | 97.9 | 36.0 |
| B_SECTION | bm25 | 100.0 | 99.2 | 48.4 |
| B_SECTION | dense | 94.1 | 94.9 | 64.1 |
| B_SECTION | hybrid | 100.0 | 99.2 | 49.7 |
| C_WINDOW | bm25 | 100.0 | 95.3 | 67.1 |
| C_WINDOW | dense | 47.1 | 79.1 | 50.6 |
| C_WINDOW | hybrid | 64.7 | 88.5 | 51.8 |

**By format**

| strategy | method | pdf (n=1877) | xlsx (n=29) |
|---|---|---:|---:|
| A_ROW | bm25 | 77.4 | 100.0 |
| A_ROW | dense | 76.7 | 100.0 |
| A_ROW | hybrid | 78.8 | 100.0 |
| B_SECTION | bm25 | 83.5 | 100.0 |
| B_SECTION | dense | 85.4 | 100.0 |
| B_SECTION | hybrid | 84.0 | 100.0 |
| C_WINDOW | bm25 | 86.6 | 100.0 |
| C_WINDOW | dense | 69.7 | 100.0 |
| C_WINDOW | hybrid | 76.8 | 100.0 |

**By anchor**

| strategy | method | checklist (n=3) | clause (n=213) | drawing (n=39) | note (n=6) | paragraph (n=552) | table_row (n=1093) |
|---|---|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 76.1 | 100.0 | 100.0 | 33.1 | 99.6 |
| A_ROW | dense | 100.0 | 93.4 | 100.0 | 100.0 | 24.3 | 99.5 |
| A_ROW | hybrid | 100.0 | 86.9 | 100.0 | 100.0 | 33.1 | 100.0 |
| B_SECTION | bm25 | 100.0 | 98.1 | 100.0 | 100.0 | 46.0 | 99.4 |
| B_SECTION | dense | 100.0 | 93.9 | 100.0 | 83.3 | 62.3 | 95.2 |
| B_SECTION | hybrid | 100.0 | 99.5 | 100.0 | 100.0 | 47.5 | 99.1 |
| C_WINDOW | bm25 | 100.0 | 85.5 | 100.0 | 100.0 | 65.6 | 97.3 |
| C_WINDOW | dense | 100.0 | 70.0 | 100.0 | 100.0 | 46.7 | 80.8 |
| C_WINDOW | hybrid | 100.0 | 81.7 | 100.0 | 100.0 | 48.5 | 89.8 |

**By genre**

| strategy | method | AMENDMENT_NOTICE (n=59) | BUYER_IQC_STANDARD (n=104) | BUYER_MODULE_SPEC (n=851) | BUYER_PURCHASE_SPEC (n=171) | COA_OR_CERT (n=89) | DRAWING_SHEET (n=39) | STANDARD_REFERENCE (n=141) | SUPPLIER_CATALOGUE (n=152) | SUPPLIER_DATASHEET (n=130) | SUPPLIER_QUALITY_SPEC (n=170) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 100.0 | 56.4 | 98.8 | 100.0 | 100.0 | 66.7 | 99.3 | 100.0 | 98.2 |
| A_ROW | dense | 100.0 | 100.0 | 50.3 | 100.0 | 100.0 | 100.0 | 90.1 | 100.0 | 100.0 | 100.0 |
| A_ROW | hybrid | 100.0 | 100.0 | 56.6 | 100.0 | 100.0 | 100.0 | 80.1 | 100.0 | 100.0 | 100.0 |
| B_SECTION | bm25 | 100.0 | 100.0 | 64.8 | 98.8 | 100.0 | 100.0 | 98.6 | 97.4 | 100.0 | 99.4 |
| B_SECTION | dense | 100.0 | 99.0 | 71.9 | 94.7 | 100.0 | 100.0 | 93.6 | 92.1 | 100.0 | 97.1 |
| B_SECTION | hybrid | 100.0 | 100.0 | 65.7 | 98.8 | 100.0 | 100.0 | 99.3 | 96.0 | 100.0 | 100.0 |
| C_WINDOW | bm25 | 100.0 | 86.5 | 75.8 | 93.0 | 100.0 | 100.0 | 98.6 | 89.5 | 100.0 | 99.4 |
| C_WINDOW | dense | 88.1 | 83.7 | 46.7 | 84.2 | 100.0 | 100.0 | 85.8 | 82.9 | 100.0 | 90.0 |
| C_WINDOW | hybrid | 100.0 | 89.4 | 56.3 | 91.2 | 100.0 | 100.0 | 95.7 | 86.2 | 100.0 | 94.1 |

### small dev format twins (DOCX / CSV): `spec-corpus-v3-small-formats-3.2.0`

Documents 190; located facts 2313; labelled 2183; unlabelled 130 {'paragraph': 9, 'table_row': 121}. Command: `msa-spec v3-retrieval --corpus ../../data/synthetic/spec-corpus-v3-small-formats-3.2.0 --embedder precomputed --vectors ../../data/processed/spec-retrieval-kaggle-20261222 --report <md> --json <json> --workers 3`.

| strategy | chunks | chunks / document | mean tokens | max tokens |
|---|---:|---:|---:|---:|
| A_ROW | 41205 | 216.9 | 27.6 | 72 |
| B_SECTION | 9228 | 48.6 | 84.6 | 512 |
| C_WINDOW | 2144 | 11.3 | 405.5 | 658 |

All 18 combinations scored (percent except MRR and tokens):

| strategy | method | query | facts | hit@1 | hit@3 | hit@5 | hit@10 | recall@5 | mrr | hit@512tok | hit@1024tok | hit@2048tok | tokens_to_hit |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | name | 2183 | 41.5 | 60.0 | 65.2 | 69.8 | 65.2 | 0.519 | 72.4 | 74.1 | 75.1 | 4089 |
| A_ROW | bm25 | register | 2183 | 50.8 | 69.4 | 77.0 | 79.2 | 76.8 | 0.614 | 80.1 | 80.8 | 81.1 | 3342 |
| A_ROW | dense | name | 2183 | 48.4 | 65.5 | 69.9 | 72.9 | 69.8 | 0.579 | 74.9 | 76.6 | 78.6 | 3479 |
| A_ROW | dense | register | 2183 | 50.8 | 67.4 | 74.2 | 76.8 | 74.1 | 0.605 | 78.6 | 79.9 | 80.9 | 2830 |
| A_ROW | hybrid | name | 2183 | 44.1 | 62.2 | 67.5 | 72.3 | 67.3 | 0.545 | 76.4 | 78.2 | 79.2 | 3788 |
| A_ROW | hybrid | register | 2183 | 51.9 | 70.1 | 75.4 | 77.5 | 75.4 | 0.618 | 80.3 | 81.8 | 82.2 | 3230 |
| B_SECTION | bm25 | name | 2183 | 55.3 | 73.2 | 76.8 | 80.1 | 76.8 | 0.652 | 75.1 | 79.5 | 80.5 | 2388 |
| B_SECTION | bm25 | register | 2183 | 65.2 | 80.1 | 83.5 | 85.9 | 83.5 | 0.733 | 82.4 | 85.8 | 86.7 | 1794 |
| B_SECTION | dense | name | 2183 | 54.6 | 71.7 | 76.7 | 82.6 | 76.7 | 0.648 | 75.4 | 82.8 | 88.4 | 1064 |
| B_SECTION | dense | register | 2183 | 55.8 | 75.1 | 80.4 | 86.7 | 80.4 | 0.670 | 78.6 | 87.0 | 90.9 | 961 |
| B_SECTION | hybrid | name | 2183 | 55.9 | 74.0 | 77.5 | 81.1 | 77.5 | 0.660 | 75.5 | 81.2 | 86.2 | 1379 |
| B_SECTION | hybrid | register | 2183 | 60.8 | 77.8 | 82.5 | 85.9 | 82.5 | 0.706 | 80.7 | 86.0 | 89.8 | 1107 |
| C_WINDOW | bm25 | name | 2183 | 72.3 | 85.3 | 85.9 | 88.1 | 83.7 | 0.794 | 70.8 | 82.5 | 85.7 | 1953 |
| C_WINDOW | bm25 | register | 2183 | 78.1 | 90.2 | 90.8 | 91.9 | 88.6 | 0.844 | 76.5 | 86.9 | 90.5 | 1459 |
| C_WINDOW | dense | name | 2183 | 60.7 | 79.3 | 83.4 | 88.2 | 79.2 | 0.714 | 59.5 | 74.3 | 82.1 | 1868 |
| C_WINDOW | dense | register | 2183 | 59.5 | 77.0 | 80.7 | 85.7 | 76.7 | 0.695 | 58.2 | 71.5 | 79.2 | 2313 |
| C_WINDOW | hybrid | name | 2183 | 66.2 | 81.7 | 84.1 | 88.9 | 81.3 | 0.751 | 64.6 | 77.5 | 83.1 | 1717 |
| C_WINDOW | hybrid | register | 2183 | 68.2 | 82.1 | 85.0 | 90.0 | 82.4 | 0.765 | 66.4 | 78.1 | 83.8 | 1610 |

Slices, `register` queries, hit within 1,024 context tokens (percent); `name`-query slices and every other metric are in the JSON file.

**By truth_status**

| strategy | method | CONFLICT (n=1) | DELEGATED (n=451) | PLACEHOLDER (n=1) | STATED (n=1730) |
|---|---|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 18.2 | 100.0 | 97.1 |
| A_ROW | dense | 100.0 | 7.5 | 100.0 | 98.7 |
| A_ROW | hybrid | 100.0 | 18.0 | 100.0 | 98.4 |
| B_SECTION | bm25 | 100.0 | 34.4 | 100.0 | 99.1 |
| B_SECTION | dense | 100.0 | 55.4 | 100.0 | 95.2 |
| B_SECTION | hybrid | 100.0 | 35.9 | 100.0 | 99.0 |
| C_WINDOW | bm25 | 100.0 | 58.3 | 100.0 | 94.4 |
| C_WINDOW | dense | 100.0 | 35.9 | 100.0 | 80.8 |
| C_WINDOW | hybrid | 100.0 | 38.8 | 100.0 | 88.3 |

**By pages**

| strategy | method | unknown (n=2183) |
|---|---|---:|
| A_ROW | bm25 | 80.8 |
| A_ROW | dense | 79.9 |
| A_ROW | hybrid | 81.8 |
| B_SECTION | bm25 | 85.8 |
| B_SECTION | dense | 87.0 |
| B_SECTION | hybrid | 86.0 |
| C_WINDOW | bm25 | 86.9 |
| C_WINDOW | dense | 71.5 |
| C_WINDOW | hybrid | 78.1 |

**By pages_stated**

| strategy | method | unknown (n=1730) |
|---|---|---:|
| A_ROW | bm25 | 97.1 |
| A_ROW | dense | 98.7 |
| A_ROW | hybrid | 98.4 |
| B_SECTION | bm25 | 99.1 |
| B_SECTION | dense | 95.2 |
| B_SECTION | hybrid | 99.0 |
| C_WINDOW | bm25 | 94.4 |
| C_WINDOW | dense | 80.8 |
| C_WINDOW | hybrid | 88.3 |

**By gold**

| strategy | method | alias (n=21) | label (n=1558) | value (n=604) |
|---|---|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 96.8 | 38.9 |
| A_ROW | dense | 100.0 | 98.6 | 31.0 |
| A_ROW | hybrid | 100.0 | 98.3 | 38.7 |
| B_SECTION | bm25 | 100.0 | 99.0 | 51.0 |
| B_SECTION | dense | 100.0 | 95.4 | 64.9 |
| B_SECTION | hybrid | 100.0 | 99.1 | 51.7 |
| C_WINDOW | bm25 | 100.0 | 93.8 | 68.9 |
| C_WINDOW | dense | 47.6 | 79.8 | 51.0 |
| C_WINDOW | hybrid | 61.9 | 87.9 | 53.5 |

**By format**

| strategy | method | csv (n=345) | docx (n=1838) |
|---|---|---:|---:|
| A_ROW | bm25 | 99.7 | 77.3 |
| A_ROW | dense | 100.0 | 76.1 |
| A_ROW | hybrid | 100.0 | 78.4 |
| B_SECTION | bm25 | 98.8 | 83.3 |
| B_SECTION | dense | 97.4 | 85.0 |
| B_SECTION | hybrid | 99.4 | 83.5 |
| C_WINDOW | bm25 | 91.6 | 86.1 |
| C_WINDOW | dense | 89.3 | 68.2 |
| C_WINDOW | hybrid | 92.8 | 75.3 |

**By anchor**

| strategy | method | checklist (n=6) | clause (n=213) | note (n=6) | paragraph (n=619) | table_row (n=1339) |
|---|---|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 79.3 | 100.0 | 40.4 | 99.6 |
| A_ROW | dense | 100.0 | 90.1 | 100.0 | 32.6 | 99.9 |
| A_ROW | hybrid | 100.0 | 87.3 | 100.0 | 40.2 | 100.0 |
| B_SECTION | bm25 | 100.0 | 98.1 | 100.0 | 52.2 | 99.2 |
| B_SECTION | dense | 100.0 | 93.9 | 83.3 | 65.8 | 95.7 |
| B_SECTION | hybrid | 100.0 | 99.5 | 100.0 | 52.8 | 99.0 |
| C_WINDOW | bm25 | 100.0 | 84.5 | 100.0 | 69.6 | 95.2 |
| C_WINDOW | dense | 100.0 | 67.6 | 100.0 | 50.4 | 81.6 |
| C_WINDOW | hybrid | 100.0 | 80.8 | 100.0 | 53.3 | 88.9 |

**By genre**

| strategy | method | AMENDMENT_NOTICE (n=59) | BUYER_IQC_STANDARD (n=192) | BUYER_MODULE_SPEC (n=851) | BUYER_PURCHASE_SPEC (n=171) | COA_OR_CERT (n=165) | STANDARD_REFERENCE (n=141) | SUPPLIER_CATALOGUE (n=229) | SUPPLIER_DATASHEET (n=205) | SUPPLIER_QUALITY_SPEC (n=170) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 100.0 | 56.4 | 98.8 | 100.0 | 70.9 | 99.1 | 100.0 | 98.2 |
| A_ROW | dense | 100.0 | 100.0 | 50.9 | 100.0 | 100.0 | 85.1 | 100.0 | 100.0 | 100.0 |
| A_ROW | hybrid | 100.0 | 100.0 | 56.5 | 100.0 | 100.0 | 80.8 | 100.0 | 100.0 | 100.0 |
| B_SECTION | bm25 | 100.0 | 100.0 | 65.0 | 98.8 | 100.0 | 98.6 | 96.5 | 100.0 | 99.4 |
| B_SECTION | dense | 100.0 | 98.4 | 71.5 | 97.7 | 100.0 | 92.9 | 91.7 | 100.0 | 97.1 |
| B_SECTION | hybrid | 100.0 | 100.0 | 65.5 | 98.8 | 100.0 | 98.6 | 96.5 | 100.0 | 100.0 |
| C_WINDOW | bm25 | 100.0 | 85.4 | 75.2 | 93.0 | 100.0 | 98.6 | 86.5 | 100.0 | 99.4 |
| C_WINDOW | dense | 88.1 | 82.3 | 46.3 | 80.1 | 100.0 | 83.7 | 78.6 | 100.0 | 89.4 |
| C_WINDOW | hybrid | 100.0 | 88.5 | 54.6 | 88.9 | 100.0 | 95.7 | 84.7 | 100.0 | 94.1 |

### standard dev (PDF / XLSX): `spec-corpus-v3-standard-3.2.0`

Documents 650; located facts 8197; labelled 8196; unlabelled 1 {'paragraph': 1}. Command: `msa-spec v3-retrieval --corpus ../../data/synthetic/spec-corpus-v3-standard-3.2.0 --embedder precomputed --vectors ../../data/processed/spec-retrieval-kaggle-standard-20261222 --report <md> --json <json> --workers 3`.

| strategy | chunks | chunks / document | mean tokens | max tokens |
|---|---:|---:|---:|---:|
| A_ROW | 177571 | 273.2 | 26.9 | 64 |
| B_SECTION | 40431 | 62.2 | 80.4 | 512 |
| C_WINDOW | 8856 | 13.6 | 411.1 | 768 |

All 18 combinations scored (percent except MRR and tokens):

| strategy | method | query | facts | hit@1 | hit@3 | hit@5 | hit@10 | recall@5 | mrr | hit@512tok | hit@1024tok | hit@2048tok | tokens_to_hit |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | name | 8196 | 42.5 | 60.0 | 63.6 | 67.2 | 62.4 | 0.519 | 69.8 | 70.7 | 71.2 | 5225 |
| A_ROW | bm25 | register | 8196 | 50.8 | 68.7 | 73.8 | 76.2 | 72.5 | 0.606 | 77.1 | 77.7 | 77.8 | 4315 |
| A_ROW | dense | name | 8196 | 47.0 | 62.9 | 66.9 | 70.0 | 65.6 | 0.559 | 71.6 | 73.1 | 75.5 | 4490 |
| A_ROW | dense | register | 8196 | 50.8 | 66.1 | 70.8 | 73.1 | 69.5 | 0.594 | 75.2 | 76.6 | 78.0 | 3719 |
| A_ROW | hybrid | name | 8196 | 43.9 | 60.4 | 64.7 | 69.2 | 63.4 | 0.534 | 73.4 | 75.0 | 76.3 | 4885 |
| A_ROW | hybrid | register | 8196 | 51.5 | 68.7 | 72.0 | 74.4 | 70.7 | 0.607 | 77.3 | 79.0 | 79.7 | 4212 |
| B_SECTION | bm25 | name | 8196 | 53.1 | 72.3 | 75.2 | 77.3 | 75.2 | 0.633 | 74.0 | 76.6 | 77.9 | 2951 |
| B_SECTION | bm25 | register | 8196 | 62.1 | 78.8 | 81.9 | 83.6 | 81.9 | 0.710 | 81.0 | 83.2 | 84.5 | 2258 |
| B_SECTION | dense | name | 8196 | 51.4 | 70.6 | 75.1 | 80.2 | 75.1 | 0.624 | 73.8 | 80.4 | 86.3 | 1267 |
| B_SECTION | dense | register | 8196 | 55.2 | 75.8 | 80.1 | 85.3 | 80.1 | 0.666 | 79.1 | 85.2 | 89.3 | 1129 |
| B_SECTION | hybrid | name | 8196 | 54.8 | 72.8 | 75.5 | 78.5 | 75.5 | 0.647 | 74.5 | 78.1 | 84.0 | 1665 |
| B_SECTION | hybrid | register | 8196 | 58.9 | 77.5 | 80.8 | 83.6 | 80.8 | 0.691 | 80.0 | 83.1 | 88.1 | 1338 |
| C_WINDOW | bm25 | name | 8196 | 71.5 | 84.1 | 85.1 | 86.8 | 82.8 | 0.783 | 70.0 | 80.8 | 84.7 | 2350 |
| C_WINDOW | bm25 | register | 8196 | 77.4 | 89.1 | 90.0 | 91.0 | 88.1 | 0.834 | 75.8 | 85.8 | 89.6 | 1770 |
| C_WINDOW | dense | name | 8196 | 58.8 | 75.8 | 80.4 | 86.5 | 75.8 | 0.691 | 57.6 | 71.2 | 78.7 | 2216 |
| C_WINDOW | dense | register | 8196 | 57.6 | 74.3 | 78.5 | 84.2 | 73.4 | 0.676 | 56.5 | 69.3 | 76.8 | 2605 |
| C_WINDOW | hybrid | name | 8196 | 65.6 | 79.6 | 82.6 | 87.2 | 79.2 | 0.739 | 64.0 | 75.5 | 81.3 | 2027 |
| C_WINDOW | hybrid | register | 8196 | 67.8 | 80.5 | 83.9 | 88.6 | 80.6 | 0.756 | 66.1 | 76.8 | 82.7 | 1838 |

Slices, `register` queries, hit within 1,024 context tokens (percent); `name`-query slices and every other metric are in the JSON file.

**By truth_status**

| strategy | method | CONFLICT (n=25) | DELEGATED (n=1948) | PLACEHOLDER (n=7) | STATED (n=6216) |
|---|---|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 18.4 | 100.0 | 96.2 |
| A_ROW | dense | 100.0 | 6.7 | 100.0 | 98.5 |
| A_ROW | hybrid | 100.0 | 18.2 | 100.0 | 98.0 |
| B_SECTION | bm25 | 100.0 | 34.1 | 100.0 | 98.5 |
| B_SECTION | dense | 100.0 | 55.3 | 100.0 | 94.4 |
| B_SECTION | hybrid | 100.0 | 35.8 | 100.0 | 97.8 |
| C_WINDOW | bm25 | 96.0 | 56.5 | 100.0 | 94.9 |
| C_WINDOW | dense | 96.0 | 35.8 | 100.0 | 79.7 |
| C_WINDOW | hybrid | 96.0 | 39.1 | 100.0 | 88.5 |

**By pages**

| strategy | method | 1-2 (n=1837) | 3-9 (n=632) | 10-19 (n=1327) | 20+ (n=4216) | unknown (n=184) |
|---|---|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 93.8 | 81.0 | 63.6 | 100.0 |
| A_ROW | dense | 100.0 | 98.9 | 83.9 | 59.8 | 100.0 |
| A_ROW | hybrid | 100.0 | 96.4 | 83.5 | 64.9 | 100.0 |
| B_SECTION | bm25 | 100.0 | 99.7 | 86.0 | 71.9 | 100.0 |
| B_SECTION | dense | 100.0 | 97.3 | 85.3 | 76.2 | 100.0 |
| B_SECTION | hybrid | 100.0 | 99.2 | 84.9 | 72.0 | 100.0 |
| C_WINDOW | bm25 | 100.0 | 92.7 | 83.4 | 78.7 | 100.0 |
| C_WINDOW | dense | 98.3 | 88.6 | 69.9 | 52.5 | 96.7 |
| C_WINDOW | hybrid | 100.0 | 94.0 | 78.5 | 62.6 | 99.5 |

**By pages_stated**

| strategy | method | 1-2 (n=1794) | 3-9 (n=631) | 10-19 (n=1108) | 20+ (n=2499) | unknown (n=184) |
|---|---|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 93.8 | 92.9 | 95.2 | 100.0 |
| A_ROW | dense | 100.0 | 98.9 | 98.0 | 97.3 | 100.0 |
| A_ROW | hybrid | 100.0 | 96.4 | 95.9 | 97.7 | 100.0 |
| B_SECTION | bm25 | 100.0 | 99.7 | 95.1 | 98.6 | 100.0 |
| B_SECTION | dense | 100.0 | 97.3 | 88.8 | 91.8 | 100.0 |
| B_SECTION | hybrid | 100.0 | 99.2 | 93.0 | 97.8 | 100.0 |
| C_WINDOW | bm25 | 100.0 | 92.9 | 88.0 | 94.4 | 100.0 |
| C_WINDOW | dense | 98.3 | 88.8 | 74.0 | 65.4 | 96.7 |
| C_WINDOW | hybrid | 100.0 | 94.1 | 84.6 | 79.8 | 99.5 |

**By gold**

| strategy | method | alias (n=76) | label (n=5625) | value (n=2495) |
|---|---|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 95.8 | 36.3 |
| A_ROW | dense | 100.0 | 98.3 | 27.1 |
| A_ROW | hybrid | 100.0 | 97.7 | 36.1 |
| B_SECTION | bm25 | 100.0 | 98.4 | 48.5 |
| B_SECTION | dense | 93.4 | 94.6 | 63.6 |
| B_SECTION | hybrid | 100.0 | 97.8 | 49.4 |
| C_WINDOW | bm25 | 98.7 | 94.4 | 65.9 |
| C_WINDOW | dense | 40.8 | 78.8 | 48.9 |
| C_WINDOW | hybrid | 65.8 | 88.2 | 51.5 |

**By format**

| strategy | method | pdf (n=8012) | xlsx (n=184) |
|---|---|---:|---:|
| A_ROW | bm25 | 77.2 | 100.0 |
| A_ROW | dense | 76.1 | 100.0 |
| A_ROW | hybrid | 78.5 | 100.0 |
| B_SECTION | bm25 | 82.8 | 100.0 |
| B_SECTION | dense | 84.8 | 100.0 |
| B_SECTION | hybrid | 82.7 | 100.0 |
| C_WINDOW | bm25 | 85.5 | 100.0 |
| C_WINDOW | dense | 68.7 | 96.7 |
| C_WINDOW | hybrid | 76.3 | 99.5 |

**By anchor**

| strategy | method | checklist (n=18) | clause (n=897) | drawing (n=169) | note (n=20) | paragraph (n=2384) | table_row (n=4708) |
|---|---|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 76.2 | 100.0 | 100.0 | 33.4 | 99.5 |
| A_ROW | dense | 100.0 | 92.4 | 100.0 | 100.0 | 23.7 | 99.4 |
| A_ROW | hybrid | 100.0 | 86.4 | 100.0 | 100.0 | 33.2 | 99.9 |
| B_SECTION | bm25 | 100.0 | 98.0 | 100.0 | 100.0 | 46.1 | 98.5 |
| B_SECTION | dense | 100.0 | 94.1 | 100.0 | 90.0 | 61.7 | 94.8 |
| B_SECTION | hybrid | 100.0 | 98.3 | 100.0 | 100.0 | 47.0 | 97.7 |
| C_WINDOW | bm25 | 100.0 | 86.2 | 100.0 | 100.0 | 64.3 | 95.9 |
| C_WINDOW | dense | 94.4 | 69.0 | 100.0 | 100.0 | 44.7 | 80.6 |
| C_WINDOW | hybrid | 100.0 | 80.0 | 100.0 | 100.0 | 48.2 | 89.7 |

**By genre**

| strategy | method | AMENDMENT_NOTICE (n=238) | BUYER_IQC_STANDARD (n=453) | BUYER_MODULE_SPEC (n=3676) | BUYER_PURCHASE_SPEC (n=736) | COA_OR_CERT (n=383) | DRAWING_SHEET (n=169) | STANDARD_REFERENCE (n=606) | SUPPLIER_CATALOGUE (n=649) | SUPPLIER_DATASHEET (n=568) | SUPPLIER_QUALITY_SPEC (n=718) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_ROW | bm25 | 100.0 | 99.3 | 56.5 | 98.9 | 100.0 | 100.0 | 66.7 | 99.5 | 100.0 | 98.8 |
| A_ROW | dense | 100.0 | 99.8 | 49.8 | 99.9 | 100.0 | 100.0 | 89.1 | 100.0 | 100.0 | 100.0 |
| A_ROW | hybrid | 100.0 | 99.8 | 56.6 | 99.7 | 100.0 | 100.0 | 80.2 | 100.0 | 100.0 | 100.0 |
| B_SECTION | bm25 | 100.0 | 99.6 | 64.7 | 98.8 | 100.0 | 100.0 | 98.0 | 92.5 | 100.0 | 99.2 |
| B_SECTION | dense | 100.0 | 99.6 | 71.9 | 95.5 | 100.0 | 100.0 | 95.5 | 84.9 | 100.0 | 96.8 |
| B_SECTION | hybrid | 100.0 | 100.0 | 65.1 | 98.6 | 100.0 | 100.0 | 98.2 | 87.7 | 100.0 | 99.3 |
| C_WINDOW | bm25 | 100.0 | 84.8 | 74.8 | 91.6 | 100.0 | 100.0 | 99.2 | 85.0 | 100.0 | 99.2 |
| C_WINDOW | dense | 87.8 | 83.4 | 46.0 | 78.4 | 100.0 | 100.0 | 89.1 | 79.7 | 100.0 | 90.5 |
| C_WINDOW | hybrid | 100.0 | 88.3 | 56.2 | 87.4 | 100.0 | 100.0 | 96.5 | 85.7 | 100.0 | 95.5 |
