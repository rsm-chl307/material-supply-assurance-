# modules/spec_compliance (`msa-spec-compliance`)

Spec Compliance: PROJECT_SCOPE.md §5, P3-WP1 / P3-WP5 / P4-WP1 of `docs/planning/DEVELOPMENT_PLAN.md`. This module is deterministic. It makes **no LLM calls**, and no numeric pass/fail decision is made anywhere else.

| Part | What it does |
|---|---|
| `units.py` | Exact Decimal unit conversion with dimension checks and the temperature offset. Free text is mapped to a unit through an explicit alias table. **Unrecognised or case-ambiguous spellings are refused** (`mpa`, `MOHM`), never guessed. `%` and plain numbers are different dimensions, so `0.915` never silently becomes `91.5 %`. |
| `values.py` | Parses written values into intervals: `3.2 ± 0.2 mm`, `3.2 +0.2/-0.1`, `≥ 91.5 %`, `0.5 mm max`, `<0.5 ppm`, `1.5 ~ 2.0`, `-40 ~ +85 °C`, `1.2×10¹⁵ Ω·cm`, `1,000 h`. Typical values (`typ.`, `approx.`, `nominal`) are **never an interval**. A decimal comma (`3,2`) is refused as ambiguous. `30 min` means minutes, while `0.5 mm min` means a minimum. |
| `rules.py` | The rule engine. Each requirement and each measurement becomes an interval; see the outcome rules below. |
| `workflow.py` | Requirement approval workflow, described below. |
| `catalogue.py` | Canonical parameters and units for the five material families. These are **ASSUMPTIONS** taken from the scope's example fields: no limits, pending domain review. |

**Rule engine outcomes** (`rules.py`):
- Comparison:
  - measured interval entirely inside the acceptance interval → PASS;
  - disjoint → FAIL;
  - partial overlap (e.g. `<0.5` against a maximum of 0.3) → NEEDS_REVIEW.
- Missing value → UNKNOWN.
- Unit missing, unrecognised or incompatible, or a value that is ambiguous, non-numeric or only typical → NEEDS_REVIEW.
- A value that was only an LLM proposal → NEEDS_REVIEW.
- TYPICAL requirements → INFORMATIONAL, never judged.
- Exceptions: an approved exception replaces the acceptance criterion within its scope and validity window. Two exceptions at once, or an exception of the wrong form → NEEDS_REVIEW.
- Specification version: exactly one approved version must apply; zero or several is an error.
- Verdict:
  - any FAIL → FAIL;
  - otherwise any UNKNOWN or NEEDS_REVIEW → NEEDS_REVIEW;
  - otherwise PASS.
  
  QA keeps final authority.

**Requirement workflow** (`workflow.py`), DRAFT → REVIEWED → APPROVED → RETIRED:
- Agents may only create and edit drafts. Every status change is a human action.
- Human edits require a reason. Editing a reviewed requirement sends it back to DRAFT.
- Approved requirements are immutable: to change one, retire it and create a new one.
- Four-eyes approval is on by default: the approver cannot be the creator or an editor.
- Every action is recorded in an append-only `RequirementAudit`.

Contracts live in `packages/domain-contracts` (`domain_contracts.spec`, schema 0.3.0).

## Document parsing (`parsing/`, P3-WP2)

Deterministic parsing of **digital** SPEC and COA documents, PDF and XLSX (ADR-005: no OCR). The interface brief is `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`. Libraries: `pdfplumber` (MIT) and `openpyxl` (MIT). PyMuPDF (AGPL) is not used. No network and no LLM calls.

```python
from spec_compliance.parsing import parse_document

result = parse_document(path, data_origin=DataOrigin.SYNTHETIC, recorded_at=t, family=None)
```

