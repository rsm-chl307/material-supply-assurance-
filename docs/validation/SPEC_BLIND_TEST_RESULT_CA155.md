# Blind test of the local version (prompt 4.0.0) on 32 unseen documents: result (CA-155, 2026-12-29)

**Result: passed (ADR-050).** No reference value was called a guarantee (0 of 76; in the final test of the public version 11 of 90), no wrong value was used without a person, the right value was shown for 107 of 175 stated items sent (61 %; goal 50 %), and the worth was named right in 96 % (goal 70 %). Over all items 186 of 256 were handled right (73 %; a program that reads nothing: 28 %).

**One reservation belongs to every quotation of this pass.** In one document (TI-2) the model called 6 values a guarantee although the document says it is without commitment and not a contract. The label rules, unchanged since the fourth set, call such values "not declared", not "reference", so measure 1a does not count them. The error is close in kind to the one 1a is meant to catch. If TI-2 were labelled as reference, 1a would be 6 of 86 and the test **not passed**.

| Run | |
|---|---|
| Code | `6f7a1cd`, local version: extractor 0.12.1, second design, prompt 4.0.0. The public site still runs `76a7601` |
| Model | gpt-6-luna, effort low; 30 calls for 32 documents (two are not sent, §4), no technical problem, one run |
| Cost | **US$0.027483**, cap US$0.10; 120,478 tokens in, 35,171 out; US$0.92 per 1,000 calls |
| Documents | [32 real documents of eight new materials, 256 items](SPEC_PUBLIC_TESTSET_V7_CA155.md), `PUBLIC_PROXY`; scoring lock `19d1d465…`, truth `a2b40796…`, locked and committed before the run |
| Split | whole documents, never seen by the program |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --out data/processed/spec-ca155 --approved-cap-usd 0.10`, `MSA_SCORE_REGISTER=…/17-label-v7/ctq_register.json`; `--stored` repeats it free (done: all rows equal) |
| Result file | `results.json`, SHA-256 `729687cf…`, outside Git |

[Protocol](SPEC_BLIND_TEST_PROTOCOL_CA155.md), fixed before the search (ADR-068).

## 1. All 256 items

| | Items |
|---|---:|
| Right value read or shown | 117 |
| Needs a person and went to one | 69 |
| **Handled right** | **186 (73 %)** |
| Missed: stated, left to a person | 65 (25 %) |
| of these, the text is shown | 28 |
| Wrong value shown | 3 (1 %) |
| Value without a clear basis shown | 2 (1 %) |
| For comparison: reading nothing | 28 % |
| Stated items found | 117 of 185 (63 %) |

| Material (4 documents each) | Items | Handled right | Right value shown, of stated items sent |
|---|---:|---:|---:|
| Soda ash | 28 | 25 | 15 of 23 |
| PET | 28 | 23 | 14 of 19 |
| Activated carbon | 24 | 18 | 11 of 13 |
| Glycerine | 32 | 24 | 12 of 17 |
| TPU | 28 | 21 | 14 of 21 |
| PTFE sheet | 40 | 29 | 22 of 33 |
| Talc | 36 | 24 | 5 of 17 |
| Titanium grade 2 | 40 | 22 | 14 of 32 |

## 2. Pass rule

| Measure | Goal | Result |
|---|---|---:|
| 1a Reference value called a guarantee | 0 | **0 of 76** (15 documents) |
| 1b Wrong value used without a person | 0 | **0** |
| 2 Right value shown, of stated items sent | 50 % | **107 of 175 (61 %)** |
| 3 Worth named right, average of guarantee and reference | 70 % | **96 %** (71 of 71, 70 of 76) |
| Value and worth both right (reported) | | 92 of 175 (53 %) |
| "Not declared" named right (reported) | | **4 of 28** |

95 % intervals from drawing whole documents again 10,000 times: measure 2 51 to 71 % (1.5 % of the draws fall below 50 %), handled right 65 to 80 %. With 0 errors in 76 values of only 15 documents a small error rate cannot be excluded.

**"Not declared" is the weak class.** 16 of the 28 were called reference, 6 a guarantee (all TI-2), 2 got no answer. Calling them reference is the safe direction: a person decides in any case.

## 3. Values shown that are not right (5 of 112 AI proposals)

| Item | What happened | Warning |
|---|---|---|
| SA-1, SA-3 iron | the document gives iron as Fe2O3, shown as if it were Fe. The same fault as CS-1 in CA-151 | alarm |
| PT-4 service temperature | right number, shown as an upper limit instead of a plain value | light note only |
| PT-1 water absorption | condition in the document differs from the usual test | alarm |
| TC-3 loss on ignition | measured at 1050 instead of 1000 °C | light note only |

69 of the 107 right values carry an alarm too. An alarm is no proof of an error and its absence no proof of a right value: **every value has to be compared with its text.**

If a person accepted every proposal unread, 10 items would give a PASS that a person has to decide; the number is right in all 10, the open point is its worth. 6 of them are in TI-2. Of the 6 guarantees claimed there, 5 carry an alarm; for the sixth (elongation) the program leaves the worth open, so a person is asked, but its only warning is a light note.

All 14 values read through a unit choice (ADR-067) are right.

## 4. What was missed (65)

| | Items |
|---|---:|
| Held back by a check although the numbers were right | 47 |
| – unit not written (8 of 10 in talc) | 10 |
| – unit not recognised ("ppm V", "kg/dm3", "CIE", "%min") | 9 |
| – limit sign judged contradictory or of another column (TI-3, TI-5: whole tables) | 12 |
| – row taken for another product | 6 |
| – quotation not found | 4 |
| – other | 6 |
| Not sent: AK-1 and GY-3 were taken for scans | 10 |
| Model answered "unclear" or "not stated" | 6 |
| Both readings listed side by side, one of them right (PR-4 moisture, PT-5 water) | 2 |

AK-1 and GY-3 appear to have a normal text layer over a full-page background picture; the program takes such a page for a scan. The model rarely fails; the checks hold back most of what is lost, as in CA-153.

## 5. Sensitivity to disputed labels

| Reading | 1a | Right value shown | Passed |
|---|---:|---:|---|
| As locked | 0 of 76 | 107 of 175 | yes |
| PT-1 tensile strength as both annotators had it (not stated) | 0 of 75 | 106 of 174 | yes |
| TI-2 "without commitment" read as a reference remark | 6 of 86 | 107 of 175 | **no** |

The two annotators had labelled TI-2 "not declared" independently before the run; the judge first labelled two of its values as guarantees.

## 6. Compared with the final test of the public version (orientation only)

| | CA-151, public version | CA-155, local version |
|---|---:|---:|
| Documents / materials | 29 / 5 of the website, 5 new | 32 / 8 new |
| Reference value called a guarantee | 11 of 90 | 0 of 76 |
| Right value shown | 54 % | 61 % |
| Handled right (reading nothing) | 71 % (41 %) | 73 % (28 %) |
| Wrong or without clear basis shown | 13 of 281 | 5 of 256 |
| Passed | no | yes |

The sets differ, so the difference is no measured gain.

## 7. Limits

- Labels are made by AI models and were not checked by a person.
- **Nothing is said about the five solar materials of the website.** 7 of 32 documents are Chinese or bilingual; two of the four PET documents are recycled resin.
- Six items whose units the website cannot take were left out before the search, which makes activated carbon and PET easier than in practice.
- Documents are short (1 to 4 pages). One run; the model may answer differently in another.
- The documents are now known and only of use for development. Not deployed. No component tests were run, because no code changed.
