# Local ERP simulation console

ADR-074 validation tool. It changes **SYNTHETIC** source rows in the local `msa_erp_demo` database, then lets the Owner run the existing pipeline and explicitly refresh the follow-up screen. It is not an ERP or a connection to one.

## Start

```bash
scripts/run_erp_simulator.sh
# Open http://127.0.0.1:8790
```

The script reads `~/.config/material-supply-assurance/secrets.env` only when `MSA_ERP_DEMO_SIM_URL` is unset. It also requires `MSA_ERP_DEMO_PIPELINE_URL`. Both must name local `msa_erp_demo`; no other database is accepted. The service binds only `127.0.0.1:8790` and refuses Cloud Run. Do not place URL values in commands, logs or Git.

The console stays on the 2027-01-14 example. If the source is on another morning, use **Restore 2027-01-14** and confirm twice. The restore loads `data/synthetic/erp-month/2027-01-14` and runs `msa-erp run`. It changes the local synthetic database, so use this console only for the approved demo.

## Workflow

1. Search a material, purchase order or work order. Inspect the old value and enter the new value.
2. The change updates `erp` and advances `system_state.exported_at`; the follow-up view is still unchanged.
3. Click **Update pipeline**. This invokes `msa-erp run` as a subprocess. The pipeline reads the changes into `raw`, `staging`, `core` and `mart`.
4. In the website's **Data source** page, click **Read ERP again**. `POST /api/followup/source/refresh` replaces the stored morning. The shortage list and meeting mode then use the new figures.

The six editable areas are purchase due date, receipt, inspection release/rejection, usable stock, work-order material date/quantity, and safety stock. Restore is the seventh operation. A purchase date change preserves `first_due_date`. Receipt adds a goods receipt, an OPEN inspection lot and W02 stock. Release moves W02 to W01; rejection moves W02 to W09. A missing W02 or W09 row is created when required. Every edit uses one database transaction and checks that the selected source row is unique. The simulator role has no UPDATE permission: a row is deleted and reinserted inside the transaction.

Writes require an Origin of this local page and a page token in a custom header. No CORS access is granted to other sites. No account is provided. The recent change list is process memory only and disappears when the console stops.

## Verify

```bash
cd apps/erp-simulator
uv sync --locked --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest -q
```

Without the local database address, the five rollback-only database tests skip explicitly. With it, they run within a transaction that is rolled back. CI never needs PostgreSQL. The end-to-end browser evidence and hand calculations are in [stage 36](../../docs/development/36_ERP_PIPELINE_AND_MEETING.md#10-erp-simulation-console-adr-074-ca-181).
