# Backend persistence design — APPROVED (ADR-026, 2026-12-15) — originally a PROPOSAL

| Field | Value |
|---|---|
| Status | **PROPOSAL — not approved, not implemented.** No table, role, schema or migration exists. |
| Date | 2026-12-15 |
| Gate | HANDOFF.md §4: "Database schema / migrations for the backend — propose a design and get Owner approval first". |
| Sources | AGENTS.md §5, §12.3; PROJECT_SCOPE.md §10.2, §11.1, §11.4; ADR-017, ADR-018, ADR-021, ADR-023; `docs/architecture/MONOREPO_ARCHITECTURE.md` §4 |
| Out of scope | Retrieval / vector tables (pgvector) — designed separately by the main agent (HANDOFF.md T3). This document reserves a schema name for them only. |

## 1. Goals and constraints

1. **One writer per schema** (AGENTS.md §12.3). The backend, the logistics collector and the LLM gateway may share one PostgreSQL instance (local `msa_dev` now; Neon Free per PROJECT_SCOPE.md §11.1 later), but each writer uses its own role and owns its own schema. Consumers read through documented views, not another writer's base tables.
2. **Authoritative vs non-authoritative separation is enforced by permissions, not by a `draft=true` flag** (PROJECT_SCOPE.md §10.2). Agents may write drafts / candidates / analyses; authoritative records are written only by the backend after validation.
3. **Append-only audit** for approved business mutations (PROJECT_SCOPE.md §11.4), including the four-eyes annotation of ADR-021.
4. **Provenance travels with every row** (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`), and SYNTHETIC rows must never be mistakable for real ones.
5. **Versioned inputs and predictions** (AGENTS.md §5 "Persistence and traceability"): model / configuration versions are stored with each prediction; predictions are never overwritten.
6. **Portable:** plain PostgreSQL 17 features only (plus pgvector where the retrieval design needs it), so local → Neon is a connection-string change.
7. **Zero recurring cost**; no managed migration service.

## 2. Roles and schemas (proposal)

| Schema | Owner role (DDL, via migrations only) | Writer role (DML) | Readers | Content |
|---|---|---|---|---|
| `core` | `msa_migrator` | `msa_backend_rw` | `msa_backend_ro`, modules via backend API | Authoritative business records: master data, PO / PO line, shipment / shipment line, receipts, IQC, QA release, inventory snapshots, approved spec requirements, compliance verdicts, risk events, recommendation decisions. |
| `work` | `msa_migrator` | `msa_agent_rw` (agents / module workflows), `msa_backend_rw` | `msa_backend_ro` | Non-authoritative drafts, extraction candidates, analysis records, agent run state / checkpoints. Promotion to `core` happens only through the backend validation path. |
| `audit` | `msa_migrator` | `msa_backend_rw` (INSERT only) | `msa_backend_ro`, `msa_auditor_ro` | Append-only audit events for every authoritative change. |
| `prediction` | `msa_migrator` | `msa_backend_rw` (INSERT only) | `msa_backend_ro` | ETA predictions (P50 / P80 / P90, Physical Arrival vs Available-to-Use), shortage forecasts, with model / config / input versions and seeds. Insert-only: a new prediction is a new row. |
| `logistics` | `msa_logistics_migrator` | `msa_collector_rw` | `msa_backend_ro` through views in `logistics_api` | Vessel / port-level events from `services/logistics-collector`. Shape follows `packages/logistics-contracts` (final schema gated, P5-WP1). No shipment↔vessel link here (Vessel ≠ Shipment). |
| `llm_ledger` | `msa_migrator` | `msa_gateway_rw` | `msa_backend_ro` (reporting) | Production port of the `packages/llm-gateway` SQLite ledger: reservations, append-only ledger events, controls (kill switch row). |
| `retrieval` | *(reserved; designed separately)* | — | — | Document chunks / embeddings. Not designed here. |

Role rules:

- Application roles are `NOLOGIN` group roles; each process logs in as a member login role whose password lives only in the secrets file / deployment secret store.
- No application role owns tables. Only migrator roles run DDL, and only from the migration tool.
- `REVOKE ALL ON SCHEMA public FROM PUBLIC`; explicit `GRANT USAGE` per schema; `ALTER DEFAULT PRIVILEGES` so new tables inherit the grants.
- The collector role has no privileges on `core`, `work`, `audit`, `prediction` (it must not compute ETA / risk / compliance, AGENTS.md §12.1).
- The agent role (`msa_agent_rw`) has no write privilege on `core` or `audit`.
- The backend reads collector data only through `logistics_api` views, so collector table changes do not break the backend.

Neon note (VERIFY): Neon Free supports multiple roles and schemas in one database, but limits (roles, branches, storage, compute hours) must be verified before relying on them.

## 3. Migration tool candidates

| Option | Pros | Cons |
|---|---|---|
| **Alembic** (with SQLAlchemy Core, no ORM models required) | De-facto standard for Python / FastAPI; versioned up/down scripts; `alembic_version` table; can generate SQL offline (`--sql`) for review; supports multiple independent version trees (one per writer). | Adds SQLAlchemy as a dependency; autogenerate needs SQLAlchemy metadata (we would *not* use autogenerate, to keep Pydantic contracts the single source of truth); down-migrations are often untested. |
| **Plain SQL files + small runner** (e.g. `migrations/NNNN_name.sql`, applied in order, checksums in a `schema_migrations` table) | Reviewable raw DDL (roles, grants, triggers, RLS are SQL anyway); no ORM; trivial to run in CI against a throwaway database; tool-independent. | We own the runner (ordering, checksums, locking, transactional apply); no built-in down-migrations; must write our own drift check. |
| **sqitch** | Mature, dependency-aware plan, deploy / revert / verify scripts in plain SQL. | Perl toolchain, outside the `uv` / Python toolchain (ADR-018); less familiar to most contributors. |
| **dbmate / goose / Flyway** | Simple plain-SQL runners, widely used. | Extra non-Python binary per component; Flyway Community has feature limits; adds a toolchain outside ADR-018. |

**Recommendation:** Alembic in "plain SQL in Python" mode — each revision executes hand-written SQL (`op.execute`), no autogenerate, no ORM models. This keeps raw, reviewable DDL while reusing a standard, well-tested runner. One Alembic environment per writer (`apps/backend/migrations/` for `core` / `work` / `audit` / `prediction`; the collector and the gateway keep their own migration directories and version tables), so components stay independently deployable (AGENTS.md §12.3). Plain SQL + own runner is the fallback if the Owner prefers no SQLAlchemy dependency.

CI proposal: apply all migrations to an ephemeral local PostgreSQL in a separate, opt-in job, then run a drift test comparing columns against the exported JSON Schemas (§4). Ordinary unit tests stay offline.

## 4. Mapping contracts to tables

- `packages/domain-contracts` (Pydantic v2) stays the source of truth (ADR-018 D2). Tables are written by hand to match, not generated.
- One table per persisted `Record` type, named after it in snake case (e.g. `core.purchase_order_line`, `core.shipment_line`, `prediction.eta_prediction`).
- Common columns from `Record`: primary key, `schema_version` (the contract's `SCHEMA_VERSION` at write time), provenance columns (`data_origin` as an enum / check constraint over `REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`, plus source / retrieval metadata), `created_at` / `updated_at` as `timestamptz`.
- `Quantity` → two columns (`*_value numeric`, `*_unit text` with a check constraint over `Unit`); never floats for quantities.
- Enums → `text` + `CHECK` constraint (easier to evolve than PostgreSQL `ENUM` types).
- Nested lists that are always read with the parent (e.g. field lineage, evidence refs) → `jsonb` validated by the contract on read and write; anything queried independently → its own table.
- State transitions (`domain_contracts.transitions`) are enforced in backend code; the database adds `CHECK`s for valid values only, not the transition graph.
- Shipment↔vessel associations are stored only with a document reference (B/L, booking, carrier event) and provenance; a `NOT NULL` evidence column enforces this.
- SYNTHETIC data: either a separate database / schema set for synthetic runs, or a `data_origin` column with views that filter it; recommended: **separate database** (`msa_synthetic`) so real and synthetic rows cannot mix in one query.
- A contract test reads the exported JSON Schemas (`packages/domain-contracts/schemas`) and fails if a mapped table is missing a required field.

## 5. Append-only audit

- `audit.event`: `id bigint identity`, `occurred_at timestamptz`, `actor_kind`, `actor_id`, `action`, `entity_type`, `entity_id`, `before jsonb`, `after jsonb`, `reason text`, `request_id`, `annotations jsonb` (e.g. `four-eyes disabled (demo profile, ADR-021)`), `prev_hash` / `hash` (optional hash chain for tamper evidence).
- Written in the **same transaction** as the business change.
- `msa_backend_rw` has `INSERT` and `SELECT` only; `UPDATE` / `DELETE` / `TRUNCATE` are revoked and additionally blocked by a `BEFORE UPDATE OR DELETE` trigger that raises (same pattern as the gateway's SQLite `ledger_events_no_update` trigger).
- Approved spec requirements are immutable (ADR-021): a change creates a new version row plus an audit event.
- Retention: keep everything during the prototype; any purge policy is an Owner decision.

## 6. Owner decisions required before implementation

1. Approve the schema / role split in §2 (or name changes).
2. Migration tool: Alembic (SQL-only revisions) vs plain SQL + own runner.
3. SYNTHETIC data isolation: separate database (recommended) vs `data_origin` column + filtered views.
4. Whether to add the optional hash chain to `audit.event`.
5. Whether `work` (agent drafts) and LangGraph checkpoints share one schema or get separate ones.
6. Approval to create the roles and schemas in the local `msa_dev` database (a write to the local DB, not a billable action).

Until these are approved, the backend creates no tables and runs no migrations; `/ready` only checks connectivity with `SELECT 1`.
