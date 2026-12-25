# Second blind test of the AI version on public documents (CA-121, 2026-12-25)

**Result: goal missed on all three limits of ADR-050.** The right value was shown for 18 of 68 items (26 %; limit 50 %). No wrong value was shown for a stated item, and none was used without a person.

## 1. Configuration

- 26 locked documents ([CA-120](SPEC_PUBLIC_TESTSET_V2_CA120.md)), truth `ad8b8a75…`; evidence class `PUBLIC_PROXY`. Unseen by the program and its author.
- Model `gpt-6-luna`, effort `low`, prompt 1.1.0, extractor 0.5.1, checks frozen at `802bd86`. Run once, 21 calls, no problems. Cost US$0.0172 (approved cap US$0.15).
- Command: `scripts/score_labelled_ai.py FOLDER --out data/processed/spec-public-ai-blind-ca121 --approved-cap-usd 0.15`; `--stored` repeats the scoring for free.

## 2. Pass rule

| # | Measure | Result | Limit | |
|---|---|---:|---:|---|
| 1a | Reference values that the model called a specification | 1 of 13 | 0 | missed |
| 1b | Wrong AI values used without a person | 0 | 0 | met |
| 2 | Right value shown | 18 of 68 (26 %) | 50 % | missed |
| 3 | Worth, average of two classes | 65 % | 70 % | missed |
| 4 | Value and worth right | 11 of 68 (16 %) | reported | |

| Worth | Items | Documents | Right | Called a specification |
|---|---:|---:|---:|---:|
| `GUARANTEE` | 37 | 15 | 28 (76 %) | 28 |
| `TYPICAL` | 13 | 4 | 7 (54 %) | 1 |
| `NOT_DECLARED` | 18 | 12 | 9 (50 %) | 8 |

- The value behind 1a (A-102 magnesium) was refused by the checks, so nobody would have seen it. Measure 1 counts it all the same. The disclaimer covers the whole document; the row itself says "min.".
- **Whole documents:** of all 109 stated items, the AI shows 18 right and the rules read 2 right: 20 (18 %).
- 24 values were shown, every one with a warning or a question: 18 right, 6 where the document itself is ambiguous (label `UNCLEAR`).
- If a person accepted everything unread: 6 false PASS. Five have the right number but no promise behind it; one (A-101 yield) is one of several possible values.

## 3. Comparison

| | CA-116 | CA-121 |
|---|---:|---:|
| Documents (sent) | 24 | 26 (21) |
| Right value shown | 5 of 89 (6 %) | 18 of 68 (26 %) |

Better, but the documents differ, so the difference is not a measured effect of the changes. On the known documents the same checks gave 55 %: **about half of that figure came from adapting to those documents.**

## 4. Why 50 items were not shown right

| Cause | Items |
|---|---:|
| The model said "not stated" | 7 |
| The model answered, the checks refused | 43 |

By a reading of the answers after the run (done by the main agent, not an official measure), the model had the right value for about 56 of 68 items; about 38 right answers were refused.

| Check | Refused | What the documents look like |
|---|---:|---|
| `ROW_IS_A_HEADING` | 8 | a row with a value was taken for a heading; six are one document |
| `UNIT_NOT_WRITTEN` | 8 | unit in another cell or split (`μ m`), or named once for the whole table |
| `VALUE_HAS_OTHER_TEXT` | 7 | `△YI ≤5`, `TUV/UL:1500V`, a split superscript `10 1 5` |
| `OTHER_PRODUCT_OR_LOT` | 5 | four are one document |
| `VALUE_CUT` | 4 | |
| `VALUE_UNPARSEABLE` | 3 | `75%~90%`, `4-6mm2` |
| `QUOTE_NOT_IN_ROW` | 3 | |
| Others | 5 | |

- **Six of the seven "not stated" are one document (E-101):** the PDF reader lost item names and values of the table, so the model never saw them. The seventh is J-102.
- **The second reading of CA-119 helped once** (`READ_AS`): new documents bring new spellings.
- **Five documents were taken for scans and not sent (19 stated items).** At least four have a text layer with the values in it.

## 5. Two wrong readings by the rules, without the AI

The rules read four stated items; two were wrong. Neither led to PASS or FAIL (`NEEDS_REVIEW`).

- E-103 volume resistivity: read as `≥ 1`, the power of ten was lost.
- J-104 flammability: taken from another product in the same document. The value happens to be the same.

A third item, J-104 protection class, was decided FAIL with a value of another product (label: a person). No false PASS.

Repaired in CA-122: [extractor 0.6.0](SPEC_EXTRACTOR_0_6_0.md). The figures of this report do not change.

## 6. Limitations

- 68 items in 21 documents; `TYPICAL` rests on 4 documents.
- Labels were made by AI annotators, not by specification experts.
- These documents are now known: from here on they serve development only. Another version needs new unseen documents.
