# domain-contracts (`msa-domain-contracts`)

Core business data contracts for the Material Supply Assurance Platform — **P1-WP3 / P1-WP4** of `docs/planning/DEVELOPMENT_PLAN.md`.

Pydantic v2 models are the source of truth; JSON Schema files in `schemas/` are generated from them (ADR-018). This package contains **data shapes and deterministic integrity checks only** — no ETA, risk, compliance or recommendation logic, no database schema, no API.

## Contents

| Module | Contracts |
|---|---|
| `provenance` | `DataOrigin` (`UNVERIFIED` / `REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`), `Provenance` (record level), `FieldLineage` (field level) |
| `base` | `Record` base (provenance + schema version + required field lineage), `EntityId`, `UnLocode`, `Unit`, `Quantity` |
| `master` | `Supplier`, `Plant`, `Material` (five families; POE/EPE/EVA distinct), `SupplierMaterial`, `MaterialSpecification`, `SpecificationVersion` (applicability by plant/date) |
| `procurement` | `PurchaseOrder`, `PurchaseOrderLine` |
| `logistics` | `Shipment` (document-backed vessel link only), `ShipmentLine` (split shipments), `EtaStage` (six stages), `ShipmentStatus` |
| `receiving` | `GoodsReceipt`, `ReceiptLine`, `IqcInspection` (attempts / retest), `QaRelease` (staged), `InventorySnapshot` |
| `demand` | `DemandRequirement` (PROJECT_SCOPE.md §4.2 fields) |
| `prediction` | `EtaPrediction` (P50/P80/P90, `UNKNOWN` without numbers, borrowing level, seed/config/input versions) |
| `risk` | `RiskEvent`, `ActionRecommendation` (advisory; commercial actions require human approval) |
| `transitions` | Allowed state transitions + `check_transition` |
| `reconciliation` | Referential integrity and quantity reconciliation across PO → shipment → receipt → IQC → QA → available |

## Rules enforced by validation

- Every record carries provenance; `SYNTHETIC` needs generator identity/version, other origins need a source reference.
- `UNVERIFIED` identifies a visitor upload whose evidence class has not been established; it must not be reported as real, public, or synthetic evidence.
- Important label fields (`GoodsReceipt.received_at`, `IqcInspection.completed_at`, `QaRelease.released_at`) need field-level lineage.
- Timestamps must be timezone-aware; quantities are non-negative decimals with an explicit unit; units are never converted or mixed implicitly.
- A shipment may name a vessel only with a document-backed `vessel_link_reference` (**Vessel ≠ Shipment**).
- `MeasureUnit` includes `month` and `%/degC` since 0.7.0 (ADR-036).
- `MeasureUnit` has 13 more units since 0.9.0 (ADR-053), for materials beyond the first five (for example `mPa*s`, `kV/mm`, `g/10min`).
- 0.9.0 (ADR-053) adds 13 values to `MeasureUnit` for further materials. Nothing is removed.
- `SpecRequirement.family` is an open `MaterialCode` since 0.8.0 (ADR-046). `Material.family` stays the closed list of five: only specification review accepts further materials.
- `EvidenceRef` needs a page, cell or text span; `section` (0.6.0, optional) adds the heading path but is not a locator on its own.
- An `UNKNOWN` prediction carries no numeric output; an available prediction needs monotonic quantiles plus seed and simulation count.
- Only `RELEASED` QA quantity on the latest completed IQC attempt counts as available.

## Open points (not decided here)

Canonical ID format (OPEN_QUESTIONS.md §7 #2) — IDs are opaque tokens for now; specification requirement/clause contracts (P3); logistics event contracts (P5, `packages/logistics-contracts`); database mapping.

## Commands (verified 2026-12-15)

```bash
cd packages/domain-contracts
uv sync                                                  # Python 3.12 env + dev tools
uv run pytest                                            # unit tests (offline)
uv run ruff check . && uv run ruff format --check .      # lint / format
uv run mypy src tests                                    # strict type check
uv run python -m domain_contracts.schema_export schemas  # regenerate JSON Schemas
```
