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

### 10.1 Website integration and review fixes (ADR-075, CA-182)

**Status and scope.** Built for the local `VITE_FOLLOWUP=1` website. The simulator remains a separate process with the `erp_sim_rw` role and serves API only; the follow-up backend retains read-only access. The old simulator HTML page and route were removed after browser acceptance. No schema, shortage calculation or pipeline rule changed. This work remains local and uses only SYNTHETIC data.

**Components and contracts.** The website's `/followup/erp` route uses `FollowupShell`, `PageHeader` and MUI. The page shows current risk materials or search matches, the selected material's available/waiting/rejected stock, open orders and work-order needs, then applicable plain-language operations. One save performs ERP write → `msa-erp run` through the simulator API → follow-up `/source/refresh` → cache invalidation. A pending step survives a run or refresh failure, so retry never repeats the ERP write. The refresh response now includes `refreshed_day` and `changed`; the data-source page reports the actual day and whether its snapshot changed. Search resolves material name/number, PO and WO. Pydantic operation bodies return 422 for missing fields, and stable simulator error codes are translated by the website. The Vite proxy routes `/api/erp-sim` before `/api`; its target and the simulator's allowed local Origins/port are configurable. `scripts/run_local_site.sh` starts the simulator alongside its existing services.

**Methods and reasons.** The website checks both the shown follow-up day and source day before editing. If the shown example is past 1/14, it offers a confirmed `POST /demo` restart and warns that trial replies/counts/settings will be cleared. Own imported files are never reset here. The page explains that later days use the original example data. The simulator checks the trusted Host, local Origin, token and demo database independently of the website. A refresh compares the exact stored ERP snapshot for the shown day, not the date of the most recent pipeline run: the example can have later days preloaded. A failed mart read leaves the stored day unchanged. See the [API contract](../architecture/FOLLOWUP_API.md) and [simulator README](../../apps/erp-simulator/README.md).

**Run and verify.** Start the local website with `scripts/run_local_site.sh` and open `/followup/erp`. For an isolated browser trial use a different follow-up port and `MSA_FOLLOWUP_ROOT` outside `data/processed/followup`; set `FOLLOWUP_ORIGIN` and `ERP_SIM_ORIGIN` for the Vite proxy and the corresponding local Origin allowances for both APIs. Run `scripts/check_all.sh apps/backend apps/erp-simulator` without secret variables. Run local PostgreSQL tests for these two apps separately with the local environment; never run SPEC tests with `secrets.env`. In the website `web/` directory run `npm test`, `npm run typecheck`, `npm run lint`, and `VITE_FOLLOWUP=0 npm run build`.

**Results and evidence (SYNTHETIC).** Chromium on isolated ports :5182 (website), :8782 (follow-up) and :8791 (simulator) reproduced the hand-calculated cases from §10: RM-1183 release removed its 1/21 stop; moving PO-2701029 to 1/25 moved RM-1316's first stop from 1/26 to 2/1; setting RM-1008 available stock to zero added a 1/15 stop in the one-week group. Each changed chase risk set equaled meeting material risk; restore reproduced every field of the starting `ChaseList`. The page found RM-1183 by name/number and the expected materials by PO-2701029 and WO-260171. At 1/15 the page blocked editing; after changing 1/14 ERP, source refresh correctly reported that 1/15 had no change. A browser double click followed by a simulated run failure and retry produced one receipt only. Over-receipt and negative stock showed localized 422 errors; a missing operation field returned 422 `invalid_input`. Desktop/mobile light/dark screenshots are local ignored artifacts in `tmp/ca182_browser/`. The evidence validates this synthetic example and local workflow only.

**Checks.** `MSA_FOLLOWUP_ROOT=/tmp/msa-ca182-check scripts/check_all.sh apps/backend apps/erp-simulator`: backend 352 passed/23 skipped; simulator 5 passed/7 skipped; ruff and mypy passed for both. Local PostgreSQL: focused backend ERP/meeting tests 14 passed and simulator tests 12 passed, all database edits inside rollback-only tests. Website: 250 vitest tests passed, TypeScript and oxlint passed; `VITE_FOLLOWUP=0 npm run build` passed, emitted no ERP simulator chunk, and a Chromium visit to `/followup/erp` showed the not-found page with no ERP menu item. The isolated follow-up `ChaseList` and the ERP source export minute were checked again after all browser tests: exact starting list, 2027/01/14 07:40. No SPEC tests inherited secret variables. The legacy HTML page had no tests to remove.

