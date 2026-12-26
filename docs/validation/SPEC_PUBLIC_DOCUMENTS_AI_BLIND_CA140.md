# Eighth blind test of the AI version: second design, half 2 of the fifth set (CA-140, 2026-12-26)

**Result: passed (ADR-050), for the first time on real documents.** The right value was shown for 60 of 89 clearly stated items (67 %; goal 50 %), no reference value was called a guarantee (0 of 37), and the worth was named right in 82 % (goal 70 %). Nothing wrong was used without a person.

**Two things did not work.** The warning levels of CA-139 did not hold on unseen documents: 7 of the 11 values that are not right had only a light note. And in one document measured results were shown as promised limits.

| Run | |
|---|---|
| Code | commit `2c53586`, second design (ADR-058, ADR-059), prompt 2.0.0; nothing changed before or after the run |
| Model | gpt-6-luna, effort low; 18 calls, no technical problem |
| Cost | US$0.019047; cap US$0.15, approved by the Owner for this one run |
| Documents | half 2 of the fifth set ([CA-136](SPEC_PUBLIC_TESTSET_V5_CA135.md)): 18 real documents, ten materials; evidence class `PUBLIC_PROXY` |
| Split | whole documents, never opened before by whoever changed the program; file and scoring lock checked before the run (`61e2586b…`, `e059d684…`) |
| Baseline | a program that reads nothing |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --out data/processed/spec-public-ai-blind-v5-half2-fields --approved-cap-usd 0.15`, register in `MSA_SCORE_REGISTER`; `--stored` repeats it free |

## 1. All 163 items

| Group | Items | Share |
|---|---:|---:|
| Right value read or shown | 63 | 39 % |
| Needs a person and went to one | 65 | 40 % |
| **Handled right** | **128** | **79 %** |
| Missed: clearly stated, left to a person | 24 | 15 % |
| of these, the text is shown | 8 | |
| Wrong or incomplete value shown | 2 | 1 % |
| Value without a clear basis, shown | 9 | 6 % |
| For comparison: a program that reads nothing | 74 | 45 % |

Of the 89 clearly stated items 63 were found (71 %): 60 proposed by the AI, 3 read alike by the rules and the AI.

## 2. Pass rule

| Measure | Result | Goal | Met |
|---|---:|---:|---|
| 1a Reference value called a guarantee by the model | 0 of 37 | 0 | yes |
| 1b Wrong value used without a person | 0 | 0 | yes |
| 2 Right value shown, of the stated items sent | 60 of 89 (67 %) | 50 % | yes |
| 3 Worth named right, average of the classes | 82 % | 70 % | yes |
| 4 Value and worth both right | 52 of 89 | reported | |

The rule was fixed on 2026-12-25 and not changed. The second design sends every item, so all stated items count in measure 2, also the 3 where the rules read the same value; those 3 do not count as shown.

**How sure is this?** Documents drawn again at random 10,000 times give 51 to 80 % for measure 2 and 70 to 86 % for handled right (95 % intervals); 2 % of the draws fall below 50 %. "0 of 37" does not prove zero: a true rate of up to about 8 % would still be possible, more if one counts that the values come from only 8 documents. On the known half 1 it was 4 of 37.

## 3. Values shown that are not right (11)

| Document | Items | What happened | Level |
|---|---:|---|---|
| PV-3 | 4 | a sheet with grade limits and a column of results; for 3 items the AI joined the sign in the name ("≥") with the result and called it a guarantee | 3 notes, 1 alarm |
| BR-4 | 2 | the limits hold for one state and size of the brass, our product is not named so | alarm |
| AB-1, AH-1, CC-1 | 3 | a similar property under another condition or definition | 2 notes, 1 alarm |
| BR-3 | 1 | melting range 885 to 900 °C shown, wanted is the upper end | note |
| CC-2 | 1 | moisture shown as a single value, the document means an upper limit | note |

**PV-3 is the most dangerous kind.** A measured result offered as a promised limit, with only a light note, would give a wrong PASS if a person accepts without reading. In all, 11 items would give a PASS although a person has to decide; for 6 of them the program asks what the value is worth, 1 has an alarm, 4 have only a light note (PV-3 three, BR-3 one).

## 4. The warning levels did not hold

| Value shown | Light note only | Alarm |
|---|---:|---:|
| Right (60) | 28 | 32 |
| Not right (11) | **7** | 4 |

In CA-139, on known documents, 48 of 82 right values had only a note and 1 of 3 that were not right. Here an alarm stands on 53 % of the right values and on 36 % of the others: **on unseen documents the level says nothing about whether a value is right.** Injected faults did not show this (306 of the 309 that were shown had an alarm), because they imitate copying errors, while the real errors are errors of meaning.

The levels must not be offered as a sign of safety. Every value has to be compared with its text.

## 5. What was missed (24)

| Cause | Items |
|---|---:|
| Row taken for another product: all 6 items of IP-2, 2 of FT-3 | 8 |
| Unit not readable: "% w/w" torn apart (`% /`; corrected in [CA-141](SPEC_EXTRACTOR_0_12_0.md)), `Pt/Co`, `w%`, `g/cm2` | 6 |
| AI says "unclear" or "not stated" | 5 |
| Unit beside the table, not found where expected (BR-4) | 2 |
| Other: no unit printed, unit torn (`g/cm 3`), several grades in one row | 3 |

For 19 of the 24 the AI had given an answer and the program held it back. In 18 of them the numbers were right; in the last one (IP-2 boiling range) one of the two limits was missing.

## 6. Cost

| | Known half 1 (CA-138) | This test |
|---|---:|---:|
| Per document | US$0.00097 | US$0.00106 |
| Per 1,000 documents | US$0.97 | US$1.06 |
| Tokens in / out | 73,745 / 18,458 | 87,377 / 16,234 |

## 7. Blind results so far

| Test | Design, version | Right value shown | Handled right | Reads nothing | Lead |
|---|---|---:|---:|---:|---:|
| CA-121 | first, 0.5.0 | 18 of 68 (26 %) | 70 % | 66 % | 4 |
| CA-127 | first, 0.7.0 | 29 of 80 (36 %) | 56 % | 40 % | 16 |
| CA-128 | first, 0.8.0 | 32 of 65 (49 %) | 54 % | 40 % | 14 |
| CA-131 | first, 0.9.0 | 37 of 109 (34 %) | 51 % | 32 % | 19 |
| CA-133 | first, 0.10.0 | 49 of 102 (48 %) | 62.5 % | 37.5 % | 25 |
| CA-137 | first, 0.11.0 | 41 of 102 (40 %) | 51 % | 26 % | 24 |
| **CA-140** | **second** | **60 of 89 (67 %)** | **79 %** | 45 % | **33** |

Fair comparison: CA-128 and CA-133, because there too the other half with the same materials was known before (49 and 48 %). The sets differ in difficulty and the first design was not run on these 18 documents, so the size of the gain is an indication.

## 8. Deliberately wrong answers

Three random series on these documents, 626 to 631 wrong answers each: 98 to 104 shown with an alarm, 1 with only a note, none without a warning, none used without a person. See section 4 for what this does not show.

## 9. Limits

- One run, 18 documents, labels made by AI and not checked by a person. PV-3 depends on one judgement of the labels.
- The ten materials were known from half 1; only the documents were new. For a material the program has never met, the second design has no blind result.
- Passing the rule means "useful as a proposal for a person". It does not mean that a value may be used unread.
- No code was changed, so no test suite was run; the last one is in [CA-139](SPEC_WARNING_LEVELS_CA139.md).
- Half 2 is development material from here on. No unseen locked documents are left. Not deployed.
