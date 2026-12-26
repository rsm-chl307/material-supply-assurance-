# Extractor 0.12.0: three repairs after the eighth blind test (CA-141, 2026-12-26)

**On the 37 known documents of the fifth set, 280 of 335 items are now handled right (84 %), before 258 (77 %). No right value was lost.** The stored replies were used again: free, no call to the model.

**A development result, not a blind one.** The repairs were made for these documents (`PUBLIC_PROXY`). The official result of the second design stays [CA-140](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA140.md): 60 of 89 right values, 79 % handled right.

## 1. What was wrong and what changed (ADR-060)

| | Cause in the document | Change |
|---|---|---|
| 1. A result shown as a promised limit (PV-3) | "≥" stands in the name of the row; the row holds the grade limits and a result; the AI joined the sign with the result | If the limit sign stands only in the name and the row holds another number, the limit is ours only if the title of our column says so or names our product. Otherwise only the text is shown (`LIMIT_OF_OTHER_COLUMN`) |
| 2a. Own rows taken for another product (IP-2) | lines drawn with "____" were read as a repeated subheading, as in a catalogue | a heading without a letter or digit is no title |
| 2b. The same (FT-3) | the version mark "V5 (11/24)" was read as a product code | a version followed by a date in brackets is no product; "V5" alone still is |
| 3. Unit not readable | "% w/w" torn into three lines (CA-3); spellings `Kg/cm2`, `Kj/m2`, `kPa`, `w%`, `g/cm2`; colour scales `APHA`, `Pt/Co`; `g/cm 3` | read, with the note `READ_AS`; "% /" only with a lone "w" above and below, because "%/K" is something else |

Also repaired, because it hid a value of FT-3: "1.10 mm (±5 %)" was refused as two units that contradict each other.

Correction: the report of CA-140 said for CA-3 that unit and limit stand in one cell. They do not; the unit was torn apart.

2a and 2b change the rules version too. 1 and "% /" concern the second design only.

## 2. Result, second design

| Group | Half 1 (172) | Half 2 (163) | Both (335) | Reads nothing |
|---|---:|---:|---:|---:|
| Right value read or shown | 87 → 92 | 63 → 77 | 150 → 169 | 0 |
| Needs a person and went to one | 43 → 43 | 65 → 68 | 108 → 111 | 119 |
| **Handled right** | 130 → 135 | 128 → 145 | **258 → 280 (84 %)** | 119 (36 %) |
| Missed | 39 → 34 | 24 → 9 | 63 → 43 | 216 |
| Wrong or incomplete value shown | 1 → 1 | 2 → 3 | 3 → 4 | 0 |
| Value without a clear basis | 2 → 2 | 9 → 6 | 11 → 8 | 0 |

- **The three results of PV-3 are no longer shown as limits.** The new check cost no right value on these 37 documents.
- **One new wrong value:** the boiling range of IP-2. The document gives the two limits in two rows; the AI took one. The document was refused as a whole before. It has only a light note.
- Pass rule for orientation: right value shown 87 of 127 and 74 of 89. In half 1 the model still calls 4 reference values a guarantee (CC-3); no repair was made for that.
- Shown values that are not right: 6 of 12 have an alarm, 6 only a light note. The levels remain no sign of safety. If everything were accepted unread, 19 items would give a PASS although a person has to decide (before 22).

## 3. First design, which the website uses

Seven known sets, 1,415 items, same replies, 0.11.0 and 0.12.0: six sets unchanged, the known half 1 gains 2 right values (AB-2, FT-4) by the new unit spellings. No item got worse. Half 2 was never run with the first design.

## 4. Deliberately wrong answers

Three random series on both halves, 3,794 wrong answers: 614 shown with an alarm, 29 with only a note, none without a warning, none used without a person. This does not cover errors of meaning such as PV-3; that one has its own test now.

## 5. Checks

- `modules/spec_compliance` 1,243 passed, 2 skipped (10 new); synthetic-data 322 passed, 1 skipped; `apps/backend` 257 passed, 15 skipped; the eight other components 410 passed, 2 skipped; none failed; no existing test changed.
- 26 of 26 corpora 0 worse. Fault injection on the first design as before (3,661 wrong answers, none without a warning).
- Command: `scripts/score_labelled_ai.py FOLDER --design fields --stored --out …`. Cost US$0.

## 6. What is still missed (43) and limits

- 17 times the AI itself says "not stated" or "unclear"; 7 times no unit is printed; 5 times the unit is still not readable (`gr/10`, `R-scale`, `F`, `-`, and a shifted row); 5 times the evidence is not where the program expects it; 9 others.
- The gain on unseen documents is not known. After earlier repairs it was much smaller than on known ones: CA-134 gained 19 values on known documents and 1 on unseen ones.
- No unseen locked documents are left.
- Labels made by AI, not checked by a person; PV-3 depends on one judgement.
- Not deployed; the website still uses the first design with 0.5.0.
