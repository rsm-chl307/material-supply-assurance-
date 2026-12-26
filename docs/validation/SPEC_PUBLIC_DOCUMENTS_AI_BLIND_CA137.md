# Seventh blind test of the AI version: ten new materials, half 1 of the fifth set (CA-137, 2026-12-26)

**Result: goal missed (ADR-050).** The right value was shown for 41 of 102 items (40 %; goal 50 %), and the model called 4 reference values a guarantee (limit 0). The worth of the values reached the goal (79 %). Nothing was used without a person.

**The repairs of CA-134 brought almost nothing on unseen documents:** one right value more than 0.10.0 on the same replies. That report had warned of this.

| Run | |
|---|---|
| Code | extractor 0.11.0, prompt 1.1.0; no change since commit `8129345`, before any label existed |
| Model | gpt-6-luna, effort low; 19 calls, no technical problem |
| Cost | US$0.0122; cap US$0.15, approved by the Owner for this one run |
| Documents | half 1 of the fifth set ([CA-136](SPEC_PUBLIC_TESTSET_V5_CA135.md)): 19 real documents, ten materials, all sent; evidence class `PUBLIC_PROXY` |
| Split | whole documents, none seen before by whoever changed the program; 94 file hashes checked before the run (`truth.jsonl` SHA-256 `43e363ff…`) |
| Command | `scripts/score_labelled_ai.py FOLDER --out data/processed/spec-public-ai-blind-v5-half1 --approved-cap-usd 0.15`, register in `MSA_SCORE_REGISTER`; `--stored` repeats it free |

## 1. All 172 items

| Group | Items | Share |
|---|---:|---:|
| Right value read or shown | 46 | 27 % |
| Needs a person and went to one | 41 | 24 % |
| **Handled right** | **87** | **51 %** |
| Missed: clearly stated, left to a person | 74 | 43 % |
| of these, the text is shown | 32 | |
| Wrong or incomplete value shown | 7 | 4 % |
| Value without a clear basis, shown | 4 | 2 % |
| For comparison: a program that reads nothing | 45 | 26 % |

Of the 127 clearly stated items, 46 were found (36 %).

## 2. Pass rule

| Measure | Result | Met |
|---|---|---|
| 1a Reference value called a guarantee by the model | 4 of 37 (limit 0) | no |
| 1b Wrong value used without a person | 0 | yes |
| 2 Right value shown, of the stated items sent | 41 of 102 (40 %; goal 50 %) | no |
| 3 Worth named right, average of the classes | 79 % | yes |
| 4 Value and worth both right | 37 of 102 | reported |

Measure 3 by class (items, documents): `GUARANTEE` 32 of 40 (12), `TYPICAL` 29 of 37 (8), `NOT_DECLARED` 16 of 25 (7). All 4 reference values called a guarantee are in one Spanish document.

If a person accepted every shown value unread and called open ones a specification: 19 false PASS, 1 false FAIL.

## 3. Four versions on the same replies

For a fair comparison the quotes were matched to their rows again for every version. This gives 0.11.0 two values more than the run itself (43 instead of 41); the result of the test stays 41.

| | 0.8.0 | 0.9.0 | 0.10.0 | 0.11.0 |
|---|---:|---:|---:|---:|
| Right value shown, of 102 | **48** | 41 | 42 | 43 |
| Handled right, of 172 | 92 | 87 | 88 | 89 |
| Missed | 66 | 74 | 73 | 72 |
| Wrong value shown | 8 | 7 | 7 | 7 |
| No clear basis | 6 | 4 | 4 | 4 |
| False PASS if accepted unread | 22 | 19 | 19 | 19 |

0.8.0 shows 6 right values that 0.11.0 does not. In all 6 no unit is recognised beside the number (specific gravity, whiteness, moisture), and 0.8.0 filled in the expected one.

## 4. Why 74 stated items were missed

| Reason | Items |
|---|---:|
| Not sent: words, numbers or disclaimers the rules could not explain | 20 |
| Text shown: unit not recognised | 14 |
| The model answered "not stated" | 12 |
| Text shown: other text beside the number | 11 |
| Refused: taken for another product (2 documents) | 5 |
| Refused: quote not in one row | 5 |
| Text shown: cut value 4, several columns 3 | 7 |

**The model usually finds the number; the program cannot confirm it.** Of the 102 items, the right number is in the model's answer for 79 (77 %): 41 are shown as a value, 28 only as text, 10 are refused. A person who reads the shown text therefore sees the right number for 69 of 102 (68 %). This count compares numbers only, not limit, unit or worth, was made after the run, and does not change the rule.

Causes that cover several items:

- **Limit words and headings in Spanish** (two documents): `mín.`, `máx.`, `Mínimo`, `Máximo`, `TÍPICO`, `GARANTIZADO`. 7 items missed and 4 shown as a single number instead of a limit.
- **Specific gravity or relative density without a unit**, wanted as g/cm³: 5 items.
- **Unit or ≤ ≥ in the label of the row, one column per model:** 6 items of one document; the row with the model names is not recognised as the heading.
- **A range sign lost in the PDF** (a private character instead of "÷"): 4 items of one document.
- Limits of a composition in one row under element names (`60.0 63.0`): 4 items of two documents.

| Language | Documents | Right value shown, of the stated items sent |
|---|---:|---:|
| Chinese or bilingual | 3 | 13 of 15 |
| English only | 13 | 24 of 70 |
| German, Spanish | 3 | 4 of 17 |

Small groups; the documents differ in more than the language.

## 5. Values shown that are not right

- **Wrong or incomplete (7):** four limits of one Spanish document shown as single numbers; a heat deflection temperature by the other load; a purity taken from another line than the limit; an oxalate limit of a neighbouring row. All have at least one warning.
- **No clear basis (4):** tensile and yield strength of brass that depend on size or state (3), and a bulk density offered as density.

## 6. Blind results so far

| Test | Version | Right value shown | Handled right | Reads nothing | Lead |
|---|---|---:|---:|---:|---:|
| CA-121 | 0.5.0 | 18 of 68 (26 %) | 70 % | 66 % | 4 |
| CA-127 | 0.7.0 | 29 of 80 (36 %) | 56 % | 40 % | 16 |
| CA-128 | 0.8.0 | 32 of 65 (49 %) | 54 % | 40 % | 14 |
| CA-131 | 0.9.0 | 37 of 109 (34 %) | 51 % | 32 % | 19 |
| CA-133 | 0.10.0 | 49 of 102 (48 %) | 62.5 % | 37.5 % | 25 |
| **CA-137** | 0.11.0 | 41 of 102 (40 %) | 51 % | 26 % | 24 |

New materials give 26 to 40 %; the two tests near 50 % (CA-128, CA-133) used the same materials as the half that had just been repaired. **For a material the program has never met, about 40 % is the honest expectation today.** The sets differ in difficulty, so this is an indication, not a proof.

## 7. Limits

- One run, 19 documents, labels made by AI and not checked by a person.
- Some labels are judgement calls of the judge (CA-136); one of them, FT-2, is in this half.
- No code was changed; the last full test run is in [CA-134](SPEC_EXTRACTOR_0_11_0.md).
- Half 1 is development material from here on. Half 2 (18 documents) stays locked and unseen.
- Not deployed.
