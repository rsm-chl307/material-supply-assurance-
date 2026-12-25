# SPEC extractor 0.5.0: errors found in real backsheet sheets

- **Date / task:** 2026-12-24, CA-108 (ADR-048).
- **Evidence class:** PUBLIC_PROXY for three public backsheet sheets (known documents: the rules were changed because of them); SYNTHETIC for the regression and the new seeds.
- **Versions:** extractor 0.5.0, assessment 0.3.0. No LLM call, no cost.
- **Verdict:** 21 of 30 values of the three known sheets are now read and pass the checks (0.4.0: 0 of 30), no wrong value accepted. No decision on 4,954 known synthetic documents changed. New seeds: 0 wrong decisions. **Not yet tested on unseen real documents.**

## 1. What was wrong and what changed

| Finding | Change |
|---|---|
| The column "Reference standard" was read as the value. Real cause: a new material has one variant with the code `STANDARD`, and the rules looked for a column of that name | A variant name that is also a usual column word is not searched for |
| On the next page the table goes on without its header and with one more column | A cell that holds only a standard number or only a unit is never the value; the only unit cell of such a row is its unit |
| Column heads are spread out ("单 位 Unit") | Blanks between Chinese characters in heads are ignored; more Chinese column heads are known |
| Two names touch ("拉伸强度Tensile strength") | A change between Chinese and Latin letters separates words |
| Two directions in one cell ("MD ≥100, TD ≥80") | One row for each direction, only if the cell holds exactly two with a number each |
| "20KV" was read as 20 V; "60N/1.5cm" would have been read as 60 N/cm | Only a whole unit counts; `KV`, `Mpa`, `VDC` and `N/10mm` are known; other quotients (`N/1.5cm`, `kV/mm`, `g/m²`) and `VAC` go to a person |

The unit change also makes the checks stricter for all materials. The prompt of the AI version is unchanged. Its checks use the same unit reader, so the AI version accepts these units too; **the paid AI run of M3 was not repeated**, so its result with 0.5.0 is unknown.

## 2. The three known real sheets, 10 items each

| Document | 0.4.0 correct | 0.5.0 correct | 0.5.0 to a person or not found | Wrong value accepted |
|---|---:|---:|---:|---:|
| edition D | 0 | 9 | 1 | 0 |
| edition E | 0 | 9 | 1 | 0 |
| PET | 0 | 3 | 7 | 0 |
| All | 0 | 21 | 9 | 0 |

Still with a person:

- Thickness 310 µm: the tolerance is in another row ("-10um/+15um").
- PET: the sheet prints the thickness as "320 ± 20 mm" and the elongation in "Mpa". Both are errors of the document and are stopped as intended.
- PET: shrinkage without a direction, and names that the material settings do not hold yet.
- The three scanned sheets have no text.

Editions D and E are the same product, and one of them was used for the setup. The table shows that the errors are fixed, not how well unknown sheets are read.

## 3. Regression and new seeds (SYNTHETIC)

| Set | Documents | Checks | False PASS | False FAIL | Wrong basis |
|---|---:|---:|---:|---:|---:|
| Known sets, against 0.4.0 | 4,954 | 56,146 | 0 new | 0 new | 0 new |
| `standard-holdout7`, new seeds 8601 and 8602, scored once | 520 | 5,888 | 0 | 0 | 0 |

- Known sets: 0 checks better, 0 worse. The remaining wrong decisions are the known ones (answer-key errors, one scan).
- A first version lost five peel strengths of certificates, because "(film/glass)" was taken for a unit. Fixed before the final run.
- New seeds: 1,555 of 3,934 decidable items decided correctly (39.5 %). The layouts of `holdout7` were known, only the values are new. The set is no test of the new rules, because it holds none of the layouts of section 1.

## 4. Open: unseen real documents

24 public documents of the five materials wait in the independent test set (outside Git). The author of the extractor has not read their content. They are labelled by a second party first; then 0.5.0 is scored once, with Owner approval.

**Update 2026-12-25 (CA-114).** The labels exist, but an independent check of 8 documents found 11 of 95 labels wrong (limit set before: 5 %). Not scored yet. Scorer: `scripts/score_labelled_documents.py`.

## 5. Reproduce

```bash
cd packages/synthetic-data   # repeat for seed 8602
uv run msa-synthetic corpus-v3 --seed 8601 --preset standard --split holdout7 --out ../../data/synthetic/spec-corpus-v3-standard-holdout7-s8601-3.2.0
cd ../../modules/spec_compliance
uv run --no-sync python -m pytest -q tests/test_v3_extract_050.py
uv run --no-sync python ../../scripts/score_spec_dev.py
MSA_SPEC_READ_CACHE= uv run --no-sync python ../../scripts/score_spec_dev.py standard-holdout7-s8601 standard-holdout7-s8602
```

Manifest SHA-256: s8601 `10a5b2c5d8630b8b64aa51728b0428648556bb155b963d5a134b047952322ee9`, s8602 `3e640647b4b696593424f5343affac6eac59b2e9ecdea2b8cbcff0241ff5d705`.
