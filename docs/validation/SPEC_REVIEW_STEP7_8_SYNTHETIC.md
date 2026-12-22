# SPEC MVP steps 7-8: local review flow and API (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-066; ADR-034 steps 7-8, ADR-036.
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. Nothing here shows accuracy on real documents.
- **Versions:** extractor 0.2.0 (unchanged), assessment 0.2.0 (`a9a833f`) and 0.2.1 (`9e08cf0`), domain contracts 0.7.0. No LLM, no paid API.
- **Raw results:** [`SPEC_REVIEW_STEP7_8_RESULTS.json`](SPEC_REVIEW_STEP7_8_RESULTS.json). Method and metric definitions: [`SPEC_ASSESSMENT_STEP6_SYNTHETIC.md`](SPEC_ASSESSMENT_STEP6_SYNTHETIC.md) section 1.

## 1. Assessment results after the change

0.2.0 adds the units month and %/degC, so shelf life and the Pmax temperature coefficient can be judged.

### Development, assessment 0.2.1

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| small | 60 | 684 | 0 | 0 | 13 / 15 | 473 / 481 (98.3 %) |
| standard | 260 | 2,944 | 1 | 0 | 44 / 52 | 1995 / 2036 (98.0 %) |
| challenge-dev | 15 | 171 | 0 | 0 | 1 / 1 | 51 / 51 (100.0 %) |
| small-formats | 103 | 1,176 | 0 | 0 | 22 / 25 | 781 / 803 (97.3 %) |
| **Total** | 438 | 4,975 | **1** | 0 | 80 / 93 | 3300 / 3371 (97.9 %) |

### Holdout 3 (scored once), assessment 0.2.0

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| standard-holdout-s6201 | 260 | 2,944 | 7 | 1 | 32 / 55 | 1511 / 1968 (76.8 %) |
| challenge-holdout-s7201 | 20 | 229 | 0 | 0 | 1 / 4 | 63 / 102 (61.8 %) |
| **Total** | 280 | 3,173 | **7** | 1 | 33 / 59 | 1574 / 2070 (76.0 %) |

### Holdout 4 (scored once), assessment 0.2.1

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| standard-holdout-s6301 | 260 | 2,944 | 0 | 0 | 27 / 48 | 1534 / 1978 (77.6 %) |
| standard-holdout-s6302 | 260 | 2,944 | 0 | 0 | 41 / 64 | 1540 / 1961 (78.5 %) |
| challenge-holdout-s7301 | 20 | 229 | 0 | 0 | 3 / 4 | 59 / 99 (59.6 %) |
| challenge-holdout-s7302 | 20 | 229 | 0 | 0 | 1 / 1 | 64 / 99 (64.6 %) |
| **Total** | 560 | 6,346 | **0** | 0 | 72 / 117 | 3197 / 4137 (77.3 %) |

### Holdout 3 rescored after the fix (no longer unseen), assessment 0.2.1

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| standard-holdout-s6201 | 260 | 2,944 | 0 | 1 | 32 / 55 | 1511 / 1968 (76.8 %) |

- **Holdout 3 found 7 false PASS**, all in one data sheet (V3-EN-DS-08-S02). Its columns are "Typical value" for the target EF-221P and "EF-211P" for a sibling. The extractor preferred the sibling's limits to the target's typical values.
- **0.2.1** hides columns headed by a sibling product when no column names the target. The fix was frozen before holdout 4 was generated.
- **Non-conforming items that were not found** went to a person; none was reported as PASS. On holdout 4 that is 45 of 117.
- The remaining dev false PASS is the known missed marketing claim (V3-JB-CAT-13-S01).

## 2. Review flow and API

| Check | Result |
|---|---|
| Review rules (`modules/spec_compliance/tests/test_review.py`) | 16 passed |
| API (`apps/backend/tests/test_spec_cases.py`) | 27 passed: flow, stale page, damaged history, bad files, foreign host / origin / computer, restart |
| API against direct `assess` | Same outcome and reason for every CTQ. All four supplier genres of a seed 7 corpus once; the standing test uses two genres and two families |
| Browser (headless Chromium, 1440 and 390 px) | Upload of a PDF and an XLSX, confirmation, refused correction, reviews, sign-off by a second person, reload. No page errors, no horizontal overflow. An accepted correction (volume resistivity 5.8E14 changed to 5.8E15) moved the item from FAIL to PASS |
| Full regression | 1,181 passed, 19 skipped, 0 failed (11 components, run in parallel parts) |

The browser check also showed that the page called an item "not in the document" when the extractor had missed it (V3-EN-DS-01-S01 states film type EVA, the buyer requires POE). The page now says that the system did not find it and asks the reviewer to look first.

## 3. Limitations

- Holdout layouts come from the same generator as before. Seeds 6201 / 7201 / 6301 / 6302 / 7301 / 7302 are now used.
- The column guard needs the sibling's code in the header and a target product.
- Reviewer names are self-declared. The hash chain detects edited, removed or reordered lines, but not a truncated end or a fully rewritten file.
- Scanned documents were not scored. Real supplier documents are refused (step 12).

## 4. Run configuration

Generate with `msa-synthetic corpus-v3 --preset standard --split holdout --seed <6201|6301|6302>` and `corpus-v3-challenge --split holdout --seed <7201|7301|7302>`, then score with `msa-spec v3-assess` as in the step 6 report, section 6.
