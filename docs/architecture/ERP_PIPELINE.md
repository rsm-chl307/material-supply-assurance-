# From the ERP to the follow-up tool and the meeting mode (ADR-072)

**SYNTHETIC only.** The ERP is simulated. This shows that the way works, not that a real ERP can be connected as it is: each company has its own fields, and a real connection needs its own mapping, access and approval.

## 1. Way of the data

`simulated ERP (erp)` → `raw` → `staging` → `core` → `mart`, plus `ops` for the runs. ELT: the rows are stored first as they are and changed afterwards inside the database, so every number can be traced back and worked out again.

| Schema | Content | Written by | Read by |
|---|---|---|---|
| `erp` | source tables, state of one morning (`migrations/versions/0001_erp_source.py`) | `erp_sim_rw` | `erp_pipeline_rw` |
| `raw` | every row of every source table per run, unchanged, as text | `erp_pipeline_rw` | pipeline |
| `staging` | typed rows; a row that cannot be used goes to `ops.problem` with its reason | pipeline | pipeline |
| `core` | one shared model (items, suppliers, orders, stock, production, sales), per day | pipeline | pipeline |
| `mart` | views for the consumers; the only contract to the outside | pipeline | `erp_mart_ro` |
| `ops` | `run` (every attempt), `day` (the good run of each morning), `problem` | pipeline | pipeline; consumers see `mart.freshness` and `mart.followup_problem` |

Database `msa_erp_demo`, local PostgreSQL. Addresses: `MSA_ERP_DEMO_{MIGRATOR,SIM,PIPELINE,MART}_URL` in the local secrets file, never in Git.

## 2. Rules
- One run per day (`as_of`). Repeating a run replaces that day and gives the same result. A failed run leaves the last good data in place, and the marts show only successful runs.
- A run reads only what changed since the last good run (change log written by triggers). It reads everything on Sundays, on an empty image, or when the row counts differ.
- The marts keep every day, so an earlier morning can be looked at.
- Nothing is guessed: no conversion of units, no replaced date, no quantity for a missing row. Problems keep source table, key, field, code and the value found.
- Exactly equal doubled rows count once and are reported. Rows with the same key and other content are both refused.
- `PROMISED` dates from supplier replies, counts and settings stay in the follow-up tool. They are not in the ERP and not written back.

## 3. Marts

| View | Grain | For |
|---|---|---|
| `mart.followup_need` | day, work order, material: open needs only | shortage list |
| `mart.followup_order` | day, purchase order line, schedule: open ones only, with supplier, buyer, price | shortage list, replies |
| `mart.followup_stock` | day, material: usable and in inspection; scrap is left out | shortage list |
| `mart.followup_problem` | day, problem that touches these three | shortage list |
| `mart.supplier_delivery` | day, receipt: supplier, first due date, due date, receipt date, days late | meeting: supplier delivery |
| `mart.production_day` | day, work center: planned, good, scrap | meeting: production result |
| `mart.capacity_week` | snapshot day, work center, week: hours needed by open work orders, hours available | meeting: capacity |
| `mart.customer_order` | day, sales order line: open quantity, promised date, linked work orders | meeting: orders to customers |
| `mart.material_planning`, `mart.material_supplier`, `mart.open_requisition` | safety stock; approved suppliers with lead time and lot sizes; requisitions without an order | recommended action |
| `mart.open_work_order`, `mart.routing_step`, `mart.work_center_hours` | the plan for the production trial | open work orders, minutes per piece and line, hours per line and day |
| `mart.open_inspection_lot` | goods waiting for quality, with their arrival | stock in inspection (ADR-077) |
| `mart.recent_run` | run, also a failed one: full or changes, rows changed | data source page |
| `mart.day` | morning: run and time of the ERP export | choice of the date |
| `mart.freshness` | last good run, its problems | every page |

On-time delivery is measured against `first_due_date` (what was agreed first) and shown beside the figure against the present due date. Not every ERP keeps the first date.

## 4. Acceptance
For each of the ten mornings of the example the shortage list from `mart` equals the one from the three files: same stops, quantities, orders and unusable materials.
