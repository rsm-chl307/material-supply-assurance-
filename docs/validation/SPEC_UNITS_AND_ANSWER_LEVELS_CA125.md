# Units of other materials, three levels of answers, complete breakdown (CA-125, 2026-12-25)

Extractor 0.7.0, contracts 0.9.0 (ADR-053). Local only, no paid call. **Figures marked "development" come from known documents and are not results.**

## 1. Complete breakdown of all items

One ratio such as "18 of 68" hides what happened to the other items. Every item of the labelled set now falls into one group. Whether an item needs a person comes from the locked label (unclear, not stated, or a statement a person always judges), never from what the program did.

| Group | CA-121 blind (0.5.1) | Same documents now (development) | CA-116 documents now (development) |
|---|---:|---:|---:|
| Items | 300 | 300 | 273 |
| Right value read or shown | 20 | 47 | 56 |
| Needs a person and went to one | 189 | 183 | 144 |
| **Missed:** clearly stated, left to a person | 80 | 55 | 65 |
| of these, text and place are shown | 0 | 16 | 24 |
| **Wrong value** read or shown | 2 | 0 | 2 |
| **Value without a clear basis** in the document, shown with a warning or read | 9 | 15 | 6 |
| Handled right | 209 (70 %) | 230 (77 %) | 200 (73 %) |
| For comparison: a program that reads nothing | 198 (66 %) | 198 (66 %) | 150 (55 %) |
| Found, of the clearly stated items | 20 of 102 (20 %) | 47 of 102 (46 %) | 56 of 123 (46 %) |

- **Read "handled right" only beside the line below it.** Most items of these documents need a person, so a program that reads nothing already reaches 66 %. In the blind test the program was 4 points better than that.
- The blind column was calculated with the code and the stored replies of the blind run (commit `da290cd`); all 300 outcomes are the same as in the report. The pass rule (ADR-050) and its result do not change: goal missed.
- The second column includes the two documents asked again in CA-123.
- Values without a clear basis rose from 9 to 15, because the program now shows more. Each needs a person.

## 2. Units

- 17 more units can be used for items, 13 of them new in the contract: `g/m2`, `GPa`, `g/cm3`, `min`, `N/mm`, `gf`, `kV/mm`, `mPa*s`, `kJ/m2`, `W/(m*K)`, `ppm/degC`, `tex`, `g/eq`, `ohm*g/m2`, `g/10min`, `g/100g`, `s/100mL`. All 91 items of the third test set have a readable unit now (before: 69). The list came from the item names, not from the documents.
- Usual conversions, such as Pa·s, GPa for MPa, kg/m³, kgf, Micron for mm. Two tables of factors exist (reader and rule engine); a test compares them.
- `30 min` is a time, never "at least 30". `10 min` in a column of minutes stays with a person, because it can also be a minimum. The 10 of `g/10min` is not a value.
- gf is not converted to N: the way back has no exact decimal value, and exact conversion is a rule of the unit table. Such a value stays with a person.
- A unit that cannot be converted, such as J/m for kJ/m², is refused as before.

## 3. Three levels of answers

| Level | When | What the person does |
|---|---|---|
| Value with a warning | the program can read it, but it is doubtful: outside the plausible range, no unit, in brackets, a type inside other words or in a title | confirms each warning, then takes it over |
| Text as written | the quote is in the document, but no safe value can be made of it: other words beside it, cut, unknown unit or way of writing | reads the source and types the value; nothing is filled in |
| Refused | the quote is not in the document, another product or lot, a limit offered as a result, the number of a standard | sees the answer and the reason; cannot take it over |

- The third level stays on purpose: there is nothing in the document to confirm, or it is about something else.
- A value without a unit is offered only if no other unit stands in the row or its titles. A test showed `94` beside a cell `ppm` offered as 94 %.
- If a person accepts everything unread, false PASS: 8 (CA-121 documents, unchanged) and 4 (CA-116 documents, before 3).

## 4. Checks

| Check | Result |
|---|---|
| `scripts/check_all.sh modules/spec_compliance` | 1,101 passed, 2 skipped (need the local database) |
| `scripts/check_all.sh apps/backend` | 257 passed, 15 skipped (need the local database). Afterwards gf got its own dimension; the 62 tests of AI, setup and replay were run again and passed |
| Other nine components | all passed; `packages/synthetic-data` 322 passed, 1 skipped; `services/logistics-collector` 103 passed, 2 skipped |
| Regression on synthetic corpora | 0 worse. Run before the gf change, which no corpus uses |
| Fault injection, synthetic (50 documents) | 3,190 wrong answers: 1,782 refused, 1,011 text only, 397 with a warning, 0 without a warning, 0 used without a person; 6 false PASS if everything is accepted unread |
| Fault injection, known public documents (16) | 503 wrong answers: 263 refused, 206 text only, 34 with a warning, 0 and 0; 6 false PASS if accepted unread (before: 5) |
| Website (local branch) | 108 tests passed, type check clean |
| Replay file for contracts 0.9.0 | rebuilt from the same seeds; only version and hash fields differ |

Text only means a wrong text is on the screen with its reason, and nothing can be taken over with a click.

## 5. Limits

- Not tried by real users: whether people read the warnings is unknown.
- The setup prompt lists the new units (`setup-1.3.0`) and has not been tried with the model.
- A range of minutes (`10 ~ 12 min`) is not accepted by the rule engine and stays with a person.
- Effect on unseen documents unknown. The third test set is not used here and its documents were not read.
