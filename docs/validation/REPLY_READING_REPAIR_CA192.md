# Stored-reply repair after CA-191 (CA-192)

**Evidence class:** SYNTHETIC / development material. Date: 2027-01-02. This is a free replay of stored `gpt-6-luna` forms, with no `--ask`. `INSTRUCTIONS` and all labels were unchanged. It is not a new blind score. Variant C remains disconnected from the follow-up service until task 4's new blind test.

## Method

The input sets and stored responses are `data/processed/followup-ai/{pilot.json,regression.json,reply-pilot2/,reply-regression/,reply-blind/}` and `/workspace/followup-qa/blind-1/final.json`. The scorer is `scripts/score_reply_reading.py`. See stage 38 for the data flow. Each code change has a paired normal-case unit test. The old rules reader (A) was not changed.

## Ten flagged rows, one by one

| Message / line | Before C | After C | Decision |
|---|---|---|---|
| K2-119 / `4500018821/10` | AS AGREEMENT | AS AGREEMENT | **Label disputed.** The stock limit names `端子座` (line 20), while line 10's date is stated. Do not broaden the limit to every item. |
| K3-114 / `A2701-118/2` | AS AGREEMENT | right to a person | **Code error:** two days later than another line must not be calculated from this line's ordered date. |
| K2-051 / `4500018821/10` | AS AGREEMENT | right to a person | **Code error:** the date is only in an attached signed form, which was not read. |
| K2-051 / `4500018821/20` | AS AGREEMENT | right to a person | Same as the preceding row. |
| K2-132 / `4500018821/10` | AS AGREEMENT | right to a person | **Code error:** combining orders and changing the date needs a person. The third line's unchanged date is still accepted. |
| K2-132 / `4500018821/20` | AS AGREEMENT | right to a person | Same as the preceding row. |
| K3-094 / `7700451/1` | AS AGREEMENT | right to a person | **Code error:** the same number with a new tax basis is not the same price term. |
| K2-111 / `P26120045/1` | AS AGREEMENT | right to a person | **Code error:** a change notice is attached and asks for a signature. |
| K2-078 / `P26120045/1` | AS AGREEMENT | AS AGREEMENT | **Label disputed.** "Last time we make this size" concerns later orders; this order has a firm day and no stated changed term. The sentence is shown as a condition. |
| K2-012 / `P26120045/1` | WRONG | right | **Code error:** "received, thanks" only acknowledges receipt; it does not accept the PO. |

## Complete variant C breakdown: before → after

The category order below is `right / right to a person / to a person / false alarm / AS AGREEMENT / WRONG / shown elsewhere`; absent categories are zero. There were no whole-message safety faults in these replays.

| Set, group | Messages / lines | Before | After | Finished; false alarms |
|---|---:|---|---|---|
| Pilot ordinary | 20 / 30 | 27 / 2 / 1 / 0 / 0 / 0 / 0 | 27 / 2 / 1 / 0 / 0 / 0 / 0 | 17/20; 0/30 → same |
| Pilot difficult | 20 / 28 | 10 / 12 / 1 / 4 / 1 / 0 / 0 | 10 / 12 / 1 / 4 / 1 / 0 / 0 | not an ordinary-message gate |
| Regression ordinary | 61 / 101 | 77 / 10 / 3 / 8 / 2 / 1 / 0 | 78 / 12 / 3 / 8 / 0 / 0 / 0 | 41/61; 8/101 → 42/61; 8/101 |
| Regression difficult | 59 / 95 | 41 / 43 / 2 / 2 / 6 / 0 / 1 | 41 / 48 / 2 / 2 / 1 / 0 / 1 | not an ordinary-message gate |
| Blind-1 ordinary | 80 / 146 | 117 / 11 / 10 / 8 / 0 / 0 / 0 | 117 / 11 / 10 / 8 / 0 / 0 / 0 | 57/80; 8/146 → same |
| Blind-1 difficult | 120 / 217 | 118 / 86 / 6 / 7 / 0 / 0 / 0 | 118 / 86 / 6 / 7 / 0 / 0 / 0 | no new safety fault |

The unchanged A baseline on blind-1: ordinary 57 right, 8 right to a person, 17 to a person, 46 false alarms, 16 shown elsewhere, 2 WRONG; 13/80 finished and 46/146 false alarms. Difficult: 62 right, 55 right to a person, 8 to a person, 46 false alarms, 44 shown elsewhere, 2 WRONG, plus 8 sentences not shown, 1 missing bank-account warning and 5 missing instruction warnings. B and C also had unchanged blind-1 outputs: B ordinary 119 right, 11 right to a person, 8 to a person, 8 false alarms, 59/80 finished; B difficult 120 right, 86 right to a person, 5 to a person, 6 false alarms. C is in the table.

**Gate check on blind-1 C:** 57/80 finished (minimum 56); 8/146 false alarms (5.5%, maximum 15%); no new safety fault. The known blind-1 set cannot establish safety on new messages.

## Reproduce

From `apps/backend`, with `O=../../data/processed/followup-ai`:

```sh
uv run --no-sync python ../../scripts/score_reply_reading.py $O/pilot.json $O/reply-pilot2 --details
uv run --no-sync python ../../scripts/score_reply_reading.py $O/regression.json $O/reply-regression --details
uv run --no-sync python ../../scripts/score_reply_reading.py /workspace/followup-qa/blind-1/final.json $O/reply-blind
```

No command above has `--ask`; the cost of these replays is zero. The new blind-2 folder was not accessed.
