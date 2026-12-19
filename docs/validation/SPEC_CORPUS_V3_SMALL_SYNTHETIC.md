# SPEC corpus v3 — `small` preset validation (SYNTHETIC)

- **Task:** CA-054 (Phase B of `docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md` §6; Owner answers 1a–4a, 2026-12-19).
- **Dataset type:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. Not expert-reviewed. Says nothing about real-world extraction accuracy.
- **Run configuration:** `msa-synthetic corpus-v3 --seed 1 --preset small`, corpus 3.0.0, CTQ register 3.0.0, `msa-synthetic-data` 0.2.0. Local output `data/synthetic/spec-corpus-v3-small-3.0.0/` (git-ignored; regenerate with the command).

## 1. What this report validates

The corpus generator, not an extractor. Phase D will add the CTQ-targeted extraction baseline and its scores. Checks here establish that the documents are well formed, that every fact in truth is really present where truth says, that the presets are reproducible and that the intended variety is there.

## 2. Corpus shape

| Measure | `small` (seed 1) |
|---|---|
| Documents | 135 = 5 families × 9 genres × 3 instances; every family × genre gets one clean, one realistic and one hard document |
| Formats | PDF 125, XLSX 10 (COA / certificate and IQC standards) |
| Languages | English 86; Simplified Chinese + English 15 (supplier); Traditional Chinese + English 34 (Taiwan buyer, ROC dates) |
| PDF pages | 1–30, total 609 |
| CTQ facts | 1,539 (one per applicable CTQ per document) |
| Fact status | STATED 946, NOT_STATED 557, DELEGATED 26, CONFLICT 7, PLACEHOLDER 3 |
| Authority of stated facts | GUARANTEED 438, REQUIREMENT 255, REFERENCE 141, MEASURED 89, TYPICAL 13, OPTION_SELECTED 9, AMENDED_REQUIREMENT 8 |
| Distinct nuisance tags | 41 |
| Mean nuisance tags per document | clean 1.8, realistic 3.2, hard 4.7 |

Pages per genre (PDF): purchase specification 9–30 (mean 19.3); catalogue 6–14 (9.7); standard-like reference 3–5; IQC standard 2–3; quality specification 2–3; datasheet, drawing, amendment and COA 1.

## 3. Checks and results

| Check | Method | Result |
|---|---|---|
| Locator truth | `scripts/verify_spec_corpus_v3_locators.py`: every non-NOT_STATED, non-PLACEHOLDER fact's value tokens must be in the pdfplumber text of its listed pages or in its listed XLSX cells | **1,034 checks, 0 missing** |
| Structural validation | `validate_doc` (fail closed): page range, at least one stated CTQ, page/cell locator per stated fact, authority, delegation target, two values per conflict | 135/135 valid |
| One fact per applicable CTQ | test against the register and each document's target variant | pass |
| Amendments | every AMENDED_REQUIREMENT fact equals the world amendment (value and effective date) | 8/8 |
| Delegation | every purchase-spec delegation points to a drawing number present in the corpus | pass |
| Reproducibility | same seed → identical sha256 for every file; another seed → different; existing directory refused | pass |
| Supplier non-conformance | share of supplier guarantees that miss the base buyer requirement (world truth) | between 0 and 25 % (tested) |
| `standard` smoke run | 585 documents, 1–46 PDF pages (3,475 pages), 6,624 facts; locator check | 4,433 checks, 0 missing |

## 4. Realism coverage against the Public Document Benchmark

The ledger (`docs/data/public_spec_document_ledger.json`, 22 public PDFs, PUBLIC_PROXY, agent-annotated) lists the features seen in real documents. Coverage by the digital `small` corpus:

| Real-document feature (ledger tag) | v3 nuisance | Covered |
|---|---|---|
| per_page_header_footer, commercial_preamble | HEADER_FOOTER, COMMERCIAL_PREAMBLE | yes |
| rotated_drawing_text (extracts reversed) | ROTATED_TEXT | yes; reproduces reversed extraction ("0.1±2832" for 2382±1.0) |
| chart_ticks_in_table | CHART_NEAR_TABLE | yes (1 document in `small`) |
| bilingual_interleaved | BILINGUAL | yes |
| checkbox_option_levels, tiered_limits_by_level | CHECKBOX_OPTION | yes |
| standard_delegation, deferred_values | DELEGATED_VALUE | yes |
| bidder_fill_in, template_placeholders | BIDDER_FILL_IN, PLACEHOLDER | yes |
| internal_tolerance_conflict, marketing vs table | CONTRADICTION | yes |
| typical_disclaimer | TYPICAL_DISCLAIMER, TYPICAL_ONLY | yes |
| decimal_comma, full_width_symbols, typos | DECIMAL_COMMA, FULL_WIDTH, TYPO_LABEL, TYPO_TEXT | yes |
| roc_dates, effective_date_conditions | ROC_DATE, AMENDMENT_OVERRIDE | yes |
| amendment_patch_by_clause | AMENDMENT_OVERRIDE ("delete and substitute") | yes |
| two_column_prose | TWO_COLUMN | yes (1 document in `small`) |
| ordering_code | ORDERING_CODE | yes |
| type_class_matrix, purchaser_options | CLASS_MATRIX, PURCHASER_OPTION | yes |
| area_scaled_defect_table | AREA_SCALED_TABLE | yes |
| near_empty_pages | NEAR_EMPTY_PAGE | yes |
| no_text_layer, ocr_text_layer_errors, image_only_drawing_pages | — | **no** (Phase C, gated) |
| split_subscripts, multi-language beyond zh/en | — | no |

## 5. `standard` preset smoke run

`standard` is defined but, per decision 2a, is not the validated deliverable of this unit. A smoke build (seed 1) produced 585 documents, 1–46 PDF pages and 6,624 facts without validation errors. Locator check: **4,433 checks, 0 missing**.

## 6. Limitations

- All values, limits and nuisance frequencies are design assumptions. Nuisance shares are not measured real-world frequencies.
- Digital text layer only. One real document of 22 has no text layer and three have pages without text; v3 does not yet model that (Phase C).
- The locator check confirms presence of value tokens, not that a reader could bind them to the right CTQ; that is the Phase D extraction benchmark.
- Several nuisances are rare in `small` (chart beside table 1, two-column prose 1, ordering code 2). `standard` raises the counts; per-nuisance diagnostics need it.
- Truth comes from the world model, so it does not share the evaluator's rules (the CA-051 limitation), but the genre builders and the truth writer are the same code; the independent locator check guards that link.
