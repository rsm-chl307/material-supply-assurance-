# Extractor 0.13.0: three repairs after the blind test, replayed free on 98 known documents (CA-157, 2026-12-30)

**The three faults of [CA-155](SPEC_BLIND_TEST_RESULT_CA155.md) are repaired in the local version, and no right value was lost.** The number of items handled right does not change (693 of 872). What changes is safety: 6 values are no longer called a guarantee, and 3 wrong iron values are no longer shown as numbers.

All 98 documents are known, and the repairs were made for faults found in them. `PUBLIC_PROXY`, labels by AI: **a development figure, not a new score.** The result of the blind test stays as published, with its reservation. Nothing is deployed. Decision: ADR-069.

| Run | |
|---|---|
| Code | extractor 0.13.0, second design, prompt 4.0.0 unchanged; before: `6f7a1cd` (0.12.1) |
| Replies | the stored ones of CA-154 (66 documents) and CA-155 (32); kill switch on, **no call, US$0** |
| Command | `scripts/score_labelled_ai.py FOLDER --design fields --stored --out data/processed/spec-ca157/{h1,h2,fin,v7}` |
| Files (outside Git) | `stored.json`: h1 `53f01e58…`, h2 `ee40729e…`, fin `f213c376…`, v7 `af3aa599…` |

## 1. Result

| 872 items | Before | After |
|---|---:|---:|
| **Handled right** | 693 (79 %) | **693 (79 %)** |
| of these, right value | 406 | 406 |
| of these, needs a person and went to one | 287 | 287 |
| Missed: stated, left to a person | 146 | 149 |
| of these, the text is shown | 59 | 62 |
| Wrong value shown | 15 | **12** |
| Value without a clear basis shown | 18 | 18 |
| Reference value called a guarantee | 0 | 0 |
| "Not declared" called a guarantee in TI-2 | 6 | **0** |
| Wrong value used without a person | 0 | 0 |

23 of 872 rows changed, all in the six documents below: CS-1 (1), SA-1 (1), SA-3 (1), TI-2 (6), AK-1 and GY-3 (14, no answer yet). By set, handled right: 139 of 172, 152 of 163, 216 of 281, 186 of 256, each as before.

## 2. The three repairs

1. **"Without commitment" (TI-2).** `leave_worth_open` knew only remarks such as "for reference only". It now also knows wording by which the document binds nobody ("sans engagement", "non-binding", "not a contractual document", "不具約束力"). A value the model calls a guarantee then has an open worth, and a person decides. A common warranty clause does not count: CA-2 has one, and its 9 values stay guarantees. The rules version treats such a remark as a disclaimer too.
2. **Background picture taken for a scan (AK-1, GY-3).** The reader accepted a page with a full-page picture only if all its fonts are embedded. Word leaves Arial and Times out, so one embedded font is enough now. Invisible text, text under the picture, pages without any embedded font and fonts of OCR programs still count as a scan. Of 241 PDFs in the test folders three changed: these two and PF-2 of an older set. The real scans stay scans.
3. **Fe2O3 is not Fe (SA-1, SA-3, CS-1).** If the item asks for iron and the document gives the oxide, or the other way round, the text is shown and no number (`OTHER_CHEMICAL_FORM`). The same holds for the rules version.

**Why no conversion from Fe2O3 to Fe?** The factor (0.699) is exact, but the settings of these items name both forms ("Fe", "Iron as Fe2O3"), so it is not certain which one the limit is meant for. Converting on a wrong guess makes the value 30 % too low, which could turn a FAIL into a PASS. It becomes possible once the settings say which form the limit is for.

## 3. Not measured

**AK-1 and GY-3 have no answer of the model**, because they were never sent. The repair is shown only up to the point that they are read as text with their tables and would be sent. Whether their 10 stated values are then read right needs a paid call (two documents, about US$0.002). Until then they count as missed; by the scorer's own counting they now belong to the items sent, so the v7 figure for right values shown reads 107 of 185 instead of 107 of 175.

## 4. Do the checks still stop wrong answers?

Fault injection on the replies of all four sets, free:

| Fate of 3,352 wrong answers | |
|---|---:|
| refused | 1,865 |
| text only | 758 |
| both readings listed | 30 |
| shown with an alarm | 677 |
| shown with a light note only | 22 |
| shown without any warning | **0** |
| used without a person | **0** |

If a person accepted everything unread, 40 would give a wrong PASS. A person must still compare every value with its text.

**Synthetic documents, rules version:** 480 documents (five known development corpora, one of them scans), 5,457 checks with the old and the new code: 0 better, 0 worse.

## 5. Tests

`modules/spec_compliance`: 1,305 passed, 2 skipped (optional local database); 23 of them are new. `apps/backend`: 268 passed, 15 skipped (the same reason). ruff and mypy clean. No existing test was changed in what it demands.

## 6. Limits and open items

- Only iron is covered. Other pairs (SiO2 and Si, SO3 and SO4) are not checked; no real document has shown the fault yet.
- The list of wordings for "without commitment" is finite; other languages or phrases can still be missed.
- A scan with visible OCR text on top of the picture and one embedded font, for example from a stamp, would now be taken for normal text. No such document is known.
- Before a deployment the website needs a text for `UNIT_BY_MODEL`. `OTHER_CHEMICAL_FORM` gets no sentence of its own (Owner, 2026-12-30): the page shows the general one, "the program could not confirm this answer", with the text of the document.
- No unseen documents are left. Whether the repairs carry over is not shown.
