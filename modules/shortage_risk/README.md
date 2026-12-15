# modules/shortage_risk (`msa-shortage-risk`)

Material Shortage Risk: PROJECT_SCOPE.md §7, P6 of `docs/planning/DEVELOPMENT_PLAN.md`. It is deterministic and statistical code only. **It is not an MRP engine.** It does not plan orders, transfers or allocations.

| Part | What it does |
|---|---|
| `inputs.py` | **Input boundary.** Reads observed domain records and `EtaPrediction` records, all validated through `packages/domain-contracts`. |
| `positions.py` | Builds per-plant × material positions. Each quantity is in exactly one state: `ON_ORDER`, `IN_TRANSIT`, `IN_QUALITY`, `BLOCKED` or `AVAILABLE`. Only `AVAILABLE` counts as usable. The result is cross-checked against inventory snapshots. Mismatches, duplicates, unit mismatches and missing references are **reported, never silently fixed**. |
| `demand.py` | Builds the demand plan: CONFIRMED takes precedence over FORECAST (and this is reported). A demand scenario replaces quantities only on its own dates. Units are never converted implicitly, and no forecasting is done. |
| `simulation.py` | Plant × Material × Date Monte Carlo. The Available-to-Use time of every open supply line is sampled from its `EtaPrediction` 21-point quantile grid. Outputs per pair: P(shortage within horizon), daily probabilities, expected maximum shortfall, expected shortage days, first-shortage date (P10 / P50), illustrative band, and Demand Scenario Impact. Seed, config, model and input versions are persisted. |
| `evaluation.py` | Brier score and band calibration against realised outcomes of known supply. Comparator is the deterministic P50 plan. Includes a starting-stock stress dimension. |

**Unknown supply rule.** A supply line counts as unknown when its prediction is UNKNOWN, missing, stale (different `predicted_at`) or for the wrong target. Unknown supply is **not assumed to arrive**. It is excluded and reported (`unknown_supply_qty` / `unknown_supply_lines`). This is conservative by design. Next to it, the `*_optimistic` fields (`shortage_probability_optimistic`, `expected_max_shortfall_optimistic`, `first_shortage_p50_optimistic`, `risk_band_optimistic`) give the bound obtained by **assuming** unknown supply becomes available on its PO line required date (the next day if overdue). The optimistic bound uses the same random draws, so it is never above the primary value. The assumption is stated in `optimistic_assumption` on every record. Owner decision, 2026-12-15.

## Results on synthetic data (not real-world accuracy)

The full report is `docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md`. Setup: 3 independent `standard` datasets (seeds 1–3), 56-day horizon, 2,000 simulations, starting stock × 1.0 / 0.5 / 0.25.

| Group | Pairs | Observed rate | Mean predicted | Brier MC | Brier deterministic P50 |
|---|---|---|---|---|---|
| All open supply has a usable ETA | 396 | 31.3% | 32.2% | **0.0298** | 0.0429 |
| Some supply has an UNKNOWN ETA: conservative | 249 | 32.5% | 57.1% | 0.2258 | 0.2410 |
| Same pairs: optimistic bound | 249 | 32.5% | 30.2% | 0.0545 | — |

- When every supply line has an ETA, the probabilities are calibrated within each illustrative band and beat the deterministic plan.
- When some supply has an UNKNOWN ETA, the conservative value **over-predicts** shortage (57.1% predicted vs 32.5% observed). The optimistic bound (30.2%) sits just below the observed rate, so in this synthetic run the two values bracket reality. Both are shown; neither is a calibrated forecast for these pairs.

## Measured performance

`enterprise` dataset (273,644 records, 281 plant × material pairs): `msa-shortage simulate` with 10,000 simulations ran in 8.0 s at 619 MB peak RSS. Most of the time is contract validation of the input records.

## Commands

```bash
cd modules/shortage_risk
uv sync
uv run msa-shortage simulate --dataset ../../data/synthetic/standard \
    --predictions ../../data/processed/eta.jsonl --out ../../data/processed/shortage.jsonl \
    [--scenario SCN-ID] [--horizon 56] [--simulations 2000] [--seed 20261215]
uv run msa-shortage evaluate --run DATASET PREDICTIONS [--run ...] --report REPORT.md
uv run pytest && uv run ruff check . && uv run mypy src tests
```

`simulate` refuses to run (exit 3) when integrity problems are found, unless `--allow-problems` is given.

## Boundaries and limitations

- `ShortageForecast` is this module's own output model. A shared contract in `packages/` will be defined when P8 Action Recommendation consumes it (AGENTS.md §12.2).
- Supply lines are sampled independently. Shared drivers (port disruption, holidays) are not modelled, so joint delays may be understated.
- Pending inspection quantity is assumed fully accepted.
- No inter-plant transfers and no substitutes.
- Risk bands are illustrative placeholders, not calibrated thresholds.
- Synthetic demand is a flat plan, so demand uncertainty is not evaluated.
