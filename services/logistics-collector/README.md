# logistics-collector

> **Status: skeleton only (2026-12-15).** No provider, ingestion, normalization, validation, storage or scheduling code exists yet. Directories contain only `.gitkeep` placeholders. Implementation requires separate Owner authorization (see [ADR-017](../../docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md)).

## Purpose

An independently buildable, testable and deployable service that **acquires logistics data from external sources, normalizes it into shared logistics events, validates and de-duplicates it, and stores it with provenance**.

It is a data-acquisition service, not a business module. It does **not** compute ETA, shortage risk, compliance results or recommendations; those belong to `modules/`.

## Planned layout

```
services/logistics-collector/
├── README.md
├── pyproject.toml                      # NOT created yet — added with the first real code (tooling TBD)
├── src/logistics_collector/
│   ├── providers/
│   │   ├── twport/                     # Phase 1 (planned): Taiwan International Ports Corp. open-data XML
│   │   ├── mpb/                        # Phase 1 (planned): MOTC Maritime and Port Bureau dataset 99641 (monthly)
│   │   ├── carrier/                    # Optional future: carrier / container-tracking APIs
│   │   └── ais/                        # Optional future: AIS provider — only if a spike proves value
│   ├── ingestion/                      # fetch scheduling, retry/backoff, raw payload capture
│   ├── normalization/                  # provider payload → normalized logistics event (contract-defined)
│   └── validation/                     # schema/business checks, idempotency/dedup keys, freshness
└── tests/                              # unit tests with local fixtures; no network in unit tests
```

## Provider scope

| Provider | Phase | Data | Shipment-level? | Notes |
|---|---|---|---|---|
| `twport` | 1 (planned) | Vessel arrival forecast / berthing / actual in-out (XML, rolling window) | No — vessel-level | No history; continuous collection is a long-running activity and needs explicit Owner authorization |
| `mpb` | 1 (planned) | Monthly vessel arrival/departure actuals since 2020-01 (CSV) | No — vessel-level | Open Government Data License v1; attribution mandatory |
| `carrier` | Optional | Carrier or container-tracking milestones | Yes (booking / B/L / container) | Usually customer-gated or paid; not authorized |
| `ais` | Optional | Vessel positions | No | AIS is **not** a required source; AISstream.io shuts down 2026-12-31 |

Evidence and licensing details: [docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md](../../docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md) and [docs/validation/TECHNICAL_FEASIBILITY_REPORT.md §2](../../docs/validation/TECHNICAL_FEASIBILITY_REPORT.md).

## Boundary rules

1. **Vessel ≠ Shipment.** The collector stores vessel- or port-level events as such. It must not assert that a shipment was aboard a vessel; that link comes only from documents (B/L, booking, carrier events) and is handled downstream.
2. **Contracts.** Output events conform to [`packages/logistics-contracts`](../../packages/logistics-contracts/README.md). The collector does not define its own private event format for downstream use.
3. **Independence.** Own dependency set, own tests, own container image and deployment unit. It does not run inside the backend process and does not import business modules.
4. **Database.** May share the PostgreSQL instance, but writes only to its own schema/tables with its own role; business modules read through views or the contract-defined tables. Exact schema is **not** defined yet.
5. **Provenance.** Every stored record carries provider, provider record id, fetch time, licence tag and evidence class (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`).
6. **Cost and authorization.** No paid provider, sign-up, bulk download, or continuous collection without explicit Owner authorization.

## Build / test / run

Not available — there is no code. Commands will be documented here only after they have been run and verified.
