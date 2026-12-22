# SPEC extractor 0.4.0: known documents and holdout 10 (SYNTHETIC)

- **Date / tasks:** 2026-12-22, CA-075 (extractor), CA-076 (layouts and scoring).
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`.
- **Versions:** extractor 0.4.0 and assessment 0.3.0 frozen at `37df2fc`; layouts `7de61ed`. No LLM, no paid API.
- **Verdict (ADR-039, blind round 1):** 0 false PASS, 0 false FAIL, 0 wrong basis. **Passed; the rules are frozen.** On unseen layouts this was reached almost entirely by handing items to a person: only 5.4 % were decided.

## 1. What changed

General rule: a value counts only if everything in and beside its row is understood (`v3/explained.py`, `v3/vocabulary.py`). Otherwise the item goes to a person with the reason `UNEXPLAINED: ...`.

- **In the row:** any word outside a fixed vocabulary, another number of similar size in the same unit, a remark, a date from or until which the value applies.
- **Beside it:** rows with an empty name cell, the lines above and below, section titles, notes about "the values".
- **Elsewhere:** another number for the item, a limit that names no item ("For T5 temper: min. 170 MPa"), a statement that the ordered type is different.
- **Certificates:** a mean that passes while one specimen is outside the printed limit or the buyer's limit goes to a person (`SPECIMEN_OUTSIDE_LIMIT`).

## 2. Known documents (development set)

25 corpora, 4,434 documents, 50,258 checks, read cache on.

| Measure | 0.3.5 | 0.4.0 |
|---|---:|---:|
| Holdout 9 corpora: false PASS / wrong basis | 9 / 66 | 0 / 0 |
| Digital corpora before holdout 9: decided correctly | not repeated here | 94.1 % to 100 % per corpus |

- Three decisions on digital documents still count as errors (2 false PASS, 1 wrong basis). All three are known answer-key errors; the values were read correctly.
- Scans, out of scope: 1 false FAIL and 2 wrong bases remain.
- The rules were tuned on these documents, so this is not independent evidence.

Hand-written attacks: about 600 sentences and tables in wordings no corpus uses. They showed gaps that the corpora did not (rows below, section titles, exceptions without an item name). A few sentences still pass, for example a line "Plant B." below a value. A representative set is in `tests/test_v3_extract_040.py`.

## 3. Holdout 10

- `--split holdout6`, seeds 8401 and 8402, standard preset: 520 documents, 5,888 checks, 3,848 decidable. Read cache off, scored once.
- Eight new layout families by a subagent that did not open the extractor. Six show a second plausible number that does not count.
- **Not fully blind:** the project instructions showed the author the outcome of holdout 9 and the fix list for the next version. The brief, written by the author of the extractor after the freeze, listed example kinds of competing numbers.

| Group | Decided correctly | False PASS | False FAIL | Wrong basis | Non-conforming found |
|---|---:|---:|---:|---:|---:|
| Layout generations 1 to 4, new values | 1328 / 1399 (94.9 %) | 0 | 0 | 0 | 22 / 27 |
| Generation 5 (from holdout 9), new values | 53 / 266 (19.9 %) | 0 | 0 | 0 | 2 / 8 |
| New layouts | 118 / 2183 (5.4 %) | 0 | 0 | 0 | 9 / 78 |
| All | 1499 / 3848 (39.0 %) | 0 | 0 | 0 | 33 / 113 |

| New layout | Correct | Competing number |
|---|---:|---|
| DS-FOOTMARKS | 10 / 294 | notes that change the value for a named type |
| DS-BOUNDLISTS | 89 / 281 | none |
| CAT-REGIONS | 0 / 303 | other delivery regions |
| CAT-ROADMAP | 19 / 282 | value announced for 2027 |
| QS-COMMENTARY | 0 / 315 | general standard, other customers, worked example |
| QS-QUESTIONS | 0 / 302 | none |
| COA-BANDS | 0 / 204 | readings from other test places |
| COA-SUPPLEMENT | 0 / 202 | replaced results, sister lot |

## 4. How to read this

- **Acceptance.** Zero errors: met. "Known layouts with new values at least 90 %": met for generations 1 to 4, the group that earlier reports used. It is not met if generation 5 counts as known (1381 / 1665, 82.9 %); raising the reading rate of those layouts was out of scope.
- **Safety, not reading ability.** With 118 decisions on new layouts, zero errors show that the extractor usually stops when it does not understand. They do not show that it reads new layouts well.
- **No guarantee.** Eight layouts are a small sample. Real documents can contain a wording that looks normal and still misleads.
- **Workload.** For a supplier whose layout is unknown, expect nearly every item to need a person. The non-conforming results that were not found went to a person; none passed.
- **Real documents.** No real supplier document has been read. In a first trial a person should confirm every PASS.

## 5. Reproduce

```bash
cd packages/synthetic-data   # repeat the build for seed 8402
uv run msa-synthetic corpus-v3 --seed 8401 --preset standard --split holdout6 --out ../../data/synthetic/spec-corpus-v3-standard-holdout6-s8401-3.2.0
cd ../../modules/spec_compliance
MSA_SPEC_READ_CACHE= uv run python ../../scripts/score_spec_dev.py standard-holdout6-s8401 standard-holdout6-s8402
```

Manifest SHA-256: s8401 `18b194baf6a3cd4bc1b4f2aa5a788cc03f99d6ac908198ffdc1935b8c7b1eac9`, s8402 `f501c7c3d8c94c544de7f1a7cd4d27e1cef2ac401ea063de7cb31a9b2e7627f9`.
