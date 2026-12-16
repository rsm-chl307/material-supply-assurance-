# 06: Backend skeleton (FastAPI, ADR-023)

## 1. Status and scope

| Item | Value |
|---|---|
| Status | **Skeleton done** |
| Decisions | ADR-023: D3 FastAPI; D4 `apps/backend` holds the API and orchestration entry points |
| Executed by | A subagent (CA-014, AGENTS.md §8.1); verified and integrated by the main agent |
| Not in scope | Business endpoints, database tables, migrations, authentication (P8-WP2, P9-WP2) |

## 2. What was built

`apps/backend` (`msa-backend`, package `msa_backend`).

**Endpoints:**

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness |
| `GET /ready` | Readiness: DB configured / reachable with the password masked, kill-switch state, component versions |
| `GET /version` | Name, version and environment |
| `GET /contracts/schema-version` | The domain-contracts schema version |
| `GET /live-llm/probe` | Placeholder guarded by `require_live_llm()`; returns 503 while the kill switch is on |

**Structure:**

| File | Role |
|---|---|
| `factory.py` | App factory |
| `settings.py` | pydantic-settings, reading the `MSA_*` variables |
| `errors.py` | Consistent JSON error shape |
| `middleware.py` | Request-id middleware |
| `logging_config.py` | JSON logging |
| `probes.py` | Database probe (psycopg, short timeouts) |

**Persistence:** `docs/PERSISTENCE_PROPOSAL.md` records the design approved in ADR-026:
- one writer role and one schema per writer;
- Alembic with hand-written SQL;
- an append-only audit table.

## 3. Methods and design decisions

- **Kill switch fails closed.** Only `0`, `false`, `no` or `off` disable it; anything else counts as ON. It is read at startup.
- **Four-eyes control.** `MSA_FOUR_EYES=false` is accepted only with `MSA_ENV=demo` (ADR-021). In dev or test, settings validation fails.
- **No secret output.** The database URL password is masked in every response and log line. Errors never echo user input.
- **No business logic.** The backend only exposes contracts and probes. It imports no module internals and no LLM SDK.

## 4. How to run and verify

```bash
cd apps/backend && uv run pytest
uv run uvicorn msa_backend.app:app --reload
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a; uv run pytest tests/test_localdb.py   # opt-in, local DB
```

## 5. Results

58 passed and 1 skipped. The skipped test is the opt-in local-DB test, which skips when `MSA_DATABASE_URL` is unset. It passed when run against the local `msa_dev` database.

## 5b. Persistence foundation (ADR-026, main agent, CA-015)

- **Bootstrap** (`db/bootstrap.sql`): roles, nine schemas owned by `msa_migrator`, default privileges. The database owner is `msa_migrator`, so the application login cannot create objects in `public`. A test found this gap (PostgreSQL 15+ ownership of `public`), and it is now closed.
- **Alembic revisions:**

  | Revision | Content |
  |---|---|
  | 0001 | Append-only `audit.event` with a hash chain and `audit.verify_chain()` |
  | 0002 | Retrieval tables |
  | 0003 | Version table locked |

- **Applied** to local `msa_dev` (head 0003).
- **Tests:** 68 passed with the local database; 61 passed and 7 skipped without it (CI).

## 6. Limitations and open items

- **Licence.** `psycopg` is LGPL-3.0, used unmodified as a library.
- **Test client.** The dev dependency `httpx2` replaces the deprecated `httpx` TestClient path.
- **Kill switch wiring.** A change to the kill switch needs a restart. The gateway's database flag is not wired in yet.
- **Hash chain limits.** It gives tamper *evidence*, not prevention: a superuser or the table owner can disable triggers, but `verify_chain()` then reports the change.
- **No business tables yet.** They come with P8-WP2.

## 7. Handover notes

- **Next step:** P8-WP2 draft / authoritative boundary. This must enforce the incomplete-SPEC cap (04 §3) and four-eyes approval. Migrations 0001–0003 and the initial writer roles already exist (CA-015); new schemas, roles, or databases still require Owner approval.
- **Dependencies.** Keep the backend free of domain calculations; call modules through their public interfaces.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-014.
