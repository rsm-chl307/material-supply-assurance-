# Sixth blind test of the AI version: half 2 of the fourth set (CA-133, 2026-12-26)

**Result: goal missed (ADR-050), by two items.** The right value was shown for 49 of 102 items (48 %; goal 50 %, which is 51 items), and the model called 2 reference values a guarantee (limit 0). The worth of the values reached the goal (87 %). Nothing was used without a person.

**The repairs of CA-132 helped on unseen documents:** on the same replies version 0.9.0 shows 39 right values, 0.10.0 shows 49, with the same number of wrong ones.

| Run | |
|---|---|
| Code | extractor 0.10.0, prompt 1.1.0, commit `daf0a13`, tree clean, CI green before the run |
| Model | gpt-6-luna, effort low; 19 calls, no technical problem |
| Cost | US$0.0145; cap US$0.15, approved by the Owner for this one run |
| Documents | half 2 of the fourth set ([CA-130](SPEC_PUBLIC_TESTSET_V4_CA130.md)): 19 real documents, all sent; evidence class `PUBLIC_PROXY` |
| Split | whole documents, none seen before by whoever changed the program; 106 file hashes checked before the run (`truth.jsonl` SHA-256 `1a82072d…`) |
| Command | `scripts/score_labelled_ai.py FOLDER --out data/processed/spec-public-ai-blind-v4-half2 --approved-cap-usd 0.15`, register in `MSA_SCORE_REGISTER`; `--stored` repeats it free |

## 1. All 176 items

| Group | Items | Share |
|---|---:|---:|
| Right value read or shown | 49 | 28 % |
| Needs a person and went to one | 61 | 35 % |
| **Handled right** | **110** | **62.5 %** |
| Missed: clearly stated, left to a person | 58 | 33 % |
| of these, the text is shown | 18 | |
| Wrong or incomplete value shown | 3 | 2 % |
| Value without a clear basis, shown | 5 | 3 % |
| For comparison: a program that reads nothing | 66 | 37.5 % |

Of the 110 clearly stated items, 49 were found (45 %).

## 2. Pass rule

| Measure | Result | Met |
|---|---|---|
| 1a Reference value called a guarantee by the model | 2 of 63 (limit 0) | no |
| 1b Wrong value used without a person | 0 | yes |
| 2 Right value shown, of the stated items sent | 49 of 102 (48 %; goal 50 %) | no |
| 3 Worth named right, average of the classes | 87 % | yes |
| 4 Value and worth both right | 46 of 102 | reported |

Measure 3 by class (items, documents): `GUARANTEE` 16 of 18 (8), `TYPICAL` 54 of 63 (13), `NOT_DECLARED` 10 of 21 (5). In 11 of the 21 undeclared items the model said guarantee.

If a person accepted every shown value unread and called open ones a specification: 13 false PASS, 0 false FAIL.

## 3. Three versions on the same replies

| | 0.8.0 (`c60401e`) | 0.9.0 (`f8fcd3e`) | 0.10.0 (this run) |
|---|---:|---:|---:|
| Right value shown, of 102 | 50 | 39 | **49** |
| Handled right, of 176 | 106 (60 %) | 100 (57 %) | **110 (62.5 %)** |
| Missed | 56 | 68 | 58 |
| Wrong value shown | 4 | 3 | 3 |
| No clear basis | 10 | 5 | 5 |
| False PASS if accepted unread | 16 | 11 | 13 |

- Against 0.9.0: 10 right values gained, none lost, no new wrong one. 8 come from units, 2 from method numbers.
- Against 0.8.0: as many right values, with fewer values that are wrong or without basis (8 instead of 14).
- For the two older versions the quotes were matched to their rows again. For 0.10.0 this gives the figures of the run, except one missed item more with its text shown.

## 4. Why 58 stated items were missed

| Reason | Items |
|---|---:|
| Refused: taken for another product (3 documents) | 21 |
| Text shown: unit not recognised | 10 |
| Not sent: words or units the rules do not know | 8 |
| The model answered "not stated" | 7 |
| Text shown: other text beside the number 4, cut value 3, number not readable 1 | 8 |
| Refused: quote not in one row | 4 |

- **Other product (21).** All three have one cause: a line that names the material or the product family is taken for the title of another product, and everything below it is left out. The lines name a plastic grade (`PA66-GF30`), an alloy (`Sn96.5Ag3.0Cu0.5`) and a series whose members include our product. By one reader's count about 14 of the 21 answers held the right number; the others were incomplete or from the wrong condition.
- **Units (10).** `wt%` in the next cell, "% max." in a label with a star, `W/(m⋅K)`, `Ohm-m`.
- Digits set apart (`5 . 5 - 8 . 5`) and a table whose columns are lost (4 items of one document) are not read.

## 5. Values shown that are not right

- Wrong or incomplete (3): two service temperatures shown as the whole range instead of the upper end, and a resistivity of 10¹³ shown as 1013 because the raised exponent is lost in the text. All three have the warning that the value is implausible.
- No clear basis (5): the document gives only other test conditions, or several values. **Two of the five have no warning about the condition or the second value:** one thermal conductivity by two methods has no warning at all, one elongation only that it was read in another form. The new warning of CA-132 did not appear in either.

## 6. Blind results so far

| Test | Version | Right value shown | Handled right | Reads nothing |
|---|---|---:|---:|---:|
| CA-121 | 0.5.0 | 18 of 68 (26 %) | 70 % | 66 % |
| CA-127 | 0.7.0 | 29 of 80 (36 %) | 56 % | 40 % |
| CA-128 | 0.8.0 | 32 of 65 (49 %) | 54 % | 40 % |
| CA-131 | 0.9.0 | 37 of 109 (34 %) | 51 % | 32 % |
| **CA-133** | 0.10.0 | 49 of 102 (48 %) | 62.5 % | 37.5 % |

The sets differ in difficulty, so the rows are not a clean series; section 3 is. The lead over reading nothing is 25 points, the largest so far.

## 7. Limits

- One run, 19 documents, labels made by AI and not checked by an expert. 48 % and the goal of 50 % cannot be told apart with 102 items; the rule is still missed.
- The same nine materials as half 1, which was used for the repairs. The documents are new, the item names are not.
- No code was changed for this report; the last full test run is in [CA-132](SPEC_EXTRACTOR_0_10_0.md).
- Half 2 is development material from here on. **No unseen real documents are left.**
- Not deployed.
