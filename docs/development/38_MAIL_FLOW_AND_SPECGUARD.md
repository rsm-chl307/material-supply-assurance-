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
Eight development mails (SYNTHETIC) end at the expected next step. They were used while building: **not a score**. Test counts: CA-185.

## 6. Limitations and open items
- Rules sort the mails; the AI test waits for approval (`docs/planning/REPLY_READING_AI_PLAN.md`).
- Goods in inspection count as not usable until released. A delivery that arrives can therefore bring the stop date forward in the list. Owner decision open.
- No online version.

## 7. Handover
Next: `docs/planning/VIRTUAL_MAIL_BRIEF.md` (Codex), then `docs/planning/PRODUCTION_TRIAL_DESIGN.md`. Developers do not read `/workspace/followup-qa/mail-1-answers`. Do not add sorting rules because of single mails.

## 8. Commits
`ba290f6` (code); website `67760d2` (local).
