# Stage 38: mail flow with SpecGuard

## 1. Status and scope
ADR-076; CA-185. Built locally: test mailbox, inbox, specification review inside the mail, drafts, local outbox. Designed only: production trial. Open: score on mails written by someone else.

## 2. What was built
- `order_followup/mail`: reads `.eml`, sorts by rules, writes drafts.
- Backend: `followup/mailbox.py`, `followup/mail_routes.py`, `material_specs.json` (SYNTHETIC link material to specification). `spec_probe.read_safely` is now shared with the SpecGuard website.
- `followup-contracts` 0.10.0: role of a contact.
- Website (`feat/followup`, local): tabs 收件匣 / 交期比對 / 寄件匣, mail page, SpecGuard components with cases of the follow-up service.

## 3. Methods and reasons
See `docs/architecture/MAIL_FLOW.md`. In addition:
- One request reads one mail, so that the page shows progress and a bad document delays only itself.
- Items not found are not put into the supplier's mail by the program: a reading gap would look like the supplier's fault.
- Any statement about an order makes the mail also an order mail. A missed date costs more than one extra click.

## 4. How to run and verify
`scripts/run_local_site.sh`, then `/followup/replies`. Mailbox: `MSA_FOLLOWUP_MAIL` (default `data/synthetic/mail-demo`, built by `scripts/build_mail_demo.py`). To start again, remove the folder `data/synthetic/mail-demo` and restart.
Tests: `apps/backend/tests/test_followup_mail.py`, `modules/order_followup/tests/test_mail.py`, website `src/pages/Mail.test.tsx`.

## 5. Results
Eight development mails (SYNTHETIC) end at the expected next step. They were used while building: **not a score**.

**Score on 30 independent mails (CA-189, once, no model):** `docs/validation/MAIL_FLOW_SCORE_CA189.md`. Afterwards one gap was repaired: documents that a colleague passes on are read too. The set is now development material.
 Test counts: CA-185.

**CA-192 replay repair:** `docs/validation/REPLY_READING_REPAIR_CA192.md` holds all ten row decisions and the complete before/after breakdown of pilot, regression and blind-1. The focused AI-reader test had 39 passed. `scripts/check_all.sh modules/order_followup` passed ruff and mypy, then had 1,379 passed and 1 failed: the unchanged `test_many_short_lines_are_read_quickly` exceeded its 2-second bound by about 0.01–0.08 seconds in three full runs on this host. The same test passed when run alone (1 passed). The whole-module gate is therefore not claimed as passed.

## 6. Limitations and open items
- Rules sort and read the mails. **Reading by a model (CA-191):** `modules/order_followup/src/order_followup/replies/ai_read.py`, variant C. Blind test: benefit reached, safety missed in 4 of 200 messages, so it is not connected to the service (`docs/validation/REPLY_READING_AI_BLIND_CA191.md`). The model never sees ordered values; code checks every value against the words. CA-192 repaired eight flagged lines by checking acknowledgements, relative dates, unseen signed forms, combined orders, tax basis and change notices. Two labels remain disputed; see `docs/validation/REPLY_READING_REPAIR_CA192.md`. The repair has only been replayed on known stored responses. A new blind test is task 4.
- Goods in inspection: changed by ADR-077 (stage 36 §11).
- No online version.

## 7. Handover
The mails of `/workspace/followup-qa/mail-1` are scored and may be read, with their answers. A new score needs new mails. Do not add sorting rules because of single mails. Keep `INSTRUCTIONS` unchanged; both allowed revisions were used. Until task 4 is complete, do not edit `modules/order_followup`, `packages/llm-gateway`, `assistant_ai.py` or `scripts/score_reply_reading.py`.

## 8. Commits
`ba290f6` (original code); `6527470` (CA-192 replay repair, frozen until task 4); website `67760d2` (local).