- `result.measurements`: COA → `SpecMeasurement` records (`DETERMINISTIC_PARSER`).
- `result.requirements`: SPEC → `SpecRequirement` records, status DRAFT only. Approval is the human workflow.
- `result.chunks`: HEADER / TABLE_ROW / FREE_TEXT retrieval chunks, with no embeddings.
- `result.report`: the `ParseReport`, which holds:
  - metadata and counts;
  - unmapped and ambiguous labels;
  - empty results and unparseable rows;
  - ignored columns;
  - warnings and errors.

CLI: `uv run msa-spec parse <file> --origin SYNTHETIC [--family SOLAR_GLASS] [--records]` prints JSON. The exit code is 1 when the report has document-level errors.

| Part | What it does |
|---|---|
| `pdf.py` | Per page, it first tries **ruled** tables (`find_tables`, grid lines). If there are none, it uses **word positions**: the header line is found by column synonyms, and its cells' left edges define the columns. A multi-page table repeats its header row on each page, and the segments are joined into one table. On page 1, lines above the table are the header block (`Key: value` or `Key value`, also as a gridded key/value table) and the title. Other lines are free text. |
| `xlsx.py` | Reads sheet `SPEC` / `COA`, or the first sheet with a warning. Header keys are in column A and values in column B. The table header row is found by synonyms. Data rows run to the first blank row. A non-text cell is converted with `str()` and a warning is given. |
| `labels.py` | Maps a label to its canonical parameter id. The table holds the `catalogue.py` labels, explicit variants and `<family word> <label>` forms. Matching ignores case, whitespace and punctuation, and strips a trailing unit suffix (`Thickness (mm)`, `[µm]`, `, mm`) only when `units.parse_unit` recognises it. Matching is exact on that key, never fuzzy. |
| `build.py` | Header metadata, records, chunks and the report. Ids are deterministic: `MEAS-` / `REQ-` use a hash of the document id and row index, and `CHUNK-` uses a hash of the document id, kind and ordinal. |

**Rules (brief §7):**
- **COA:**
  - `text_value` is the result cell text exactly, and `unit_text` is the unit cell text or `None`. A unit in the label is not used.
  - Evidence is page + `text_span` (the row) for PDF, and sheet + result cell for XLSX.
  - An empty result cell gives no measurement and is reported.
  - Judgement, the supplier's spec copy and method columns are reported as ignored.
- **SPEC:**
  - The requirement text goes through `values.parse_value` and the unit through `units.parse_unit`. The unit comes from the unit cell or is written inline; if both are given, they must agree. Its dimension must match the catalogue unit.
  - Parameters without a catalogue unit become CATEGORICAL (`cell.efficiency_bin` becomes BIN). Their values are split on `/`, `;`, `,` and `or`.
  - The following are reported as unparseable rows, not guessed: a single value, an ambiguous number, a missing / unknown / conflicting / wrong-dimension unit, an invalid `Critical` flag, and an empty requirement.
  - `Critical` Y/N sets `is_critical`. If there is no Critical column, the catalogue default is used, with a warning.
  - `clause_ref` is `<spec_id> v<version> §<clause>`.
- **Labels:**
  - An unmapped label is reported.
  - A label that matches two parameters of the document's family is reported as ambiguous.
  - A COA has no family header. Pass `family=`. Otherwise the family is inferred only when exactly one family contains every mapped label, and this is reported as a warning.
- **Document-level problems:** a missing or invalid document number, supplier, material or spec reference, disagreeing document-type sources, a missing required column, or an unreadable file. These are `errors`, and then no records are produced.

**Not supported (reported, or listed here):**
- scanned PDFs / OCR;
- right-aligned or centred cells in borderless PDF tables (the words strategy assumes left alignment);
- wrapped multi-line cells in borderless PDF tables (each line becomes a row);
- merged XLSX cells;
- `.xls` / `.csv`;
- tables without a recognisable header row;
- a continuation page without its repeated header row;
- non-English labels.

Tests (`tests/test_parsing*.py`) write SYNTHETIC PDF (reportlab, with the bundled Bitstream Vera font) and XLSX fixtures at test time. They cover ruled and borderless PDF and XLSX, varying column order and synonyms, multi-page tables, inline units, empty results, samples, unmapped / ambiguous labels, unit text oddities, decimal comma pass-through, SPEC drafts, and end-to-end verdicts through `rules.evaluate`.

