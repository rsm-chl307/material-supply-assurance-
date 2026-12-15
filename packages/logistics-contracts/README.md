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

## Required before defining the schema

1. Owner decisions on logistics sources (B1) and the ground-truth definition of "arrival" (anchorage, signal station, berthing, or factory receipt).
2. Review against the core business data model (PROJECT_SCOPE.md §4) so that shipment/shipment-line linkage, split shipments and partial receipts fit.
3. Sample profiling of the phase-1 sources (Owner-gated download).
4. Decision on contract technology (e.g. JSON Schema, Pydantic models, or both) and versioning policy.

## Rules

- Contract changes are versioned; breaking changes require updating every producer and consumer in the same change, with tests.
- The contract must not encode a shipment↔vessel association that is not backed by a document or carrier event (**Vessel ≠ Shipment**).
- No business logic (ETA, risk, compliance) lives here — only data definitions and validation of the data shape.
