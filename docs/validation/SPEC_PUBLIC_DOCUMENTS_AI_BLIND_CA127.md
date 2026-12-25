# Third blind test of the AI version: ten other materials, half 1 (CA-127, 2026-12-25)

**Result: goal missed (ADR-050).** Nothing was used without a person. Compared with a program that reads nothing, the review is 16 points better; in the second blind test it was 4 points. The materials differ, so the two tests cannot be compared directly.

| Run | |
|---|---|
| Code | commit `af4621f`, extractor 0.7.0, prompt 1.1.0, frozen before the run |
| Model | gpt-6-luna, effort low; 17 calls, no technical problem |
| Cost | US$0.0122 (approved cap US$0.10) |
| Documents | half 1 of the third set: 18 real documents of ten materials, 17 sent; evidence class `PUBLIC_PROXY` |
| Split | whole documents, none seen before; labels locked (`truth.jsonl` SHA-256 `7954dc16…`) |

## 1. All 163 items

| Group | Items | Share |
|---|---:|---:|
| Right value read or shown | 30 | 18 % |
| Needs a person and went to one | 61 | 37 % |
| **Handled right** | **91** | **56 %** |
| Missed: clearly stated, left to a person | 58 | 36 % |
| of these, the text is shown | 32 | |
| Wrong value shown | 10 | 6 % |
| Value without a clear basis, shown | 4 | 2 % |
| For comparison: a program that reads nothing | 65 | 40 % |

Of the 98 clearly stated items, 30 were found (31 %).

## 2. Pass rule

| Measure | Result | Met |
|---|---|---|
| 1a Reference value called a guarantee by the model | 9 of 39 (limit 0) | no |
| 1b Wrong value used without a person | 0 | yes |
| 2 Right value shown, of the stated items sent | 29 of 80 (36 %; goal 50 %) | no |
| 3 Worth named right, average of the classes | 55 % | no |

Measure 3 by class: `GUARANTEE` 14 of 26, `TYPICAL` 22 of 39, `NOT_DECLARED` 7 of 12 (3 documents only).

What the program did with the 9 reference values: 3 were corrected to "reference value", 3 left the worth to the person, 2 were text only. **One was shown as a guarantee**, with warnings. The 9 are in two documents (5 and 4).

If a person accepted every shown value unread and called open ones a specification: 8 false PASS and 1 false FAIL.

## 3. The 10 wrong values

| Cause | Items | Note |
|---|---:|---|
| Typical column read instead of the specification column beside it | 5 | one document; the number is in the document and is shown as a reference value, but the guaranteed limit is missed |
| **Wrong unit** | 4 | the number is shown with the unit of the item although the document uses another one |
| Minimum shown as a single number | 1 | number right |

The four unit errors come from the change of CA-125 that offers a value without a unit with the unit of the item. All four carried two strong warnings (unit not written, outside the plausible range). **A value with both warnings should not be offered at all.**

## 4. The 58 missed values

| What happened | Items |
|---|---:|
| Text shown, no value made of it | 32 |
| Not sent to the AI: the rules read the row but could not explain a word, a unit or a conflict | 17 |
| The model answered "not stated" or "unclear" | 5 |
| Refused | 4 |

The largest reasons for "text only":

- No unit in the answer (10); in most of them the document gives the unit beside the number or in the row title.
- The value is cut or stands with other words (12).
- Types and classes: new materials have no list of known types (4).

In several of the 58, the document uses a unit such as cP, g/ml, Kgf/cm² or lb/in³; whether the unit itself is the cause was not checked for each one. One document with six stated values was not sent at all.

## 5. Limits

- One run, 18 documents. One document can move a class or a material by many points.
- Labels were made and judged by AI models of one family, not by an expert.
- Half 1 is now development material. **Half 2 (17 documents) is the only unused real set.**
- The causes were found by one reader after the run.
