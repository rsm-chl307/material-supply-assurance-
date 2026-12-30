# Stage 27 — SPEC MVP (ADR-034)

## 1. Status and scope

- **Plan:** P3 Spec Compliance; Owner request "做1 2 3, 授權新增" (2026-12-21; python-docx authorized) and the SPEC MVP definition approved the same day (ADR-034, `PROJECT_SCOPE.md` §5.4).
- **Done:** CA-061, MVP steps 1–2: Word / CSV format twins of corpus v3.2, DOCX and CSV readers, material family detection with a confirmation state machine. CA-062, MVP step 3: extractor 0.2.0 (multi-lot guard, annex, product cards / grids, prose), a new holdout with new seeds, splits v3.0.0, and both extractor versions scored once on it.
- **Done:** CA-063 / CA-064, MVP step 4, retrieval evaluation (chunking A / B / C × BM25 / BGE-M3 / RRF hybrid × 2 query styles; no LLM; all 54 scores recorded).
- **Done:** CA-065, MVP step 6 (ADR-035): extraction wired to the rule engine, plausibility check, `EvidenceRef.section`; plus a local design of the page (part of step 9, not connected to anything).
- **Done:** CA-066, MVP steps 7–8 as a local version (ADR-036): review rules, file-backed API and connected page; units month and %/degC.
- **Done:** CA-067, extractor 0.3.0 (ADR-037) and a read-only inventory of the website (`docs/planning/WEBSITE_INTEGRATION_INVENTORY.md`).
- **Done:** CA-068, extractor 0.3.1 / 0.3.2 (ADR-038), one-command development scoring, and an evaluation of the LLM fallback (`docs/planning/SPEC_LLM_FALLBACK_EVALUATION.md`, proposal only).
- **Done:** CA-069 to CA-076, extractors 0.3.3 to 0.4.0. **0.4.0 was the last planned rule version (ADR-039).** CA-108: 0.5.0 corrects errors found in real documents (ADR-048).
- **Next in this stage:** Owner chooses between the LLM pilot, the website and a real-document trial (`HANDOFF.md` §5). Steps 5 and 9–13 are gated (ADR-034).
- Builds on stage 26 (corpus v3, Phase D baseline). Everything is SYNTHETIC.

## 2. What was built

