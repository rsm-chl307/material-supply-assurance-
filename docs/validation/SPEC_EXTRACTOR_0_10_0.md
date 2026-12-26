# Extractor 0.10.0: five repairs after the fifth blind test (CA-132, 2026-12-26)

**These are development figures, not a blind result.** All documents were known; the stored replies of the model were scored again, free. Proof needs unseen documents. Decision: ADR-056. Not deployed.

## 1. What changed

1. **Units printed beside the number in an unusual form are recognised:** `gm/cm3`, `g /cm3`, `g/cm 3`, `kJ/m 2`, `[oC]`, `0C`, `o C`, and a cell that holds only `C` for an item in °C. A title such as "Loss % max." gives its unit too, and the titles of lines set in columns and of two tables side by side are found. **A unit that is not written is still never filled in.**
2. **A test method number is not a product.** `D1512` counts as a method only in a column called method, standard, norm or ASTM, in a document that names ASTM and has a second number of its kind. A sentence such as "QX-10 is typically used in:" is no longer taken for the title of another product's card.
3. **New warning `OTHER_TEST_CONDITION`:** another row gives the item under a different condition, for example 1.8 MPa and 0.45 MPa. The program does not choose; it does not know the usual test of an item.
4. **Limits and tolerances in another cell are read with the number:** columns "Minimum" and "Maximum", a column "Tolerance", and a limit word at the end of the row label.
5. **Number spellings:** `3,8 - 4,3`, `130 Min MPa`, a star after a number, and `61 HB` for an item named Brinell hardness (another scale stays refused).

Also: one title over several filled columns ("Typical value" above three sizes) no longer hides that there are several columns.

Every value read this way carries a warning and waits for a person.

**Tried and dropped:** adding a limit word that the model left out in the same sentence. It gained one value and weakened a check that three existing tests protect.

## 2. Results on known documents

Same replies, old and new code, full breakdown of all items:

| Set | Items | Right value | Rightly to a person | Missed | Wrong value | No clear basis | Handled right | Reads nothing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CA-116 | 273 | 56 → 56 | 145 → 145 | 65 → 65 | 2 → 2 | 5 → 5 | 74 → 74 % | 55 % |
| CA-121 | 300 | 44 → 45 | 187 → 187 | 58 → 57 | 0 → 0 | 11 → 11 | 77 → 77 % | 66 % |
| CA-127 | 163 | 54 → 54 | 59 → 60 | 40 → 40 | 4 → 4 | 6 → 5 | 69 → 70 % | 40 % |
| CA-128 | 155 | 41 → 43 | 61 → 61 | 51 → 49 | 1 → 1 | 1 → 1 | 66 → 67 % | 40 % |
| **CA-131** | 176 | **38 → 75** | 53 → 52 | 75 → 42 | 7 → 3 | 3 → 4 | **52 → 72 %** | 32 % |
| All | 1,067 | 233 → 273 | 505 → 505 | 289 → 253 | 14 → 10 | 26 → 26 | 69 → 73 % | |

- No right value was lost in any set. One value was newly shown for an item that the document does not state (a "% max." of another property), with a warning that it is implausible.
- **37 of the 40 new right values are in CA-131, the set the repairs were made for; the four other sets gained 3.** The effect on unseen documents will be clearly smaller than 38 → 75. CA-129 showed the same pattern and then lost ground on new documents. This time no check became stricter except the one for several columns.
- The old column differs from the blind report by one item (38, not 37 right), because the comparison matches the quotes to the rows again. CA-121 uses its first replies, without the two documents asked again in CA-123, so its figure is 3 below the one in the CA-129 report.

**What a person must still catch.** If every shown value of the CA-131 set were accepted unread, 16 false PASS would result (before: 5). In all 11 new cases the number is right, but the supplier does not guarantee it: it is a reference value or its worth is not declared. The model still calls 8 reference values a guarantee. Without a person nothing wrong is used.

The heat deflection temperature at 1.8 MPa is still shown instead of the one at 0.45 MPa, now with the new warning.

Still held back in the CA-131 set, among stated items: several columns 8, cut 6, unit 6, other text 4, category 2, other product 2 (rightly), quote not in the row 1.

## 3. Checks

- `modules/spec_compliance` 1,177 passed, 2 skipped (30 new tests, no existing test changed); `apps/backend` 257 passed, 15 skipped; the nine other components passed (synthetic-data 1 skipped, logistics-collector 2 skipped).
- Synthetic regression: 25 of 25 groups and the small sets 0 worse.
- Fault injection: 3,661 wrong answers, 0 without a warning; if accepted unread 10 false PASS (0.9.0: 10).
- Website: 108 tests, type check and lint passed.

## 4. Limits

- The gain on unseen documents is unknown. Half 2 of the fourth set (19 documents) is still unseen; scoring it needs Owner approval.
- Not repaired on purpose: documents with several columns, scans, values that the model cut.
- The website has the two texts of the new warning locally (`feat/specguard`); nobody has tried them in the browser.
