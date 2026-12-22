# SPEC extractor 0.3.0 (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-067; ADR-037.
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. Nothing here shows accuracy on real documents.
- **Versions:** extractor 0.2.0 (`6fed82a`) and 0.3.0 (`13ed7f8`), both with assessment 0.2.1. No LLM, no paid API.
- **Raw results:** [`SPEC_EXTRACTOR_0_3_0_RESULTS.json`](SPEC_EXTRACTOR_0_3_0_RESULTS.json). Metric definitions: [`SPEC_ASSESSMENT_STEP6_SYNTHETIC.md`](SPEC_ASSESSMENT_STEP6_SYNTHETIC.md) section 1.

**Result in one line:** the known problems are solved and stay solved with new values, but two of the four new arrangements are still mostly read by a person, and the acceptance rule "0 false PASS" was not met as scored (2, traced to an answer-key error).

## 1. Gate: existing documents

The Owner asked to prove the fixes on existing documents before any new layout or seed was made. DS-PROSE, CAT-CARDS and COA-MULTILOT became development layouts for this. These documents were used during development, so the numbers below show that the errors were fixed, not how well the rules generalise.

Cells: decided correctly; false PASS / false FAIL.

| Corpus | 0.2.0 | 0.3.0 |
|---|---|---|
| challenge-dev | not rerun | 51 / 51 (100.0 %); 0 / 0 |
| challenge-holdout-s7201 | not rerun | 102 / 102 (100.0 %); 0 / 0 |
| challenge-holdout-s7301 | not rerun | 99 / 99 (100.0 %); 0 / 0 |
| challenge-holdout-s7302 | not rerun | 99 / 99 (100.0 %); 0 / 0 |
| small-formats | not rerun | 801 / 803 (99.8 %); 0 / 0 |
| small-holdout-s4001-formats | 559 / 796 (70.2 %); 0 / 0 | 796 / 796 (100.0 %); 0 / 0 |
| small-holdout-s6101-formats | 551 / 779 (70.7 %); 0 / 1 | 779 / 779 (100.0 %); 0 / 0 |
| small | not rerun | 480 / 481 (99.8 %); 0 / 0 |
| standard-holdout-s6101 | 1544 / 2005 (77.0 %); 0 / 2 | 2001 / 2005 (99.8 %); 0 / 0 |
| standard-holdout-s6201 | 1511 / 1968 (76.8 %); 0 / 1 | 1966 / 1968 (99.9 %); 0 / 0 |
| standard-holdout-s6301 | 1534 / 1978 (77.6 %); 0 / 0 | 1978 / 1978 (100.0 %); 0 / 0 |
| standard-holdout-s6302 | 1540 / 1961 (78.5 %); 0 / 0 | 1961 / 1961 (100.0 %); 0 / 0 |
| standard | not rerun | 2032 / 2036 (99.8 %); 0 / 0 |
| small-holdout-scan | not rerun | 40 / 306 (13.1 %); 0 / 1 |
| small-holdout-s4001-scan | not rerun | 36 / 374 (9.6 %); 0 / 0 |

"Not rerun": 0.2.0 was not scored again in this task; earlier reports hold its results. Every digital corpus has 0 false PASS and 0 false FAIL. On scans the extractor now refuses more, because a scan that names several products no longer shows whose value a line holds. That removed 4 false PASS (2 per scan corpus). One false FAIL remains (OCR reads 300 mm as 1300 mm).

## 2. Holdout 5: new layouts, new seeds, scored once

Built with `--split holdout2` (`f01e86a`) after 0.3.0 was committed; the extractor was not run on the new layouts before this. 520 documents, seeds 8001 and 8002; 280 use the four new layout families, 240 the earlier families with new values. The read cache was off.

| | 0.2.0 | 0.3.0 |
|---|---:|---:|
| Checks | 5,888 | 5,888 |
| **False PASS** | 2 | 2 |
| False FAIL | 5 | 2 |
| Decided correctly | 2738 / 3901 (70.2 %) | 3114 / 3901 (79.8 %) |
| Non-conforming found | 43 / 74 | 54 / 74 |

| Layout | 0.2.0 | 0.3.0 |
|---|---:|---:|
| CAT-TYPEBLOCKS | 582 / 582 (100.0 %) | 582 / 582 (100.0 %) |
| COA-LOTSHEETS | 406 / 406 (100.0 %) | 406 / 406 (100.0 %) |
| DS-NARRATIVE | 198 / 528 (37.5 %) | 273 / 528 (51.7 %) |
| QS-STACKED | 23 / 588 (3.9 %) | 56 / 588 (9.5 %) |
| CAT-CARDS | 61 / 167 (36.5 %) | 167 / 167 (100.0 %) |
| COA-MULTILOT | 0 / 112 (0.0 %) | 112 / 112 (100.0 %) |
| DS-PROSE | 46 / 81 (56.8 %) | 81 / 81 (100.0 %) |
| 11 other earlier families | 1422 / 1437 (99.0 %) | 1437 / 1437 (100.0 %) |

All earlier families together: 1529 / 1797 (85.1 %) → 1797 / 1797 (100.0 %). The four new families: 1209 / 2104 (57.5 %) → 1317 / 2104 (62.6 %). CAT-TYPEBLOCKS and COA-LOTSHEETS were already read completely by 0.2.0, so they are no gain of 0.3.0. Checks not decided go to a person; they are not wrong decisions.

## 3. Wrong decisions of 0.3.0

- **2 false PASS**, both in V3-JB-DS-04-S04 (DS-TABLE, an earlier family; 0.2.0 gives the same). The text says "Rated current: ≥31 A" and the table below gives a typical value of 33 A. The generator first recorded the guarantee and then overwrote it with "typical only". The document does state the guarantee, so the answer key is wrong. The combination occurs in no earlier 3.2.0 corpus. The generator is fixed (`76fc291`); the scored files and the figures above are left as they are.
- **2 false FAIL**, both in DS-NARRATIVE, are real extractor errors. "We guarantee 30,0 mm ±0,30 for Profile height, while Cut angle is 45,0" puts the value before the name; the extractor took the next characteristic's value. **The same mechanism could produce a false PASS**, so it needs a guard before real use.

## 4. Remaining gaps

- QS-STACKED: name, "Requirement: ..." and condition on separate lines. The value line does not name the characteristic, so it is reported as not found.
- DS-NARRATIVE: value before the name, two characteristics in one sentence.
- A cable length given only by an ordering code, and a PDF table header whose letters overlap, stay with a person.

## 5. Limitations

- The new layouts were written by the same author who wrote the rules, with knowledge of them.
- Holdout 5 has no DOCX, CSV, XLSX-only or scanned set, and no buyer documents.
- Seeds 8001 and 8002 and the four layouts are now used.

## 6. Scoring time

Reading PDFs took about 85 % of a sampled run. `MSA_SPEC_READ_CACHE=<dir>` keeps parsed documents between runs: two standard corpora went from 137 s to 28 s with identical results. The cache key covers the file, the reader source and the library versions. Do not use it for a once-only holdout.

## 7. Commands

```bash
cd packages/synthetic-data
uv run --no-sync msa-synthetic corpus-v3 --seed 8001 --preset standard --split holdout2 --out ../../data/synthetic/spec-corpus-v3-standard-holdout2-s8001-3.2.0
cd ../../modules/spec_compliance
uv run --no-sync msa-spec v3-assess --corpus <corpus> --report r.md --json r.json
```

Rebuild the scored files with the generator at `f01e86a`; from `76fc291` the truth of V3-JB-DS-04-S04 differs.
