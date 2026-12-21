# SPEC extractor 0.2.0 — multi-lot guard and layout robustness (SYNTHETIC)

- **Evidence class:** SYNTHETIC; status `DRAFT_SYNTHETIC_NOT_APPROVED`. The documents come from our own generator, the limits are assumed, and no expert has reviewed them. The numbers compare two versions of a deterministic extractor on our templates. They are **not** accuracy estimates for real supplier documents.
- **Task:** CA-062. SPEC MVP step 3 (ADR-034), Owner request "做1 2 3" (2026-12-21).
- **Extractors compared on the same sets:**

| Version | Source | Note |
|---|---|---|
| `spec-v3-extract-0.1.0` | git `6e5967c` | CA-060 extractor with the CA-061 DOCX / CSV readers |
| `spec-v3-extract-0.2.0` | git `6fed82a` | `v3/*.py` SHA-256 `4388a994181d408cd1739963feaac0ba527ba3c69aa7385fb09c4b996b267ab7`; frozen and committed before the new holdout was generated |

- **Splits:**
  - development and regression: `docs/data/spec_v3_2_benchmark_splits.json` v2.0.0;
  - holdout: `docs/data/spec_v3_2_benchmark_splits_v3.json` v3.0.0, built with new seeds 4001 (small and standard holdout) and 5001 (challenge holdout), plus the scan and format twins of the new small holdout. Each holdout set was scored once per version.
- **Machine-readable results:** `docs/validation/SPEC_EXTRACTOR_0_2_0_RESULTS.json` holds 24 runs (2 versions × 12 sets), each with overall, seen / unseen, layout, format and input breakdowns, corpus manifest and register hashes. The tables below are generated from it. Metric definitions are unchanged; see `SPEC_CORPUS_V3_PHASE_D_SYNTHETIC.md` §1.

## 1. What changed in 0.2.0

All rules are deterministic, and none uses an LLM, an OCR engine or the network.

