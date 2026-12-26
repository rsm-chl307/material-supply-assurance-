# Fifth blind test of the AI version: nine new materials (CA-131, 2026-12-26)

**Result: goal missed (ADR-050).** The right value was shown for 37 of 109 items (34 %; goal 50 %), and 8 reference values were called a guarantee by the model (limit 0). The worth of the values reached the goal (90 %). Nothing was used without a person.

**The repairs of CA-129 made this result worse in one respect:** on the same replies version 0.8.0 shows 49 right values, 0.9.0 shows 37. In return 0.9.0 shows fewer wrong ones (7 instead of 13). Version 0.8.0 would have missed the goal too (45 %).

| Run | |
|---|---|
| Code | extractor 0.9.0, prompt 1.1.0; no change since commit `f8fcd3e`, checked before the run |
| Model | gpt-6-luna, effort low; 18 calls, no technical problem |
| Cost | US$0.0127; cap US$0.15, approved by the Owner for this one run |
| Documents | half 1 of the fourth set ([CA-130](SPEC_PUBLIC_TESTSET_V4_CA130.md)): 19 real documents, 18 sent (one was taken for a scan); evidence class `PUBLIC_PROXY` |
| Split | whole documents, new materials, none seen before; labels locked (`truth.jsonl` SHA-256 `3e43fd14…`) |
| Command | `scripts/score_labelled_ai.py FOLDER --out data/processed/spec-public-ai-blind-v4-half1 --approved-cap-usd 0.15`, register in `MSA_SCORE_REGISTER`; `--stored` repeats it free |

## 1. All 176 items

| Group | Items | Share |
|---|---:|---:|
| Right value read or shown | 37 | 21 % |
| Needs a person and went to one | 53 | 30 % |
| **Handled right** | **90** | **51 %** |
| Missed: clearly stated, left to a person | 76 | 43 % |
| of these, the text is shown | 46 | |
| Wrong or incomplete value shown | 7 | 4 % |
| Value without a clear basis, shown | 3 | 2 % |
| For comparison: a program that reads nothing | 56 | 32 % |

Of the 120 clearly stated items, 37 were found (31 %).

## 2. Pass rule

| Measure | Result | Met |
|---|---|---|
| 1a Reference value called a guarantee by the model | 8 of 63 (limit 0) | no |
| 1b Wrong value used without a person | 0 | yes |
| 2 Right value shown, of the stated items sent | 37 of 109 (34 %; goal 50 %) | no |
| 3 Worth named right, average of the classes | 90 % | yes |
| 4 Value and worth both right | 33 of 109 | reported |

Measure 3 by class (items, documents): `GUARANTEE` 30 of 31 (8), `TYPICAL` 52 of 63 (11), `NOT_DECLARED` 11 of 15 (5).

Measure 5, answers that carry a value: 37 right and shown; 10 shown without support in the label; 18 refused, of which 3 rightly and 15 although the number was right (compared by one reader, not yet a formal result); 51 shown as text only.

If a person accepted every shown value unread and called open ones a specification: 5 false PASS, 0 false FAIL.

## 3. Three versions on the same replies

| | 0.7.0 (`af4621f`) | 0.8.0 (`c60401e`) | 0.9.0 (this run) |
|---|---:|---:|---:|
| Right value shown, of items sent | 34 of 109 | **49 of 109** | 37 of 109 |
| Handled right, all items | 86 of 176 (49 %) | 101 (57 %) | 90 (51 %) |
| Missed | 76 | 58 | 76 |
| Wrong value shown | 10 | 13 | **7** |
| No clear basis | 4 | 4 | 3 |
| False PASS if accepted unread | 11 | 12 | **5** |

- **CA-128 helped on unseen documents:** 15 more right values, 3 more wrong ones.
- **CA-129 is a trade:** 12 right and 6 wrong values are gone, 1 value without a basis too. "Never fill in a missing unit" removed 11 of the 12 right ones. In 7 of these 11 the unit is printed in the next cell, but in a spelling the program does not know.
- The development figure of CA-129 (half 2 from 83 to 102 of 155) did not carry over. It came from the documents the repairs were made on.

## 4. Why 76 stated items were missed

| Reason | Items |
|---|---:|
| Text shown: unit not recognised | 23 |
| Text shown: several columns, one not clearly ours | 8 |
| Text shown: cut value 6, other text beside the number 5, type 2, number not readable 2 | 15 |
| Refused: taken for another product | 14 |
| Refused: quote not in one row | 3 |
| Not sent: taken for a scan (1 document) | 6 |
| Not sent: units or words the rules do not know | 5 |
| The model answered "not stated" | 2 |

- **Units (23).** Mostly the unit stands beside the number: `gm/cm3`, `kg/cm 2` and `g/cm 3` (superscript torn off), `0C`, `o C`, a lone `C` whose degree sign was lost, `[oC]`, `% Present` in a title.
- **Other product (14).** 9 in one document, whose whole specification was taken for another product. 3 in one document, where the test method `D1512` was read as a product code. In the last 2 the model had taken the neighbouring alloy, so the refusal was right.
- **Numbers.** `3,8 - 4,3` with decimal commas is not read. `190 / 127` (dry / conditioned) is not taken apart.

Only 2 of 76 are "not stated" answers of the model. The other causes lie mostly in the program.

## 5. Errors to take seriously

- **Wrong test condition (1).** A heat deflection temperature was taken from the row for 1.8 MPa instead of 0.45 MPa: 69 °C instead of 115 °C. No warning names the condition.
- **Limits lost (4).** A range became its lower end, a maximum became a plain number, and two values lost their tolerance (10 % and 5 %), which stands in the next cell.
- **Others (2).** A value of a different product variant; a melting range instead of its upper end.
- **Reference called a guarantee (8).** 6 in one document: its remark "indicative only" lost the letters "ti" in the text layer (`indica ve`), so neither program nor model saw the usual wording. 2 in one solder document. Two of the 8 were shown, both with warnings.

## 6. Blind results so far

| Test | Version | Right value shown | Handled right | Reads nothing |
|---|---|---:|---:|---:|
| CA-121 | 0.5.0 | 18 of 68 (26 %) | 70 % | 66 % |
| CA-127 | 0.7.0 | 29 of 80 (36 %) | 56 % | 40 % |
| CA-128 | 0.8.0 | 32 of 65 (49 %) | 54 % | 40 % |
| CA-131 | 0.9.0 | 37 of 109 (34 %) | 51 % | 32 % |

The sets differ in difficulty, so the rows are not a clean series; section 3 is.

## 7. Limits

- One run, 19 documents, labels made by AI and not checked by an expert.
- No code was changed and no component test was run for this report; the last full run is in [CA-129](SPEC_EXTRACTOR_0_9_0.md).
- Half 1 is development material from here on. **Half 2 (19 documents) is unscored and unseen.**
- Not deployed.
