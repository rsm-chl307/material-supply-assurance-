# SPEC AI version: blind test (CA-083, 2026-12-23)

**Result: the stop rule is met.** For 400 of 472 answerable items (85 %) the person is shown the right value; goal 50 %. 0 false PASS, 0 wrong basis. The AI only suggests; no value counts before a person accepts it.

## 1. Set-up

- Evidence class: SYNTHETIC digital PDFs. No real document, no scan.
- Model `gpt-6-luna`, effort `low`, prompt 1.0.0. Checks and prompt frozen at `b8f5cbf`, before the layouts existed; not changed since. Run once at `96d5770`.
- Documents: 64 in new layouts, 26 (known layouts, not used in CA-080) whose open items are all "not stated". Generator split `holdout7`, seeds 8501 and 8502, 520 documents; the selection depends only on names. Manifests SHA-256 `09b8cbbe…4416` and `cd89a2b5…5524`.
- Layouts by a subagent that did not open the reader, its checks or results. **Not fully blind:** its session loaded `HANDOFF.md` and recent commit titles automatically. The main agent reviewed one or two documents per layout against the truth before the run.
- Baseline: the rules alone leave all these items open.
- Owner approval of the run; cap US$0.20. Estimate 0.109 / 0.141 / 0.231, **actual US$0.097**.

## 2. Result

| Group | Documents | Asked | Answerable | Shown | Right | Wrong | Invented by the model | Invented and shown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| New layouts | 64 | 601 | 472 | 400 | 400 | 0 | 0 of 129 | 0 |
| Mostly not stated | 26 | 62 | 0 | 1 | 0 | 1 | 8 of 62 | 1 |
| **Total** | **90** | **663** | **472** | **401** | **400** | **1** | **8 of 191** | **1** |

- Accepting everything unread would give 0 false PASS and 1 outcome that differs from the expected one: a cell length read from a row called only "Dimension", which the key treats as undecided. It carries the warning that the name may belong to another item.
- **Every shown value carries at least one warning** (usually two or three). No value passed without a warning.

| Layout | Answerable | Right value shown | Main reasons for the rest |
|---|---:|---:|---|
| QS-SORTING (competing numbers) | 180 | 157 (87 %) | model named another role (12), typical value (11) |
| CAT-FAQ (plain) | 164 | 139 (85 %) | model named another role (20) |
| COA-FIELDCODES (plain) | 114 | 91 (80 %) | value stands twice in the quote (12), quote not in one row (7) |
| QS-CONCESSIONS (competing numbers) | 14 | 13 | role (1) |

## 3. What the 85 % does not say

Only items the rules could not read go to the model. In four of the eight layouts nothing answerable was sent, because the rules saw contradicting numbers or several lots and gave the items to a person. All 280 documents in the new layouts, rules only (free):

| Stated items | Count | Share |
|---|---:|---:|
| read right by the rules | 202 | 8 % |
| read wrong by the rules | **0** | 0 % |
| open, would go to the model | 893 | 37 % |
| straight to a person (conflict, unclear) | 1,293 | 54 % |

So on wholly new layouts the AI version helps with about a third of the values. The hardest cases, two competing numbers, mostly stay with a person without any AI help.

## 4. Other limits

- One generator, one model, one run. Layout authors and checks come from the same family of AI tools. Real supplier documents are untested.
- Items of one document are not independent: 472 items come from 64 documents and four layouts.
- With a warning on every value a person may get used to clicking through. The most frequent warning, "unknown word" (384 of 400), says little.

## 5. Reproduce

`cd modules/spec_compliance && uv run --no-sync python ../../scripts/spec_llm_pilot.py pilot --set blind --stored` (free). This set is now used: later changes to checks or prompt need another one.
