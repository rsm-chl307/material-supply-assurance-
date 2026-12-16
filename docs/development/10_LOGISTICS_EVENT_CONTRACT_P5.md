# 10: Logistics-event shared contract (Stage 2; P5-WP1)

## 1. Status and scope

P5-WP1 is **done** under Owner authorization ADR-028 (2026-12-16). This batch defines the local shared contract and its tests. It does not start provider adapters, a collector schedule, data persistence or live shipment linkage.

## 2. What was built

- `packages/logistics-contracts/`: independently locked Python 3.12 package, immutable Pydantic v2 `LogisticsEvent` and `EventSubject`, source event codes, normalized event types, `PLN`/`EST`/`ACT`, provenance, field lineage, revisions and a computed idempotency key.
- `schemas/`: exported `EventSubject` and `LogisticsEvent` JSON Schemas, checked against Pydantic output in tests.
- `tests/test_events.py`: 14 offline tests using synthetic records and documented TWPort/MPB field shapes, including missing IMO, missing source identity, naive source time, invalid links, duplicate/corrected events, split shipment lines and partial receipt identifiers.
- `scripts/check_all.sh` and CI matrix: logistics contracts are an independently checked tenth component.

## 3. Methods and design decisions

- Reused `domain-contracts` IDs, location, IMO and provenance types. A separate package version `0.1.0` avoids coupling the logistics envelope to the domain record version `0.4.0`.
- The subject scope distinguishes vessel calls from shipments and shipment lines. Public vessel calls can be stored without IMO or shipment IDs. Shipment-linked port events require a declared document reference; backend verification of that document remains a separate responsibility.
- The raw source timestamp is required. A normalized aware instant is optional and needs both an explicit time basis and field lineage. The contract cannot establish whether a free-text basis is factually correct; providers and backend validation must do that.
- A stable SHA-256 key identifies provider/dataset/native record/event/subject across corrections. Revision is stored separately. The batch helper rejects duplicate `(key, revision)` pairs; a persistent writer must enforce the same pair across batches.
- Facility receipt and QA release types are distinct from port events. The authoritative business labels remain `GoodsReceipt.received_at` and `QaRelease.released_at` in `domain-contracts`.

## 4. How to run and verify

```bash
cd packages/logistics-contracts
uv sync --locked --python 3.12
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
uv run python -m logistics_contracts.schema_export schemas
uv run pytest -q
cd ../..
scripts/check_all.sh
```

All commands are offline after the locked dependencies are available locally. Ordinary tests make no network or paid API call.

## 5. Results and evidence

- Contract package: 14 passed, 0 failed, 0 skipped; Ruff and mypy passed; committed JSON Schemas match the model exporter.
- Full offline regression after adding the package to CI: 816 passed, 9 skipped (opt-in local database tests), 0 failed, across ten components. A focused rerun followed the final schema-version constraint change; the final full regression is recorded in the CA-025 log entry.
- Fixtures are **SYNTHETIC** and documented public field shapes. The real sample observations and official URLs are in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`; no raw source rows were committed. Tests establish contract behavior, not real shipment ETA accuracy.

## 6. Limitations and open items

- TWPort source timezone and cross-port field consistency are VERIFY. The contract preserves raw time when they are unknown.
- Exported JSON Schema cannot express the Python model's cross-field checks; non-Python consumers need the backend validation boundary for subject links, time basis and lineage.
- Public port calls do not establish a shipment association. A declared `vessel_link_reference` still needs backend/document validation.
- Provider adapters (P5-WP2/3), milestone import (P5-WP4), persistence and cross-batch idempotency remain future work. Continuous TWPort collection is separately gated.

## 7. Handover notes

Read `packages/logistics-contracts/README.md` for the 0.1.0 contract fields and identity rule. Keep provider-specific parsing and timezone interpretation in `services/logistics-collector`, not the shared package. Before a breaking contract change, update every producer and consumer together, regenerate JSON Schemas and run contract plus affected component tests.

## 8. Commits

CA-025 (this P5-WP1 implementation batch); see `CODING_AGENT_LOG.md` for the commit identifier and exact verification record.
