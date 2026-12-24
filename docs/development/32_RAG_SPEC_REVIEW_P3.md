# 32 — RAG specification review (P3)

## 1. Status and scope

- Source: PROJECT_SCOPE §5.1 item 2, ADR-003, ADR-044 (scope, free stages only), ADR-045 (evaluation basis).
- **R1 done (CA-100):** synthetic internal library, supplier documents, questions, answer key.
- **R2 done (CA-101):** search and its evaluation, local and free. `final` is untouched.
- R3 (paid embeddings), R4 (LLM explanation), R5 (local website) and R6 (publishing) are not approved.

## 2. What was built

| Part | Path |
|---|---|
| Test-condition catalogue (32 items, 54 conditions, company and supplier wordings) | `packages/synthetic-data/src/synthetic_data/spec_library/conditions.py` |
| Parts, near-identical siblings, question wordings per split | `spec_library/parts.py` |
| Standards, specification revisions, order of precedence, answer key | `spec_library/library.py` |
| Supplier reports (PDF, three layouts) | `spec_library/suppliers.py` |
| Questions: part numbers, descriptions (English, Traditional Chinese), clause cases | `spec_library/queries.py` |
| Writer and validation of the finished files | `spec_library/build.py` |
| Exact lookup, version filter, clause scope, chunks, ranking | `modules/spec_compliance/src/spec_compliance/retrieval/spec_library.py` |
| Context relevance scores | `retrieval/spec_library_eval.py` |
| Evaluation rules | `docs/validation/RAG_EVALUATION_PROTOCOL.md` |

Library 1.0.0, seed 1: 100 parts, 200 specification revisions, 40 standards (52 revisions), 7,647 clauses, 120 supplier documents. Manifest SHA-256 `493ebcb6…`. In 233 supplier items the value meets the limit although the test conditions differ: the case this feature exists for.

## 3. Methods and design decisions

- **Answers come from the code that writes the text, never from a search.** A condition can sit in the standard, in a second standard it points to, in a special case, in the specification, or in a deviation. Order: specification, special case, standard.
- **Nothing in the searchable text names an item id.** Document numbers are opaque.
- **Near-identical parts:** in a group of four, three differ from the first in one attribute. Groups, wordings and sentence patterns differ between `dev`, `check` and `final`.
- **Old, future and withdrawn revisions** exist, and 12 standards have a superseded revision with another value.
- **Validation re-reads the written files** and recomputes answers; tests damage five kinds of answers and check that it notices.
- **The version filter and the clause scope are rules, not scores.** Following the document numbers in the requirement clause limits the search to the standards of that item.

## 4. How to run

```bash
cd packages/synthetic-data
uv run msa-synthetic spec-library --seed 1 --out ../../data/synthetic/spec-library-1.0.0
cd ../../modules/spec_compliance
uv run --no-sync msa-spec library-eval --library ../../data/synthetic/spec-library-1.0.0 --json out.json   # BM25
uv sync --extra local-embeddings   # then add: --embedder bge-m3 --cache ../../data/processed/spec-library/bge-m3
```

## 5. Results and evidence

`docs/validation/SPEC_LIBRARY_RETRIEVAL_SYNTHETIC.md` (all combinations; SYNTHETIC). Chosen on `dev`, scored once on `check`:

- Part number: exact lookup, 540 of 540. Description: Recall@5 95.0 % English, 98.0 % Chinese.
- Clauses: Recall@5 91.8 % (minimum 85), context precision 70.9 % on `check` and 69.9 % on `dev` (minimum 70). 80.4 % of the cases are complete.
- Reading the whole scope of an item takes about 680 words against 190 for the search and misses nothing. **Recommendation for R4: test the whole scope as the main candidate, search as the challenger.**

## 6. Limitations and open items

- One generator writes library, questions and answers. Sentence patterns are few and the structure of every specification is the same, so scores are optimistic for real documents.
- The author of the search also wrote the wordings. `final` protects against tuning on it, not against shared habits.
- References are undated: the revision in force always applies. Dated references to an old revision are not covered.
- About one item in five misses a deciding clause (second standard, special case, deviation).
- English documents only; questions in English and Traditional Chinese.

## 7. Handover notes

- Do not read or score `questions/descriptions_final.jsonl` or `final` clause cases before the method is chosen (R3 / R4). The tool refuses `final` without `--unlock-final`.
- `check_all.sh` removes PyTorch from the environment; sync the extra again for BGE-M3.
- The extractor, its prompt and its checks stay frozen (ADR-039). Nothing here touches them.

## 8. Commits

CA-100, CA-101: see `git log`.