The final 250/250 website result used `npm test -- --no-file-parallelism`. An earlier parallel run after the last route edit had one unrelated W3-page timeout (249/250); that file passed 7/7 alone. Running the build alongside another parallel test attempt produced at least seven timeouts before the attempt was stopped. No existing test was weakened. During test service restart, an omitted `FOLLOWUP_ORIGIN` briefly pointed the test website at the existing :8780 backend; its Origin guard rejected the write, the browser run was stopped, and read-only state comparison showed :8780 still at the original 1/14 example. All completed browser acceptance used :8782 and a temporary store.

**Limitations and handover.** The process-memory modification history disappears on restart. The simulator does not support real ERP data or an arbitrary date. A failed restore CLI run requires retrying restore; the next successful refresh restores the coherent website view. Keep the independent read-only backend and writer API boundary, and never turn the local-only website route on in the public build. No old HTML tests were removed; there were none. Owner trial remains open.

**CA-184 correction (ADR-075).** CA-183 independently found that a completed inspection form remained active and could access a removed lot on the next click; a fully received PO could disappear from the open list and leave its old quantity on the next PO. The website now stores the selected PO line/schedule, lot number, or work-order row identity rather than an array index. It assembles the request inside `try`, releases the busy guard in `finally`, and closes the operation form only after write, CLI run and refresh all succeed. The result and history remain visible. A failed run or refresh still exposes only the remaining-step retry; it cannot repeat the ERP write. The simulator now uses a nested Pydantic discriminator on work-order `field`: demand dates have a `date` value and required quantities a `Decimal` value. This prevents numeric strings such as `0` and `86400` from being interpreted as Unix dates, while the issued-quantity floor remains in force. No shortage calculation, pipeline rule or database schema changed.

**CA-184 evidence (SYNTHETIC).** Two new website regression tests failed before the fix and passed after it. The simulator's numeric-string test initially failed for `0` and `86400` and passed for `210`; all three passed after the model correction. Chromium on isolated :5182/:8782/:8791, with Google Fonts blocked and a temporary `MSA_FOLLOWUP_ROOT`, released QL-00331 for RM-1183, fully received PO-2701025 for RM-1316, and changed WO-260158 required quantity to zero. After each success the form closed while the result/history remained; PO-2701029 was untouched and only one receipt was recorded. Chase and meeting material risk agreed. The browser restored after each case, and the final complete `ChaseList` matched its initial JSON; `erp.system_state` was again 2027/01/14 07:40. Screenshots and baseline are ignored local artifacts in `tmp/ca184_browser/`. The running Owner services on :8780/:8790/:5181/:8770/:8000 were not restarted or stopped, so :8790 still needs an Owner restart to load this API correction.

**CA-184 checks.** `scripts/check_all.sh apps/erp-simulator` without database variables: 8 passed, 8 explicitly skipped; ruff and mypy passed. With the local database variables, `uv run pytest -q` in `apps/erp-simulator`: 16 passed, all mutations rolled back. In `web/`, `npm test -- --no-file-parallelism`: 254 passed across 24 files. A first `check_all.sh` attempt stopped at a formatting check in the new test; `ruff format` corrected it and the complete check passed. No existing test was deleted or weakened. Browser evidence is for the SYNTHETIC local example only.

**Commits.** CA-182: this repository's verified commit; website `feat/followup` `e3aa7f3` is a local commit only. CA-184: this repository's correction commit and local-only website `feat/followup` `8ab6264`; the website must not be pushed.

## 11. Handover text to purchasing (CA-183)

`Handover.tsx` (website) builds one text for the page and for copying: until when the stock lasts, what is missing and until when, the delivery concerned, the request, then the other approved suppliers with lead time, expected arrival and minimum order. The Owner decided that the text makes no choice between suppliers, because the buyer decides. The quantity asked for is `missing_total`, the largest lack before the delivery that ends the shortage: the lack of the first day alone would only move the stop by a day. `followup-contracts` 0.9.0 adds `PurchaseOption.min_qty` and `ReceiptUse.supplier_id`; an open order of another supplier is named on its line. The example of 2027-01-14 has no material that lacks and has open orders at two suppliers; only a test covers that case.

## 11. Goods in inspection (ADR-077, CA-186)

An open lot counts from its arrival plus `workdays_until_usable` and `inspection_workdays`. After that day it does not count until it is released. `ChaseItem.lots` shows each lot; `ChaseList.waiting_release` lists materials that last only because of a release (release by, stop date if not). Shown in the chase list, morning list, handover to quality and the meeting page "material risk".

Example: RM-1183 on 2027-01-13 is no lack but "release by 1/20, otherwise stop 1/21"; on 1/14 the expected day has passed, so it is a lack again. The other 29 mornings do not change.

A stored morning does not know its lots until it is read again: reload the example, or refresh the day.
