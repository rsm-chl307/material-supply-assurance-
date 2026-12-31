# erp-pipeline

Takes the state of a **simulated ERP** every morning and turns it into tables for the follow-up tool and the meeting mode: `erp → raw → staging → core → mart` (ADR-072, specification: [ERP_PIPELINE.md](../../docs/architecture/ERP_PIPELINE.md)).

**SYNTHETIC only.** The commands refuse every database except `msa_erp_demo` (and `msa_erp_demo_test`). This shows that the way works, not that a real ERP can be connected as it is.

## Commands

The addresses are in the local secrets file, never in Git: `MSA_ERP_DEMO_MIGRATOR_URL` (migrations, tests), `_SIM_URL` (simulate), `_PIPELINE_URL` (run, status), `_MART_URL` (consumers, read only).

```bash
cd services/erp-pipeline
uv sync
set -a; . ~/.config/material-supply-assurance/secrets.env; set +a
uv run alembic upgrade head

uv run msa-erp simulate --source DIR --day 2027-01-04   # replace the content of schema erp
uv run msa-erp run                                      # one run for the day in erp.system_state
uv run msa-erp days --source DIR --until 2027-01-12     # both, day after day
uv run msa-erp status                                   # last runs, row counts, problems in words
```

`DIR/<day>/<table>.csv`: one file for each table of migration 0001, UTF-8, header = column names, empty = NULL.

Exit codes: 0 good, 1 a load or run failed, 2 refused as given (address, database, files), 3 another run is under way.

## Layers

| Schema | What happens | Where |
|---|---|---|
| `raw` | every ERP row unchanged as JSON, with run, table and row number | `run.py` |
| `staging` | `clean_row`: spaces removed, key added; then checks; then one typed table per ERP table | `sql/01` to `sql/03` |
| `core` | items, needs, orders, receipts, stock, work orders, production, sales, joined | `sql/04_core.sql` |
| `mart` | views, the only contract to the outside | migration 0004 |
| `ops` | `run` (every attempt), `day` (the run that is shown for a morning), `table_count`, `problem` | migration 0002 |

- A run is one transaction. If it fails, `ops.run` says why and the marts keep the last good data.
- A day that runs again replaces itself. ERP rows have no number, so they are numbered in the order of their content; the same morning gives the same marts, also in another file order.
- `ops.problem.used` false: the row does not count. `blocks` true: its material cannot be calculated that day. A row that is certainly finished (all issued, all received, work order closed) does not block.
- `ROWS_FELL` compares with the good morning before in the calendar, not with the run before.

## Reading the marts

- `mart.followup_*` hold open rows only. Two needs with the same work order and material are two operations: add them up.
- In `mart.capacity_week` overdue work stands in the present week and is shown again in `overdue_hours`; `available_hours` counts from the morning on. What is made is what the work center of the work order reported, also for the later test step.
- In `mart.production_day` and `mart.supplier_delivery` NULL means "not known" or "nothing reported", not zero.

## From a number back to its raw row

Every mart row about one ERP row has `source_row` (`followup_stock`: `source_rows`; orders also `line_source_row`), and every problem has `source_table` and `source_row`. As `erp_pipeline_rw`:

```sql
SELECT n.source_row, r.payload
FROM ops.day d
JOIN core.material_need n ON n.run_id = d.run_id
JOIN raw.source_row r
  ON r.run_id = n.run_id AND r.table_name = 'work_order_material' AND r.row_no = n.source_row
WHERE d.as_of = '2027-01-12' AND n.wo_no = 'WO-270003';
```

`source_row` numbers `work_order_material` (needs), `purchase_order_schedule` (orders; `line_source_row`: `purchase_order_line`), `stock`, `goods_receipt` (supplier delivery) and `sales_order_line` (customer orders). Sums per day or week have no single row: start at `core.production_report` or `core.work_order`.

## Tests

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && uv run pytest
```

Without the addresses the database tests skip. With them they run in `msa_erp_demo` inside a transaction that is rolled back, so the schemas need no other names for tests and no test row stays. `test_against_import.py` compares the follow-up marts with the file import for the ten generated mornings; it needs `data/synthetic/` (or `MSA_SYNTHETIC_DIR`) and `uv`.
