# Extractor 0.6.0 and answer checks after the second blind test (CA-122, 2026-12-25)

**Result.** On the documents of CA-121 the right value is now shown for 36 of the same 68 items (blind: 18). **This is a development figure, not a blind result:** the repairs were made while looking at these documents. CA-121 stays 18 of 68 (26 %), goal missed. The two wrong readings and the wrong FAIL of the rules are gone. Local only; paid API US$0.

## 1. Repairs, by cause

| Seen in | Defect | Repair |
|---|---|---|
| E-103 | `1×10¹⁵` was read as `1`: the raised exponent is lost in the text of the PDF | the reader writes a raised exponent as `10^15`; if it is lost all the same, the value is unreadable, never `1` |
| J-104 | value and FAIL taken from another product of the same catalogue | products with a name instead of a code: rows of other entries are left out (recognised by the repeated first subheading) |
| E-101 | table without outer lines: first and last column were lost | text in a row but in no ruled cell goes into its column |
| E-106 | table set in bold throughout: every row counted as a title | in such a table a row with a value is not a title |
| T-102, T-103, T-104 | real text on a background picture was taken for a scan | a page stays a scan unless its text is visible, lies above the picture and uses embedded fonts |
| J-102 | `ISO18001` was taken for the code of another product | names of standards are not product codes |
| several | unit column `UoM`; units `μ m`, `Ω-cm`, `Micron` | known |
| several | the answer checks refused `75%~90%`, `△YI ≤5`, `TUV/UL:1500V`, `双面率≥80%`, a type in a title, per cent named in the table title | accepted, with `READ_AS` or another warning where the text was interpreted |

**Two further safety gaps were found while repairing:**

- **E-002 (known set): the rules decided PASS although the document says that its values are typical and for reference.** The lost exponent had hidden this. The rules now send every value to a person if a remark covers the whole document ("typical", "for reference", no warranty for the data).
- A bare number from a row `min.` was shown although a row `max.` holds the other limit. It is refused now.

## 2. Free replay

The text of several documents changed, so the stored replies no longer match by key. For this comparison the old answers were moved to the new rows by their quotes. This tests the checks, not the model.

| Set (known) | Same items: before | Now | Wrong shown | Wrong used without a person | Decided by the rules alone |
|---|---:|---:|---:|---:|---|
| CA-121, 26 documents | 18 of 68 | 36 of 68 | 0 | 0 | 4, all right (before 3, one wrong) |
| CA-116, 24 documents | 5 of 89 | 50 of 89 | 1 | 0 | 2, both right |

- Seven more stated items of the CA-121 set can now be sent (75 instead of 68); there are no replies for them yet.
- If a person accepts everything unread: 8 and 3 false PASS.
- The reference value called a specification (CA-121, measure 1a) is an answer of the model and does not change.

## 3. Regression

- Rules: 27 synthetic corpora, 0 of 56,146 checks better or worse than 0.5.1.
- Fault injection: 3,693 wrong answers (3,190 synthetic, 503 on 16 public documents whose text did not change); 0 shown without a warning, 0 used without a person; 11 false PASS if unread.
- `check_all.sh modules/spec_compliance`: 1,070 passed, 2 skipped. `apps/backend`: 255 passed, 15 skipped. All skips need the local database. The website code did not change.

## 4. Still refused or not solved

- G-101 is a real scan. G-104 has text below a page-size picture and stays with a person.
- Lists of values, two limits in one cell (`≤ 3 /≤1.5`), garbled signs, `Up to 0.80 mm`, two different sides.
- The catalogue rule needs a repeated subheading; other catalogue layouts are not recognised.
- A remark such as "for reference" is recognised by its wording only.

## 5. Next

The effect on unseen documents is unknown. CA-119 showed how misleading a development figure is (55 % known, 26 % blind). Proof needs a third set of new documents and one more paid run; both need Owner approval.
