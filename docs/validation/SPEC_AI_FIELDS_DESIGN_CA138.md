# Second design of the AI version: separate fields, all items sent (CA-138, 2026-12-26)

**On 19 known documents, 130 of 172 items are now handled right (76 %); the first design had 87 (51 %). Wrong values shown fell from 7 to 1.** The new design costs 1.5 times as much: US$0.97 instead of US$0.64 per 1,000 documents.

**This is a development result, not a blind result.** The design was made after the causes in these same documents were known. Only unseen documents can show what it is worth.

## 1. What changed (ADR-058)

| | First design (1.1.0) | Second design (2.0.0) |
|---|---|---|
| Sent to the AI | only items the rules could not read | every item with a value; the rules are a second opinion |
| Answer | the value as one piece of text from one cell | kind of value, numbers, unit, limit word, worth, condition; each with the words it rests on, which may stand in different cells |
| Unknown word | mostly refused | shown with a warning that names the word |
| Word that contradicts the AI | refused | refused |
| Rules and AI read different values | could not happen | both are listed, a person chooses |
| Value of the rules, AI finds none | could not happen | shown with a warning, not used alone |

Unchanged: the program converts units and decides PASS or FAIL; no value of the AI counts without a person; the AI never sees the limits of the buyer; scans are not sent; a missing unit is never filled in.

The first design stays the default, and the public website still uses it. Certificates also keep it. Statements such as "RoHS compliant" always go to a person.

## 2. All 172 items

| Group | First design (CA-137) | Second design | Reads nothing |
|---|---:|---:|---:|
| Right value read or shown | 46 | **87** | 0 |
| Needs a person and went to one | 41 | 43 | 45 |
| **Handled right** | **87 (51 %)** | **130 (76 %)** | 45 (26 %) |
| Missed: clearly stated, left to a person | 74 | 39 | 127 |
| of these, the text is shown | 32 | 18 | |
| Wrong or incomplete value shown | 7 | 1 | 0 |
| Value without a clear basis, shown | 4 | 2 | 0 |

- Of the 127 clearly stated items, 87 were found (69 %; before 46, 36 %).
- 44 items were gained in 15 of the 19 documents, 3 were lost (AB-2 hardness, PO-1 impact, PO-3 modulus).
- On the 102 items the first design had sent: 67 right values, before 41.

## 3. Pass rule (ADR-050), for orientation only

| Measure | First design | Second design | Goal | Met now |
|---|---:|---:|---:|---|
| 1a Reference value called a guarantee by the model | 4 | **4** | 0 | **no** |
| 1b Wrong value used without a person | 0 | 0 | 0 | yes |
| 2 Right value shown, of the stated items sent | 41 of 102 (40 %) | 82 of 127 (65 %) | 50 % | yes |
| 3 Worth named right, average of the classes | 79 % | 83 % | 70 % | yes |

All four cases of 1a are in one document (CC-3), where limit signs stand beside values that are for reference only. **With this result the rule as a whole is still not met.**

## 4. Cost

| | First design | Second design |
|---|---:|---:|
| 19 documents, measured | US$0.012243 | US$0.018454 |
| Per document | US$0.00064 | US$0.00097 |
| Per 1,000 documents | US$0.64 | US$0.97 |
| Input tokens | about 56,500 (estimate) | 73,745 (measured) |
| Output tokens | about 10,400 (derived from the price) | 18,458 (measured) |

- 41 more right values for US$0.0062 more: US$0.00015 per additional right value.
- Half of the price is now output, because each answer has more fields.
- The first design did not record tokens, so its token counts are not measured. The second one records them.
- One run; the cost changes with the length of the documents and with the price list (`openai-2026-12-23`).

## 5. Deliberately wrong answers

`scripts/spec_fault_injection_fields.py` breaks each stored answer in nine ways and sends it through the real checks, free of charge.

| Fault | Wrong | Refused | Text only | Both listed | Shown with a warning | No warning |
|---|---:|---:|---:|---:|---:|---:|
| Digit changed | 111 | 111 | 0 | 0 | 0 | 0 |
| Number cut | 56 | 56 | 0 | 0 | 0 | 0 |
| Lower and upper limit exchanged | 46 | 46 | 0 | 0 | 0 | 0 |
| Limit left out | 73 | 6 | 63 | 1 | 3 | 0 |
| Limit invented | 38 | 4 | 6 | 0 | 28 | 0 |
| Unit changed | 96 | 93 | 2 | 0 | 1 | 0 |
| Number of another column | 34 | 13 | 11 | 0 | 10 | 0 |
| Number of another row | 75 | 45 | 8 | 2 | 20 | 0 |
| Answer of another item | 114 | 8 | 62 | 3 | 41 | 0 |
| **All** | **643** | **382** | **152** | **6** | **103** | **0** |

None was used without a person. If a person accepted everything without reading, 13 of the 643 would give a wrong PASS. With the real answers it would be 11 of 172 items (first design: 19). In 8 of them the document does not say what the value is worth, and the program asks the person. In the other 3 (CC-3) a value for reference only is called a guarantee; the person sees warnings, but none about the worth.

## 6. The weak point: too many warnings

**Every one of the 82 right values shown carries at least one warning** (first design: 39 of 41). The most frequent one says that the AI, not the program, recognised the name of the item (45 times). "No wrong value without a warning" is therefore a weak statement: a person who sees a warning on everything stops reading them. 27 of the 82 have a warning other than unknown name, unknown word, rewritten number or doubt of the rules.

Before this design is offered to users, the warnings need levels: a quiet note "please compare with the text", and a clear alarm for real doubts. Built afterwards in [CA-139](SPEC_WARNING_LEVELS_CA139.md).

## 7. What is still missed (39)

| Cause | Items |
|---|---:|
| Unit not readable for the program, text shown (`Kg/cm2`, `gr/10`, `APHA`, `-`) | 10 |
| No unit printed (mostly specific gravity), text shown | 6 |
| AI says "not stated" | 7 |
| AI says "unclear" | 5 |
| Evidence not where the program expects it, or number not in the row | 5 |
| AI gave two values in two units, or two numbers for one | 2 |
| Limit sign beside the value left out by the AI, text shown | 2 |
| Other (another product; units that contradict each other) | 2 |

The one wrong value is an oxalate limit in CA-4: the table reader shifts the lines, so the neighbouring limit stands beside the name.

## 8. How it was tested

| | |
|---|---|
| Model | gpt-6-luna, effort low, prompt 2.0.0; 19 calls, no technical problem |
| Authorisation | Owner, one retest of these 19 documents, cap US$0.15; used up |
| Documents | half 1 of the fifth set, known since CA-137; `PUBLIC_PROXY` |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --out data/processed/spec-fields-v5-half1 --approved-cap-usd 0.15`; `--stored` repeats it free |
| Changes after seeing the result | none; these are the figures of the first run |
| First design | same score as before with today's code (46 right, 7 wrong) |

Tests: spec_compliance 1,229 passed, 2 skipped (19 new); synthetic-data 322 passed, 1 skipped; backend 257 passed, 15 skipped; the eight other components 410 passed, 2 skipped; none failed. The rules were not worse on any of the 26 development corpora. Fault injection on the first design: 3,661 wrong answers, none without a warning, as before.

## 9. Limits

- One run on known documents; labels made by AI, not checked by a person.
- The older test sets were not tried with the new design, because that needs paid calls.
- Half 2 of the fifth set (18 documents) is unseen and was not opened.
- The website cannot show the new warnings or two readings side by side yet. Not deployed.
