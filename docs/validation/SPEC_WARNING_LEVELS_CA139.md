# Two levels of warnings in the second design (CA-139, 2026-12-26)

**Of the 82 right values shown, 48 (59 %) now carry only a light note and 34 (41 %) an alarm; before, all 82 looked equally doubtful.** No value, refusal or decision changed. The replies stored in [CA-138](SPEC_AI_FIELDS_DESIGN_CA138.md) were used again: free, no call to the model.

**The split is not safe enough to skip the notes.** The one plainly wrong value in these documents (CA-4 oxalate) has only a light note. A person still has to compare every value with its text.

**Later finding ([CA-140](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA140.md)): on 18 unseen documents the split did not hold.** 7 of 11 values that were not right had only a light note.

A development result: the same 19 known documents (`PUBLIC_PROXY`), and the levels were chosen after looking at their warnings.

## 1. The levels (ADR-059)

| Level | Meaning | Codes |
|---|---|---|
| Light note | the program lacks a word or changed only the spelling; no sign of an error | `NAME_BY_MODEL`, `UNKNOWN_WORD`, `READ_AS`, `RULES_NOT_READ` |
| Alarm | something points to another value, another item, another limit or no promise | every other code, also any code added later |

- The levels follow the meaning of a code, not the best split of these documents. `SECOND_VALUE` stays an alarm although it is the most frequent one on right values (16 of 34), because the document really gives a second value.
- Two codes mixed harmless and serious cases and were divided. A number such as `1,200`, which can be 1200 or 1.2, is now `NUMBER_AMBIGUOUS` (alarm). A doubt of the rules is a note (`RULES_NOT_READ`) only if every doubt is an unknown word, heading or form; another number, several rows or a disclaimer stay `RULES_DOUBT` (alarm).
- The rules used to report only their first doubt, so a harmless one could hide a serious one. `Extraction.doubts` now keeps all of them. The output of the rules is unchanged.
- The level is separate from the question what a value is worth. A reference value or a value without a stated worth still needs the choice of a person at both levels.
- Result `WARNED` now means at least one alarm; `CHECKED` may carry notes.

## 2. Result on the real answers

| Value shown | Light note only | Alarm | No warning |
|---|---:|---:|---:|
| Right (82) | 48 | 34 | 0 |
| Wrong (1) | 1 | 0 | 0 |
| Without a clear basis (2) | 0 | 2 | 0 |

The complete breakdown is the same as in CA-138: of 172 items 87 right, 43 rightly to a person, 39 missed, 1 wrong, 2 without a clear basis; 130 handled right (76 %), a program that reads nothing 45 (26 %).

- The three shown reference values that the model calls a guarantee (CC-3) all have an alarm.
- 11 items would give a PASS although a person has to decide. 5 have an alarm; the other 6 have light notes, but the program asks for all 6 what the value is worth.

## 3. Deliberately wrong answers

Nine kinds of faults (`scripts/spec_fault_injection_fields.py`), five random series:

| Series | Wrong | Refused, text only or both listed | Alarm | Light note only | No warning |
|---|---:|---:|---:|---:|---:|
| 137 (as in CA-138) | 643 | 540 | 94 | 9 | 0 |
| 1 | 636 | 538 | 91 | 7 | 0 |
| 2 | 631 | 534 | 93 | 4 | 0 |
| 3 | 636 | 544 | 89 | 3 | 0 |
| 4 | 634 | 537 | 92 | 5 | 0 |

Of 487 wrong answers shown in the five series, 459 (94 %) have an alarm and 28 (6 %) only a light note. None was used without a person. The series share documents and faults, so they are not independent tests.

**The 28 are of two kinds:**

- **23: the AI takes the value of another item, and the program does not recognise the printed name as that other item.** Example: the limit of chloride offered as the limit of sulphate.
- **5: a digit of the formula is taken as the value,** the "2" of Na₂O in AH-2, the same item in each series. The program could notice this, because the digit is part of the name; that check is not built.

Exchanged limits, changed units and invented limits never ended at the light level.

So the main thing a person must check at the light level is the name. The page should put the printed name beside the item, for example "The document says CHLORIDE. Is this sulphate?".

## 4. Checks

| | |
|---|---|
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --stored --out data/processed/spec-fields-v5-half1`; faults with `MSA_FAULT_SEED` |
| Cost | US$0 |

Tests: spec_compliance 1,233 passed, 2 skipped (4 new); synthetic-data 322 passed, 1 skipped; backend 257 passed, 15 skipped; the eight other components 410 passed, 2 skipped; none failed. The rules were not worse on any of the 26 development corpora, and fault injection on the first design is unchanged. One assertion written in CA-138 was changed, because an answer with only notes is now `CHECKED` instead of `WARNED`.

## 5. Limits

- 19 known documents, one run of the model, labels made by AI. Whether 59 / 41 holds for other documents is not known.
- 41 % alarms on right values is still a lot.
- Not measured: whether people really read alarms more carefully.
- The website shows neither the levels nor the new codes yet, and still uses the first design. Not deployed.
- Half 2 of the fifth set was not opened.
