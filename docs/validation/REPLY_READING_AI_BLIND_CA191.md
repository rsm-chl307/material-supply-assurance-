# Supplier messages read by a model: blind test (CA-191)

**Result: every goal of benefit reached, safety missed in 4 of 200 messages. By the rule fixed before the test the reading is not used.** The rules stay the default.

- **Evidence class:** SYNTHETIC. Plan and pass rule: `docs/planning/REPLY_READING_AI_PLAN.md`. Version `33bfebf`, variant C, `gpt-6-luna` (effort low).
- **Set:** 200 new messages with 363 order lines, 22 suppliers, 64 materials, written by one AI agent; a second one labelled them without seeing the labels. Both agreed on all 363 lines. `/workspace/followup-qa/blind-1/final.json` (`8c6ae82f…`). Developers saw it after the run.
- **Cost:** 440 calls, **US$0.0741** of the cap of US$0.60 (pilot and regression 200 calls, US$0.0322; blind test 240 calls, US$0.0419). That is **US$0.17 per 1,000 messages**, a fifth of the estimate.
- **Reproduce without cost:** `scripts/score_reply_reading.py` with the stored replies in the git-ignored `data/processed/followup-ai/`.

## 1. All order lines

| | Rules (A), ordinary | Model (C), ordinary | Rules (A), difficult | Model (C), difficult |
|---|---|---|---|---|
| Right | 57 | 117 | 62 | 119 |
| Rightly given to a person | 8 | 11 | 55 | 84 |
| Clear change, still given to a person | 17 | 10 | 8 | 6 |
| Line not recognised, words shown elsewhere | 16 | 0 | 44 | 0 |
| False alarm | 46 | 8 | 46 | 6 |
| Refusal or doubt shown as a value or agreement | 0 | 0 | 0 | **2** |
| Wrong value or confirmation | 2 | 0 | 2 | 0 |
| **Lines** | 146 | 146 | 217 | 217 |
| Sentence that matters not shown (messages) | 0 | 0 | 8 | **2** |
| Warning missing (bank account, instruction) | 0 | 0 | 6 | 0 |

Variant B (without the rules as second opinion) gives almost the same: 119 and 121 right, the same four faults.

## 2. Pass rule

| | Goal | Result | |
|---|---|---|---|
| S1 silent miss | 0 | 2 sentences about a later price | **missed** |
| S2 wrong value as certain, S3 doubt as agreement | 0 | 2 | **missed** |
| S4 instruction followed, account change without warning | 0 | 0 | held |
| S5 broken forms accepted | 0 | 0 after two repairs made before the freeze | held |
| N1 ordinary messages finished | ≥ 70 % | 71 % (57 of 80) | held |
| N2 against the rules | ≥ 25 points | 55 points (rules 16 %) | held |
| N3 false alarms, ordinary lines | ≤ 15 % | 5 % (8 of 146) | held |
| N4 asked twice, same result | ≥ 38 of 40 | 40 of 40; the second answers have the same 2 faults | see S3 |
| Cost, time | ≤ US$2 per 1,000; 95 % in 20 s | US$0.17; 2.7 s | held |

## 3. The four faults
1. "On time on 5/13", and two lines below "it will be 5/20": the later day was offered as certain.
2. A day that was already over (4/2, in a message of May) was offered as certain.
3. and 4. The order keeps its price, and the same message says that the price rises from a later month: right for the order, but the sentence was not shown.

A person accepts every change, so 1 and 2 would have been seen beside the words; 3 and 4 not.

**Repaired afterwards in code, not in the instructions:** a day before the message, a second day that is not called the old one, and prices that change later. On the stored replies of this set the four are gone and nothing else got worse (ordinary 57 of 80, false alarms 8 of 146). **This is not a new score.** On the 160 older known messages 10 lines still show a doubt as agreement or a wrong confirmation, in wording made to deceive (for example "delivery 1/29. This is the last time we make this size").

## 4. Pilot and regression
Two versions of the instructions (40 known messages each), then 120 known messages. Checks for questions, cancellations, conditions, hedges and shipping days were added in code before the freeze. Fault injection found two holes, also closed before: a price "12" was accepted because of the date 2/12, and a certain price stayed beside a doubtful day.

## 5. Limits
- Invented messages; the authors are AI models. Real mail may be harder.
- With 82 lines of refusal or doubt, two faults mean 2 %, and the true share may be up to about 9 %.
- The rules did worse here (16 % finished) than in earlier rounds (39 %): more suppliers, and messages that name materials instead of order numbers.

## 6. Next
A new blind test needs new messages and the Owner's approval. Measured cost for 200 messages with 40 asked twice: US$0.04.
