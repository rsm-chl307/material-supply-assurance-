# logistics-contracts

> **Status: P5-WP1 contract 0.1.0 implemented (2026-12-16).** Owner authorization followed the Stage 2 readiness review. Provider adapters, persistence and continuous collection remain separate work.

## Purpose

A shared, versioned package that defines the **data contracts for logistics events** exchanged between:

- `services/logistics-collector` (producer), and
- business modules such as ETA Prediction and Event Intelligence (consumers), and the backend API.

Keeping the contract in one package prevents each service from inventing its own event format, and lets producers and consumers be tested against the same definitions.

## Current boundary and open points

| Concept | Contract 0.1.0 | Later integration / verification |
|---|---|---|
| Event subject | Separate vessel call, shipment and shipment-line identities | Backend verification of document-backed shipment links |
| Event meaning | Raw source code plus a small explicit normalized code list; `PLN` / `EST` / `ACT` | Provider-specific mapping, DCSA interoperability and additional event types |
| Provenance | Reuses record-level `Provenance` and important-field lineage from `domain-contracts` | Source-specific license/attribution and raw-payload retention policy |
| Provider metadata | Provider, dataset, native record ID, raw time, optional normalized instant and time basis | Provider parsing and factual verification of source timezone |
| Location | Optional UN/LOCODE | Terminal/berth detail and cross-port consistency |
| Identity | Stable idempotency key and explicit revision; in-batch duplicate rejection | Cross-batch persistence, late-arriving records and freshness |

## Prerequisites and authorization

The completed evidence review is in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md` (2026-12-16). ADR-028 later authorized the implementation.

1. **Source direction:** ADR-017 confirms MPB 99641 and TWPort XML as phase-1 public providers. Their shipment-level suitability remains VERIFY (B1); AIS is optional. Owner/forwarder milestones are the documented path to a shipment link.
2. **Arrival meaning:** `PROJECT_SCOPE.md` §6.1 already defines Physical Arrival as destination-facility receipt; QA release defines Available-to-Use. Port signal, berth and reported entry are distinct vessel-level events, not alternative shipment arrival ground truths.
3. **Business model:** `domain-contracts` already has Shipment/ShipmentLine and partial ReceiptLine relationships. A shipment-to-vessel association requires a document-backed reference; the collector cannot infer it.
4. **Samples:** the existing MPB history and Kaohsiung TWPort snapshots have been profiled. They support an initial extensible event shape, while cross-port consistency and source time-zone semantics remain VERIFY. No new download is implied.
5. **Contract technology:** ADR-018 D2 confirms Pydantic v2 as source of truth with exported JSON Schema. The logistics contract is versioned independently at 0.1.0.

The Owner authorized the local P5-WP1 model, JSON Schema and contract tests on 2026-12-16 (ADR-028). Continuous collection, new database objects and paid or external integrations retain their own gates.

## Contract 0.1.0

- `LogisticsEvent` is an immutable Pydantic v2 source event revision with `provider_id`, `dataset_id`, `source_record_id`, raw `source_event_code`, normalized type, `PLN`/`EST`/`ACT`, location, provenance and field lineage.
- `EventSubject` keeps `VESSEL_CALL`, `SHIPMENT` and `SHIPMENT_LINE` distinct. Public vessel calls may lack IMO. A shipment-linked port event requires `vessel_link_reference`; this is a declared document reference, not an assertion that the collector verified the document. Backend validation remains authoritative.
- `raw_time` is mandatory. `event_at` is optional and requires a timezone-aware value, `time_basis`, and field lineage. If the source's time basis is unverified, leave `event_at` absent. `time_basis` records evidence for a conversion; its truth is verified by the adapter or backend, not by string syntax.
- `idempotency_key` is a stable SHA-256 identity over provider, dataset, native record, event code, time type and subject identifiers. It intentionally excludes raw time and revision so a correction has the same identity. Persisted identity is the pair `(idempotency_key, revision)`. `validate_event_batch` rejects duplicate pairs within one batch; cross-batch idempotency is the storage writer's responsibility.
- `GOODS_RECEIPT` and `QA_RELEASE` are shipment-scoped representations for documented milestones. Authoritative Physical Arrival and Available-to-Use labels remain `domain_contracts.receiving.GoodsReceipt.received_at` and `QaRelease.released_at` respectively.
- The committed schemas in `schemas/` are generated from Pydantic models. Test fixtures use synthetic values and documented TWPort/MPB field shapes; no public raw rows are committed.
- JSON Schema describes the field shapes and fixed version. Pydantic cross-field validators (subject scope, document reference, time basis and lineage) are not encoded by this export; non-Python consumers must use the backend's authoritative validation boundary for those checks.

## Offline verification

```bash
cd packages/logistics-contracts
uv sync --locked --python 3.12
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
uv run python -m logistics_contracts.schema_export schemas
uv run pytest -q
```

## Rules

- Contract changes are versioned; breaking changes require updating every producer and consumer in the same change, with tests.
- The contract must not encode a shipment↔vessel association that is not backed by a document or carrier event (**Vessel ≠ Shipment**).
- No business logic (ETA, risk, compliance) lives here — only data definitions and validation of the data shape.
