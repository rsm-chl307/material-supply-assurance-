# synthetic-data (`msa-synthetic-data`)

Configurable synthetic supply-chain data generator with ground truth — PROJECT_SCOPE.md §3.4, P2 of `docs/planning/DEVELOPMENT_PLAN.md`, placed by ADR-019.

> **Everything this package produces is `SYNTHETIC`.** It validates pipelines, calculations and the detection of injected defects. It does **not** establish real-world predictive accuracy, and it does not represent any real company's records (AGENTS.md §4). Suppliers and plants are named "Synthetic …"; UN/LOCODE port codes are public reference data.

## What it generates

The end-to-end chain from PROJECT_SCOPE.md §4.1, as `packages/domain-contracts` records:

`Supplier / Material / Spec versions → Demand → PO / PO Line → Shipment / Shipment Line (splits) → six-stage timeline → Goods Receipt (partial) → IQC (nonconformance, fail + retest) → QA Release (delay) → Inventory`

| Output | Content |
|---|---|
| `observed/*.jsonl` (16 tables) | What an operator could see at `as_of`. Nothing after `as_of` leaks in. Open items are **kept** in their current state (right-censoring): open shipments, `PENDING` inspections, `ON_HOLD` quantities. |
| `truth/stage_timings.jsonl` | Start/end of all six ETA stages per shipment (ground truth, including the future). |
| `truth/shipment_bookings.jsonl` | Booking time per shipment, so consumers can re-censor at an earlier cutoff. |
| `truth/receipt_line_outcomes.jsonl` | Physical Arrival and Available-to-Use labels per receipt line, evaluated separately. |
| `truth/scenario_labels.jsonl` | One label per injected exception: entity, stage, magnitude. |
| `truth/shortage_labels.jsonl` | Shortage ground truth per plant × material, flagged `injected` or emergent. |
| `truth/disruption_windows.jsonl` | Port-disruption windows (a shared driver). |
| `manifest.json` | Generator and version, seed, full config and its SHA-256, every assumption with its basis, scenario counts, censoring counts, per-file record count and SHA-256, disclaimer. |

Ground-truth tables are evaluation outputs, not shared operational contracts. The logistics-event contract comes later in `packages/logistics-contracts` (P5).

## Exception scenarios (each with ground truth)

Supplier manufacturing delay · partial shipment · shipment delay · customs hold · port/route disruption · material nonconformance · partial receipt · IQC failure + retest · QA release delay · inventory shortage.

- Scenario volumes are **exact counts**: `round(rate × eligible)`, and at least 1 when the rate is above 0.
- Tests check both directions: every injected defect appears in the data with a correct label, and no defect appears without one.

## Design properties

- **Reproducible.** The same config and seed give byte-identical output. Every random draw is keyed by `(seed, purpose, entity id)`, so draws don't depend on generation order. Changing one scenario's rate never reshuffles unrelated records (there is a test for this).
- **Scale.** Volume comes from presets or config: plants, suppliers per family, SKUs per family, horizon, order interval, plant-SKU usage share.
- **Steady-state start.** POs placed before `start_date` are already in transit on day one, and opening stock is safety stock.
- **Heterogeneity and shared drivers.** Each supplier has a reliability factor. Lanes are tied to origin countries and ports, and mode varies by family (part of TOPCon cell volume goes by air).
  - Holiday closures at origin (Lunar New Year, Golden Week) pause manufacturing and origin work.
  - Port-disruption windows delay every ocean arrival that falls inside them.
  - **No correlation coefficients are invented** (TFR §4.3).
- **Fail-closed.** Before anything is written, the dataset passes `domain_contracts.reconciliation.reconcile_chain`, foreign-key checks and a future-leakage check. Invalid data is never written.
  - Output is written atomically, via a staging directory and a rename.
  - The writer refuses to replace a directory it did not create.

## Assumptions (P2-WP4)

All parameters live in `src/synthetic_data/assumptions.py` and are copied into every manifest.

- Each one is a triangular distribution with a rationale and a basis label.
- **In this version every parameter is `ASSUMPTION`.** Stage 1 found no public shipment-level duration data (TFR §4).
- Where an aggregate public proxy informed a range, it is listed in `informed_by`. That does not make the parameter observed.
- Holiday closure lengths are assumptions. Holiday dates are marked VERIFY.

## Presets and measured performance

Measured 2026-12-15 on the development machine (WSL2, Python 3.12, single process), seed 20261215:

| Preset | Plants | Suppliers/family | SKUs/family | Horizon | Records written | Time | Peak RSS |
|---|---|---|---|---|---|---|---|
| `small` | 2 | 2 | 2 | 150 d | 3,766 | 0.5 s | — |
| `standard` | 4 | 6 | 5 | 365 d | 22,301 observed + truth | < 2 s | — |
| `enterprise` | 8 | 12 | 10 | 730 d | 266,113 (115 MB) | 7.2 s | 481 MB |

Enterprise scenario volume: 13k labelled exceptions; 97 shortage pairs (22 injected, 75 emergent). At `as_of`: 194 open shipments, 70 pending inspections, 71 on-hold releases.

## Commands

```bash
cd packages/synthetic-data
uv sync
uv run msa-synthetic presets
uv run msa-synthetic generate --preset standard --out ../../data/synthetic/standard
uv run msa-synthetic generate --config my.toml --out ../../data/synthetic/mine --overwrite
uv run pytest            # offline; includes a `scale` test on the standard preset
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
```

A config TOML may name a base `preset` and override any field, for example `seed`, `n_plants` or `[rates]`. `data/synthetic/` is git-ignored: generated datasets are never committed.

## Limitations

- Every duration is an assumption; results say nothing about real lead times.
- The demand plan is a flat daily rate per plant × SKU; there is no demand forecasting (out of scope).
- Order policy is fixed-interval replenishment, not a planner model or MRP (out of scope).
- Stages are independent apart from the explicit shared drivers, which likely understates P90 width (TFR §4.3).
- Air shipments use city-level UN/LOCODEs for airports. Spec versions carry metadata only; clause content arrives with P3.
- Single-process generation; the order-independent RNG allows parallel generation later.