## Retrieval baseline (`retrieval/`, P3-WP3)

Finds the evidence chunk for a question; it **never decides compliance**.

| File | Role |
|---|---|
| `text.py` | Tokenizer: Latin words plus CJK unigrams and bigrams, no stemming |
| `bm25.py` | Okapi BM25 in Python: the measured lexical baseline |
| `embedding.py` | `EmbeddingProvider` interface with three implementations: `HashingEmbedder` (test stub), `BgeM3Embedder` (local CPU, optional extra), `GatewayEmbedder` (paid models **only** through `llm-gateway`; V9 is gated, never called in tests) |
| `fusion.py` | Reciprocal-rank fusion for hybrid retrieval |
| `store.py` | Insert-only storage in the `retrieval` schema (Alembic revision 0002). Accepts only SYNTHETIC documents in `msa_dev` (ADR-026). Storage chunk ids are per document version. |
| `evaluation.py`, `pipeline.py` | Query set, Recall@k / MRR / Precision@k with relevance from generator truth, and the report |

**Local model.** BGE-M3 needs the optional extra:

```bash
uv sync --extra local-embeddings
```

It installs PyTorch CPU from the PyTorch CPU index (ADR-025, about 800 MB). CI does not install it.

**Run the evaluation.** With `--db`, it writes to `msa_dev` as the `msa_indexer` login (`MSA_INDEXER_DATABASE_URL`). Indexing is idempotent and embedding is incremental.

```bash
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a
uv run --no-sync msa-spec retrieval-eval --dataset ../../data/synthetic/docs_standard \
  --report ../../docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md \
  --json ../../data/processed/retrieval_baseline_standard.json --embedder bge-m3 --db
```

Without `--embedder`, only BM25 runs.

**Held-out fusion tuning (T6).** This reads the existing SYNTHETIC BGE-M3 vectors; it does not write to the database or call a paid provider. The selected weight is reported against an untouched test split and is not applied to the search default automatically.

```bash
uv run --no-sync msa-spec retrieval-tune --dataset ../../data/synthetic/docs_standard \
  --report ../../docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md \
  --json ../../data/processed/retrieval_tuning_standard.json --db
```

See `docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md` for the split, test metrics and limitations.

**Tests** (`tests/test_retrieval.py`):
- They use stub embeddings and no model.
- The two database tests run only when `MSA_INDEXER_DATABASE_URL` is set, and roll back every write.

## SPEC v2 and linked COA benchmark (`v2/`, CA-051)

Module-local, versioned shapes for the v2 control plans (Owner decision 1A; not a shared contract). Components: `readers.py` reads SPEC/COA digital PDF and XLSX; `interpret.py` turns requirement text into NUMERIC / CATEGORICAL / ATTESTATION / HOLD / INFORMATIONAL requirements; `evaluate.py` applies the document gate and the attestation rule (decision 2A), sending numeric rows through `rules.check_requirement`. HOLD and INFORMATIONAL rows are never PASS; a missing method, drawing revision or evidence gives NEEDS_REVIEW. QA keeps final authority.

```bash
uv run --no-sync msa-spec benchmark-v2 --dataset ../../data/synthetic/spec-v2-coa-2.0.0 \
  --report /tmp/v2.md --json /tmp/v2.json   # exit 1 on any false PASS or read error
```

SYNTHETIC results and limits: `docs/validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md`.

## SPEC corpus v3 CTQ extraction baseline (`v3/`, Phase D, CA-060)

Deterministic, rule-based extraction of the buyer CTQ register (passed by path, never imported from the generator) from digital PDF / XLSX and OCR text layers. No OCR engine and no LLM are called: a PDF without a text layer returns `NEEDS_REVIEW` (`NO_TEXT_LAYER`) for every CTQ. Outputs stay module-local (an `EvidenceRef` section field needs Owner contract review).

