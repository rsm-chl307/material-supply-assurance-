# Unit choice, two units and open worth on 66 known documents: result (CA-154, 2026-12-29)

**Passed by the rule fixed beforehand, one measure exactly at its limit.** No reference value is called a guarantee any more (before 4, and 15 with prompt 2.0.0). 274 of 376 right values are shown (before 242), and 507 of 616 items are handled right (82 %, before 78 %). More shown also means more wrong or unclear values shown: 28, before 22; allowed were 28.

Known documents, `PUBLIC_PROXY`, labels by AI, and the changes were made after looking at these very documents: **not** a new score. The [final test](SPEC_FINAL_TEST_RESULT_CA151.md) stays the figure to quote. [Protocol](SPEC_REGRESSION_PROTOCOL_CA154.md), [ADR-067](../../DECISION_LOG.md). The public site is unchanged.

| Run | |
|---|---|
| Code | `bc2753d`, prompt 4.0.0, extractor 0.12.1; gpt-6-luna, effort low |
| Calls and cost | 65 calls for 66 documents (one is a scan), no technical problem, **US$0.070571**, cap US$0.15; 337,484 tokens in, 79,564 out |
| Cost per 1,000 documents | US$1.09 as billed (prompt 3.0.0: 1.04); about US$1.26 without any cache discount (1.19) |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --out data/processed/spec-ca154/{h1,h2,fin} --approved-cap-usd …`; `--stored` repeats it free |
| Files (outside Git) | `results.json`: `de80f07e…`, `091b1a61…`, `f6c92f5a…`; after the change of section 3 `stored.json`: `ea7a1b3a…`, `f7ed76c2…`, `e6727220…` |

## 1. Result against the rule

| Measure | Before (CA-153) | Free replay, changes 2 and 3 only | Passes if | Run |
|---|---:|---:|---|---:|
| Reference value called a guarantee (of 170) | 4 | 0 | 0 | **0** |
| Wrong value used without a person | 0 | 0 | 0 | **0** |
| Guarantee called a reference value (of 141) | 8 | 8 | at most 10 | **6** |
| Guarantee named right (of 141) | 126 | 126 | at least 121 | **123** |
| Right value shown (of 376) | 242 | 253 | at least 265 | **274** |
| Shown, but wrong or without a clear basis | 22 | 23 | at most 28 | **28** |
| Handled right (of 616) | 478 | 488 | at least 488 | **507** |

| Complete breakdown (616 items) | Before | Now |
|---|---:|---:|
| **Handled right** | 478 (78 %) | **507 (82 %)** |
| of these, needs a person and went to one | 222 | 218 |
| Missed: stated, left to a person | 116 | 81 |
| of these, the text is shown | 46 | 31 |
| Wrong value shown | 10 | 12 |
| Value without a clear basis shown | 12 | 16 |

By set, handled right: fifth set half 1 139 of 172, half 2 152 of 163, final set 216 of 281 (77 %; the blind run gave 199, 71 %).

## 2. What each change did

1. **Unit from a list.** 26 values were read through a choice; 20 are the right value. None of the other 6 failed because of the unit: the limit or its remark was read differently (2), or the document gives the value only for another state or temperature (4). Without this change such values were held back.
2. **One value in two units, or twice.** Worth 10 more right values in the free replay. Prompt 4.0.0 now also asks for one number only.
3. **Worth left open beside a remark.** Removed the 4 faults of CE-2 in the free replay. In the paid run the model itself gave the remark its full scope, so the rule was a second safeguard there. The 6 guarantees of ZO-1, whose column promises them, stayed.

One run each: part of the difference is chance. CA-4 lost two values and CC-2 gained two only because the model answered differently.

## 3. Changed after the run (no figure moves)

The model often answered OTHER for a spelling the program knows (`g/cm3`, `mg/kg`, `kN/m`): 15 needless alarms. OTHER no longer counts as another opinion. Replay: all figures above are the same. 41 warnings `UNIT_BY_MODEL` became 26.

## 4. Do the checks still stop wrong answers?

The check of units is looser now, so the fault injection was repeated free on the new replies of all three sets, with a new fault: another entry of the list, the words unchanged.

| Fate of 2,288 wrong answers | |
|---|---:|
| refused, text only, or both readings listed | 1,761 |
| shown with an alarm | 512 |
| shown with a light note only | 15 |
| shown without any warning | **0** |
| used without a person | **0** |

If a person accepted everything unread, 32 would give a wrong PASS. Of the 95 wrong choices of a unit 43 were stopped and 52 shown with an alarm; none passed quietly.

In the real run 301 values are shown as proposals, 27 of them not right (the 28 above also count values read by the rules). 9 of these 27 have only a light note. **A person must still compare every value with its text.**

## 5. What is still lost (88 stated values do not reach the person as the right value)

| | Items |
|---|---:|
| The model answered "unclear" or "not stated" | 26 |
| Unit not written in the document (mostly density) | 9 |
| Limit or minus sign unclear | 16 |
| Row taken for another product | 8 |
| Unit still not recognised | 6 |
| Other checks | 11 |
| Shown, but not equal to the label | 12 |

## 6. Limits and open items

- Tuned on these documents. Only a blind run on unseen documents can show the gain; none are left.
- The website has no text for `UNIT_BY_MODEL` yet and would show the code. The five samples have replies to 2.0.0, which stay usable.
- Not deployed.
- Tests: `modules/spec_compliance` 1,282 passed, 2 skipped; `apps/backend` 268 passed, 15 skipped (local database is opt-in); before the run and again after section 3.
