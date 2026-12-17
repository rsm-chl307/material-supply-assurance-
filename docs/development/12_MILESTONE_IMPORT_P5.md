# 12: Offline milestone candidate import (Stage 3A; P5-WP4)

## 1. Status and scope

P5-WP4 offline candidate intake is complete under the Owner's Stage 3A authorization on 2026-12-17. This unit handles manual rows and CSV supplied to the backend validation function. It does not expose an HTTP route, read a real supplier file or write authoritative records. Source: `docs/planning/DEVELOPMENT_PLAN.md` P5-WP4 and `HANDOFF.md` §5.

## 2. What was built

- `apps/backend/src/msa_backend/milestones.py` reads CSV or manual row mappings, checks them against backend-owned `Shipment`, `ShipmentLine` and document-reference indexes, then emits candidate `LogisticsEvent` records and row-level issues.
- `apps/backend/tests/test_milestones.py` exercises synthetic shipment/line fixtures, document ownership, source offsets, duplicates, corrections, stale revisions and late arriving actual observations.
- `apps/backend/pyproject.toml` and `uv.lock` add the versioned logistics contract dependency.

## 3. Methods and design decisions

- The trusted evidence index maps a document reference to a shipment ID. A reference merely existing is insufficient: it must belong to the claimed shipment. A vessel link is allowed only for an ocean shipment and only when its link reference resolves to that shipment.
- CSV and manual input share one validation path. Missing or invalid rows produce issue codes and no candidate. Explicit UTC offsets are required for both raw and normalized timestamps, and the instants must match; input without an offset or with a mismatch is rejected. Provenance carries the supplied evidence class, source reference and field lineage.
- Exact repeats are suppressed. A later correction retains the source identity and increments the revision. An older revision is rejected. A late arriving actual observation with a distinct identity is retained with an `OUT_OF_ORDER_OBSERVATION` issue because arrival order need not be event order.
- The function returns candidates only. Backend-owned indexes must come from trusted storage in the later persistence unit; a caller-supplied index is not an authorization mechanism. Neither a port event nor a candidate changes `GoodsReceipt` or `QaRelease`.

## 4. How to run and verify

```bash
cd apps/backend
uv sync --locked --python 3.12
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
MSA_LLM_KILL_SWITCH=1 uv run pytest -q
cd ../..
scripts/check_all.sh
```

## 5. Results and evidence

- Evidence class: **SYNTHETIC** fixtures; no real shipment or document was ingested. Focused intake tests: 17 passed, 0 failed, 0 skipped. Backend component: 78 passed, 7 optional DB tests skipped, 0 failed. Full regression results are recorded in `CODING_AGENT_LOG.md` CA-027.
- The tests establish validation behavior only. They do not establish shipment-level ETA accuracy or public-provider linkage.

## 6. Limitations and open items

- No backend business tables, document registry, HTTP intake route or authoritative write exists yet. The next storage unit must supply trusted indexes and audit any accepted business-state change.
- Cross-batch duplicate and freshness policy still require persistent storage. The 48-hour bounded TWPort observation remains a later, separately verified unit.

## 7. Handover notes

Keep `milestones.py` in the backend and source-specific parsing in the collector. Do not let an API caller supply the trusted shipment or evidence indexes. Preserve vessel/shipment separation, source offsets and issue codes when adding persistence.

## 8. Commits

CA-027: verified commit on `dev/foundation`; resolve with `git log -1 --format=%h -- docs/development/12_MILESTONE_IMPORT_P5.md`.