- `reader.py`: rows from ruled tables (`find_tables`), gap-split text lines, rotated drawing text, headings (bold size, or numbering patterns on an OCR layer), section path and table caption per row; OCR layers detected as text over a page-sized image; bilingual OCR records merged.
- `values.py`: comparator / limit parser (`≥`, `不小于`, `max.`, `±`, `between … and …`, ranges, scientific notation, decimal comma, alternative units to the canonical unit).
- `extract.py`: per-CTQ status STATED / NOT_STATED / DELEGATED / PLACEHOLDER / CONFLICT / NEEDS_REVIEW, value, context and citation (page or cells, section path, anchor, quote) plus a reference chain (POINTER / SUPERSEDED). Follows "see clause", "see Note n" and "Table A.n of Annex A" pointers; scopes multi-product and multi-material documents; refuses to guess (bare number where a limit is expected, unit missing with an off-scale magnitude, ambiguous OCR columns, garbled OCR categories → NEEDS_REVIEW).
- `score.py` / `benchmark.py`: scores status, value (Decimal equality, inclusivity), wrong values (safety metric), citations (only for correct values) and chain recall against `truth/documents.jsonl`; breakdowns by genre, layout, seen / unseen layout, tier, format, input kind, scan profile, truth status and nuisance. Pinned split sets are selected by corpus key, doc id and SHA-256.

```bash
uv run --no-sync msa-spec v3-benchmark --corpus ../../data/synthetic/spec-corpus-v3-small-3.2.0 \
  --report /tmp/v3.md --json /tmp/v3.json
uv run --no-sync msa-spec v3-benchmark --corpus <corpus> --splits ../../docs/data/spec_v3_2_benchmark_splits.json \
  --set regression --corpus-key small_dev --report /tmp/reg.md
```

SYNTHETIC results and limits: `docs/validation/SPEC_CORPUS_V3_PHASE_D_SYNTHETIC.md`.

## Word / CSV input and material detection (`v3/`, CA-061, ADR-034)

`read_document` also reads `.docx` (Word heading styles, tables; locators `P<n>`, `T<t>.R<r>`) and `.csv` (UTF-8, UTF-8 BOM or cp950; locator `R<n>`). `v3/material.py` proposes the material family (or several, for a module BOM) from register aliases and family names, and `MaterialSelection` records the user's confirmation or override (named actor, registered families only, audit events). Extraction must take families only from a confirmed selection. Evaluate with `uv run --no-sync msa-spec v3-material --corpus <corpus> [--register <file>] [--json out.json]`. SYNTHETIC results: `docs/validation/SPEC_V3_FORMATS_MATERIAL_SYNTHETIC.md`; stage 27.

## Extractor 0.2.0 (`v3/lots.py`, `v3/layouts.py`, CA-062)

`spec-v3-extract-0.2.0` adds:

