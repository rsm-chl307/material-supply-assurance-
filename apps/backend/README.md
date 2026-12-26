# backend (`msa-backend`)

FastAPI backend for the Material Supply Assurance Platform (ADR-023 **D3** FastAPI, **D4** `apps/backend` holds the API and orchestration entry points).

> **Status (2026-12-17):** System endpoints, backend-only P8-WP2 specification authority, P5-WP4 formal milestone persistence, and offline P8-WP3 LangGraph routing. The milestone route requires trusted server-side identity and document indexes before it can accept requests.

## Run

```bash
cd apps/backend
uv sync
uv run uvicorn msa_backend.app:app --reload
```

Settings are read from the environment when `msa_backend.app` is imported. To use the local database, load the secrets file first (never print it): `set -a; source ~/.config/material-supply-assurance/secrets.env; set +a`.

## Endpoints

The offline synthetic replay (artifact 2.0.0: per-frame ETA, decision-point shortage/advice and quality-gate panels) is available at `GET /demo/replay`, `GET /demo/replay/{step}` and `GET /demo/replay/view/page`; it remains available with the LLM kill switch on and returns 503 if the artifact fails its pinned-hash or consistency check. Rebuild with `uv run python -m msa_backend.replay_build build ...`; see `docs/development/21_REPLAY_DEMO_P9.md`.

| Method / path | Purpose |
|---|---|
| `GET /health` | Liveness. Touches no dependency. |
| `GET /ready` | Readiness. Reports database `configured` / `reachable` (URL masked), kill-switch state, and installed versions of `msa-backend`, `msa-domain-contracts`, `fastapi`, `pydantic`. No database configured → `200 ready`. Database configured but unreachable → `503 not_ready`. The kill switch does not affect readiness. |
| `GET /version` | Backend name, version and `MSA_ENV`. |
| `GET /contracts/schema-version` | `SCHEMA_VERSION` of `msa-domain-contracts`. |
| `GET /live-llm/probe` | Placeholder guarded by `require_live_llm()`: `503 llm_kill_switch_on` while the kill switch is on. Makes no LLM call. |
| `POST /milestones/intake` | Manual rows or CSV. Default `503 milestone_intake_unavailable` until trusted principal/context providers are configured. Accepted events are append-only and audited; invalid rows return issue codes. |
| `GET /spec/config`, `GET /spec/cases`, `GET /spec/cases/{id}` (`/events`, `/pages/{n}.png`) | Local SPEC review (CA-066): materials, documents, findings, history, page images. |
| `POST /spec/cases`, `/spec/cases/{id}/material`, `/reviews`, `/sign-off` | Upload (raw body), confirm material, review an item, close. `expected_seq` must match the current state (`409 state_changed`). |

Errors use one JSON shape: `{"error": {"code", "message", "request_id"[, "details"]}}`. Unhandled exceptions return a generic `500 internal_error`; validation errors never echo the submitted input. Every response carries `X-Request-ID` (a caller value matching `[A-Za-z0-9._-]{1,64}` is kept, otherwise a new id is generated).

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `MSA_ENV` | `dev` | `dev` / `test` / `demo`. Anything else is rejected at startup. |
| `MSA_DATABASE_URL` | unset | PostgreSQL URL (`postgresql://`, `postgres://`, `postgresql+psycopg://`). Secret: held as `SecretStr`, only ever logged / returned with the password replaced by `***`. Empty = unset. |
| `MSA_LLM_KILL_SWITCH` | unset → **ON** | Fail-closed. Only `0` / `false` / `no` / `off` turn it off; unset, empty or any other value counts as ON. Read at startup (restart to change). |
| `MSA_FOUR_EYES` | `true` | Four-eyes approval of specification requirements. `false` is accepted **only** with `MSA_ENV=demo` (ADR-021); otherwise startup fails. |
| `MSA_DB_CONNECT_TIMEOUT_S` | `2.0` | Readiness probe connect / statement timeout, `0 < t ≤ 10`. libpq rounds the connect timeout up to at least 2 s. |
| `MSA_LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL`. |
| `MSA_SPEC_DATA_DIR`, `MSA_SPEC_REGISTER` | unset | Local SPEC review storage and CTQ register. Both are needed, otherwise `/spec` returns `503 spec_review_disabled`. |
| `MSA_SPEC_WEB_*` | unset | Separate website service `msa_backend.spec_web` (`ROOT`, `REGISTER_FILE`, `SAMPLES_DIR`, `ORIGINS`, `COOKIE_SECURE`, limits; accounts: `GOOGLE_CLIENT_ID`, `ACCOUNT_EMAILS`, `ACCOUNT_STORE`, stage 34); stage 28, `scripts/run_spec_web.sh`. |
| `MSA_SPEC_AI_*` | off | AI-assisted version of the website service (`ENABLED`, `PASSWORD_SALT_HEX`, `PASSWORD_SCRYPT_HEX`, `LEDGER`, limits in US$, `DESIGN`: `text`, the default, or `fields`, the second design, local only, ADR-061); with `OPENAI_API_KEY` it is live, without a key it only replays the stored replies of the samples. Stage 29. |
| `MSA_SPEC_PAGE_DIR` | unset | Serves the review page at `/spec-review/`. |

Logs are JSON lines on stderr (`msa_backend` logger), each request logged with method, path, status, duration and request id.

## Boundaries

