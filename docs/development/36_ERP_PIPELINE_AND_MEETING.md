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

## 10. ERP simulation console (ADR-074, CA-181)

**Status and scope.** Built locally for the 2027-01-14 SYNTHETIC example. The Owner can edit the simulated ERP and observe the follow-up and meeting results. It is not a full ERP. The website branch is local only; there is no deployment, paid call or real data.

**What was built.** `apps/erp-simulator/` provides a small FastAPI page on 127.0.0.1:8790, seven operations and a recent-change list. `scripts/run_erp_simulator.sh` starts it. `apps/backend/src/msa_backend/followup/state_routes.py` adds `POST /api/followup/source/refresh`. The website data-source page calls it and invalidates the state, chase, meeting and source caches. See the component README and `docs/architecture/FOLLOWUP_API.md` for commands and the API.

**Methods and reasons.** The console uses `erp_sim_rw` only. Since this role lacks UPDATE permission, an edit checks for exactly one matching row, deletes it by `ctid` and reinserts the replacement in one transaction. Receipt, inspection and stock moves are committed together; negative balances and over-receipts are refused. Every edit advances the source export minute. The pipeline is invoked through the `msa-erp` CLI, without importing the service's internal modules. The refresh first reads a complete mart morning and only then calls `save_day` under `store.lock`; it keeps replies, manual counts, phone dates and settings. A failed mart read leaves the stored day unchanged. The local console refuses a non-local or non-demo database, and writes require the local page's Origin and token.

**How to run and verify.** Start the console with `scripts/run_erp_simulator.sh`; use a separate temporary follow-up store and port for tests, never `data/processed/followup` or an already running 8780. Run `scripts/check_all.sh apps/backend apps/erp-simulator services/erp-pipeline` without secret variables for the backend SPEC suite. Run the simulator and pipeline database tests separately with the local secret variables, inside rollback-only test transactions. Website checks: `npm test`, `npm run typecheck`, `npm run lint` in `web/` of the `feat/followup` worktree. Browser acceptance used Chromium against console :8790, follow-up :8781 and website :5182; the running :8780 service was untouched.

**Results and evidence (SYNTHETIC).** The initial 2027-01-14 shortage list had four materials: RM-1183 on 1/21, RM-1316 on 1/26, RM-1498 on 1/27 and RM-1323 on 1/30. Calculations below use the initial day-by-day balances, then compare the rendered page and meeting material risk with the changed list.

| Case | Hand calculation before interaction | Browser and pipeline result |
|---|---|---|
| a. Release QL-00331, 2,700 PCS of RM-1183 | The 1/21 balance is -181; release adds 2,700, making it 2,519. The first shortage leaves the 30-day horizon ending 2/13. | W02 2,700 → 0, W01 559 → 3,259; RM-1183 no longer has a stop in the list. Meeting material IDs equal the list. |
| b. PO-2701029 due 1/28 → 1/25 | Its 2,200 KG becomes usable on 1/26 instead of 1/29. The 1/26 balance is -144 + 2,200 = 2,056; after the same 2,200 arrives, the later 2/1 balance remains -324, so the first stop becomes 2/1. | First stop 2/1, 1/26 balance 2,056; meeting shows RM-1316. `first_due_date` remains unchanged. |
| c. RM-1008 W01 stock 2,442 → 0 | The first open need is 210 PCS on 1/15; with no usable stock before that need, the first balance is -210 and the material belongs to the one-week group (through 1/21). | First stop 1/15, balance -210; chase and meeting both show RM-1008. |
| d. Source versus stored morning | Editing `erp` alone cannot affect the stored snapshot; running the pipeline changes `mart`, not the stored snapshot. | Both comparisons remained identical before explicit refresh; the change appeared after refresh. |
| e. Restore | Replaying the original source and refreshing should reproduce the initial list. | Every field of the `ChaseList` matched the initial JSON, with no differing fields; meeting material risk matched. |

The changed runs read in `CHANGES` mode. A forced full read after case c (empty `raw.image`, then `msa-erp run`) gave the same `items`, `below_safety` and `undetermined` results as the changed run. The database and follow-up store were returned to the original 1/14 morning after case e. Source data are generated assumptions; these results validate the plumbing and injected changes, not a real ERP integration or commercial shortage accuracy.

Final checks: backend `scripts/check_all.sh apps/backend` without secret variables: 352 passed, 22 skipped, ruff and mypy passed; the focused local PostgreSQL follow-up tests: 13 passed. Console: 9 passed with PostgreSQL, 4 passed and 5 skipped without it; ruff and mypy passed. Pipeline: 56 passed with PostgreSQL, 9 passed and 47 skipped without it; ruff and mypy passed. Website: 246 vitest tests passed; tsc and oxlint passed. The source freshness test now checks the ordering and limit of the recent-run view because a fixed historical four-run sequence ceases to be recent after normal validation reruns. No SPEC test was run with secret variables.

**Limitations and open items.** The console's recent-change list is not durable. A restore invokes the existing `simulate` and `run` CLI commands in sequence; a run failure must be resolved before follow-up refresh. The Owner's local trial and validation with real users remain open. The hand calculations cover the specified synthetic cases only.

**Handover.** Keep the two-step pipeline and refresh boundary explicit. Never make a supplier reply or manual count an ERP source edit. The console's source day is deliberately fixed; loading the next morning would overwrite manual edits. Use the existing `erp_sim_rw` permissions and the exact-row check if another field is added.

**Commits.** CA-181: this repository's verified commit; website `feat/followup`: `522d368`, local commit only, never pushed.
