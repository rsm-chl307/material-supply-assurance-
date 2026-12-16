# Hybrid retrieval tuning — SYNTHETIC held-out test (T6)

> Evidence class: SYNTHETIC. This compares local methods on generated documents; it is not V9 or real-world retrieval quality.

- Dataset: `docs_standard`; manifest SHA-256 `96c5ebfd1b870ed4b8d1fb4411948141c4266b1d21ba8bba0cc83df645c4fafe`; model `bge-m3@5617a9f61b02`.
- Split seed: 20261215; parameter groups: 19 tuning / 10 test.
- Query cases: 4308 tuning / 2268 test. All documents for a material-family/parameter group stay together.
- Candidates fixed before testing: dense, rrf_equal, rrf_bm25_025, rrf_bm25_050, rrf_bm25_200, rrf_latin_only, rrf_latin_only_bm25_050.
- Selection uses tuning cases only: unweighted mean of document Recall@5 and family Precision@5 across three query styles.
- Selected: **rrf_bm25_050**. The table below contains **test results only**.

| Method | Task / query style | n | Primary metric | Score |
|---|---|---:|---|---:|
| dense | document/en | 746 | Recall@5 | 0.997 |
| dense | document/en_paraphrase | 746 | Recall@5 | 0.985 |
| dense | document/zh_tw | 746 | Recall@5 | 0.995 |
| dense | family/en | 10 | Precision@5 | 1.000 |
| dense | family/en_paraphrase | 10 | Precision@5 | 0.520 |
| dense | family/zh_tw | 10 | Precision@5 | 0.860 |
| rrf_equal | document/en | 746 | Recall@5 | 0.999 |
| rrf_equal | document/en_paraphrase | 746 | Recall@5 | 0.962 |
| rrf_equal | document/zh_tw | 746 | Recall@5 | 0.995 |
| rrf_equal | family/en | 10 | Precision@5 | 1.000 |
| rrf_equal | family/en_paraphrase | 10 | Precision@5 | 0.660 |
| rrf_equal | family/zh_tw | 10 | Precision@5 | 0.860 |
| rrf_bm25_050 | document/en | 746 | Recall@5 | 0.998 |
| rrf_bm25_050 | document/en_paraphrase | 746 | Recall@5 | 0.963 |
| rrf_bm25_050 | document/zh_tw | 746 | Recall@5 | 0.995 |
| rrf_bm25_050 | family/en | 10 | Precision@5 | 1.000 |
| rrf_bm25_050 | family/en_paraphrase | 10 | Precision@5 | 0.560 |
| rrf_bm25_050 | family/zh_tw | 10 | Precision@5 | 0.860 |
| rrf_latin_only | document/en | 746 | Recall@5 | 0.999 |
| rrf_latin_only | document/en_paraphrase | 746 | Recall@5 | 0.962 |
| rrf_latin_only | document/zh_tw | 746 | Recall@5 | 0.995 |
| rrf_latin_only | family/en | 10 | Precision@5 | 1.000 |
| rrf_latin_only | family/en_paraphrase | 10 | Precision@5 | 0.660 |
| rrf_latin_only | family/zh_tw | 10 | Precision@5 | 0.860 |
| rrf_latin_only_bm25_050 | document/en | 746 | Recall@5 | 0.998 |
| rrf_latin_only_bm25_050 | document/en_paraphrase | 746 | Recall@5 | 0.963 |
| rrf_latin_only_bm25_050 | document/zh_tw | 746 | Recall@5 | 0.995 |
| rrf_latin_only_bm25_050 | family/en | 10 | Precision@5 | 1.000 |
| rrf_latin_only_bm25_050 | family/en_paraphrase | 10 | Precision@5 | 0.560 |
| rrf_latin_only_bm25_050 | family/zh_tw | 10 | Precision@5 | 0.860 |

Held-out six-cell mean: selected 0.896; equal RRF 0.913. This comparison is diagnostic, not a new A8 gate.
The tuning-selected method did not beat equal RRF on the held-out split. Keep the existing retrieval default; do not promote the tuned weight.

## Limitations

- The query wording was authored for the synthetic set; no public-document or user-query test is included.
- The family task has few distinct parameter groups. Test estimates are sensitive to which groups are held out.
- This comparison changes only fusion strategy; it does not calibrate A8 quality thresholds or authorize a paid embedding call.

## Reproduction

From `modules/spec_compliance`, with the local indexer URL set:

```bash
uv run --no-sync msa-spec retrieval-tune --dataset ../../data/synthetic/docs_standard \
  --report ../../docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md \
  --json ../../data/processed/retrieval_tuning_standard.json --db
```
The command reads stored SYNTHETIC BGE-M3 chunk vectors and embeds the fixed query list locally.
