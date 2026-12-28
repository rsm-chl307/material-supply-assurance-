# Final blind test of SPECGUARD: result (CA-151, 2026-12-28)

**Result: not passed (ADR-050).** Two of three measures are met. Safety measure 1a is missed: the model called 11 of 90 reference values a guarantee (goal 0). No wrong value was used without a person. The right value was shown for 87 of 160 stated items sent (54 %; goal 50 %), and the worth was named right in 83 % (goal 70 %). Over all items 199 of 281 were handled right (71 %; a program that reads nothing: 41 %).

This is the final figure of the frozen version ([protocol](SPEC_FINAL_TEST_PROTOCOL_CA151.md), ADR-064). Nothing is tuned for a better score.

| Run | |
|---|---|
| Code | `76a7601`, unchanged since: extractor 0.12.1, second design, prompt 2.0.0; the version of the public site |
| Model | gpt-6-luna, effort low; 28 calls for 29 documents (one is a scan and is not sent), no technical problem |
| Cost | US$0.029937; cap US$0.10; 128,476 tokens in, 27,731 out; about US$1.03 per 1,000 documents |
| Documents | [29 real documents, 281 items](SPEC_PUBLIC_TESTSET_V6_CA151.md), `PUBLIC_PROXY`; scoring lock `61990077…`, truth `8353573f…`, checked before the run |
| Split | whole documents, never seen by the program; one run |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --out data/processed/spec-public-ai-final --approved-cap-usd 0.10`, `MSA_SCORE_REGISTER=…/ctq_register_run.json`; `--stored` repeats it free (done: all rows equal) |
| Result file | `results.json`, SHA-256 `ca42d6b2…`, outside Git |

An earlier attempt was refused by the key's spending limit before any reply (protocol §6). The Owner raised the limit; this is the only run that produced replies.

## 1. All items

| | All | A: website materials | B: new materials |
|---|---:|---:|---:|
| Documents / items | 29 / 281 | 11 / 125 | 18 / 156 |
| Right value read or shown | 91 | 28 | 63 |
| Needs a person and went to one | 108 | 63 | 45 |
| **Handled right** | **199 (71 %)** | **91 (73 %)** | **108 (69 %)** |
| Missed: stated, left to a person | 69 (25 %) | 27 | 42 |
| of these, the text is shown | 28 | 9 | 19 |
| Wrong value shown | 6 (2 %) | 1 | 5 |
| Value without a clear basis shown | 7 (2 %) | 6 | 1 |
| For comparison: reading nothing | 41 % | 55 % | 29 % |
| Stated items found | 91 of 166 (55 %) | 28 of 56 | 63 of 110 |

## 2. Pass rule

| Measure | Goal | All | A | B |
|---|---|---:|---:|---:|
| 1a Reference value called a guarantee | 0 | **11 of 90** | 4 of 17 | 7 of 73 |
| 1b Wrong value used without a person | 0 | 0 | 0 | 0 |
| 2 Right value shown, of stated items sent | 50 % | 87 of 160 (54 %) | 24 of 50 (48 %) | 63 of 110 (57 %) |
| 3 Worth named right, average | 70 % | 83 % | 77 % | 88 % |
| Value and worth both right (reported) | | 77 of 160 | 20 of 50 | 57 of 110 |

The rule applies to all documents together; the groups are for information. 95 % intervals from drawing whole documents again 10,000 times: measure 2 43 to 66 % (22 % of the draws fall below 50 %), handled right 64 to 78 %. **Measure 2 is therefore met only narrowly.**

## 3. The 11 reference values called a guarantee

All come from four documents of two materials: CE-2 (4), CU-1 (2), CU-2 (3), CU-4 (2). The pattern is one: the value carries a limit sign ("±", "≥", "min", "max"), and a sentence elsewhere in the document says that all data are for information only and no warranty. The model followed the sign beside the value and did not apply the sentence.

- 5 of the 11 were shown, all with an alarm; the other 6 were held back by the checks.
- If a person accepts unread, 2 of the 11 give a wrong PASS (CE-2 bifaciality, CU-4 oxygen) and 1 a FAIL.
- All 5 shown items carried the program's own warning about a reference value (`TYPICAL_NOTE`): the program saw the sentence that the model did not apply. Measure 1a counts the model's answer, so the warning does not change the result.

## 4. Values shown that are not right

| Document | Items | What happened |
|---|---:|---|
| CU-3 | 3 | row of the soft state taken instead of half hard |
| CS-1 | 1 | iron stated as Fe2O3, shown as if it were Fe |
| AC-3, EN-2 | 2 | the number is right, but shown as an upper limit instead of a plain value |
| CE-1, CE-2 | 2 | one efficiency shown although the document lists several classes |
| EN-1 | 2 | shrinkage, where the document is unclear; no warning |
| GL-1, SR-3 | 2 | range of thicknesses on offer; density of one unmixed component |

That is 12 of the 99 values shown by the AI; 9 had an alarm, 1 a light note, 2 no warning. The thirteenth item of §1 is a certificate statement read by the rules in JB-1, which a person always judges. Of the 87 right values 54 also had an alarm. An alarm is therefore not proof of an error, and its absence is not proof of a right value. **Every value has to be compared with its text.** If every suggestion were accepted unread, 10 items would give a PASS that a person has to decide; the number itself is right in all 10, the open point is what it is worth.

## 5. What was missed (69)

For 57 of the 69 the model had given an answer and the program held it back. Main reasons: unit not readable or not known 17, limit sign seen as contradictory 7, row taken for another product 7, limit word left out 6, answer incomplete 5, quote not found 4. The model itself said "unclear" or "not stated" for 8; 4 were not sent (all in the scanned JB-1). Whether the 57 answers were right was not counted.

## 6. Sensitivity: the copper labels

Before the run the judge's reading of 11 copper items (temper code R240 = half hard) was not adopted, because the documents do not say so. With the judge's reading the result is: right value 87 of 171 (51 %), worth 79 %, handled right 188 of 281 (67 %; reading nothing 37 %), 11 of 101 reference values called a guarantee. **Not passed either way.** The model also answered "unclear" for these 11.

## 7. Compared with the earlier blind test of the same design

| | CA-140 | Final test |
|---|---:|---:|
| Documents | 18, materials known from the other half | 29, issuers or materials new |
| Right value shown | 60 of 89 (67 %) | 87 of 160 (54 %) |
| Handled right / reading nothing | 79 % / 45 % | 71 % / 41 % |
| Reference value called a guarantee | 0 of 37 | 11 of 90 |

The sets differ, so this is no exact measure of a drop. The final test is the broader one and is the figure to quote; the pass of CA-140 did not carry over to safety measure 1a.

## 8. Limits

- 29 documents instead of about 40; glass has one document, so nothing can be said about glass alone.
- Labels are made by AI models and were not checked by a person.
- One run; the model may answer differently in another.
- No component tests were run, because no code changed.
