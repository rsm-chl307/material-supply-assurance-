# SPEC extractor 0.3.1 and 0.3.2 (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-068; ADR-038.
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. Nothing here shows accuracy on real documents.
- **Versions:** extractor 0.3.0 (`13ed7f8`), 0.3.1 (`c7bac11`), 0.3.2 (`cef9fd0`), all with assessment 0.2.1. No LLM, no paid API.
- **Raw results:** [`SPEC_EXTRACTOR_0_3_2_RESULTS.json`](SPEC_EXTRACTOR_0_3_2_RESULTS.json).

**Result in one line:** DS-NARRATIVE and QS-STACKED are now read completely, but 0.3.1 still gave 8 false PASS on a new value-first layout; 0.3.2 closes that and has 0 wrong decisions on new seeds, while three of the four newest layouts still mostly or partly go to a person.

**Correction (same day, after the first version of this report): the 0 false PASS does not cover COA-LINES.** In "Tensile strength: found 100 MPa, specified min. 200 MPa" 0.3.2 reads the specified limit, not the measured result. On holdout 6 (checked with 0.3.2), 301 of the 315 COA-LINES checks counted as correct used the limit and agreed with the oracle only because the synthetic results conform; none of the 18 non-conforming items was found. A hand-written line with a failing result returns the limit as the value and can therefore become a false PASS. **This is an open safety gap; do not use 0.3.2 on certificates written as text lines.** 0.3.0 and 0.3.1 were not checked for it.

## 1. Gate: existing documents

These documents were used during development, so this table shows that errors were fixed, not how well the rules generalise. Cells: decided correctly; false PASS / false FAIL.

| Corpus | 0.3.0 | 0.3.2 |
|---|---|---|
| standard-holdout2-s8001 | 1584 / 1982 (79.9 %); 2 / 1 | 1982 / 1982 (100.0 %); 2 / 0 |
| standard-holdout2-s8002 | 1530 / 1919 (79.7 %); 0 / 1 | 1919 / 1919 (100.0 %); 0 / 0 |
| standard | 2032 / 2036 (99.8 %); 0 / 0 | 2032 / 2036 (99.8 %); 0 / 0 |
| small | 480 / 481 (99.8 %); 0 / 0 | 480 / 481 (99.8 %); 0 / 0 |
| small-formats | 801 / 803 (99.8 %); 0 / 0 | 801 / 803 (99.8 %); 0 / 0 |
| challenge-dev | 51 / 51 (100.0 %); 0 / 0 | 51 / 51 (100.0 %); 0 / 0 |
| standard-holdout-s6301 | 1978 / 1978 (100.0 %); 0 / 0 | 1978 / 1978 (100.0 %); 0 / 0 |
| standard-holdout-s6302 | 1961 / 1961 (100.0 %); 0 / 0 | 1961 / 1961 (100.0 %); 0 / 0 |
| standard-holdout-s6201 | 1966 / 1968 (99.9 %); 0 / 0 | 1966 / 1968 (99.9 %); 0 / 0 |
| standard-holdout-s6101 | 2001 / 2005 (99.8 %); 0 / 0 | 2002 / 2005 (99.9 %); 0 / 0 |
| challenge-holdout-s7201 | 102 / 102 (100.0 %); 0 / 0 | 102 / 102 (100.0 %); 0 / 0 |
| challenge-holdout-s7301 | 99 / 99 (100.0 %); 0 / 0 | 99 / 99 (100.0 %); 0 / 0 |
| challenge-holdout-s7302 | 99 / 99 (100.0 %); 0 / 0 | 99 / 99 (100.0 %); 0 / 0 |
| small-holdout-s6101-formats | 779 / 779 (100.0 %); 0 / 0 | 779 / 779 (100.0 %); 0 / 0 |
| small-holdout-s4001-formats | 796 / 796 (100.0 %); 0 / 0 | 796 / 796 (100.0 %); 0 / 0 |
| small-holdout-s4001-scan | 36 / 374 (9.6 %); 0 / 0 | 35 / 374 (9.4 %); 0 / 0 |
| small-holdout-scan | 40 / 306 (13.1 %); 0 / 1 | 40 / 306 (13.1 %); 0 / 1 |