- **Multi-lot certificate guard** (`lots.py`). A certificate that lists two or more lots returns `NEEDS_REVIEW` (`MULTI_LOT`) for every result unless the delivered lot is selected. The selection comes from `Query.lot` (the buyer's delivered lot number) or from a delivered-lot marker in the document. A buyer lot that is not on the certificate gives `LOT_MISMATCH`.
- **Annex references inside the same document**, followed into the annex.
- **Product cards and side-by-side product grids** (`layouts.py`; on OCR layers rows are only flagged for review).
- **Prose comparator words and sentences with several requirements.**
- **OCR prose veto.**

Hand-made fixtures: `tests/test_v3_handmade.py`. Holdout splits: `docs/data/spec_v3_2_benchmark_splits_v3.json` (v3.0.0; also has `holdout_formats`). SYNTHETIC results for both versions: `docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md`.

## Extractor 0.3.0 (CA-067, ADR-037)

- Reads only the target's product card ("Card: X" headings), and selects a delivered sub-lot by its whole number.
- Joins sentences wrapped by narrow columns; reads bilingual dot-leader lines, several statements per sentence and converted units.
- Refuses text values on scans that name several products.
- Its value-before-name gap is closed in 0.3.2.

Tests: `tests/test_v3_extract_030.py`. Results: `docs/validation/SPEC_EXTRACTOR_0_3_0_SYNTHETIC.md`.

## LLM fallback, offline part (CA-073)

`llm_fallback/` selects items the rules leave open, builds the request and checks every answer against the document; replies are stored by request key. There is no provider adapter and no call has been made. A value it fills is marked `LLM_FALLBACK` in `reason`. It is not wired into the review flow.

## Extractor 0.5.0 (CA-108, ADR-048)

- Errors found in real backsheet sheets: quoted standard taken for the value, tables without a header on the next page, spread-out Chinese heads, touching names, two directions in one cell, part of a unit read as the unit.
- Results: `docs/validation/SPEC_EXTRACTOR_0_5_0.md`. Tests: `tests/test_v3_extract_050.py`. The limits of 0.4.0 below still hold.

## Extractor 0.13.0 (CA-157, ADR-069)

A document "without commitment" leaves the worth open, a background picture with some fonts not embedded is no scan, and Fe2O3 is not read as Fe. Report: `docs/validation/SPEC_EXTRACTOR_0_13_0.md`.

## Extractor 0.12.0 (CA-141, ADR-060)

- `v3/layouts.py`: `_VERSION` (version mark of a sheet) is no product; `_other_entries` ignores headings without a letter or digit.
- `llm_fallback/fields_checks.py`: `_check_whose_limit` (limit sign in the name of the row), `_by_weight` ("% w/w" torn apart), `_COLOUR_SCALE`.
- `v3/values.py`: new spellings in `ASKED` only, so a person confirms them.
- Results: `docs/validation/SPEC_EXTRACTOR_0_12_0.md`.

## Extractor 0.11.0 (CA-134, ADR-057)

- `v3/layouts.py`: `_names_us` and `_own_other_name` decide whether a code above the data is our own sheet; also used by the rules.
- `llm_fallback/checks.py`: `_other_statement` warns of a second value, `_LOST_POWER` refuses "1013 Ω·cm".
- `v3/values.py`: new spellings in `ASKED` only, so a person confirms them.
- Results: `docs/validation/SPEC_EXTRACTOR_0_11_0.md`.

## Extractor 0.10.0 (CA-132, ADR-056)

- `llm_fallback/spelling.py`: `cell_unit` for a cell that holds only a unit, `without_scale` for "61 HB"; torn powers and `gm` in `_unit_key`.
- `llm_fallback/checks.py`: `_whole_statement` joins limits and tolerances from other cells; `_is_method` separates `D1512` from a product; `_conditions` gives the warning `OTHER_TEST_CONDITION`.
- `v3/layouts.py`: a sentence about a product is not the title of its card (also changes the rules version).
- Results: `docs/validation/SPEC_EXTRACTOR_0_10_0.md`.

## Extractor 0.9.0 (CA-129, ADR-055)

- `llm_fallback/checks.py`: a missing unit always raises `UNIT_NOT_WRITTEN` (text only); `_several_columns` raises `SEVERAL_COLUMNS`; `_titles` joins the first and the nearest title rows.
- `v3/extract.py`: `_label_has_other_unit` leaves a value open if its label names another unit; a remark "for reference only" keeps a typical value.
- Results: `docs/validation/SPEC_EXTRACTOR_0_9_0.md`.

## Extractor 0.8.0 (CA-128, ADR-054)

Only answers of the model are read differently; the rules are unchanged. `v3/values.py` `ASKED` holds units that `parse_value` reads with `asked=True` only. `llm_fallback/checks.py`: `_near_unit` (unit beside the number or in its titles), `_two_units`, `_specified` (specification column before typical column). `spelling.listed_category` recognises types of added materials from `plausibility.listed_categories`. All of them warn with `READ_AS`. Results: `docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA128.md`.

## Extractor 0.7.0 (CA-125, ADR-053)

More units, and three levels for an answer of the model: value with a warning, text as written (`AS_WRITTEN`, no value), refused. `checks.STRONG` and `checks.AS_WRITTEN` hold the codes. Report: `docs/validation/SPEC_UNITS_AND_ANSWER_LEVELS_CA125.md`.

## Extractor 0.6.0 (CA-122, ADR-051)

Repairs after the second blind test on public documents: lost exponents, open and bold tables, text on a background picture, catalogue entries named without a code, and remarks that cover the whole document. Results and limits: `docs/validation/SPEC_EXTRACTOR_0_6_0.md`. Tests: `tests/test_v3_extract_060.py`, `tests/test_v3_reader_pdf.py`.

## Extractor 0.4.0 (CA-075, ADR-039)

- A value counts only if everything in and beside its row is understood (`v3/explained.py`, `v3/vocabulary.py`); otherwise the item is `NEEDS_REVIEW` with `UNEXPLAINED: ...`. Adding a word to the vocabulary weakens this check: only add words that can never mark a value as void, requested or belonging to something else.
- A passing mean with one specimen outside the limit goes to a person.
- **Frozen.** Holdout 10: 0 wrong decisions, but only 5.4 % of the items on unseen layouts were decided: `docs/validation/SPEC_EXTRACTOR_0_4_0_SYNTHETIC.md`. Rules change only for an error in a real document or a new Owner-approved scope.

## Extractor 0.3.5 (CA-072)

- Negated comparisons keep their direction; unclear ones go to a person. No "first row" default in tables with the item as a column.
- **Did not pass holdout 9** (9 false PASS, 66 wrong bases on new layouts): `docs/validation/SPEC_EXTRACTOR_0_3_5_HOLDOUT9_SYNTHETIC.md`.

## Extractor 0.3.4 (CA-071)

- When a row, column head or sentence does not say which value counts, the item goes to a person; there is no "first column" default.
- Reads limit types and units from column heads, and tables with one row per grade. Results and limits: `docs/validation/SPEC_EXTRACTOR_0_3_4_SYNTHETIC.md`.

## Extractor 0.3.3 (CA-069)

- On a certificate only a measured result counts; a limit, or two values that cannot be told apart, goes to a person.
- Reads "a) Acceptance value:" sub-items and tables with two items per row.
- The benchmark reports `wrong_basis`: decisions made on a wrongly read value. Results: `docs/validation/SPEC_EXTRACTOR_0_3_3_SYNTHETIC.md` (existing documents only).

## Extractor 0.3.2 (CA-068, ADR-038)

- Reads "(n) Name" / "Requirement: value" / "Condition: ..." on separate lines, sentences with the value first, and "value - name" bullets.
- Takes nothing when the owner is unclear: an unclaimed value before the name, another name in between, two names with two values, a negation or a promise by someone else.
- Does not read lettered sub-items; reads two-pair table rows and result lines only partly.

Tests: `tests/test_v3_extract_031.py`. Results: `docs/validation/SPEC_EXTRACTOR_0_3_2_SYNTHETIC.md`. Development scoring: `scripts/score_spec_dev.py`.

Repeated benchmark runs can keep parsed documents with `MSA_SPEC_READ_CACHE=<local dir>` (`v3/read_cache.py`); leave it unset for a once-only holdout.

## SPEC v3 retrieval evaluation (`retrieval/spec_v3_eval.py`, CA-063)

`msa-spec v3-retrieval` scores row, section and window chunks with BM25, dense and RRF hybrid retrieval against the v3.2 truth locations, within the same document. `--embedder precomputed --vectors <dir>` reads vectors computed from a `v3-retrieval-export` directory; `--embedder hashing` is a test stub, and only its BM25 rows are meaningful. SYNTHETIC results and limits: `docs/validation/SPEC_RETRIEVAL_V3_SYNTHETIC.md`.

## Specification library search (`retrieval/spec_library.py`, CA-101)

`msa-spec library-eval` scores part lookup, description search and clause search on the synthetic library with BM25, BGE-M3 and their fusion. Vectors: local (`--embedder bge-m3 --cache`) or from Kaggle (`--export-texts`, then `--embedder precomputed --vectors`). `final` is refused without `--unlock-final`. Results: `docs/validation/SPEC_LIBRARY_RETRIEVAL_SYNTHETIC.md`.

## Extraction to rule engine (`assessment/`, CA-065, ADR-034 step 6)

- `requirements.py`: CTQ register -> DRAFT `SpecRequirement` per family variant. Only the approval workflow makes them usable; CTQs with a unit outside the contract stay visible as NEEDS_REVIEW.
- `bridge.py`: `assess(...)` turns extracted supplier values into `SpecMeasurement` with page / cell, section and quote, runs `rules.evaluate` and returns one finding per CTQ. Anything not clearly `STATED` is withheld and can never PASS. Buyer documents are refused as evidence.
- `plausibility.py`, `plausible_ranges.json` (assumptions): implausible values, values read from a test condition, values from another product's section, unrecognised categories -> human review.
- `benchmark.py` (`msa-spec v3-assess`): end-to-end score against an independent oracle; exit code 1 on any false PASS. Results: `docs/validation/SPEC_ASSESSMENT_STEP6_SYNTHETIC.md`.
- `products.py`: hides table columns of a sibling product before extraction (0.2.1).
- `review.py`: human review rules over an append-only event list (CA-066). `view.py`: finding data and page highlights shared by the API and the export.
- `review_export.py` (`msa-spec v3-review-export`): data for the local page `apps/frontend/spec-review`.

## A8 gates covered here (SYNTHETIC test cases)

| Gate | Result |
|---|---|
| Unit and boundary tests = 100% | 170 / 170 pass: inclusive/exclusive bounds, tolerance edges, unit-converted edges, temperature offset, censored values |
| Missing critical data falsely marked Pass = 0 | 0 in 2,000 randomised cases (seed 20261215) plus targeted tests |
| Mutation check | 4 injected defects (exclusive bound, trusting LLM values, missing value, skipped unit conversion), all caught |

Retrieval, extraction and citation gates need the gated benchmark (P3-WP4 / P4-WP2–4).

## Commands

```bash
cd modules/spec_compliance
uv sync
uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
```

## Boundaries and limitations

- **Persistence:** the workflow is deterministic logic with in-memory state. Storage, authentication and roles belong to the backend (D3, not authorized yet).
- **Not done here:** retrieval and embeddings (gated: V9 / BGE-M3), and LLM extraction (gated: V8).
- **Locale assumption:** English-convention numbers (see `values.py`).
- **Categorical values:** compared case- and width-insensitively. IP ratings are matched exactly, not ordered (IP68 does not automatically satisfy IP67).

### Second design of the AI version (CA-138, ADR-058)

`llm_fallback/combined.py` `run_combined` sends every item with a value and compares the answer with the rules; `fields_request.py` holds prompt 4.0.0 (first the document's statements about its values, ADR-066; a unit from the list in `unit_choices.py`, ADR-067) and the answer in separate fields; `fields_checks.py` tests it. Outcomes besides those of the first design: `AGREED`, `TWO_VALUES` (both readings in `CombinedResult.both`), `RULES_ONLY`, `CHECKED`. It is not the default: `run_fallback` is unchanged and is what the website uses. Results: `docs/validation/SPEC_AI_FIELDS_DESIGN_CA138.md`.

`dry_run_combined` gives the free estimate. A value that both read alike but judge differently (promise or not) counts as a difference (`same_worth`, ADR-061). The website does not show the levels below.

Warnings of this design have two levels (ADR-059): `fields_checks.NOTES` are light notes, all other codes are alarms. `WARNED` means at least one alarm. `Extraction.doubts` holds all doubts of the rules and is not part of `as_dict()`. Results: `docs/validation/SPEC_WARNING_LEVELS_CA139.md`.
