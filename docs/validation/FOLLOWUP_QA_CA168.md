# Supplier follow-up: quality checks, rounds 1 and 2 (CA-166 to CA-168)

- **Evidence class:** SYNTHETIC only. All messages, orders and stocks are invented, the test messages by an AI agent. Nothing here says how the tool does on real supplier mail or a real ERP export.
- **Dates and versions:** 2026-12-31. Round 1 at `b04d003`, round 2 at `e0aa11f`.
- **Who:** a QA agent that did not write the code. It fixed its expectations before each run and adjusted two judgements of round 2 afterwards (marked in its file). Messages and answers are outside the repository in `/workspace/followup-qa/`.
- **Cost:** US$0. No AI model reads the messages; the reading is deterministic.

## 1. Chase list (flow A)

| Check | Result |
|---|---|
| Planted answers, seeds 1 to 3, 307 shortages, all fields | 0 differences (rerun at `e948eb5`) |
| Round 1: independent calculator, 320 random worlds, 2,179 stops | 0 differences |
| Round 2: 380 worlds over five days with imports, accepted, refused and phoned dates | 1 wrong (N1) |
| Round 2: no schedule column, receipts only, 120 worlds | 0 wrong |
| Round 2: the same, ERP dates also move, 120 worlds | 1 false early stop (safe side) |

## 2. Reading supplier messages (flow B)

Unit: one order line of one message.

**The figure that counts: 150 new messages, round 2**

| | Ordinary (75 messages) | Hidden or misleading (75 messages) |
|---|---|---|
| Read right | 59 | 8 |
| Rightly given to the person | 21 | 68 |
| False alarm | 26 | 15 |
| Silent miss, or called unchanged | 0 | 0 |
| Wrong value offered | 0 | 1 |
| Total | 106 | 92 |

One in four lines of ordinary messages (26 of 106) is given to the person without need. The wrong value: "samples on 1/20, delivery seven days after approval" was offered as delivery on 1/20.

**The 265 messages of round 1, before and after the repair.** The developers knew the failing examples, so the right column shows only that these are repaired.

| | Before | After |
|---|---|---|
| Change read right | 68 | 64 |
| Rightly given to the person | 135 | 174 |
| Unchanged or not mentioned, right | 59 | 54 |
| False alarm | 36 | 44 |
| Called unchanged, words not shown | 13 | 0 |
| Called unchanged, sentence shown elsewhere | 6 | 0 |
| Wrong value | 9 | 0 |
| Not mentioned, no words shown | 13 | 3 |
| Total | 339 | 339 |

**Example data** (three seeds, 45 messages, 215 lines) at `e0aa11f`: 208 right, 7 given to the person without need, 0 missed. The generator belongs to the project, so this is a regression check, not a score.

## 3. Faults of round 2 that could hide a line stop

| | Fault | State |
|---|---|---|
| N1 | Deciding one line of a reply again made old dates of its other lines the newest | repaired in `c9e0356`, with a test |
| N2 | After an accepted split, a return to the ERP date looked unchanged | repaired in `c9e0356`, with a test |
| N3 | An ERP change equal to the last part of a split was ignored | repaired in `c9e0356`, with a test |
| N4 | Two replies of one day handled in reverse order, no warning | warning `SAME_DAY_REPLY` in `c9e0356` |

The random worlds were **not** run again after these repairs; that belongs to round 3.

## 4. Walk of two played roles

A buyer role and a material controller role used the pages in a real browser. Both said: not yet ready for the owner. The main reasons were a wrong hand-over order, an export with 4 of 10 materials, a stock count that ended silently, price increases and cancellations described as a missing date, and "ask material control" without a way back. The corrections are task CA-169. Played roles are a hypothesis, not user evidence.

## 5. Limitations
- No real message, no real ERP export, no real user, no two users at once.
- The same AI model family wrote the code, the messages and the expectations, so shared blind spots are possible.
- Attachments are not read. An answer typed inside quoted mail without a mark can go unnoticed.
