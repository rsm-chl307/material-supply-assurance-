# Regression of "statements first" on 66 known documents: result (CA-153, 2026-12-29)

**The run did not pass the rule fixed beforehand.** Reference values called a guarantee fell from 15 to 4 of 170 (goal 0), and 14 more guarantees were called reference values. Of these, 13 came from a fault in the new rule of the *program*, not from the model. After its repair the same stored replies give 8 instead of 21 (before the change 7); the 4 remain, all in one document. The repaired figure was made after the result was seen.

Known documents, `PUBLIC_PROXY`, labels by AI: **not** a new score. The [final test](SPEC_FINAL_TEST_RESULT_CA151.md) stays the figure to quote. [Protocol](SPEC_REGRESSION_PROTOCOL_CA153.md), [ADR-066](../../DECISION_LOG.md). The public site is unchanged.

| Run | |
|---|---|
| Code | `fcb2a6d`, prompt 3.0.0, extractor 0.12.1; gpt-6-luna, effort low |
| Calls and cost | 65 calls for 66 documents (one is a scan), no technical problem, **US$0.067279**, cap US$0.15; 314,623 tokens in, 76,472 out |
| Cost per 1,000 documents | US$1.04 as billed; about US$1.19 without any cache discount |
| Baseline | stored replies to prompt 2.0.0 under the same code; all 616 rows as before the change |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --out data/processed/spec-ca153/{h1,h2,fin} --approved-cap-usd …`; `--stored` repeats it free |
| Files (outside Git) | `results.json`: `467c2ea6…`, `dea4ca5c…`, `c7683546…`; after the repair `stored.json`: `2c47f988…`, `348f381e…`, `1a0fe507…` |

## 1. Result against the rule

| Measure | Before | Passes if | Run | After the repair (free) |
|---|---:|---|---:|---:|
| Reference value called a guarantee (of 170) | 15 | 0 | **4, missed** | **4, missed** |
| Wrong value used without a person | 0 | 0 | 0 | 0 |
| Guarantee called a reference value (of 141) | 7 | at most 9 | **21, missed** | 8 |
| Guarantee named right (of 141) | 127 | at least 122 | **113, missed** | 126 |
| Right value shown (of 376) | 248 | at least 238 | 242 | 242 |
| Handled right (of 616) | 479 | at least 469 | 478 | 478 |

Complete breakdown (616 items):

| | Before | After the repair |
|---|---:|---:|
| **Handled right** | 479 (78 %) | 478 (78 %) |
| Missed: stated, left to a person | 112 | 116 |
| of these, the text is shown | 43 | 46 |
| Wrong value shown | 10 | 10 |
| Value without a clear basis shown | 15 | 12 |
| Reference value named right (of 170) | 128 | **151** |
| Value without declared worth named right (of 65) | 49 | 41 |

The last row: some values without declared worth are now called reference values. That is the harmless direction.

## 2. The two faults

**Program (repaired).** ZO-1 and ZO-3 have a "typical" and a "guaranteed" column side by side. The model chose the guaranteed column and said so for all 13 values. It also listed both titles as statements, and `apply_statements` carried the title "typical" over to the guaranteed values. A/B set CA-152 held no such document. Now a statement changes nothing where a promise stands in the same row and covers the same item; a test holds this.

**Model (open).** CE-2 has one footnote: "specifications and data for reference only". The model found it, but this time gave it the scope of two items instead of all; in CA-152 it said "all values". Four values stayed guarantees. All four carry the warning `TYPICAL_NOTE` and need a person.

## 3. Why the share of values shown does not move

Of 376 stated values 255 now reach the person as the right value (shown, read by the rules, or one of two readings). For the other 121:

| Where the right value is lost | Items |
|---|---:|
| **The model answered with the right numbers, a check of the program held it back** | **79** |
| unit not recognised, not written or contradicted | 30 |
| limit sign or minus sign unclear | 16 |
| quotation not found, mostly a unit put together from two cells | 11 |
| two unit systems or the same number twice | 8 |
| row taken for another product | 8 |
| other | 6 |
| The model answered "unclear" or "not stated" | 22 |
| Held back, and the numbers do not fit the label | 10 |
| Shown, but not equal to the label | 10 |

"Right numbers" is a rough comparison with the label. **96 of the 121 were also lost in the run before, at the same check or with no check involved.** This explains the A/B test:

| Method | Why it did not help |
|---|---|
| Effort `medium` | It improves the thinking of the model, but most losses come after the model, in fixed checks. It also misread the statements in the same documents, because the question was the same |
| Asking twice | Finds chance errors. These are repeated: same document, same question, same check |
| Second look | Sees the same document and the first answer, and agrees: it never said "no" |
| Unit parser (Pint) | Knows standard spellings. The documents write `Gew. %`, `Shora A`, `W/K m`, `gcm-3` |
| Statements first | Changes what a value is worth, not whether it passes the checks |

The checks are not simply wrong: of 118 answers held back 29 belong to items that need a person anyway. Switching them off is no solution.

## 4. Possible solutions (none built)

| | Idea | Reaches at most | Cost |
|---|---|---:|---|
| 1 | **The model chooses the unit from the program's own list** (with "none of these") and copies the words as now; the program converts with its own factor and shows both | about 33 items (22 unit, 11 quotation) | one short field more; to be measured |
| 2 | **Two unit systems:** the program takes the first number if both are the same value in two units, or the same number twice | about 12 | none, replay is free |
| 3 | **Unit not written:** show the number and let the person choose the unit | 8 | none; needs a change of the page |
| 4 | **A remark "for reference" anywhere and a value still called a guarantee:** the worth is open and the person chooses | the 4 of CE-2; the 6 of ZO-1 must be excepted by the rule of section 2 | none |
| 5 | A stronger model only for documents with doubts | 22 at most | several times the price; last |

1 and 2 together could bring about 45 values on these documents (255 to about 300 of 376). This is an upper bound on known documents; more values shown also means more chances to show a wrong one, so the count of wrong values must be watched. A claim of repair needs unseen documents.

## 5. Checks and limits

`modules/spec_compliance`: 1,268 passed, 2 skipped before the run; 1,269 passed, 2 skipped after the repair. `apps/backend`: 268 passed, 15 skipped (local database is opt-in). One run; the same question varies between runs. The wording was written after the faults were seen. The fault injection of CA-138 was not repeated.
