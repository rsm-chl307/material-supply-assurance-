# 11: Offline logistics provider adapters (Stage 3A; P5-WP2/3)

## 1. Status and scope

The offline P5-WP2/3 adapter batch is **complete and verified**. Source: `docs/planning/DEVELOPMENT_PLAN.md` P5-WP2/3 and ADR-028's shared contract. This batch reads existing local files or in-memory fixture bytes only. Fetching, scheduling, persistence and shipment linkage were not implemented. A previous sandbox run could not complete backend endpoint tests; the current full regression and a focused endpoint rerun passed.

## 2. What was built

- `services/logistics-collector/src/logistics_collector/providers/mpb/normalize.py`: maps existing `MpbPortCall` parsed rows to versioned vessel-scoped `LogisticsEvent` records, retaining source date/time text, field lineage, provenance and row issues.
- `providers/twport/reader.py`: decodes Big5/cp950 XML snapshots with `defusedxml`; preserves source field text, rejects malformed roots and duplicate/unknown tags.
- `providers/twport/normalize.py`: maps feed types 5/6/7 and populated timestamp fields to vessel-scoped events. Missing `VISA_NO`, malformed calendar/clock values, invalid IMO and unmapped ports are reported as issues. No UTC instant is asserted for TWPort times.
- `normalization.py`: common in-memory results/issues and duplicate/revision handling for supplied snapshots. No persistent cross-run deduplication.
- `pyproject.toml` / `uv.lock`: local editable dependency on `packages/logistics-contracts` 0.1.0, which supplies the shared output type.

## 3. Methods and design decisions

- MPB rows have no native unique record ID. The offline adapter uses `source_file:row_number` as a source-local reference, and records that exact reference in provenance. It is not a guaranteed stable identity across a reissued monthly file; a future writer must resolve reissues with source versioning and the existing MPB profile's vessel/time deduplication evidence.
- MPB parsed dates flag malformed inputs. The adapter emits only valid entry/exit fields and reports omitted events; it does not silently interpret a malformed value. It leaves `event_at` unset because the public source timezone basis has not been established for this contract.
- TWPort `VISA_NO` supplies the source visit reference. Populated `SIGNAL_DT`, `ETA_DT`, `ETD_DT`, `ACT_PORT_DT` and `LEAVE_DT` remain distinguishable through `source_event_code`, event type and `ACT`/`EST`. The adapter maps only sampled `KHH` to `TWKHH`; an unknown port stays unmapped and produces an issue.
- `deduplicate_snapshots` coalesces identical values and assigns the next revision to a changed event in supplied observation order. Persisted idempotency, actual polling and freshness are separate work.
- All output subjects are `VESSEL_CALL`. Neither the MPB nor TWPort data supplies B/L, booking or shipment identity.

## 4. How to run and verify

```bash
cd services/logistics-collector
uv sync --locked --python 3.12
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
uv run pytest -q
cd ../..
scripts/check_all.sh
```

During the previous approval-review outage, the following direct local equivalent was run from the repository root without invoking `uv sync`:

```bash
packages/domain-contracts/.venv/bin/python scripts/check_llm_imports.py
for component in packages/domain-contracts packages/logistics-contracts packages/llm-gateway packages/synthetic-data modules/eta_prediction modules/shortage_risk modules/spec_compliance modules/action_recommendation apps/backend services/logistics-collector; do
  (cd "$component" && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src tests && MSA_LLM_KILL_SWITCH=1 .venv/bin/pytest -q)
done
```

It stopped at the first backend endpoint test. Backend non-endpoint tests were then run with `MSA_LLM_KILL_SWITCH=1 .venv/bin/python -m pytest -q tests/test_settings.py tests/test_migrations.py tests/test_localdb.py`; the collector checks were rerun directly. The completed full regression above supersedes that partial result. The focused endpoint rerun was `cd apps/backend && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_endpoints.py`.

## 5. Results and evidence

- Collector package: 80 passed, 0 failed, 0 skipped in offline tests; Ruff and mypy passed.
- The handover verification reran `scripts/check_all.sh` (Python 3.12, locked `uv sync`, Ruff, mypy, pytest and LLM import guard): **828 passed, 9 skipped, 0 failed** across ten components; import guard: 0 violations. Component pass counts in script order: 110, 14, 41, 113, 28, 29, 312, 40, 61 and 80. The nine skips are two optional retrieval DB tests and seven optional backend DB/migration tests because their URL variables were not supplied to the test command. `cd apps/backend && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_endpoints.py` passed separately: **24 passed, 0 skipped, 0 failed**. The earlier 804-pass partial run is retained in the CA-026 log as execution history.
- Read-only parsing of already authorized git-ignored Kaohsiung snapshots: type 5 had 65 rows / 98 populated time events / 13 invalid IMO values; type 6 had 74 / 265 / 7; type 7 had 31 / 122 / 3. All three parsed without malformed-source-time or missing-visit issues in this one retrieval. Counts are **REAL_OBSERVED at vessel level**; the tests use invented fixture rows. Source metadata and SHA-256 values are in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`.
- This verifies parsing and contract mapping for the sampled format, not long-term feed reliability, shipment linkage or real-world ETA accuracy.

## 6. Limitations and open items

- TWPort timezone basis and field behavior outside the single Kaohsiung retrieval are VERIFY. The parser accepts the observed 22-field shape but no continuous update has been measured.
- MPB row-number identity and TWPort `VISA_NO` scope need source-version and cross-port checks before persistent idempotency is authoritative.
- Storage-backed deduplication, freshness, polling and database writes remain unimplemented. TWPort continuous collection is separately gated.
- Optional DB integration tests remain skipped in the standard offline regression; the provider adapters have no persistent writer to exercise yet.

## 7. Handover notes

Use the provider adapters as offline producers of `LogisticsEvent`. Keep source-specific parsing in the collector and business arrival labels in `domain-contracts`; do not turn a port event into `GoodsReceipt`. Future P5-WP4 milestone import must verify document-backed shipment links through the backend. Before live collection, define persistent identity, retention, attribution and freshness behavior, then obtain its separate authorization.

## 8. Commits

CA-026: this verified commit on `dev/foundation`; resolve its hash with `git log -1 --format=%h -- docs/development/11_OFFLINE_LOGISTICS_PROVIDERS_P5.md`. See `CODING_AGENT_LOG.md` for exact checks.
