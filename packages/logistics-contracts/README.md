# logistics-contracts

> **Status: design direction only (2026-12-15).** No schema, model, enum or validation code exists. The final schema must be defined in a later, separately authorized step after the evaluation listed below.

## Purpose

A shared, versioned package that defines the **data contracts for logistics events** exchanged between:

- `services/logistics-collector` (producer), and
- business modules such as ETA Prediction and Event Intelligence (consumers), and the backend API.

Keeping the contract in one package prevents each service from inventing its own event format, and lets producers and consumers be tested against the same definitions.

## Intended coverage (direction, not final)

| Concept | Direction | Open points |
|---|---|---|
| Normalized Logistics Event | One record per observed or planned logistics milestone, with references to shipment and/or vessel where known | Exact fields; how shipment vs vessel references are separated |
| Event Type | Align with DCSA Track & Trace concepts (e.g. transport arrival/departure, equipment load/discharge, gate-in/gate-out) plus project-specific milestones (customs release, goods receipt, IQC, QA release) | Which code list; mapping for non-DCSA sources |
| Event Time Type | `PLN` (planned) / `EST` (estimated) / `ACT` (actual) | Handling of revisions of the same planned/estimated time |
| Data Provenance | `REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC` (PROJECT_SCOPE.md §3.1), plus record-level source reference and field-level lineage for important fields (B4 Q7) | Field-level lineage representation |
| Provider Metadata | provider id, provider record id, fetched-at, licence/attribution tag, raw payload reference | Retention of raw payloads |
| Location | UN/LOCODE where available | Terminal/berth granularity |
| Validation Rules | Schema validation + business-rule validation (B4 Q9); idempotency key definition | Duplicate and late-arriving event semantics |

## Prerequisites and authorization

The evidence review is in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md` (2026-12-16). It does not authorize the final schema.

1. **Source direction:** ADR-017 confirms MPB 99641 and TWPort XML as phase-1 public providers. Their shipment-level suitability remains VERIFY (B1); AIS is optional. Owner/forwarder milestones are the documented path to a shipment link.
2. **Arrival meaning:** `PROJECT_SCOPE.md` §6.1 already defines Physical Arrival as destination-facility receipt; QA release defines Available-to-Use. Port signal, berth and reported entry are distinct vessel-level events, not alternative shipment arrival ground truths.
3. **Business model:** `domain-contracts` already has Shipment/ShipmentLine and partial ReceiptLine relationships. A shipment-to-vessel association requires a document-backed reference; the collector cannot infer it.
4. **Samples:** the existing MPB history and Kaohsiung TWPort snapshots have been profiled. They support an initial extensible event shape, while cross-port consistency and source time-zone semantics remain VERIFY. No new download is implied.
5. **Contract technology:** ADR-018 D2 already confirms Pydantic v2 as source of truth with exported JSON Schema. Establish the logistics-contract version with the first implementation; do not reopen D2.

**BLOCKED:** final model/schema/test implementation still requires the Owner's separate P5-WP1 authorization, as requested in the decision brief. Continuous collection, new database objects and paid or external integrations retain their own gates.

## Rules

- Contract changes are versioned; breaking changes require updating every producer and consumer in the same change, with tests.
- The contract must not encode a shipment↔vessel association that is not backed by a document or carrier event (**Vessel ≠ Shipment**).
- No business logic (ETA, risk, compliance) lives here — only data definitions and validation of the data shape.
