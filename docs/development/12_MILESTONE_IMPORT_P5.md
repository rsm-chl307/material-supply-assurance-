# 12: Offline milestone candidate import (Stage 3A; P5-WP4)

## 1. Status and scope

P5-WP4 candidate validation (CA-027) and formal intake extension (CA-035) are complete under the Owner's Stage 3A authorization on 2026-12-17. The extension adds backend-owned formal storage and a fail-closed HTTP route. No real supplier file was read. Source: `docs/planning/DEVELOPMENT_PLAN.md` P5-WP4 and `CODING_AGENT_LOG.md` CA-027/035.

## 2. What was built

- `apps/backend/src/msa_backend/milestones.py` reads CSV or manual row mappings, checks them against backend-owned `Shipment`, `ShipmentLine` and document-reference indexes, then emits candidate `LogisticsEvent` records and row-level issues.
- `apps/backend/tests/test_milestones.py` exercises synthetic shipment/line fixtures, document ownership, source offsets, duplicates, corrections, stale revisions and late arriving actual observations.
- `apps/backend/pyproject.toml` and `uv.lock` add the versioned logistics contract dependency.
- `apps/backend/migrations/versions/0005_milestone_intake.py` adds append-only `core.milestone_event` with `(idempotency_key, revision)` identity and shipment index.
- `apps/backend/src/msa_backend/milestone_authority.py` reloads prior revisions, validates against a trusted server-side context, and writes accepted events plus audit entries in one transaction.
- `apps/backend/src/msa_backend/routers/milestones.py` exposes `POST /milestones/intake`, closed by default until authenticated principal and trusted context providers are wired.
- `apps/backend/tests/test_milestone_authority.py` covers route closure, role, local DB revisions, audit, rollback and forged document reference.

## 3. Methods and design decisions

- The trusted evidence index maps a document reference to a shipment ID. A reference merely existing is insufficient: it must belong to the claimed shipment. A vessel link is allowed only for an ocean shipment and only when its link reference resolves to that shipment.
- CSV and manual input share one validation path. Missing or invalid rows produce issue codes and no candidate. Explicit UTC offsets are required for both raw and normalized timestamps, and the instants must match; input without an offset or with a mismatch is rejected. Provenance carries the supplied evidence class, source reference and field lineage.
- Exact repeats are suppressed. A later correction retains the source identity and increments the revision. An older revision is rejected. A late arriving actual observation with a distinct identity is retained with an `OUT_OF_ORDER_OBSERVATION` issue because arrival order need not be event order.
- The validator returns candidates. The formal service loads prior events from `core.milestone_event` and serializes manual batches with a transaction-scoped advisory lock before accepting revisions. Backend-owned indexes come from trusted application wiring; HTTP clients cannot supply them. Neither a port event nor a candidate changes `GoodsReceipt` or `QaRelease`.
- The HTTP route is unavailable by default. A deployment must provide an authenticated `LOGISTICS_EDITOR` human principal and server-owned shipment/document indexes. This prevents an unauthenticated request from treating its own references as evidence.

## 4. How to run and verify

```bash
cd apps/backend
uv sync --locked --python 3.12
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
MSA_LLM_KILL_SWITCH=1 uv run pytest -q
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a
uv run alembic upgrade head
uv run pytest -q tests/test_milestone_authority.py tests/test_milestones.py tests/test_migrations.py
cd ../..
scripts/check_all.sh
```

## 5. Results and evidence

- Evidence class: **SYNTHETIC** fixtures; no real shipment or document was ingested. Focused intake tests: 17 passed, 0 failed, 0 skipped. Backend component: 78 passed, 7 optional DB tests skipped, 0 failed. Full regression results are recorded in `CODING_AGENT_LOG.md` CA-027.
- The tests establish validation behavior only. They do not establish shipment-level ETA accuracy or public-provider linkage.
- CA-035 focused local DB/offline tests: 31 passed, 0 skipped/failed after revision 0005. The test database contains only SYNTHETIC records within rolled-back transactions. See CA-035 for the full regression count.

## 6. Limitations and open items

- There is no production shipment/document registry or authentication provider yet; the route remains closed until those trusted dependencies are wired. The local test supplies synthetic indexes server-side. Revision history is persisted; source freshness and business-state effects require separate rules.
- The 48-hour bounded TWPort observation is independent and still in progress. Its vessel-only records do not prove shipment linkage.

## 7. Handover notes

Keep `milestones.py` in the backend and source-specific parsing in the collector. Do not let an API caller supply trusted shipment/evidence indexes or identity. Preserve vessel/shipment separation, source offsets and issue codes. The current global advisory lock favors correctness for modest manual batches; revisit throughput only with measurements.

## 8. Commits

CA-027: verified commit on `dev/foundation`; resolve with `git log -1 --format=%h -- docs/development/12_MILESTONE_IMPORT_P5.md`.

CA-035: formal persistence and fail-closed HTTP intake on `dev/foundation` (resolve with `git log -1 -- docs/development/12_MILESTONE_IMPORT_P5.md`).
