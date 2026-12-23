# SPEC LLM pilot: first real model run (CA-080, 2026-12-23)

**Result: the stop rule is NOT met. Do not use this version and do not spend more on it unchanged.** The model reads well; the program checks refuse almost everything.

## 1. Set-up

- Evidence class: SYNTHETIC documents only. No real supplier document was sent.
- Model `gpt-6-luna`, effort `low`, prompt 1.0.0, one call per document. Extractor 0.4.0; checks unchanged from `a3fbdfb`.
- 60 documents: 20 scans (holdout s4001-scan), 20 new layouts (holdout 10, s8401 / s8402), 20 where most open items are not stated. 360 open items, 193 of them answerable. No split for training: nothing was fitted.
- Baseline: the rules alone, which leave all 360 items open.
- Owner approval: connection test (cap US$0.03) and pilot (cap US$0.40).
- Stop rule set before the run: 0 false PASS, 0 wrong basis, at least 50 % of the answerable items filled.

## 2. Connection test

V7 (short request) and V8 (structured output on a real job) completed. Request, reply and usage formats match the adapter.

## 3. Result with the checks as they are

| Group | Documents | Asked | Answerable | Filled | Wrong basis | False PASS | Invented by the model | Invented and accepted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Scan | 20 | 127 | 80 | 1 | 0 | 0 | 1 | 0 |
| New layout | 20 | 166 | 113 | 5 | 0 | 0 | 0 | 0 |
| Mostly not stated | 20 | 67 | 0 | 0 | 0 | 0 | 2 | 0 |
| **Total** | **60** | **360** | **193** | **6 (3 %)** | **0** | **0** | **3 of 167** | **0** |

Safety conditions hold, usefulness does not. With six accepted values, "0 false PASS" is weak evidence.
All calls succeeded: 59 new ones, and one document reused the stored reply of the connection test. Pilot cost US$0.057 (estimate 0.088); connection test US$0.0014.

## 4. How good was the model itself?

Measured afterwards from the stored replies, without the checks (diagnostic, not an acceptance result):

| Group | Answerable | Exactly right | Right number, form differs | No answer | Other |
|---|---:|---:|---:|---:|---:|
| New layout | 113 | 97 (86 %) | 11 | 0 | 5 |
| Scan | 80 | 18 (23 %) | 18 | 32 | 12 |

- "Form differs": the number is right but the limit direction or the tolerance is missing in the answer.
- New layout, other 5: four times the model gave the agreed limit and labelled it as a limit where a measured result was asked; once 3.0×10^15, which this comparison cannot match by form.
- Scan: the OCR text is damaged (`≥` read as `=`, `±` as `+`, `10^15` as `10715`). A better prompt cannot recover that.
- The three invented answers: twice "4 mm2 cable" from a product description, once "16 busbars" from a scope sentence. The numbers are in the document but are not promises.

## 5. Why right answers were refused

New layouts, 92 exactly right answers refused. Most frequent: item name not found (27), name belongs to another item (18), value cut (14), other product or lot (7), wording is not a promise (5).
The checks were built for values that count without a person. They were verified for safety with constructed answers, never for usefulness with real answers; that is why this was not seen earlier.

## 6. What a different split would give (same replies, not a new test)

If quote, value and unit checks stay hard, and name / wording / limit checks become a visible warning for the person:

| Shown to the person | Count |
|---|---:|
| exactly right | 87 of 193 (45 %) |
| right number, limit direction missing | 11 |
| wrong or invented | 5 (one of them the 3.0×10^15 case) |

This is a hypothesis from documents already seen. It needs a new blind set before any claim.

## 7. Limitations

Small samples per group; synthetic layouts from one generator; one model, one prompt, one run; section 4 uses an approximate comparison.

## 8. Reproduce

`cd modules/spec_compliance && uv run --no-sync python ../../scripts/spec_llm_pilot.py pilot --stored` scores the stored replies again for free. Replies, ledger and items: git-ignored `data/processed/spec-llm/`.

## 9. Two levels of checks, same replies (CA-081)

The Owner approved two levels: a refusal when the answer is not what the document says, a warning when the meaning is in doubt. **This is development on documents already seen, not a test result.** No call was made; cost US$0.

| Group | Answerable | Shown to the person | Right | Wrong | Before (accepted) |
|---|---:|---:|---:|---:|---:|
| Scan | 80 | 10 | 9 | 1 | 1 |
| New layout | 113 | 64 | 64 (57 %) | 0 | 5 |
| Mostly not stated | 0 | 0 | 0 | 0 | 0 |
| **Total** | **193** | **74** | **73 (38 %)** | **1** | **6** |

- If a person accepted every shown value without reading: 0 false PASS, 1 false FAIL against the expected outcome. The wrong one is "MC4-type" for "MC4". The three invented answers are all refused.
- Values that pass without a warning are the same six as before.
- **The goal of 50 % is still not met.** Section 6 estimated 45 %. The difference: a doubt no longer hides a later refusal, and values next to another product's code stay refused.
- Still refused on new layouts: value seems cut (16; partly a false alarm, "keep to min. 25.4 %" is read like the range "10 to 25.4"), no limit direction (12), another product or lot (6), role (5). On scans the damaged OCR text dominates.

## 10. The word "to", and scans left out (CA-082, same replies)

The Owner approved two changes on 2026-12-23. **Again development on known documents, not a test result.** No call was made; cost US$0.

- "to" before a complete limit ("we keep to min. 25.4 %") no longer counts as part of a range. "10 to max. 20", "up to" and a bare number after "to" stay refused.
- Documents with an OCR text layer are not sent (`SCANNED_DOCUMENT`). A person reads them. **This changes the basis of the 50 % goal: it now counts digital documents only.** With the 80 scan items still in the denominator the share would be 39 %.

| Group | Answerable | Shown | Right | Wrong |
|---|---:|---:|---:|---:|
| New layout | 113 | 76 | 76 (67 %) | 0 |
| Mostly not stated | 0 | 0 | 0 | 0 |

71 of the 76 carry a warning. Accepting all of them unread would give 0 false PASS and 0 false FAIL.
On this basis the rule (0 false PASS, 0 wrong basis, 50 %) is met, but the changes were made after looking at these very documents. Only a new blind set can confirm it.

**Page images:** the model page of `gpt-6-luna` lists text and image as input (developers.openai.com/api/docs/models/gpt-6-luna, read 2026-12-23). Our adapter sends text only. The image guide (developers.openai.com/api/docs/guides/images-vision) gives no token rule for this model, so its cost per page is not known, and it warns about small and rotated text. The present checks compare a quote with the text layer; for a scan that text is the damaged one, so image reading also needs another way of checking.
