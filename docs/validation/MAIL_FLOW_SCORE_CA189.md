# Mail flow: score on 30 mails written by someone else (CA-189)

- **Date:** 2027-01-02. **Evidence class:** SYNTHETIC (invented people, orders and documents). US$0, no AI.
- **Set:** 30 mails and contacts by Codex, answers kept apart (`docs/planning/VIRTUAL_MAIL_BRIEF.md`). SHA-256 over the `sha256sum` list of contacts, mails and answer files: `8a202fb1c207c3593ba9aed282a7300f78895921690851515a4b596103adabf9`.
- **Version:** `74dd727`, ERP day 2027-01-14. Scored once with `score.py`; the set is development material now.
- **Step of a person before the score:** 11 documents name only our material number and no supplier product, so the program asks for the product. The developer typed the material number and "certificate", as a buyer would. Nothing else was decided.

## Result

| Measure | Right | Rightly left to a person | Missed | Wrong |
|---|---|---|---|---|
| Sender | 28 | 2 | 0 | 0 |
| Kind of mail | 26 | 0 | 0 | 4 |
| Order changes (mails) | 22 | 8 | 0 | 0 |
| Warnings (bank account, instruction) | 30 | 0 | 0 | 0 |
| Missing attachment | 30 | 0 | 0 | 0 |
| Specification items | 58 | 84 | 34 | 2 |

## What the faults are

- **The 2 "wrong" items are faults of the answer key.** Front glass with coating (`FRONT_AR`) needs at least 93.5 % transmittance; the document says 91.5 %. The program said FAIL, the key PASS. After this correction no specification item was judged wrongly. The printed score is left as it is.
- **The 34 missed items are three documents passed on by a colleague.** Mails of colleagues were not searched for documents. **Repaired** (CA-189): the document is read, and no draft goes to a supplier, because the supplier is not known. Checked on the same, now known, mails; not a new score.
- **Kind, 4 of 30:** three mails without order news and one "see attachment" without a file count as order mails. That costs a click and loses nothing. No rule was added (Owner rule: no new reading rules because of single mails).
- **84 items go to a person:** mostly because a document gives no date or basis that the checks accept, or only catalogue values.

## What this does not show

- **The documents are less varied than the brief asked for.** All 11 that were judged have one layout, and their item names are those of the register. So the specification figures say little about real supplier documents; for those the blind tests on public documents count (CA-155).
- The mails are invented. Eight order mails ending with a person show that reading by rules stays cautious. Whether an AI reads more is the open test in `docs/planning/REPLY_READING_AI_PLAN.md`.