| Rule | Behaviour | Files |
|---|---|---|
| Multi-lot certificate guard | Lots are found in four places: header fields, lot columns, lot rows and lot blocks. If a certificate lists two or more lots and nothing selects the delivered lot, every STATED or CONFLICT result becomes `NEEDS_REVIEW` (`MULTI_LOT`). The delivered lot is selected by `Query.lot` (the buyer's delivery note) or by a marker in the document: a row such as "delivered / shipped / 交货", or a symbol explained by a legend. A buyer lot missing from the certificate gives `LOT_MISMATCH`. | `v3/lots.py`, `extract.py` |
| Annex in the same document | "per Annex C" is followed into Annex C when Annex C is printed in the document. It stays DELEGATED only if the annex is absent. An annex that has no value for the CTQ gives NEEDS_REVIEW. | `extract.py` `_resolve_annex` |
| Product cards and grids | Cards for other products are excluded. A side-by-side grid line is narrowed to the ordered product's cells, or flagged ambiguous (→ NEEDS_REVIEW). On OCR layers nothing is narrowed: these rows are only flagged. | `v3/layouts.py` |
| Prose | Comparator words ("at least", "does not exceed", "or more", "less than"); one row may state several requirements (clause split, dot leaders excluded). | `values.py`, `extract.py` |
| OCR prose veto | On an OCR layer, a prose sentence cannot stand in for an unreadable table value of the same CTQ. | `extract.py` `_decide` |
| CSV header | A "Lot …" header cell is not read as a value. | `reader.py` |

**Development discipline.**
- Rules were written and tuned only on the dev splits, the regression set, the dev OCR scan (3.1.0) and 12 hand-made fixtures (`tests/test_v3_handmade.py`, layouts written for the tests).
- No holdout document was opened.
- The six holdout family names and their aggregate 0.1.0 failure counts were known from the earlier holdout report. While building the splits code, the metadata (not the content) of one previously used holdout twin record was printed: layout and nuisance tags.
- For these reasons the "unseen" rows below measure **new instances of layout families whose aggregate weaknesses were known**, not fully blind layouts.

## 2. Results

### Holdout, both versions

| Set / slice | facts | status | value acc. | value prec. | wrong | page | section | anchor | chain recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Fixed holdout, small part (141 docs)** — 0.1.0 | 2,286 | 91.9 % | 84.7 % | 97.2 % | 33 | 100.0 % | 100.0 % | 95.5 % | 94.4 % |
|   seen layouts — 0.1.0 | 1,134 | 99.3 % | 99.0 % | 99.9 % | 0 | 100.0 % | 100.0 % | 92.0 % | 93.1 % |
|   unseen layouts — 0.1.0 | 1,152 | 84.5 % | 71.3 % | 94.0 % | 33 | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| **Fixed holdout, small part (141 docs)** — 0.2.0 | 2,286 | 89.5 % | 82.8 % | 99.6 % | 4 | 100.0 % | 100.0 % | 95.4 % | 94.4 % |
|   seen layouts — 0.2.0 | 1,134 | 99.3 % | 99.0 % | 99.9 % | 0 | 100.0 % | 100.0 % | 92.0 % | 93.1 % |
|   unseen layouts — 0.2.0 | 1,152 | 79.8 % | 67.8 % | 99.2 % | 4 | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| **Fixed holdout, standard part (18 docs, seen layouts)** — 0.1.0 | 197 | 97.0 % | 97.3 % | 94.7 % | 4 | 100.0 % | 100.0 % | 100.0 % | – |
| **Fixed holdout, standard part (18 docs, seen layouts)** — 0.2.0 | 197 | 99.0 % | 97.3 % | 100.0 % | 0 | 100.0 % | 100.0 % | 100.0 % | – |
| **Holdout challenge (30 docs)** — 0.1.0 | 339 | 81.7 % | 78.1 % | 85.1 % | 5 | 97.9 % | 97.9 % | 100.0 % | – |
|   seen layouts — 0.1.0 | 55 | 94.5 % | 97.1 % | 100.0 % | 0 | 100.0 % | 100.0 % | 100.0 % | – |
|   unseen layouts — 0.1.0 | 284 | 79.2 % | 73.7 % | 81.3 % | 5 | 97.2 % | 97.2 % | 100.0 % | – |
| **Holdout challenge (30 docs)** — 0.2.0 | 339 | 79.3 % | 75.4 % | 90.8 % | 2 | 97.8 % | 97.8 % | 100.0 % | – |
|   seen layouts — 0.2.0 | 55 | 94.5 % | 97.1 % | 100.0 % | 0 | 100.0 % | 100.0 % | 100.0 % | – |
|   unseen layouts — 0.2.0 | 284 | 76.4 % | 70.3 % | 88.1 % | 2 | 97.1 % | 97.1 % | 100.0 % | – |
| **Holdout format twins (190 docs)** — 0.1.0 | 2,847 | 88.4 % | 78.3 % | 95.4 % | 67 | 99.5 % | 94.5 % | 96.2 % | 94.4 % |
|   seen layouts — 0.1.0 | 1,347 | 99.1 % | 98.8 % | 99.8 % | 0 | 100.0 % | 94.5 % | 93.6 % | 93.1 % |
|   unseen layouts — 0.1.0 | 1,500 | 78.7 % | 60.4 % | 89.7 % | 67 | 98.8 % | 94.5 % | 100.0 % | 100.0 % |
|   CSV — 0.1.0 | 684 | 82.2 % | 66.2 % | 89.7 % | 34 | 97.7 % | 74.3 % | 100.0 % | – |
|   DOCX — 0.1.0 | 2,163 | 90.3 % | 82.4 % | 97.1 % | 33 | 100.0 % | 100.0 % | 95.2 % | 94.4 % |
| **Holdout format twins (190 docs)** — 0.2.0 | 2,847 | 87.5 % | 80.5 % | 99.7 % | 2 | 99.5 % | 94.7 % | 96.3 % | 94.4 % |
|   seen layouts — 0.2.0 | 1,347 | 99.1 % | 98.8 % | 99.8 % | 0 | 100.0 % | 94.5 % | 93.6 % | 93.1 % |
|   unseen layouts — 0.2.0 | 1,500 | 77.0 % | 64.4 % | 99.7 % | 2 | 98.9 % | 94.9 % | 100.0 % | 100.0 % |
|   CSV — 0.2.0 | 684 | 80.4 % | 70.6 % | 99.1 % | 2 | 97.8 % | 75.9 % | 100.0 % | – |
|   DOCX — 0.2.0 | 2,163 | 89.7 % | 83.8 % | 99.9 % | 0 | 100.0 % | 100.0 % | 95.3 % | 94.4 % |
| **Holdout OCR twins (114 docs)** — 0.1.0 | 1,838 | 69.9 % | 23.5 % | 79.2 % | 30 | 100.0 % | 38.6 % | 67.5 % | 27.9 % |
|   seen layouts — 0.1.0 | 896 | 77.5 % | 26.4 % | 78.6 % | 18 | 100.0 % | 59.1 % | 74.2 % | 35.3 % |
|   unseen layouts — 0.1.0 | 942 | 62.6 % | 20.4 % | 80.0 % | 12 | 100.0 % | 10.4 % | 58.3 % | 0.0 % |
|   image_only — 0.1.0 | 919 | 100.0 % | – | – | 0 | – | – | – | – |
|   ocr_text — 0.1.0 | 919 | 39.7 % | 23.5 % | 79.2 % | 30 | 100.0 % | 38.6 % | 67.5 % | 27.9 % |
| **Holdout OCR twins (114 docs)** — 0.2.0 | 1,838 | 69.7 % | 22.5 % | 79.6 % | 28 | 100.0 % | 40.4 % | 69.7 % | 27.9 % |
|   seen layouts — 0.2.0 | 896 | 77.7 % | 26.4 % | 76.7 % | 20 | 100.0 % | 59.1 % | 74.2 % | 35.3 % |
|   unseen layouts — 0.2.0 | 942 | 62.1 % | 18.3 % | 84.3 % | 8 | 100.0 % | 11.6 % | 62.8 % | 0.0 % |
|   image_only — 0.2.0 | 919 | 100.0 % | – | – | 0 | – | – | – | – |
|   ocr_text — 0.2.0 | 919 | 39.4 % | 22.5 % | 79.6 % | 28 | 100.0 % | 40.4 % | 69.7 % | 27.9 % |

### Holdout layout families (unseen in development), value accuracy and wrong values

| Set | Layout | facts | status 0.1.0 → 0.2.0 | value acc. 0.1.0 → 0.2.0 | wrong 0.1.0 → 0.2.0 |
|---|---|---:|---:|---:|---:|
| fh-small | COA-MULTILOT | 116 | 100.0 % → 48.3 % | 48.3 % → 0.0 % | 31 → 0 |
| fh-small | BOM-ANNEX | 572 | 82.5 % → 82.5 % | 63.8 % → 63.8 % | 0 → 0 |
| fh-small | CAT-CARDS | 116 | 60.3 % → 60.3 % | 52.6 % → 52.6 % | 0 → 0 |
| fh-small | DS-PROSE | 116 | 75.0 % → 78.5 % | 62.6 % → 65.1 % | 2 → 4 |
| fh-small | PS-GTP | 116 | 98.3 % → 98.3 % | 100.0 % → 100.0 % | 0 → 0 |
| fh-small | QS-SPLIT | 116 | 99.1 % → 100.0 % | 99.0 % → 100.0 % | 0 → 0 |
| hc | COA-MULTILOT | 58 | 86.2 % → 65.5 % | 66.7 % → 0.0 % | 4 → 0 |
| hc | CAT-CARDS | 55 | 45.5 % → 45.5 % | 46.4 % → 46.4 % | 0 → 0 |
| hc | DS-PROSE | 58 | 67.2 % → 74.1 % | 53.5 % → 60.5 % | 1 → 2 |
| hc | PS-GTP | 55 | 98.2 % → 98.2 % | 100.0 % → 100.0 % | 0 → 0 |
| hc | QS-SPLIT | 58 | 98.3 % → 98.3 % | 100.0 % → 100.0 % | 0 → 0 |
| hf | COA-MULTILOT | 232 | 98.7 % → 48.3 % | 46.7 % → 0.0 % | 61 → 0 |
| hf | BOM-ANNEX | 572 | 82.5 % → 82.5 % | 63.8 % → 63.8 % | 0 → 0 |
| hf | CAT-CARDS | 232 | 54.3 % → 54.3 % | 44.3 % → 44.3 % | 2 → 2 |
| hf | DS-PROSE | 232 | 56.0 % → 94.8 % | 36.1 % → 92.8 % | 4 → 0 |
| hf | PS-GTP | 116 | 94.0 % → 94.0 % | 95.6 % → 95.6 % | 0 → 0 |
| hf | QS-SPLIT | 116 | 99.1 % → 100.0 % | 99.0 % → 100.0 % | 0 → 0 |

### Development sets (tuning allowed), both versions

| Set / slice | facts | status | value acc. | value prec. | wrong | page | section | anchor | chain recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| small dev 3.2.0 (150 docs) — 0.1.0 | 2,390 | 99.4 % | 99.2 % | 99.7 % | 3 | 100.0 % | 100.0 % | 96.2 % | 94.1 % |
| small dev 3.2.0 (150 docs) — 0.2.0 | 2,390 | 99.5 % | 99.2 % | 99.8 % | 2 | 100.0 % | 100.0 % | 96.2 % | 94.1 % |
| challenge dev 3.2.0 (30 docs) — 0.1.0 | 339 | 99.4 % | 97.7 % | 98.3 % | 3 | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| challenge dev 3.2.0 (30 docs) — 0.2.0 | 339 | 99.4 % | 97.7 % | 98.3 % | 3 | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| dev format twins 3.2.0 (190 docs) — 0.1.0 | 2,847 | 99.1 % | 98.8 % | 99.6 % | 5 | 100.0 % | 93.2 % | 97.1 % | 94.1 % |
| dev format twins 3.2.0 (190 docs) — 0.2.0 | 2,847 | 99.2 % | 98.8 % | 99.7 % | 3 | 100.0 % | 93.2 % | 97.1 % | 94.1 % |
| regression set, small dev part (29 docs) — 0.1.0 | 374 | 99.7 % | 100.0 % | 99.5 % | 1 | 100.0 % | 100.0 % | 94.4 % | 94.7 % |
| regression set, small dev part (29 docs) — 0.2.0 | 374 | 100.0 % | 100.0 % | 100.0 % | 0 | 100.0 % | 100.0 % | 94.4 % | 94.7 % |
| regression set, challenge part (10 docs) — 0.1.0 | 114 | 98.2 % | 98.0 % | 100.0 % | 0 | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| regression set, challenge part (10 docs) — 0.2.0 | 114 | 98.2 % | 98.0 % | 100.0 % | 0 | 100.0 % | 100.0 % | 100.0 % | 100.0 % |
| standard dev 3.2.0 (650 docs; not used for tuning) — 0.1.0 | 10,300 | 99.2 % | 98.6 % | 99.6 % | 19 | 100.0 % | 100.0 % | 96.2 % | 93.3 % |
| standard dev 3.2.0 (650 docs; not used for tuning) — 0.2.0 | 10,300 | 99.2 % | 98.6 % | 99.6 % | 17 | 100.0 % | 100.0 % | 96.2 % | 93.3 % |
| dev scan 3.1.0, OCR text layer (60 twins) — 0.1.0 | 912 | 50.4 % | 27.8 % | 85.2 % | 24 | 100.0 % | – | – | – |
| dev scan 3.1.0, image only (60 twins) — 0.1.0 | 912 | 100.0 % | – | – | 0 | – | – | – | – |
| dev scan 3.1.0, OCR text layer (60 twins) — 0.2.0 | 912 | 49.6 % | 27.6 % | 89.0 % | 17 | 100.0 % | – | – | – |
| dev scan 3.1.0, image only (60 twins) — 0.2.0 | 912 | 100.0 % | – | – | 0 | – | – | – | – |

## 3. How to read these results

- **Safety, the main goal of 0.2.0, improved on every digital set.** Wrong values on the same holdout:

| Set | 0.1.0 | 0.2.0 |
|---|---:|---:|
| Fixed holdout, small part | 33 | 4 |
| Fixed holdout, standard part | 4 | 0 |
| Holdout challenge | 5 | 2 |
| Format twins | 67 | 2 |
| OCR text layer | 30 | 28 |

  Value precision went to 99.6 % (small holdout) and 99.7 % (format twins). A wrong value can let a non-conforming lot pass; a refusal is seen by a reviewer.

- **COA-MULTILOT: every certificate is now refused.**
  - Status accuracy fell from 100 % to 48.3 % and value accuracy from 48.3 % to 0 %. 0.1.0 had "found" the right lot about half the time only because it took the first lot column.
  - The truth expects the delivered lot's result, so the holdout template must identify that lot in a form the 0.2.0 marker rules do not recognise. The extractor never guesses here, as designed.
  - For the website, the user can give the delivered lot number (`Query.lot`); the guard then selects that lot.

- **Layout robustness on PDF did not improve.**
  - BOM-ANNEX and CAT-CARDS scores are unchanged: the generic annex and card rules written on hand-made fixtures did not match these templates' structures.
  - DS-PROSE improved a little on PDF (value 62.6 % → 65.1 %, but wrong 2 → 4) and a lot on the Word / CSV twins (36.1 % → 92.8 %). A likely cause, not verified at document level: the DS-PROSE records carry a `TWO_COLUMN` nuisance tag (the metadata noted in §1), and the PDF reader merges two-column text line by line, while the twins keep whole sentences.
  - Unseen-layout value accuracy on the small holdout fell from 71.3 % to 67.8 %. This comes entirely from COA-MULTILOT refusals.

- **Seen layouts are unchanged** (99.0 % value accuracy in both versions), and every dev set is equal or better.

- **OCR text layer:** wrong values 30 → 28 on the holdout (24 → 17 on dev). Value accuracy is unchanged within one point (22.5 % against 23.5 %). OCR stays a review aid, not an extraction source.

## 4. Limitations

- SYNTHETIC only; one generator; layout families are hand-written templates.
- The holdout's unseen families were known by name and aggregate failure counts before development (§1), so "unseen" is weaker than in the 0.1.0 report. A fully blind test needs layouts written by someone else or real documents (MVP step 12, gated).
- The multi-lot rules recognise generic marker forms only. Lots without a label ("L1, L2" in a bare header with no lot word anywhere) are not detected.
- `Query.lot` is not exercised by the benchmark: the truth records carry no delivered-lot field.
- Product-grid narrowing assumes that cells divide evenly among the products; anything else is flagged.
- No document-level diagnosis of holdout errors was done. Any fix goes into a new extractor version, scored on a new splits version.

## 5. Run configuration

```bash
cd packages/synthetic-data
D=../../data/synthetic
uv run msa-synthetic corpus-v3 --split holdout --seed 4001 --out $D/spec-corpus-v3-small-holdout-s4001-3.2.0
uv run msa-synthetic corpus-v3 --preset standard --split holdout --seed 4001 --out $D/spec-corpus-v3-standard-holdout-s4001-3.2.0
uv run msa-synthetic corpus-v3-challenge --split holdout --seed 5001 --out $D/spec-corpus-v3-challenge-holdout-s5001-3.2.0
uv run msa-synthetic corpus-v3-formats --source $D/spec-corpus-v3-small-holdout-s4001-3.2.0 --out $D/spec-corpus-v3-small-holdout-s4001-formats-3.2.0
uv sync --locked --extra scan   # system tesseract-ocr 5.5.0; about 60 minutes
uv run --no-sync msa-synthetic corpus-v3-scan --source $D/spec-corpus-v3-small-holdout-s4001-3.2.0 --seed 4001 \
    --out $D/spec-corpus-v3-small-holdout-s4001-scan-3.2.0
uv run --no-sync msa-synthetic corpus-v3-splits --dev $D/spec-corpus-v3-small-3.2.0 --std-dev $D/spec-corpus-v3-standard-3.2.0 \
    --holdout $D/spec-corpus-v3-small-holdout-s4001-3.2.0 --std-holdout $D/spec-corpus-v3-standard-holdout-s4001-3.2.0 \
    --challenge-dev $D/spec-corpus-v3-challenge-dev-3.2.0 --challenge-holdout $D/spec-corpus-v3-challenge-holdout-s5001-3.2.0 \
    --holdout-scan $D/spec-corpus-v3-small-holdout-s4001-scan-3.2.0 \
    --holdout-formats $D/spec-corpus-v3-small-holdout-s4001-formats-3.2.0 --out ../../docs/data/spec_v3_2_benchmark_splits_v3.json
cd ../../modules/spec_compliance
SP=../../docs/data/spec_v3_2_benchmark_splits_v3.json; B="uv run --no-sync msa-spec v3-benchmark --workers 2 --splits $SP"
$B --corpus $D/spec-corpus-v3-small-holdout-s4001-3.2.0 --set fixed_holdout --corpus-key small_holdout --report fh.md --json fh.json
$B --corpus $D/spec-corpus-v3-standard-holdout-s4001-3.2.0 --set fixed_holdout --corpus-key std_holdout --report fhs.md --json fhs.json
$B --corpus $D/spec-corpus-v3-challenge-holdout-s5001-3.2.0 --set holdout_challenge --corpus-key challenge_holdout --report hc.md --json hc.json
$B --corpus $D/spec-corpus-v3-small-holdout-s4001-formats-3.2.0 --set holdout_formats --corpus-key small_holdout_formats --report hf.md --json hf.json
$B --corpus $D/spec-corpus-v3-small-holdout-s4001-scan-3.2.0 --register $D/spec-corpus-v3-small-holdout-s4001-3.2.0/truth/ctq_register.json \
    --set holdout_ocr --corpus-key small_holdout_scan --report ho.md --json ho.json
# 0.1.0: the same commands with PYTHONPATH pointing at `git archive 6e5967c modules/spec_compliance/src`
```

New corpora (git-ignored), locator verifier (`scripts/verify_spec_corpus_v3_locators.py`):

| Corpus | Documents | Locator checks | Structure checks | Chains |
|---|---:|---:|---:|---:|
| Small holdout s4001 | 150 | 1,954 | 4,812 | 70 |
| Challenge holdout s5001 | 30 | 292 | 539 | 0 |
| Format twins s4001 | 190 | 2,371 | 5,496 | 70 |
| Standard holdout s4001 | 650 | 8,435 | 20,862 | 360 |

Every corpus had 0 missing locators, 0 missing structure checks and 0 unresolved chains. Scan twins: 120 from 60 sources; OCR values intact: 90.6 % (light), 84.0 % (heavy). Workers 2; the output is deterministic for these inputs.