The 2 false PASS on standard-holdout2-s8001 are the known answer-key error (0.3.0 report, section 3). The false FAIL on small-holdout-scan is an OCR misreading. One scanned value on small-holdout-s4001-scan that was decided before now goes to a person.

## 2. Holdout 6: new layouts, scored once

`--split holdout3` (`cc8ef67`), written after 0.3.1 was committed; seeds 8101 and 8102, 520 documents, no read cache.

| | 0.3.0 | 0.3.1 |
|---|---:|---:|
| Checks | 5,888 | 5,888 |
| **False PASS** | 8 | 8 |
| False FAIL | 18 | 18 |
| Decided correctly | 2273 / 3934 (57.8 %) | 2410 / 3934 (61.3 %) |
| Non-conforming found | 29 / 85 | 30 / 85 |

All wrong decisions are in DS-VALUEFIRST ("0.9% max. - Damp heat • 4.5% max. - Wear resistance"; the PDF text runs bullets together). The name took the value of the next bullet. **0.3.1 had been meant to prevent exactly this and covered only sentences.** 0.3.0 makes the same errors.

Missed or wrong for 0.3.1: QS-SUBITEMS 615 of 615, DS-VALUEFIRST 541 of 553, CAT-TWOUP 277 of 586, COA-LINES 91 of 406. Every earlier family: complete.

## 3. Fix and holdout 7: same layouts, new seeds, scored once

0.3.2 applies one general rule: if an unclaimed value stands directly before a name, the value after the name is never taken, whatever the separator (dash, colon, equals sign, arrow, "of"). A bullet always ends an item. Hand-written sentences found further leaks that no corpus contains; they are now tests.

Seeds 8103 and 8104, 520 documents, no read cache:

| | 0.3.1 | 0.3.2 |
|---|---:|---:|
| Checks | 5,888 | 5,888 |
| **False PASS** | 3 | 0 |
| False FAIL | 14 | 0 |
| Decided correctly | 2502 / 4011 (62.4 %) | 3032 / 4011 (75.6 %) |
| Non-conforming found | 52 / 95 | 64 / 95 |

This proves the fix on new values, **not on new layouts**: the DS-VALUEFIRST template had been seen by then.

## 4. What is still left to a person

All but one of the decidable checks that 0.3.2 leaves open on holdout 7 are in three layouts (the exception is one COA-TRANSPOSED value):

- QS-SUBITEMS: "3.1 Name", then "a) Acceptance value: ..." (nothing read);
- CAT-TWOUP: two name / value pairs in one table row (only the first pair read);
- COA-LINES: result and specification in one line of text (the limit is read instead of the result; see the correction above).

Scans remain at about 10 %.

## 5. Guards added by hand-written tests

Not read, so a person decides: "we do not / cannot / no longer guarantee ...", other makers' values, "on request", dated promises, "for A and B we guarantee X and Y", a second requirement line for one item (conflict). See `tests/test_v3_extract_031.py`.

## 6. Limitations

- The new layouts were written by the author of the rules.
- Holdouts 6 and 7 have no DOCX, CSV or scanned set and no buyer documents.
- Seeds 8101 to 8104 and the four `holdout3` layouts are now used.
- Three holdout rounds in a row each found a new wrong-value mechanism or layout gap. Expect the same from real documents.

## 7. Scoring time

`scripts/score_spec_dev.py` scores the 17 existing corpora in one worker pool and compares with a saved baseline.

| Run | Time |
|---|---:|
| 520 documents, read cache, 0.3.0 matcher | 8.4 s |
| 520 documents, read cache, new matcher | 2 to 3 s |
| 520 documents, first read | 33 s |
| 2,334 documents, read cache | 10 to 17 s |

Name matching used about 85 % of a cached run; plain string search with a word-boundary check replaces one regular expression per alias. Results were identical. Development only: once-only holdouts use `msa-spec v3-assess` without the cache.

## 8. Commands

```bash
cd packages/synthetic-data
uv run --no-sync msa-synthetic corpus-v3 --seed 8103 --preset standard --split holdout3 --out ../../data/synthetic/spec-corpus-v3-standard-holdout3-s8103-3.2.0
cd ../../modules/spec_compliance
uv run --no-sync msa-spec v3-assess --corpus <corpus> --report r.md --json r.json
uv run --no-sync python ../../scripts/score_spec_dev.py --save before
uv run --no-sync python ../../scripts/score_spec_dev.py --against before
```