`internal_mcp.py` supplies in-process MCP-shaped read and controlled-draft tools. It has no listener or public route; its writer adapter delegates to the existing backend `submit_spec_draft` validation service. See `docs/development/22_INTERNAL_MCP_P8.md`.

P9-WP2 offline access policy is in `demo_access.py`; the kill-switch UI and trusted shipment/document index binding are specified in `docs/architecture/DEMO_ACCESS_DESIGN.md`. This process-local prototype is not connected to an HTTP route or production credential/quota store.

- `workflows.py` is the trusted in-process entry for read-only risk/action specialist graphs and cross-module commentary. Direct tasks skip the Supervisor. The `WorkflowRunner` uses process-local checkpoints by default, supports a review interrupt/resume, and withholds pending/rejected commentary. It has no HTTP route or live LLM provider; see `docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`.
- `checkpoints.py` provides an opt-in PostgreSQL saver in the existing `agent_state` schema. Apply hand-written Alembic revision 0006 before use, then supply an existing `msa_agent_rw` login URL to `persistent_saver`; runtime never runs `PostgresSaver.setup()`. The default remains process-local. See the CA-043 follow-up in `docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`.
- Calls business modules in `modules/` through their public API and validates through `packages/` contracts. Does not import module internals, holds no domain calculations, and never fetches from external logistics providers (AGENTS.md §12.1).
- `milestones.py` validates manual/CSV rows against server-owned shipment, line and evidence indexes. `milestone_authority.py` persists accepted revisions and audit events in one transaction. A verified document reference must resolve to the same shipment; out-of-order actual observations are retained with an issue. `routers/milestones.py` exposes a default-closed route that must be supplied trusted identity and indexes by application wiring, never client input.
- `spec_authority.py` accepts agent/human DRAFT records in `work`, requires human review of the exact payload, then promotes an approved requirement and audit event in one transaction. QA humans alone can store formal verdicts; the backend reconciles all approved requirement checks and caps an incomplete SPEC at `NEEDS_REVIEW`. The `Principal` must come from a trusted internal caller, never request data. No public business route is exposed before authentication is implemented.
- `spec_cases.py` and `routers/spec_cases.py` keep local review records in files, for this computer only. They never write authoritative tables, and a sign-off is not a QA verdict. Start with `scripts/run_spec_review.sh`.
- No paid LLM / embedding SDK here. Any future live-LLM route goes through `packages/llm-gateway` and `require_live_llm()`, plus authentication and per-invite quotas (PROJECT_SCOPE.md §11.3).
- New schemas, roles and databases still need Owner approval; revision 0004 uses the existing ADR-026 boundary.

## Layout

```
src/msa_backend/
  app.py              ASGI entry point (app = create_app())
  factory.py          create_app(settings, database_probe=...)
  settings.py         Settings (pydantic-settings), kill-switch parsing, URL masking
  dependencies.py     get_settings, require_live_llm
  errors.py           ApiError + JSON error handlers
  middleware.py       X-Request-ID middleware + access log
  logging_config.py   JSON log formatter, request-id context
  probes.py           PostgreSQL readiness probe (SELECT 1 only)
  versions.py         installed component versions, contract SCHEMA_VERSION
  routers/            system.py, contracts.py, live_llm.py
docs/PERSISTENCE_PROPOSAL.md
```

## Checks

```bash
cd apps/backend
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
uv run pytest            # test_localdb.py is skipped unless MSA_DATABASE_URL is set
```

Dependency note: `psycopg` (readiness probe) is licensed LGPL-3.0, used unmodified as a library.

## Database (ADR-026)

The local `msa_dev` database holds **SYNTHETIC / development data only**.

**Bootstrap** (once per database, as the PostgreSQL administrator). It creates:
- the roles;
- the schemas `core`, `work`, `audit`, `prediction`, `logistics`, `logistics_api`, `llm_ledger`, `retrieval` and `agent_state`, all owned by `msa_migrator`;
- the grants.

It never sets passwords.

```bash
su postgres -c "psql -v dbname=msa_dev -v app_login=msa_dev -f -" < db/bootstrap.sql
```

**Migrations** use Alembic with hand-written SQL only (no autogenerate, no ORM). They connect as `msa_migrator` through `MSA_MIGRATOR_DATABASE_URL`:

```bash
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a
uv run alembic upgrade head          # apply
uv run alembic upgrade head --sql    # render SQL for review, no database needed
```

| Revision | Content |
|---|---|
| 0001 | `audit.event`: append-only (no UPDATE / DELETE / TRUNCATE grant, plus triggers), with a SHA-256 hash chain. `audit.verify_chain()` returns the first broken `seq` or NULL. |
| 0002 | Retrieval tables (`docs/architecture/RETRIEVAL_STORAGE_PROPOSAL.md`) |
| 0003 | Applications cannot write the Alembic version table |
| 0004 | P8-WP2: agent-writable draft column grants, backend-only approved requirements and formal verdicts, append-only triggers |
| 0005 | P5-WP4: append-only `core.milestone_event` with revision key, shipment lookup index, and backend/audit boundary |

**Business tables** are added with the features that use them (P8-WP2 onward). The local `msa_dev` feature tests use only synthetic records.

**Tests.**
- `tests/test_migrations.py` renders the SQL offline everywhere.
- Its database tests are opt-in: they run when both database URLs are set, and every write is rolled back.
- The database tests cover:
  - the hash chain;
  - append-only enforcement, including tamper detection;
  - role permissions;
  - pgvector search.

