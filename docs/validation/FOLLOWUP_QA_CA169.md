# Supplier follow-up: quality checks, rounds 3 and 4 and closing check (CA-169)

- **Evidence class:** SYNTHETIC only. Orders, stocks and messages are invented, the messages by an AI agent. Nothing here says how the tool does on real supplier mail or a real ERP export.
- **Date and versions:** 2026-12-31. Round 3 at `40b70b1`, round 4 at `0a97d1d`, closing check at `7158308`. Rounds 1 and 2: `FOLLOWUP_QA_CA168.md`.
- **Who:** a QA agent that did not write the code and fixed its expectations before each run. Messages and answers lie outside the repository in `/workspace/followup-qa/`.
- **Cost:** US$0. The messages are read by rules, not by an AI model.

## 1. Chase list

| Check | Result |
|---|---|
| Planted answers, 3 seeds, 307 shortages, all fields, at `7158308` | 0 differences |
| Round 3: 360 random worlds over five days, 5,537 stops | stop dates and lacks 0 wrong; undated quantity 6 and ending delivery 5 wrong (S1, S2 below) |
| Round 4: 360 worlds, 5,723 stops | stop date 2 wrong, lack 2 wrong (H1, H2 below) |
| After the repair, run by the main agent at the content of `7811bb9`: 320 worlds with new seeds, 5,037 stops | 0 stops hidden or too late, 2 false early stops (safe side); undated quantity 8, total lack 3, ending delivery 5 and days late 5 differ from the model. The inspected case is a second date without a quantity after a partial delivery, where the tool dates fewer pieces than the model |
| Letters to suppliers | round 3: 571, round 4: 618; nothing internal in any |

## 2. Reading supplier messages: new messages only

Unit: one order line of one message. Each round used 150 messages never seen before.

| | Round 3 ordinary | Round 3 hidden | Round 4 ordinary | Round 4 awkward |
|---|---|---|---|---|
| Read right | 54 | 7 | 48 | 12 |
| Rightly given to the person | 6 | 49 | 6 | 46 |
| Clear change, still given to the person | 8 | 11 | 10 | 21 |
| False alarm | 29 | 19 | 36 | 10 |
| Silent miss | 0 | 0 | 0 | 1 |
| Wrong value as certain | 1 | 2 | 0 | 0 |
| Total | 98 | 88 | 100 | 90 |

- **Round 4, per ordinary message:** 29 of 75 were finished without an unclear line (13 of 47 with a signature, 16 of 28 without). A person needed 1.9 clicks and typed 0.6 values on average (estimate of the QA agent).
- **One click on a refusal:** in round 3, 16 lines carried a suggestion in spite of a real doubt; in round 4 none.
- **Closing check, 30 new messages:** 11 of 15 signed ordinary ones finished without an unclear line. Of 15 with something important below the closing or in the quoted mail, 2 were silent; both answers were typed into the quoted mail.

**Regression at `7158308`** (developers may know rounds 1 to 4): round 1 still has 2 silent lines, round 2 one debatable wrong value, rounds 3 and 4 none. Round 4 ordinary messages finished without an unclear line: 35 of 75.

## 3. What this means

- In all rounds the calculation held; the faults that could hide a stop came from decisions made again after other data had changed. All that were found are repaired with tests.
- The reading by rules does not generalise. Each repair made the known messages better and new wording stayed difficult: about one in three lines of new ordinary messages is a false alarm (round 2: 26 of 106, round 3: 29 of 98, round 4: 36 of 100). More words in the list do not solve this. No further rules are added; the way of reading is a decision for the Owner.

## 4. Known limits
- An answer typed into the quoted old mail can go unnoticed. The page says that this part is not compared.
- Words below a closing that are not understood are shown, but the order line stays "unchanged" (for example 「數量少兩百個喔」).
- After a partial promise, 「全部 1/15 到貨」 dates only the known part; the rest stays undated (safe side).
- Attachments are not read. No real message, ERP export or user; no two users at once. One hostile text of 100,000 characters takes 15 s.
- The same AI model family wrote the code, the messages and the expectations.

## 5. Walk of two played roles (second time)
- **Material controller:** two materials recalculated by hand, both right. Would use the list for the meeting, at first beside the own Excel.
- **Buyer:** would not yet replace mail and Excel; decisive are ordinary signed messages and never missing a price or a refusal. These points were worked on afterwards; the role has not walked a third time.
- Played roles are a hypothesis, not user evidence.
