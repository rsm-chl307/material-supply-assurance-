# 36 — Simulated ERP, pipeline and meeting mode (ADR-072)

## 1. Status and scope
Built 2026-12-31 to 2027-01-01: simulated ERP, pipeline, follow-up tool reads from it, seven pages of the meeting mode, page of the data source. Extended on 2027-01-01 by the realistic month and the to-do list (ADR-073, §9). Open: trial by the Owner. Local and SYNTHETIC only; nothing is deployed.

## 2. What was built
| Part | Where |
|---|---|
| Generator of the ERP, ten mornings, 19 tables | `packages/synthetic-data/src/synthetic_data/erp_demo.py` (`msa-synthetic erp-demo`) |
| Database, transformations, views | `services/erp-pipeline/` (`msa-erp simulate / run / days / status`) |
| Reader for the follow-up tool | `apps/backend/src/msa_backend/followup/erp_source.py` |
| Data of the meeting mode | `meeting_routes.py` beside it; definitions in `docs/architecture/MEETING_MODE.md` |
| Scenarios | `modules/order_followup/src/order_followup/chase/scenarios.py` |
| Pages | website repository, `web/src/pages/MeetingPage.tsx`, `web/src/components/meeting/` (conclusions in `sentences.ts`), `components/followup/chase/DataSourcePage.tsx` |
| Start of the whole site | `scripts/run_local_site.sh` |

Architecture and rules: `docs/architecture/ERP_PIPELINE.md`.

## 3. Methods and design decisions
- **ELT.** Rows are stored as they are and changed inside the database, so each number leads back to a source row.
- **One transaction per run, one run per morning.** Repeating it replaces the morning; a failure leaves the last good data.
- **Views as the only contract.** The reader's role has rights on schema `mart` only.
- **One way of saving a morning.** Files and ERP both end in `save_day` (`chase_routes.py`), so counts, promises, doubts and history behave the same.
- **The meeting shows the figures of the shortage list.** It does not calculate a second time.
- **On time means the date agreed first.** Otherwise a supplier who postpones is always punctual.

## 4. How to run and verify
```bash
pg_ctlcluster 17 main start                      # if PostgreSQL is down
set -a; . ~/.config/material-supply-assurance/secrets.env; set +a
cd services/erp-pipeline && uv run alembic upgrade head
uv run msa-erp days --source ../../data/synthetic/erp-month --until 2027-02-02 && uv run msa-erp status
MSA_SYNTHETIC_DIR=$PWD/../../data/synthetic uv run pytest -q
cd ../../apps/backend && uv run pytest -q tests/test_followup_erp.py tests/test_followup_meeting.py
scripts/run_local_site.sh                        # from the repository root; http://localhost:5181
```
CI has no PostgreSQL: there the database tests are skipped, so run them here before a push.

## 5. Results (SYNTHETIC)
- Pipeline: 51 passed with the database; 9 passed and 42 skipped without. One morning takes about 0.6 s.
- The complete shortage list from the ERP equals the one from the three files on all ten mornings (`test_the_same_list_from_both_sources`).

## 6. Limitations
- The ERP is invented. A real one needs its own mapping, access and approval.
- What managers want to see is an assumption; no manager has confirmed it.
- The example has 42 receipts in its last week against 5 the week before, because the open orders of the example fall due then. A chart of receipts per week shows this step.
- The simulated ERP always holds one morning; the mornings of the example are loaded ahead with `msa-erp days`.

## 7. Handover
- A new source field: migration, `sql/03_typed.sql`, `04_core.sql`, view; then the reader.
- Never pass the database address as a pytest argument or fixture value: pytest prints it when a test fails.
- `numeric` columns come back as `972.000000`; `plain()` in `erp_source.py` removes the zeros, since they would be printed in letters.
- If the example data change, generate again (§9) and run `msa-erp days`.

## 8. Commits
`b594656` (decision, skeleton), `0a894df` (generator), `dcd2789` and `9567a79` (pipeline), `0aba61a`, `84b10e0` (follow-up reads it), `4c09b96` (meeting data), `17b5565` (scenarios). Website, local only: `17b75c3`, `ae232d1`, `7f71a8e`.

## 9. Realistic month and to-do list (ADR-073, CA-177 to CA-179)
**Example.** `uv run msa-synthetic factory-month --example DIR --erp DIR --causes FILE` in `packages/synthetic-data`. 75 days of warm-up, then 30 mornings. Each shortage is planted with a cause (`TROUBLES`), written to the causes file. Line A runs 24/7, line B two shifts; safety stock covers 5 to 10 days. All of this is assumed.

**Pipeline.** Triggers in `erp` write a change log; a run takes the changes in the same transaction, so a failed run loses nothing. Full reading on Sundays, on an empty image, or when row counts differ. Migration 0006.

**Actions** (`modules/order_followup/.../chase/actions.py`). The first that helps: release inspection, get the overdue delivery, pull the order forward, order what is requested, buy, buy and reschedule. Quantity to buy = safety stock less the lowest balance within 30 days with everything ordered so far, rounded to the minimum and the lot size of the supplier. It is shown for every material, also when another action comes first; doing both would leave too much stock, and the page says that buying is for the case that the action fails. No ranking by price, nothing is ordered.

**Groups.** Within 7 and within 30 calendar days by the expected stop date, no material twice. Materials below the safety stock without a stop are listed separately.

**Fixtures of the website.** `followupMonth.json` is recorded from the service (2027-01-14). `followup.json` holds the older planted cases, recorded again from files. In `meeting.json` the new fields were added by calculation.

**Pitfall.** Run the backend tests for SPEC without the variables of `secrets.env`; with them three tests fail.

**Commits.** `9fa8f88`, `410dbf3`, `fb85731` and the commit of CA-179. Website, local only: `3099802`.
