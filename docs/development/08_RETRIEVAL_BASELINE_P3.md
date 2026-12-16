# 08: Retrieval baseline: BM25, BGE-M3 and hybrid on pgvector (P3-WP3)

## 1. Status and scope

| Item | Value |
|---|---|
| Status | **Done** (SYNTHETIC evaluation) |
| Plan and decisions | P3-WP3; A3, B6 Q2, ADR-024, ADR-025 (PyTorch CPU), ADR-026 (storage, `msa_dev` SYNTHETIC only) |
| Owner approvals | Login `msa_indexer` for the indexer (2026-12-16) |
| Executed by | Main agent (CA-017) |
| Not in scope | V9 paid embeddings (gated), reranker (A4), `text-embedding-3-large`, public documents |

## 2. What was built

- **Code:** `modules/spec_compliance/src/spec_compliance/retrieval/`, described in the module README.
  - `text`, `bm25`, `fusion`: lexical retrieval and rank fusion.
  - `embedding`: the `EmbeddingProvider` interface, with a stub, local BGE-M3 and a gateway-only paid provider.
  - `store`: storage in the `retrieval` schema.
  - `evaluation`, `pipeline`: query set, metrics and report.
- **CLI:** `msa-spec retrieval-eval`.
- **Dependencies:**
  - core: `numpy`, `psycopg`, `msa-llm-gateway`;
  - optional extra `local-embeddings`: `sentence-transformers`, plus `torch` from the PyTorch CPU index. CI does not install it.
- **Database:** login `msa_indexer`, a member of `msa_indexer_rw`. It may INSERT and SELECT in `retrieval` only; it has no UPDATE or DELETE and no access to `audit`, all verified.
  - Its URL is `MSA_INDEXER_DATABASE_URL` in the secrets file.
  - `msa_dev` now holds the standard SYNTHETIC set: 375 documents, 3,201 chunks, 3,201 BGE-M3 vectors and one evaluation run.
- **Report:** `docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md`.

## 3. Methods and design decisions

| Decision | Reason |
|---|---|
| Relevance from generator truth (document id + row index) | The parser's label mapping is never used to grade retrieval, so the parser is not graded against itself |
| Three query styles: `en`, `en_paraphrase`, `zh_tw` | Tests exact terms, different wording and cross-language search (B6 Q2) separately |
| Two tasks: `document` (Recall@1/3/5, MRR) and `family` (Precision@5/10, Hit@1) | Finding the row in one document is the COA and SPEC citation case. Cross-document search tests distractors. |
| Storage chunk id derived from `document_key` (id + file hash) | Parser chunk ids depend only on the document id and would collide between two versions of a file |
| Store refuses non-SYNTHETIC documents | ADR-026: `msa_dev` is SYNTHETIC only |
| Dense scores use exact cosine in evaluation; HNSW is checked separately | Exact numbers are reproducible. HNSW top-10 agreement with exact search is 0.966, with pgvector iterative scan so filters cannot starve results. |
| Embeddings committed per batch; missing ones only | An interrupted run resumes; the tables are insert-only |
| Paid provider only via `llm-gateway` | Spend guard and kill switch apply. A test proves the kill switch blocks it before any provider call. |

## 4. How to run and verify

```bash
cd modules/spec_compliance
uv run pytest -q tests/test_retrieval.py                      # offline; 2 DB tests skip
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a
uv run pytest -q tests/test_retrieval.py -k db                # opt-in, rolled back
uv sync --extra local-embeddings                              # PyTorch CPU (~800 MB)
uv run --no-sync msa-spec retrieval-eval --dataset ../../data/synthetic/docs_standard \
  --report ../../docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md \
  --json ../../data/processed/retrieval_baseline_standard.json --embedder bge-m3 --db
```

## 5. Results (SYNTHETIC; full tables in the report)

