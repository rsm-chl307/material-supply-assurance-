# 35. Supplier follow-up: buyers and material controllers (ADR-071)

## 1. Status and scope
In progress since 2026-12-31. Direction: `docs/planning/PRODUCT_DIRECTION.md`. Stages 1 and 2 are built; stage 3 (QA and corrections, CA-168 / CA-169) is done up to the local trial of the Owner. Local only, SYNTHETIC data. **Not yet confirmed by real users.**

## 2. What was built
- `packages/followup-contracts` (now 0.6.0): shared data and JSON Schemas
- `modules/order_followup`: `chase/` (flow A) and `replies/` (flow B)
- `apps/backend/src/msa_backend/followup`: local app and store; `scripts/run_followup.sh`
- Website pages behind `VITE_FOLLOWUP`, branch `feat/followup` of the website repository, not published
- `msa-synthetic followup`: ten mornings of three exports, 72 materials, 15 suppliers, supplier messages, 17 planted cases
- API: `docs/architecture/FOLLOWUP_API.md`

## 3. Methods and design decisions
- New contract package instead of a new version of `domain-contracts`, which would need new replay artifacts.
- Internal report and supplier draft are two types without a common parent, so internal data have no field in the draft.
- A buyer role and a material controller role reviewed the flow before any code; what was taken over is in PRODUCT_DIRECTION §9a. This is a hypothesis, not user evidence.
- The answers are worked out from the true state of the generated world, not from the exported files, and lie outside the repository. Developers do not read them or the generator.
- Messages are read by rules, not by an AI model. Words that are not understood are shown to the person; this costs false alarms on purpose.
- An unchanged ERP export does not undo an accepted date; an ERP that changes the line counts again.
- Entries of one reply belong together (a split). After an accepted split, a new reply is compared with the split, not with the ERP.
- The packages are development dependencies of the backend, so they stay out of the public service bundle.
- The local app has no accounts; it refuses to start on Cloud Run.

## 4. How to run
```
cd packages/synthetic-data
uv run msa-synthetic followup --seed 1 --out ../../data/synthetic/followup-demo --answers /workspace/followup-qa/seed-1-answers
```
Seeds 2 and 3 with answers are for QA (`/workspace/followup-qa/`).

## 5. Results
See `docs/validation/FOLLOWUP_QA_CA168.md` and `FOLLOWUP_QA_CA169.md` (SYNTHETIC). Chase list: 0 differences to the planted answers, no hidden stop in 5,037 stops of random worlds. Reading, 150 new messages of round 4: 1 silent miss, 0 wrong values, 36 false alarms in 100 lines of ordinary messages.

## 6. Limitations
No real message, ERP export or user so far. Attachments are not read. No accounts, one user at a time.

Ten to fourteen of 72 materials are short on most days: more than in a normal factory, chosen for testing. The open questions for real users are in PRODUCT_DIRECTION §12.

## 7. Handover
Next: the Owner tries it locally; the Owner decides how messages are read. **Do not add more words or rules to the reader:** four rounds showed that this does not generalise. Pitfall: what a person accepted is a history (`store.py`); a repeated decision, an ERP change and a phone date must keep their order, see the tests in `test_followup_replies.py`.

## 8. Commits
`2486827` (CA-165), `4ffa42b` to `e7febae` (CA-166), `a8c16ef`, `b04d003` (CA-167), `0f3333d` to `c9e0356` (CA-168), `e948eb5` to `7158308` (CA-169).
