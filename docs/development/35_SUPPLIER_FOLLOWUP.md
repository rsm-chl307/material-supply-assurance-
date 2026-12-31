# 35. Supplier follow-up: buyers and material controllers (ADR-071)

## 1. Status and scope
In progress since 2026-12-31. Direction: `docs/planning/PRODUCT_DIRECTION.md`. Stage 1 done except the screen design. Local only, SYNTHETIC data. **Not yet confirmed by real users.**

## 2. What was built
- `packages/followup-contracts` 0.1.0: shared data and JSON Schemas
- `modules/order_followup`: `chase/` (flow A) and `replies/` (flow B); so far empty
- `apps/backend/src/msa_backend/followup`: local app and store; `scripts/run_followup.sh`
- `msa-synthetic followup`: ten mornings of three exports, 72 materials, 15 suppliers, supplier messages, 17 planted cases
- API: `docs/architecture/FOLLOWUP_API.md`

## 3. Methods and design decisions
- New contract package instead of a new version of `domain-contracts`, which would need new replay artifacts.
- Internal report and supplier draft are two types without a common parent, so internal data have no field in the draft.
- A buyer role and a material controller role reviewed the flow before any code; what was taken over is in PRODUCT_DIRECTION §9a. This is a hypothesis, not user evidence.
- The answers are worked out from the true state of the generated world, not from the exported files, and lie outside the repository. Developers do not read them or the generator.
- The local app has no accounts; it refuses to start on Cloud Run.

## 4. How to run
```
cd packages/synthetic-data
uv run msa-synthetic followup --seed 1 --out ../../data/synthetic/followup-demo --answers /workspace/followup-qa/seed-1-answers
```
Seeds 2 and 3 with answers are for QA (`/workspace/followup-qa/`).

## 5. Results
Tests of the generator and the contracts only. No figure about the product yet.

## 6. Limitations
Ten to fourteen of 72 materials are short on most days: more than in a normal factory, chosen for testing. The open questions for real users are in PRODUCT_DIRECTION §12.

## 7. Handover
Next: the two modules in parallel, the website, then QA.
