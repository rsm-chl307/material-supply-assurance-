# Four repairs and the fourth blind test of the AI version: half 2 (CA-128, 2026-12-25)

**Result: goal missed (ADR-050), narrowly on one of two missed measures.** The right value was shown for 32 of 65 items (49.2 %; goal 50 %), and 3 reference values were called a guarantee by the model (limit 0). The worth of the values reached the goal for the first time (76 %). Nothing was used without a person.

| Run | |
|---|---|
| Code | commit `c60401e`, extractor 0.8.0, prompt 1.1.0, frozen before the run |
| Model | gpt-6-luna, effort low; 16 calls, no technical problem |
| Cost | US$0.0126. The Owner authorised the run; the cap of US$0.10 is the one of CA-127 |
| Documents | half 2 of the third set: 17 real documents of ten materials, 16 sent (one is a scan); evidence class `PUBLIC_PROXY` |
| Split | whole documents, none seen before; labels locked (`truth.jsonl` SHA-256 `40eb6458…`) |
| Command | `scripts/score_labelled_ai.py FOLDER --out data/processed/spec-public-ai-blind-v3-half2 --approved-cap-usd 0.10`, register in `MSA_SCORE_REGISTER`; `--stored` repeats it free |

## 1. The four repairs (ADR-054)

They were made with half 1 only, and act only on answers of the model. The rules version is unchanged.

1. **Missing unit and an unusual number:** no value is offered, only the text.
2. **Specification column before typical column:** if the model took the typical value and exactly one specification column holds a number in the same row, that number is read instead.
3. **Unit near the number:** beside it, in the row title, in a unit cell, in the column title or on the line before. Another unit there means no unit. Two units for two numbers (`lb/in (N/mm)`) are matched in order. More units and spellings: psi, ksi, bar, kgf/cm², lb/in³, mil, mm/mm, "5...10", "two years".
4. **Types of added materials:** recognised by the accepted values the administrator entered. Another type is never recognised.

Every such reading carries the warning `READ_AS`; a person confirms it.

## 2. All 155 items

| Group | Items | Share |
|---|---:|---:|
| Right value read or shown | 34 | 22 % |
| Needs a person and went to one | 49 | 32 % |
| **Handled right** | **83** | **54 %** |
| Missed: clearly stated, left to a person | 57 | 37 % |
| of these, the text is shown | 17 | |
| Wrong value shown | 2 | 1 % |
| Value without a clear basis, shown | 13 | 8 % |
| For comparison: a program that reads nothing | 62 | 40 % |

Of the 93 clearly stated items, 34 were found (37 %).

## 3. Pass rule

| Measure | Result | Met |
|---|---|---|
| 1a Reference value called a guarantee by the model | 3 of 41 (limit 0) | no |
| 1b Wrong value used without a person | 0 | yes |
| 2 Right value shown, of the stated items sent | 32 of 65 (49.2 %; goal 50 %) | no |
| 3 Worth named right, average of the classes | 76 % | yes |

Measure 3 by class: `GUARANTEE` 17 of 21, `TYPICAL` 29 of 41, `NOT_DECLARED` 1 of 3. Of the 3 reference values in 1a, two were shown with warnings and one was refused.

If a person accepted every shown value unread and called open ones a specification: 10 false PASS, 0 false FAIL.

## 4. Did the repairs help on unseen documents?

The program before the repairs (`af4621f`) was run on the same stored replies, free:

| Half 2 | Before (0.7.0) | After (0.8.0) |
|---|---:|---:|
| Right value shown, of items sent | 24 of 65 (37 %) | **32 of 65 (49 %)** |
| Handled right, all items | 75 of 155 (48 %) | **83 of 155 (54 %)** |
| Missed | 65 | 57 |
| Wrong value / no clear basis | 2 / 13 | 2 / 13 |
| Worth, average of the classes | 76 % | 76 % |
| False PASS if accepted unread | 9 | 10 |

All 8 new values are right and come from repair 3. Repairs 1, 2 and 4 changed no item here, so this test does not show their effect. The better worth compared with CA-127 comes from the documents, not from the repairs.

Development figures on known documents: half 1 from 91 to 112 of 163 handled right (56 % to 69 %), wrong values 10 to 5; the two older sets are unchanged (230 of 300, 200 of 273).

## 5. The errors

**Wrong value shown (2).**

- **The most serious one:** a chlorine limit of 0.1 wt% (1,000 ppm) was shown as 0.1 ppm. The unit stands in the column title, stuck to the name (`chlorinewt%≤`), and was not recognised. (Corrected in CA-129: this report first said that the title was lost.) The number is inside the plausible range, so repair 1 does not stop it. Accepted without reading, it would turn a FAIL into a PASS. It had the warning that no unit is written.
- A temperature range read as such instead of its upper end. It carried several warnings.

**No clear basis (13).** In 9 the document has one column for each thickness and the product is not tied to one; the model took the first. The others: 2 from a table without readable titles, 2 with no unit written near the number.

**Missed (57).**

| Reason | Items |
|---|---:|
| Not sent: the document is a scan | 6 |
| Not sent: a remark such as "for reference only" on the table, one document | 7 |
| Not sent: units or words the rules do not know, several rows or limits, a conflict | 13 |
| Text shown, no value: unit not recognised near the number | 10 |
| Text shown, no value: cut value 5, type 1, other text 1 | 7 |
| Refused: taken for another product 6 (4 in one document), quote not in one row 3 | 9 |
| The model answered "not stated" | 5 |

## 6. Checks before the run

`modules/spec_compliance` 1,135 passed, 2 skipped (34 new tests); `apps/backend` 257 passed, 15 skipped; the nine other components passed (synthetic-data 1 skipped, logistics-collector 2 skipped). Synthetic regression: 25 of 25 groups and the small sets 0 worse. Fault injection: 3,658 wrong answers, 0 without a warning; if accepted unread 11 false PASS.

## 7. Limits

- Goal missed. 32 or 33 of 65 is the same result in practice: the sample is small and there was one run.
- The scorer now accepts "Type 304" as the accepted type "304". This was fixed before the run, with half 1 only.
- Labels were made and checked by AI, not by an expert.
- **All real documents are now used.** Half 2 is development material from here on; proof of a later version needs new documents.
- Not deployed.