| Component | Files | Purpose |
|---|---|---|
| Format twins | `packages/synthetic-data/src/synthetic_data/spec_v3/formats.py`; CLI `msa-synthetic corpus-v3-formats --source --out` | DOCX and CSV versions of an existing corpus with recomputed truth |
| Locators | `spec_v3/anchors.py` (references use cells for non-PDF) | DOCX `P12` / `T3.R5`, CSV `R7` |
| Verifier | `scripts/verify_spec_corpus_v3_locators.py` | reads DOCX (python-docx) and CSV (truth `encoding`) |
| Readers | `modules/spec_compliance/src/spec_compliance/v3/reader.py` `read_docx`, `read_csv` | Word heading styles / tables; CSV UTF-8, UTF-8 BOM, cp950 |
| Material detection | `spec_compliance/v3/material.py`; CLI `msa-spec v3-material` | ranked families, multi-material, confidence, reason; `MaterialSelection` audit trail |
| Tests | `packages/synthetic-data/tests/test_spec_v3_formats.py` (8), `modules/spec_compliance/tests/test_v3_formats_material.py` (11) | |
| Extractor 0.2.0 (CA-062) | `spec_compliance/v3/lots.py`, `v3/layouts.py`; changes in `extract.py`, `values.py`, `reader.py` | multi-lot guard (`Query.lot`, delivered-lot markers), annex resolution, product cards / grids, prose comparators, OCR prose veto |
| Hand-made fixtures | `modules/spec_compliance/tests/test_v3_handmade.py` (12) | layouts written for the tests; development never opened holdout documents |
| Splits v3.0.0 | `spec_v3/splits.py` (`--holdout-formats`), `docs/data/spec_v3_2_benchmark_splits_v3.json` | new holdout seeds 4001 / 5001; sets regression 39, fixed holdout 159, challenge 30, OCR 114, formats 190 |
| Retrieval evaluation (CA-063) | `spec_compliance/retrieval/spec_v3_eval.py`; CLI `msa-spec v3-retrieval`, `v3-retrieval-export`; `scripts/kaggle_bge_m3_embed.py`; `tests/test_v3_retrieval_eval.py` | 3 chunkings × 3 retrievers × 2 query styles against v3.2 truth locations; embeddings can be computed elsewhere |
| Assessment (CA-065) | `spec_compliance/assessment/`; CLI `msa-spec v3-assess`; `tests/test_assessment.py` | register -> draft requirements, extraction -> measurement -> rule engine, misread checks, end-to-end benchmark |
| Contract 0.6.0 (CA-065) | `packages/domain-contracts` `EvidenceRef.section`; replay artifact rebuilt (only version and hash fields changed) | cite the heading path |
| Local page (CA-065) | `apps/frontend/spec-review/`; CLI `msa-spec v3-review-export`; `tests/test_review_export.py` | material confirmation, results, highlighted source, review form |
| Units (CA-066) | `packages/domain-contracts` 0.7.0; `spec_compliance/units.py`; replay artifact rebuilt | month and %/degC |
| Review rules (CA-066) | `spec_compliance/assessment/review.py`, `view.py`, `products.py`; `tests/test_review.py` | state from events, allowed actions, corrections, sign-off; sibling column guard |
| Local API (CA-066) | `apps/backend/src/msa_backend/spec_cases.py`, `routers/spec_cases.py`; `tests/test_spec_cases.py` | upload, material, review, sign-off, page images |
| Connected page (CA-066) | `apps/frontend/spec-review/api.js`; `scripts/run_spec_review.sh` | works against the API; `file://` stays a read-only demo |
| Extractor 0.3.0 (CA-067) | `v3/extract.py`, `layouts.py`, `lots.py`, `values.py`, `reader.py`; `tests/test_v3_extract_030.py` | product cards, delivered sub-lots, wrapped prose, bilingual labels, converted units; scans naming several products are refused |
| Read cache (CA-067) | `v3/read_cache.py` | optional, benchmarks only (`MSA_SPEC_READ_CACHE`) |
| Layouts 2 (CA-067) | `spec_v3/layouts_holdout2.py`; CLI `--split holdout2` | four new families, kept apart so that earlier corpora keep their bytes |
| Extractor 0.3.1 / 0.3.2 (CA-068) | `v3/extract.py` (`_stacked`, `_crosses`, `_VALUE_FIRST`, `_VALUE_BEFORE`, `_NOT_A_PROMISE`); `tests/test_v3_extract_031.py` | names and requirements on separate lines, values before names, guards for unclear owners |
| Development scorer (CA-068) | `scripts/score_spec_dev.py` | 17 corpora in seconds, comparison with a saved baseline |
| Extractor 0.3.3 (CA-069) | `v3/extract.py` (`_result_part`, `_result_columns`, `_repeated_columns`, `_SUB_ITEM`); `tests/test_v3_extract_033.py` | a limit is never a result; sub-items; two items per table row |
| Wrong-basis metric (CA-069) | `assessment/benchmark.py`, `scripts/score_spec_dev.py` | counts decisions made on a wrongly read value even when the outcome is right |
| Extractor 0.4.0 (CA-075) | `v3/explained.py`, `v3/vocabulary.py`, `v3/names.py`; `tests/test_v3_extract_040.py` | a value counts only if everything around it is understood |
| Extractor 0.5.0 (CA-108) | `v3/extract.py` (`_tidy_header`, `_directions`, `_only_standard`), `v3/values.py`, `v3/register.py`; `tests/test_v3_extract_050.py` | layouts and units of real sheets; `docs/validation/SPEC_EXTRACTOR_0_5_0.md` |
| Readability (CA-159, no change of output) | `v3/extract.py`, `v2/evaluate.py`; also `apps/backend/src/msa_backend/spec_ai.py` | `extract()` runs in six commented steps and its state is declared at the top of the class; table rows and sentences are read by two separate linear methods. Checked by running the old and the new code on 655 known documents and the stored AI replies: 0 of 5,711 compared fields differ. Repeat such a comparison for any later refactoring |
| Specimen rule (CA-075) | `Extraction.singles`, `assessment/bridge.py` | a passing mean with one failing specimen goes to a person |
| Layouts 6 (CA-076) | `spec_v3/layouts_holdout6.py`; CLI `--split holdout6` | eight further families, six with a competing number |
| Layouts 5 (CA-074) | `spec_v3/layouts_holdout5.py`; CLI `--split holdout5` | eight further families, seven with a competing number |
| Layouts 4 (CA-070) | `spec_v3/layouts_holdout4.py`; CLI `--split holdout4` | six further families, non-conforming certificates |
| Layouts 3 (CA-068) | `spec_v3/layouts_holdout3.py`; CLI `--split holdout3` | four further families |

