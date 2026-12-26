# Extractor 0.11.0: three repairs after the sixth blind test (CA-134, 2026-12-26)

**These are development figures, not a blind result.** All documents were known; the stored replies of the model were scored again, free. Decision: ADR-057. Not deployed.

## 1. What changed

1. **The name of a material or a series is no longer taken for another product's title** (`v3/layouts.py`, also changes the rules version). Not a title of another product:
   - a part of our product's name, or its name with more words, compared by whole words (`HG-32` is not `HG-320`);
   - a Chinese sentence that begins with a code, and a British postcode;
   - the only code in the document, above the first table, if our product is named there as a title too. The code must stand before our name or be a common name of a material (`PA66-GF30`, `SAC305`), and may not be a sibling (`HG-330` for `HG-320`).
2. **More unit spellings,** each with a warning: `wt%`, `(% max.)`, `W/(m⋅K)`, `Mil.`, `volts/mil`, `Ohm.cm`, `Ohm-m` (converted), `60 [-]`, and torn decimal points (`5 . 5 - 8 . 5`). A unit that is not written is still never filled in. **New refusal:** a resistivity such as `1013` or `>1010` may be 10¹³ or 10¹⁰ with its raised figure lost; only the text is shown.
3. **A second value for the same item gives a warning** also if its unit stands behind another cell, its label is torn (`Thermal C onductivity`) or our number is one end of its range.

## 2. Results on known documents

Same replies, 0.10.0 and 0.11.0:

| Set | Items | Right value | Rightly to a person | Missed | Wrong value | No clear basis | Handled right |
|---|---:|---:|---:|---:|---:|---:|---:|
| CA-116 | 273 | 56 → 56 | 145 | 65 → 65 | 2 → 2 | 5 | 74 % |
| CA-121 | 300 | 45 → 45 | 187 | 57 → 57 | 0 → 0 | 11 | 77 % |
| CA-127 | 163 | 54 → 54 | 60 | 40 → 40 | 4 → 4 | 5 | 70 % |
| CA-128 | 155 | 43 → 43 | 61 | 49 → 49 | 1 → 1 | 1 | 67 % |
| CA-131 | 176 | 75 → 75 | 52 | 42 → 42 | 3 → 3 | 4 | 72 % |
| **CA-133** | 176 | **49 → 68** | 61 | 58 → 38 | 3 → 4 | 5 | **62.5 → 73 %** |
| All | 1,243 | 322 → 341 | 566 | 311 → 291 | 13 → 14 | 31 | 71 → 73 % |

- **All 19 new right values are in the set the repairs were made for; the other five sets did not change at all.** That is weaker support than CA-132 had (3 of 40 elsewhere). The repairs answer rare layouts, so a small effect on new documents must be expected.
- No right value was lost.
- Wrong values in CA-133: one gone (the lost power of ten), two new. Both come from documents that were refused as a whole before: a water absorption under another condition, with a warning about the second value, and a melting range instead of its upper end, with other warnings.
- The new warning about a second value appeared on 5 more shown items. All 5 are wrong or without a clear basis; no right value got it.
- If every shown value of CA-133 were accepted unread: 21 false PASS (before 13). As before, a person has to confirm the worth of each value.

## 3. Checks

- `modules/spec_compliance` 1,210 passed, 2 skipped (33 new tests, no existing test changed); `apps/backend` 257 passed, 15 skipped; the nine other components passed (synthetic-data 1 skipped, logistics-collector 2 skipped).
- 26 of 26 corpus runs 0 worse. Fault injection: 3,661 wrong answers, 0 without a warning; if accepted unread 10 false PASS, as with 0.10.0.
- An existing test found a hole in the first form of repair 1: a code *below* our product's title may begin the sheet of another product. The rule was made stricter; the test was not changed.
- The website needs no change: there is no new warning code.

## 4. Limits

- The gain on unseen documents is unknown. Documents for a fifth set are being collected ([ADR-052](../../DECISION_LOG.md)); its items were fixed before the search.
- Alloy compositions (`Sn96.5Ag3.0Cu0.5`) are not taken apart into silver and copper; only the text is shown.
- Not repaired: several columns, cut values, items the rules never send to the model (10 in CA-133).