- **Task `document`, Recall@5:**

  | Method | en | en_paraphrase | zh_tw |
  |---|---|---|---|
  | BM25 | 0.952 | 0.502 | 0.000 |
  | BGE-M3 (dense) | 0.993 | 0.977 | 0.986 |
  | Hybrid | 0.995 | 0.960 | 0.986 |

- **Findings:**
  - BM25 cannot serve Traditional Chinese queries over English documents.
  - BGE-M3 can: zh_tw Recall@1 is 0.762, against 0.808 for en.
  - Plain RRF hybrid is **worse than dense** for paraphrases: Recall@1 0.546 against 0.602, because a weak BM25 list adds noise.
  - When BM25 returns nothing (zh_tw), hybrid equals dense.
- **Cost and time:** US$0, local CPU. Embedding 3,201 chunks plus 87 queries took 1,762 s, about 1.8 chunks/s. That is slower than the 5.9 chunks/s probe on short texts; the run total was 1,854 s. Peak memory was about **2.4 GB** RSS: sampled once per second and summed over the `uv` wrapper and Python processes, so approximate.

## 6. Limitations and open items

- **SYNTHETIC only.** The label vocabulary is small and fixed, and the query wording was written by the agent. These are not real-world numbers.
- **The primary k for the V9 gate is undecided** (C7). Suggested defaults: Recall@5 for `document` and Precision@5 for `family`.
- **Hybrid weighting was tested in T6.** The tuning-selected weight did not outperform the existing default on held-out synthetic queries; see the follow-up below.
- **V9 still to run.** Add `text-embedding-3-small` (gated) and a public-document set (P3-WP4).

### T6 follow-up: held-out fusion tuning (2026-12-16)

- **Scope / source:** P3-WP3 follow-up, Owner authorization 2026-12-16 (ADR-027). Only the offline SYNTHETIC BGE-M3 benchmark was run. The existing search default was not changed.
- **Built:** `retrieval/tuning.py` and `msa-spec retrieval-tune` reuse the stored BGE-M3 chunk vectors and locally embed the fixed queries. A seeded, family-stratified split keeps every document for a `(material family, parameter)` question in one partition. Weighted RRF candidates and a Latin-term BM25 gate are fixed before the test score is seen.
- **Method:** 19 parameter groups (4,308 query cases) tune the method; 10 groups (2,268 cases) form the untouched test set. Selection uses the equal-weight mean of `document` Recall@5 and `family` Precision@5 over English, English paraphrase and Traditional Chinese query styles. This is a selection rule for the experiment, not a new A8 gate.
- **Verification:** `cd modules/spec_compliance && uv run --no-sync msa-spec retrieval-tune --dataset ../../data/synthetic/docs_standard --report ../../docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md --json ../../data/processed/retrieval_tuning_standard.json --db`; requires the local indexer URL and the approved `local-embeddings` extra. `scripts/check_all.sh` runs the component's lint, types and offline tests.
- **Held-out evidence:** `docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md`. Tuning selected BM25 weight 0.5, but its held-out six-cell mean was 0.896 versus 0.913 for equal RRF. Latin-only matched equal RRF on this set. Keep the existing equal-RRF default; do not promote the tuned weight.
- **Limits / handover:** The family task has only 10 independent held-out parameter questions; the queries and documents are synthetic. V9 still needs separate public-document evidence and an individually authorized paid run. Preserve the parameter-group split and never use test metrics for candidate selection.
- **Commit:** CA-022.

## 7. Handover notes

- `check_all.sh` runs `uv sync --locked` without extras, which removes PyTorch from the spec_compliance venv. Re-run `uv sync --extra local-embeddings` before using BGE-M3.
- DB tests must scope their queries to their own rows: `msa_dev` now holds real evaluation data. The retrieval DB test uses a different generator seed so its documents are new versions.
- A new embedding model needs its own `emb_*` table, created by an Alembic revision, plus an entry in `store.EMBEDDING_TABLES`.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-017.