Dependency: `python-docx>=1.1,<2` (MIT; brings lxml) in both components.

## 3. Methods and design decisions

- **Twins, not a new corpus.** The same IR rendered in another format makes format effects measurable against identical truth. Each source document is rebuilt from the manifest seed and must match its source SHA-256 first; the build renders every document in build order because rendering is not stateless across documents. A failed build removes its output directory.
- **Eligibility.** DOCX: every PDF except drawing sheets (a drawing is not a Word document). CSV: COA, datasheet, catalogue and IQC genres plus every XLSX (genres that plausibly travel as spreadsheet exports).
- **CSV encodings by tier.** Hard → cp950 (Big5, as Taiwanese Excel exports) when encodable, realistic → UTF-8 BOM, clean → UTF-8. The reader tries UTF-8 (BOM-aware) first, then cp950; cp950 accepts most byte strings, so the order matters.
- **openpyxl pinned to its standard-library writer.** python-docx installs lxml, and openpyxl switches its XML writer to lxml whenever lxml is importable, which changed XLSX bytes (5 documents failed the rebuild check). `synthetic_data/__init__.py` sets `OPENPYXL_LXML=False` by default, so every existing XLSX stays byte-identical.
- **CSV structure has no styling.** Single-cell records are text; numbering patterns or short capitalised lines are headings. Multi-cell records are table rows; the first row of a block is a header unless a cell looks like a value (digits or comparators, but not a product code such as `SG-111AR`).
- **Detection is explainable, not learned.** Score per family = distinct CTQs found through register aliases; an alias shared by n families counts 1/n and a short alias half. The family name in the title area or a heading adds 3, a distinctive word of it ("glass", "frame") adds 2. A second family with ≥ 30 % of the top score and a CTQ score ≥ 2.5 makes the document multi-material. The result lists matched CTQs so the user interface can say why.
- **0.2.0: refuse instead of guessing on multi-lot certificates.** A wrong value is worse than a refusal: it can let a non-conforming lot pass. Results are evidence only for a known delivered lot (the buyer's lot number or a marker in the document). The web upload flow can ask for the lot number from the delivery note.
- **0.2.0: rules from hand-made fixtures, not from holdout templates.** The holdout must stay unseen, so the annex, card / grid and prose rules were written against fixtures modelled on generic document forms. The extractor was frozen and committed (`6fed82a`, source hash in the validation report) before the new holdout was generated.
- **0.2.0 on OCR layers.** Cell splits follow word gaps, so product rows are flagged, not narrowed. A prose sentence cannot replace an unreadable table value.
- **Comparison on the same sets.** 0.1.0 (`6e5967c`) and 0.2.0 were both scored on splits v3.0.0 and on every dev set; all 24 runs are kept in `docs/validation/SPEC_EXTRACTOR_0_2_0_RESULTS.json` for later citation.
- **Step 6: withhold, do not guess.** The bridge sits outside `v3/`, so extractor 0.2.0 stays frozen. It passes a value on only if it is `STATED`, plausible, from the target product and re-read by the rule engine exactly as extracted. The rest becomes NEEDS_REVIEW or UNKNOWN with its reason.
- **Step 6: guarantee and measurement differ.** A measured value must lie inside the limits; a guaranteed range must lie inside them completely. Partial overlap is reviewed, not failed.
- **Step 6: independent oracle.** Expected outcomes come from separate comparison code, so the engine does not grade itself.
- **Steps 7–8: a reviewer never sets an outcome.** They confirm a reading, correct a value, judge a statement or ask the supplier; the rule engine decides again. Confirming or asking cannot create a PASS.
- **Steps 7–8: events, not a status field.** The state is folded from `events.jsonl`, so history is never overwritten. Each line holds the hash of the previous one. `expected_seq` stops a stale page from overwriting newer work.
- **Steps 7–8: local only.** Off unless configured; loopback client, host and origin checks; names are self-declared; sign-off is recorded as `LOCAL_REVIEW_NOT_A_QA_VERDICT`. The authoritative path stays `spec_authority.py`.
- **Page in plain HTML / CSS / JS.** It opens from a file for design review; the website uses React and MUI, so a port is expected. It shows real pipeline output, and all text is inserted as text, never as HTML.
- **Retrieval is scored within one document, with a reading budget.** After upload the document is known, so the question is which passage to read. hit@k favours large chunks; hit within 512 / 1,024 / 2,048 tokens compares chunk sizes fairly.
- **Embeddings computed elsewhere, checked here.** BGE-M3 on the CPU host stalled on 60k texts, so SYNTHETIC texts are exported, embedded on a free GPU with the same pinned revision, and accepted only if text hash, shape and norms match.
- **Confirmation is a rule, not a UI.** `MaterialSelection` enforces named actors, time-zone-aware ordered events and registered families; persistence and authentication belong to the backend (MVP steps 7, 8, 10).

- **Explain or hand over (0.4.0).** Up to 0.3.5 every blind round found a new way to mark a value as not valid, so listing the dangerous words could not end. 0.4.0 turns this around: the words that are known to be harmless are listed, anything else goes to a person. The price is more manual work on unknown layouts.
- **Whitelist in the row, blocklist around it.** Section titles and neighbouring lines contain free text; a whitelist there would send nearly everything to a person. They are checked for status words, notes about "the values" and limits without an item. This is the weaker part of the check.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run msa-synthetic corpus-v3-formats --source ../../data/synthetic/spec-corpus-v3-small-3.2.0 \
  --out ../../data/synthetic/spec-corpus-v3-small-formats-3.2.0
uv run msa-synthetic corpus-v3-formats --source ../../data/synthetic/spec-corpus-v3-small-holdout-3.2.0 \
  --out ../../data/synthetic/spec-corpus-v3-small-holdout-formats-3.2.0
cd ../../modules/spec_compliance
.venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py ../../data/synthetic/spec-corpus-v3-small-formats-3.2.0
uv run msa-spec v3-benchmark --corpus ../../data/synthetic/spec-corpus-v3-small-formats-3.2.0 --report /tmp/f.md
uv run msa-spec v3-material --corpus ../../data/synthetic/spec-corpus-v3-small-formats-3.2.0
# scan corpora carry no register: --register ../../data/synthetic/spec-corpus-v3-small-holdout-3.2.0/truth/ctq_register.json
```

Builds are deterministic: the same source gives the same file hashes (tested).

Extractor 0.2.0 and splits v3.0.0 (CA-062): the commands that generate the new holdout corpora, build the scan twins, write the splits and score them are in `docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md` §5. Hand-made fixtures: `uv run pytest -q tests/test_v3_handmade.py`.

Local review page (CA-066): `scripts/run_spec_review.sh`, then open `http://localhost:8765/spec-review/`. Uploads and reviews are stored in git-ignored `data/processed/spec-review/`.

## 5. Results and evidence

SYNTHETIC; details in `docs/validation/SPEC_V3_FORMATS_MATERIAL_SYNTHETIC.md`.

- Twins: 190 per small corpus (130 DOCX, 60 CSV); locator verification 0 missing, all chains resolved.
- Extraction (dev twins): DOCX value accuracy 99.4 %, CSV 96.8 %, precision 99.6 %. Holdout twins not scored for extraction yet.
- Material detection: every digital document exact on dev and on every holdout set (scored once after freezing); OCR text layer 50 of 60 holdout exact; image-only documents always ask the user.
- Extractor 0.2.0 against 0.1.0 on the new holdout (`docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md`):

| Set | Wrong values 0.1.0 → 0.2.0 | Other effects |
|---|---|---|
| Small holdout | 33 → 4 | value precision 97.2 % → 99.6 % |
| Standard part | 4 → 0 | |
| Challenge | 5 → 2 | |
| Format twins | 67 → 2 | DOCX / CSV DS-PROSE value 36.1 % → 92.8 % |
| OCR text layer | 30 → 28 | |

  - COA-MULTILOT is now always refused (value 48.3 % → 0 %): the holdout marks the delivered lot in a form the rules do not recognise.
  - BOM-ANNEX and CAT-CARDS are unchanged; unseen-layout value accuracy on PDF is 71.3 % → 67.8 %.
  - Seen layouts and every dev set are equal or better.
- Retrieval (CA-063 / CA-064; `docs/validation/SPEC_RETRIEVAL_V3_SYNTHETIC.md`):
  - Stated values: section chunks + BM25 reach the right passage within 1,024 tokens for 99.2 % (`small`) and 98.5 % (`standard`).
  - Delegated requirements: at most 58 % within 1,024 tokens for any combination; the clause often does not name the CTQ.
  - Overall recall@5 passes the 85 % critical gate only for window chunks + BM25 + alias queries (87.6 % / 88.1 %).

- Step 6 (CA-065; `docs/validation/SPEC_ASSESSMENT_STEP6_SYNTHETIC.md`):
  - Holdout 1 found 12 false PASS from neighbouring product cards; assessment 0.1.1 withholds them.
  - Holdout 2 (new seeds): 0 false PASS and 4 false FAIL in 5,262 checks; 72.1 % of decidable checks decided. Dev: 1 false PASS (known extractor gap), 95.4 % decided.
- Steps 7–8 (CA-066; `docs/validation/SPEC_REVIEW_STEP7_8_SYNTHETIC.md`): holdout 3 found 7 false PASS from a sibling product column, fixed in 0.2.1; holdout 4 (new seeds) has 0 false PASS and 0 false FAIL in 6,346 checks, 77.3 % of decidable checks decided.
- Extractor 0.3.0 (CA-067; `docs/validation/SPEC_EXTRACTOR_0_3_0_SYNTHETIC.md`): decided correctly 2738 / 3901 (70.2 %) → 3114 / 3901 (79.8 %) on holdout 5. Earlier layouts 100 %; of four new layouts two are complete, DS-NARRATIVE and QS-STACKED mostly go to a person. 2 false PASS as scored (answer-key error), 2 false FAIL (real).
- Extractor 0.3.2 (CA-068; `docs/validation/SPEC_EXTRACTOR_0_3_2_SYNTHETIC.md`): holdout 6 (new layouts) showed 8 false PASS and 18 false FAIL for 0.3.1, all in value-first bullets. After the general guard, holdout 7 (same layouts, new seeds) has 0 / 0 and 3032 / 4011 (75.6 %) decided correctly.

- **Extractor 0.4.0 (CA-075 / CA-076; `docs/validation/SPEC_EXTRACTOR_0_4_0_SYNTHETIC.md`):** holdout 10 has 0 false PASS, 0 false FAIL and 0 wrong bases. Decided correctly: layout generations 1 to 4 1328 / 1399, generation 5 53 / 266, new layouts 118 / 2183.

## 6. Limitations and open items

- 0.4.0 decides almost nothing on unknown layouts; zero errors there mean abstention, not reading ability. No real document has been read.

- Not read by 0.3.2: lettered sub-items (QS-SUBITEMS); partly read: two pairs per table row (CAT-TWOUP) and results as text lines (COA-LINES). Scans stay at about 10 %.
- **0.3.5 did not pass holdout 9 (CA-074; `docs/validation/SPEC_EXTRACTOR_0_3_5_HOLDOUT9_SYNTHETIC.md`):** 9 false PASS and 66 wrong bases, mostly a withdrawn value whose replacement stands in the next row without a name. Earlier layouts with new values: 1768 / 1821, no wrong decision.
- Extractor 0.3.4 (CA-071) removed the "first column" default and 0.3.5 (CA-072) the "first row" default and reversed negations.
- LLM fallback, offline part (CA-073, by a subagent): selection, request, checks and reply store with a fake provider; no adapter, no call, not wired into the review. `checks.py` imports private helpers of the extractor: rerun `tests/test_llm_fallback.py` after every extractor change.
- **0.3.3 did not pass holdout 8 (CA-070; `docs/validation/SPEC_EXTRACTOR_0_3_3_HOLDOUT8_SYNTHETIC.md`):** 15 false PASS and 323 wrong bases, because it takes the first of two limit columns. Earlier layouts with new values: 1780 / 1781.
- Extractor 0.3.3 (CA-069; `docs/validation/SPEC_EXTRACTOR_0_3_3_SYNTHETIC.md`) fixes the next item and reads the three layouts on existing documents. That report covers known layouts only.
- **Safety gap in 0.3.2 (fixed in 0.3.3 on known documents):** in a certificate line "found X, specified Y" the limit Y is read as the result. It can cause a false PASS; the 0 false PASS on holdout 7 does not cover it.
- The 0.3.2 guard is proved on new values, not yet on new layouts.
- The local review has no authentication, no deletion or retention rule and no supplier message; asking the supplier is only recorded.

- Retrieval is evaluated but not wired into the extractor, which reads the whole document. English queries only; dev corpora only; 130 twin facts could not be labelled.

- python-docx output is simpler than real Word files (no text boxes, tracked changes, floating tables).
- CSV heuristics were tuned on dev; section-path accuracy on CSV is 93 %.
- OCR text: multi-material BOMs often miss a family; the user confirms or overrides.
- Extractor 0.2.0: the generic annex and card rules did not transfer to the BOM-ANNEX and CAT-CARDS templates. The holdout's unseen family names and aggregate 0.1.0 weaknesses were known before development, so "unseen" is not fully blind. `Query.lot` is not exercised by the benchmark (no delivered-lot field in the truth).

## 7. Handover notes

- `v3/vocabulary.py` is a safety list. Do not add a word to win coverage without checking what else it can mean (`requested`, `typical`, `average`, `former` are left out on purpose).
- Holdout seeds 8201, 8202, 8301, 8302, 8401 and 8402 and the `holdout4` to `holdout6` layouts are used.

- Holdout seeds 6001–6302, 7001–7302, 8001–8002 and 8101–8104, and the `holdout2` and `holdout3` layouts, are used.
- Corpora alone miss traps: before freezing a rule, attack it with hand-written sentences (other separators, negation, two names). That found more leaks than the 2,354 documents. Score a change on new seeds.
- `assess(...)` needs `target_product` for the product-section check; the upload flow must ask for it.
- Findings keep their own reasons (for example `OTHER_PRODUCT_SECTION`); they are not in the shared `ReasonCode`. Decide on that when the API contract is defined.

- Do not remove `OPENPYXL_LXML=False` from `synthetic_data/__init__.py`: XLSX bytes, and every pinned SHA, depend on it.
- A twin's truth is recomputed by `annotate`; never copy pages or cells from the source.
- Twin doc ids end in `-DOCX` / `-CSV` and carry `twin_of` and `source_sha256`.
- `MaterialSelection` must stay the only way to obtain families for extraction once the backend wires uploads.
- Splits v3.0.0 holdout has now been used once (0.1.0 and 0.2.0). A new extractor version needs a new splits version with new seeds or new layouts. Keep scoring the previous version on the same sets for a fair comparison.
- To develop a rule for a holdout family, look at its generator template only after the Owner agrees that the family becomes a dev (seen) layout; a later holdout then needs new families.
- Retrieval vectors, run JSON files and `build_report.py` are git-ignored; see the validation report §5. Exported texts stay valid only while chunking and query text are unchanged.
- `check_all.sh` removes the optional embedding extra; `--embedder precomputed` does not need it.

**Update 2026-12-25 (CA-115).** On 24 public supplier documents the rules version (0.5.0) decided 2 of 102 items, both right. Results on synthetic documents do not carry over to real ones. See `docs/validation/SPEC_PUBLIC_DOCUMENTS_BLIND_CA115.md`.

## 8. Commits

- CA-061: `6e5967c`.
- CA-062: `6fed82a` (frozen extractor 0.2.0), then the completion commit with splits v3.0.0, results and docs (`5111057`).
- CA-065: `cb285cd` (step 6, assessment 0.1.0), `b787a51` (0.1.1), then the completion commit with results, page and docs.
- CA-066: `a9a833f` (units), `9e08cf0` (review rules, 0.2.1), `1e63e29` (API and page), then the documentation commit.
- CA-067: `dac94b2` (inventory), `13ed7f8` (frozen extractor 0.3.0), `f01e86a` (new layouts), `76fc291` (answer-key fix), then the documentation commit.
- CA-068: `c7bac11` (frozen 0.3.1, scorer), `cc8ef67` (new layouts), `cef9fd0` (frozen 0.3.2), then the documentation commit.
- CA-069: one commit with extractor 0.3.3, the metric and the documents.
- CA-071: `de3f83b` (0.3.4), `988d535` (report). CA-072: `78f8155` (0.3.5). CA-073: `f5a70e8` (LLM fallback). CA-074: `5d1eccb` (layouts), then the holdout 9 report.
- CA-075: `37df2fc` (frozen 0.4.0). CA-076: `7de61ed` (layouts), then the holdout 10 report.
- CA-108: extractor 0.5.0 (check `git log`).
- CA-070: `dc191c9` (layouts by a blind author), then the holdout 8 report.
- CA-063: `9a0249e` (tooling), `bf700f5` (partial results). CA-064: completion commit (check `git log`).
