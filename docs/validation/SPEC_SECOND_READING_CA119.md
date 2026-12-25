# SPEC AI version: the class "not declared" and a second reading of values (CA-119, 2026-12-25)

**Result.** On the known public documents the right value is now shown for 51 of 93 items (55 %; CA-117: 26, CA-116: 5). **This is a development figure:** the rules were written while looking at these documents. The blind result stays CA-116 (goal missed). No wrong value is used without a person. Not deployed. Cost US$0.

## 1. What changed

- **Prompt 1.1.0:** new role `NOT_DECLARED`; `SPECIFICATION_LIMIT` and `MEASURED_RESULT` only for certificates; the role follows the words of the document, not its kind. **Its effect is unknown** until a paid run: all stored replies answer prompt 1.0.0. They stay usable for replay (`EARLIER_VERSIONS`); a new question is only asked with 1.1.0.
- **Pass rule:** `spec_compliance.llm_fallback.worth` computes the four measures of ADR-050; `scripts/score_labelled_ai.py` reports them.
- **Second reading** (`llm_fallback/spelling.py`): only if the strict parser refuses a value, and always with the warning `READ_AS`.

| Written | Read as |
|---|---|
| `75-95`, `0.4 - 0.8` | a range, if the second number is larger |
| `4mm2`, `1500V DC`, `-0.30%/°K` | 4 mm², 1500 V, -0.30 %/°C |
| `≥1.0 × 1015 Ω·cm` | 10^15, only for a resistivity |
| `130±10%µm` | 130 ± 13 µm |
| `≤1.5% (120 °C, 3 min)` | ≤ 1.5 %; only if the brackets hold nothing but test conditions |
| `182.2mmx182.2mm±0.5mm` | 182.2 ± 0.5 mm, only for equal sides |
| `IP68(In potting)` | IP68, if it is the only known type in the text |
| unit in a column without a title | that unit |

- **The same value twice in one row** is shown with the warning `VALUE_REPEATED`.
- **Still refused:** lists (`20A, 25A, 30A`), garbled signs (`;:::: 91`), two different sides (a first version guessed the longer side as length and was wrong on 2 documents), several properties in one text.

## 2. Free replay (replies to prompt 1.0.0)

| Set | Items | Right shown: CA-117 | Now | Wrong shown | Used without a person, wrong |
|---|---:|---:|---:|---:|---:|
| Public documents, known | 93 | 26 | 51 (55 %) | 3 → 5 | 0 |
| Synthetic blind set, known | 472 | 438 | 440 (93 %) | 1 → 1 | 0 |

If a person accepts everything unread, the public set gives 3 false PASS (CA-117: 2). The third is a value without a direction of shrinkage.

Trial of the pass rule on the known public set (old labels, no `NOT_DECLARED` items): worth `GUARANTEE` 39 of 76, `TYPICAL` 16 of 17, average 73 %; both right 33 of 93. The four items of the two newly readable PDFs have no stored reply and count as wrong.

## 3. Fault injection, repeated (method: CA-117)

| | Wrong answers | Refused | Shown with a warning or question | Without any | Used without a person | False PASS if unread |
|---|---:|---:|---:|---:|---:|---:|
| Synthetic | 3,190 | 2,950 | 240 | 0 | 0 | 6 |
| Public | 685 | 664 | 21 | 0 | 0 | 10 |

## 4. Tests

`check_all.sh modules/spec_compliance`: 1,034 passed, 2 skipped (local database). `apps/backend`: 255 passed, 15 skipped (local database). Website: 107 passed, type check and lint clean. The extraction rules did not change, so the 4,954-document regression was not repeated.
