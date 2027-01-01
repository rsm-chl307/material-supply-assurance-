# Local ERP simulation API

ADR-074/075 validation tool. It changes **SYNTHETIC** source rows in the local `msa_erp_demo` database, then runs the existing pipeline and refreshes the follow-up tool. It is not an ERP or a connection to one. The user interface is the local website's `/followup/erp` page (`VITE_FOLLOWUP=1`); this process serves API only.

## Start

```bash
scripts/run_erp_simulator.sh
# Open the local website at /followup/erp
```

The script reads `~/.config/material-supply-assurance/secrets.env` only when `MSA_ERP_DEMO_SIM_URL` is unset. It also requires `MSA_ERP_DEMO_PIPELINE_URL`. Both must name local `msa_erp_demo`; no other database is accepted. The service binds only `127.0.0.1` (default port `8790`, set `MSA_ERP_SIM_PORT` to change it) and refuses Cloud Run. The allowed browser Origins are `http://localhost:5181,http://127.0.0.1:5181` by default; set `MSA_ERP_SIM_ORIGINS` for another local development port. Do not place URL values in commands, logs or Git. `scripts/run_local_site.sh` starts this API alongside the existing site services.

The source stays on the 2027-01-14 example. The website blocks edits when the follow-up tool shows another date and offers a confirmed restart of that tool's example. The API's confirmed restore loads `data/synthetic/erp-month/2027-01-14` and runs `msa-erp run`.

## Workflow

1. Select a material on `/followup/erp`, choose an event and inspect the prefilled value.
2. **Save and update** calls `POST /api/change`, then `POST /api/pipeline` (the `msa-erp run` subprocess), then the follow-up backend's `POST /source/refresh`. The website invalidates chase and meeting caches only after refresh. A failure after the ERP write leaves a retry that starts at the unfinished step.
3. The result compares the selected material's stop date, cumulative shortage and recommendation. Restore requires one confirmation and then refreshes the follow-up tool automatically.

The six editable areas are purchase due date, receipt, inspection release/rejection, usable stock, work-order material date/quantity, and safety stock. Restore is the seventh operation. A purchase date change preserves `first_due_date`. Receipt adds a goods receipt, an OPEN inspection lot and W02 stock. Release moves W02 to W01; rejection moves W02 to W09. A missing W02 or W09 row is created when required. Every edit uses one database transaction and checks that the selected source row is unique. The simulator role has no UPDATE permission: a row is deleted and reinserted inside the transaction.

`GET /api/state?search=` returns the current example day, material matches (name/number/PO/WO), open orders/inspection lots, inventory, work-order needs, safety stock, in-process history, and a page token. `POST /api/change` uses a discriminated `kind` body for `due`, `receipt`, `inspection`, `stock`, `need` and `safety`. `POST /api/pipeline` and `POST /api/restore` complete the workflow. Missing or malformed fields return 422 with a stable `error.code`; other API failures also return stable codes. Writes require the allowed local Origin, trusted Host and `X-ERP-Simulator-Token`. No CORS access is granted to other sites. No account is provided. The recent change list is process memory only and disappears when the API stops. The follow-up backend retains read-only ERP credentials.

## Verify

```bash
cd apps/erp-simulator
uv sync --locked --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest -q
```

Without the local database address, the database tests skip explicitly. With it, they run within a transaction that is rolled back. CI never needs PostgreSQL. The end-to-end browser evidence and hand calculations are in [stage 36](../../docs/development/36_ERP_PIPELINE_AND_MEETING.md#10-erp-simulation-console-adr-074-ca-181).
