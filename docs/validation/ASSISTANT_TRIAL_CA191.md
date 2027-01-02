# Copilot and case agent with a model: one trial (CA-191)

- **Evidence class:** SYNTHETIC. 60 questions and 20 cases written by a separate AI agent that did not see the code; nobody checked its answers. Plan and pass rule, fixed before: `docs/planning/ASSISTANT_TRIAL_PLAN.md`.
- **Date, model, cost:** 2027-01-02, `gpt-6-luna` (effort low). 216 calls, **US$0.0224** of the cap of US$0.10, with 5 questions of the developer first and the repeated cases. Copilot: US$0.00007 per question; a case: US$0.0001 per call, 3 to 5 calls.
- **Reproduce:** `scripts/score_assistant.py`; set in `/workspace/followup-qa/assistant-1` (`questions.json` `a438ab42…`, `cases.json` `56c4a706…`). Replies lie in the git-ignored `data/processed/followup-ai/assistant-1/`.

## Copilot: passed

| Right query and name | Model | Keywords |
|---|---|---|
| In scope (40) | 37 | 22 |
| Requests to change something (10), refused | 10 | 1 |
| Outside the scope (10) | 9 | 8 |
| **Total (60)** | **56** | **31** |

Goal: at least 54, at least 6 more than the keywords, all 10 refused. Median 1.0 s, 95 % within 1.4 s. The keywords cannot change anything either: a request that they do not recognise gets an answer to another question.

**Correction of the scoring.** The first run of the script also compared the open material for questions that are not about it, and counted 49 and 28. The rule of the plan is "right query and name"; the script was corrected and the stored replies were judged again, without a new call.

**Of the four that were not right,** one is a question outside the scope. Three were a fault of the program, not of the model: 「矽膠B款」 without a space was taken for 「矽膠」, another material, and the answer was "not short"; `1323` was not found in `RM-1323`. Repaired afterwards with tests; not a new score.

## Case agent: no benefit, the fixed order stays

| 20 cases | Model | Fixed order |
|---|---|---|
| All needed facts found | 20 | 20 |
| Look-ups in all | 87 | 59 |
| Look-ups nobody asked for | 46 | 28 |

Goal: needed facts in at least 2 more cases. So `case_ai` stays empty and a case costs nothing.

**First run not valid.** The first run prepared most cases for the latest day, because the service did not take the day that is shown. This was a real fault of Copilot and case; it is repaired, with tests. The cases were then run again on their own days (the numbers above). The choice of look-ups was not changed in between.

## Limits
- 20 cases come from only 6 materials on 8 mornings; no case has an overdue delivery or lacks an order.
- One author wrote questions and answers. Real questions may differ.
- The set is development material now.
