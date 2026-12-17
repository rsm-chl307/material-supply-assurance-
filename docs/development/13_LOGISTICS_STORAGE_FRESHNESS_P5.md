# 13: Collector event persistence and freshness (Stage 3A; P5-WP3)

## 1. Status and scope

The synthetic-only local collector persistence unit is complete under the Owner's 2026-12-17 Stage 3A option C authorization and ADR-026. The bounded Kaohsiung observation is a later unit. No public snapshot was written to `msa_dev`.

## 2. What was built

- `services/logistics-collector/migrations/`: independent Alembic environment and hand-written SQL revision for `logistics.snapshot`, append-only `logistics.event_revision`, and a backend-readable `logistics_api.vessel_event_latest` view.
- `src/logistics_collector/storage.py`: transactional snapshot and event writer; payload SHA-256 source version, cross-run idempotency, correction revisions and a synthetic-only guard for `msa_dev`.
- `src/logistics_collector/freshness.py`: deterministic `MISSING`, `UNKNOWN`, `FRESH` and `STALE` assessments with an explicit threshold reference.
- `tests/test_storage.py` and `tests/test_freshness.py`: offline SQL/freshness tests and opt-in local PostgreSQL integration tests.
- Existing bootstrap already had `logistics`, `logistics_api` and `msa_collector_rw`. A local `msa_collector_dev` login was configured outside Git; its URL is held only in `~/.config/material-supply-assurance/secrets.env` as `MSA_COLLECTOR_DATABASE_URL`.

## 3. Methods and design decisions

- Each observed snapshot is recorded, even if its payload matches an earlier one; its source version is SHA-256 of the payload. This separates freshness observations from event revisions. Replaying the exact same observation is idempotent.
- Event identity comes from the shared contract. A changed event value receives the next revision under a transaction-level advisory lock; an unchanged value adds no revision. The collector stores vessel events only. Stored JSON retains provenance and field lineage.
- The collector can insert and read its own tables but cannot update or delete them. The backend reads the view and cannot write or read the base tables. Migrations use their own version table; no backend migration version is changed.
- `msa_dev` rejects non-SYNTHETIC writer input. The later public observation retains raw payloads in git-ignored local files, never in this development database.
- Freshness remains `UNKNOWN` until a positive maximum age and its evidence reference are supplied. The official advertised cadence is not treated as measured reliability.

## 4. How to run and verify

```bash
cd services/logistics-collector
uv sync --locked --python 3.12
uv run alembic upgrade head --sql
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
MSA_LLM_KILL_SWITCH=1 uv run pytest -q

# Only against the already-authorized local synthetic database:
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a
uv run alembic upgrade head
MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_storage.py
```

From the repository root, run `scripts/check_all.sh` for the offline regression.

## 5. Results and evidence

- Evidence class: **SYNTHETIC** fixtures. The local `msa_dev` collector migration `0001` applied. The collector-role integration test verified repeated observation, unchanged content, corrected revision and rollback isolation; a separate test verified write privileges and rejection of a REAL_OBSERVED snapshot in `msa_dev`.
- An initial integration test mistakenly committed six synthetic test snapshots because its outer transaction was not started. The test now starts an outer transaction and verifies rollback from a second connection. The six generated test snapshots and four event revisions were removed with a guarded transaction; a follow-up count was zero. No public data was involved.
- Exact final test counts are in `CODING_AGENT_LOG.md` CA-028. Ordinary regression tests skip the two optional local DB cases when credentials are absent.

## 6. Limitations and open items

- The collector login is local only. No real/public data database has been created or authorized for writing. The payload hash is stored, while the raw payload belongs in a separately controlled file workspace.
- The view exposes vessel events only. Shipment-linked candidate intake remains backend-owned and is not written by the collector.
- Source timezone, measured update cadence and cross-port identity remain VERIFY. No scheduling, retry or network fetch was introduced in this unit.

## 7. Handover notes

The bounded observation may fetch only Kaohsiung type 5/6/7, for at most 48 hours and 24 total requests. Before starting it, implement a hard request counter, deadline, stop on source errors/rate limiting, atomic manifests and local retention under git-ignored `data/public/`. Retain the raw snapshots and request manifest locally for 30 days after the observation for review, then request an explicit retention decision; no automatic purge. Never store public payloads in `msa_dev`.

## 8. Commits

CA-028: verified commit on `dev/foundation`; resolve with `git log -1 --format=%h -- docs/development/13_LOGISTICS_STORAGE_FRESHNESS_P5.md`.
