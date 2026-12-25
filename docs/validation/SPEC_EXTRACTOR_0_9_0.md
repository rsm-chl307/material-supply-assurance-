# Extractor 0.9.0: three repairs after the fourth blind test (CA-129, 2026-12-25)

**These are development figures, not a blind result.** All documents were known; the stored replies of the model were scored again, free. Proof needs new documents. Decision: ADR-055. Not deployed.

## 1. What changed

1. **A missing unit is never filled in.** Without a unit near the number, only the text is shown and a person types the value. Two causes of a missing unit were removed at the same time:
   - a unit stuck to the name in a column title (`chlorinewt%≤`) is read, with its limit sign;
   - a title row that holds digits, such as "Rp0.2 (N/mm²)", counts as a title.
2. **One column for each size:** if the row gives different values for several sizes or types and the document does not name ours, no value is offered (new code `SEVERAL_COLUMNS`, text only). Equal values, columns such as "Specification | Result", other properties and the same value in two units are not affected.
3. **A table "for reference only" is read** and gives reference values, never a guarantee, if its column is already called typical or the remark covers all values. Any other doubt in the same remark, such as "withdrawn", still stops it.

Repair 3 also changes the rules version, which had stopped at these remarks. While testing it two faults of the rules were found and fixed:

- "表干时间/h ≤3": the label names hours, the rules read 3 minutes **without a warning**. Another unit in the label now leaves the value open.
- After the word "typical" a later "withdrawn" in the same remark was not seen.

## 2. Results on known documents

| Set | Handled right before (0.8.0) | after (0.9.0) | Reads nothing | Wrong value | No clear basis |
|---|---:|---:|---:|---:|---:|
| CA-116, 24 documents | 200 of 273 (73 %) | 201 (74 %) | 55 % | 2 → 2 | 6 → 5 |
| CA-121, 26 documents | 230 of 300 (77 %) | 234 (78 %) | 66 % | 0 → 0 | 15 → 11 |
| CA-127, half 1 | 112 of 163 (69 %) | 113 (69 %) | 40 % | 5 → 4 | 7 → 6 |
| CA-128, half 2 | 83 of 155 (54 %) | **102 (66 %)** | 40 % | 2 → 1 | 13 → 1 |

Half 2 in full: right value 41, rightly to a person 61, missed 51 (20 with the text shown), wrong 1, no clear basis 1. The first three sets hardly moved, because the repairs were made for the errors of half 2.

- The value 0.1 wt% that was shown as 0.1 ppm is now read as at most 1,000 ppm.
- Of the five right values expected to be lost by repair 1, four were kept because their unit is now found in the title. One is lost: a specific gravity without a unit.
- One wrong value is left in half 2: a temperature range instead of its upper end, with warnings.
- In half 2 the model still called 3 reference values a guarantee. The program cannot repair that answer; it warns.

The figures for the sets of half 2 and CA-121 use replies matched again to the changed rows. In half 2 this concerns one document, where one more item is now open and the model was not asked about it.

## 3. Checks

- `modules/spec_compliance` 1,147 passed, 2 skipped (12 new tests); `apps/backend` 257 passed, 15 skipped; the nine other components passed (synthetic-data 1 skipped, logistics-collector 2 skipped).
- Synthetic regression: 25 of 25 groups and the small sets 0 worse. A first run found 15 groups worse: the remark "typical values are for reference only" had also stopped the guaranteed limits beside them. This was fixed and has its own test.
- Fault injection: 3,658 wrong answers, 0 without a warning; if accepted unread 10 false PASS (0.8.0: 11).
- Website: 108 tests passed, type check clean.

## 4. Limits

- The gain on unseen documents is unknown.
- Missed values are the largest group: 51 in half 2. Most were stopped by our program; in 5 the model said the value is not stated.
- Still open: scans (6), values of another product by mistake (6), units and words the rules do not know.
- The website has the two changed sentences locally (`feat/specguard`); nobody has tried them.
