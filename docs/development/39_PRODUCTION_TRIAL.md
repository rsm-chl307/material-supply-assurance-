# Stage 39: production trial (產銷試算)

## 1. Status and scope
ADR-076 (1); CA-188. Built locally, on SYNTHETIC ERP data. Open: ten cases calculated by someone other than the developer. Until then the old Control Tower pages stay in the local menu.

## 2. What was built
- `services/erp-pipeline` migration 0008: read-only views `mart.open_work_order`, `mart.routing_step`, `mart.work_center_hours`.
- `modules/order_followup/src/order_followup/trial.py`: finish day of each work order, free hours, placing additional pieces.
- `apps/backend/src/msa_backend/followup/trial_routes.py`: the change, the materials, before against after.
- Website (`feat/followup`, local): `/followup/trial`, entry in menu and cover, the kept result on the first meeting page.

## 3. Methods and reasons
- **Only the difference moves a work order.** The same schedule is calculated with and without the change, and each work order moves by the days between the two finish dates. So a plan that is overloaded on paper does not move by itself, and no change gives exactly the meeting mode.
- **Two steps.** A line works in the order of the plan. The test line takes the work orders in the order in which assembly finishes them.
- **Additional pieces** go into free hours after the work planned for the same order; if that is too late, from the first possible day. Each day needs the material of the pieces made on it. Putting all material on the first day made other orders look short of material.
- **Shortages and late orders** come from `build_list` and `customer_page`, unchanged.
- **Hours and material are separate reasons.** "Earliest shipment" is the workday after the last work order, if the material is there.
- The change stands in the address of the page, so reload, back and the meeting lead to the same result.
- A kept trial stores only the change; the result is calculated again.

## 4. How to run and verify
`scripts/run_local_site.sh`, then `/followup/trial`. Tests: `modules/order_followup/tests/test_trial.py`; `apps/backend/tests/test_followup_trial.py` (needs `MSA_ERP_DEMO_MART_URL`, skipped in CI); website `src/pages/Trial.test.tsx`.

## 5. Results (SYNTHETIC)
- No change: the same orders with the same reasons as the meeting mode on all 30 mornings.
- A longer stop never lets orders leave sooner: 15 stops on three lines, sum of days late.
- One answer takes 0.1 to 0.4 seconds.
- **One acceptance point was worded wrongly.** "Fewer hours never reduce the number of late orders" does not hold: when production moves behind a delivery, an order is no longer short of material (example: WC-A stopped 1/18 to 1/20, 13 orders at risk become 12). This is correct; the page names such orders.

## 6. Limitations and open items
- No overtime, outside work, other sequence or second supplier. One change at a time.
- Finished stock is not a separate reason: an order without open work orders counts as covered, as in the meeting mode.
- The materials of additional pieces follow an open work order of the product; without one the trial refuses.

## 7. Handover
Independent check: ten cases by hand, given to Codex on 2027-01-02. Data, rules and task: `/workspace/followup-qa/trial-1/` (`RULES.md`, `PROMPT.md`, outside Git); the answers will lie in `trial-1-answers/`. While writing the rules one fault was found and repaired: added pieces were served before the planned work of the same day. Afterwards remove the `tower` entries in `FollowupShell.tsx` and `HomePage.tsx` (local version only).

## 8. Commits
See CA-188 in `CODING_AGENT_LOG.md`; website `2dd573c` (local).
