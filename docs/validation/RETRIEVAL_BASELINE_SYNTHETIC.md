# Retrieval baseline on SYNTHETIC documents (P3-WP3)

> **Evidence class: SYNTHETIC.** These numbers compare methods on generator-made documents with known answers. They are **not** real-world retrieval quality and not the V9 benchmark (which adds the gated OpenAI model and public documents).

## 1. Run

```bash
msa-spec retrieval-eval --dataset ../../data/synthetic/docs_standard --report ../../docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md --json ../../data/processed/retrieval_baseline_standard.json --embedder bge-m3 --db
```

- **Dataset:** `docs_standard` (manifest SHA-256 `96c5ebfd1b870ed4…`): 375 documents, 3,201 chunks, 2,587 table rows with a truth parameter. Parse errors: 0.
- **Run id:** `RUN-0c589cce169a51b4` (recorded in `retrieval.eval_run` when run with `--db`).
- **Embedding model:** `BAAI/bge-m3` revision `5617a9f61b02`, 1024 d, settings `{"device": "cpu", "max_seq_length": 512, "pooling": "cls"}`; 3,201 chunks embedded in this run, 1762.2 s (embedding + queries).
- **Methods:** BM25 (k1 1.5, b 0.75, tokenizer: Latin words + CJK uni/bigrams); dense = exact cosine; hybrid = reciprocal-rank fusion (k0 60) of the top 50 of each.
- **Relevance:** from generator truth (document id + row index), not from the parser's label mapping.
- **Query styles:** `en` (common English term), `en_paraphrase` (different wording), `zh_tw` (Traditional Chinese). The wording table is in `spec_compliance/retrieval/evaluation.py`.

## 2. Task `document`: find the row in one document

| Method / style | Queries | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|---|
| bm25/en | 2163 | 0.823 | 0.940 | 0.952 | 0.912 |
| bm25/en_paraphrase | 2163 | 0.408 | 0.492 | 0.502 | 0.467 |
| bm25/zh_tw | 2163 | 0.000 | 0.000 | 0.000 | 0.000 |
| dense/en | 2163 | 0.808 | 0.968 | 0.993 | 0.921 |
| dense/en_paraphrase | 2163 | 0.602 | 0.930 | 0.977 | 0.790 |
| dense/zh_tw | 2163 | 0.762 | 0.946 | 0.986 | 0.888 |
| hybrid/en | 2163 | 0.834 | 0.976 | 0.995 | 0.938 |
| hybrid/en_paraphrase | 2163 | 0.546 | 0.843 | 0.960 | 0.735 |
| hybrid/zh_tw | 2163 | 0.762 | 0.946 | 0.986 | 0.888 |

## 3. Task `family`: find rows across all documents of a material family

| Method / style | Queries | Precision@5 | Precision@10 | Hit@1 |
|---|---|---|---|---|
| bm25/en | 29 | 1.000 | 1.000 | 1.000 |
| bm25/en_paraphrase | 29 | 0.690 | 0.672 | 0.690 |
| bm25/zh_tw | 29 | 0.000 | 0.000 | 0.000 |
| dense/en | 29 | 0.993 | 0.979 | 1.000 |
| dense/en_paraphrase | 29 | 0.710 | 0.703 | 0.724 |
| dense/zh_tw | 29 | 0.910 | 0.879 | 0.931 |
| hybrid/en | 29 | 1.000 | 0.993 | 1.000 |
| hybrid/en_paraphrase | 29 | 0.752 | 0.700 | 0.793 |
| hybrid/zh_tw | 29 | 0.910 | 0.879 | 0.931 |

## 4. pgvector HNSW vs exact search

Mean overlap of HNSW top-10 with the exact top-10 over 29 family-filtered English queries: **0.966** (iterative scan enabled).

## 5. Limitations

- Synthetic documents use a small, fixed vocabulary of label variants; real supplier documents are more varied, so absolute numbers will be lower on real data.
- The query wording was written by the agent, not collected from users; the Traditional Chinese queries are single terms.
- Task `family` counts any row of the right parameter as relevant; it does not test picking the right supplier or document.
- The primary k for the V9 gate is not decided (OPEN_QUESTIONS C7).
