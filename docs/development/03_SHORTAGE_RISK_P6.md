# 03: Shortage risk (P6)

## 1. Status and scope

Done (SYNTHETIC evaluation). Scope reference: PROJECT_SCOPE.md §7. This is a simplified availability and shortage layer, **not an MRP**.

Decisions:
- ADR-020: optimistic bound.
- Contract 0.4.0 made `ShortageForecast` a shared contract for P8.

## 2. What was built

`modules/shortage_risk` (CLI `msa-shortage simulate | evaluate`):

| File | Role |
|---|---|
| `inputs.py` | Loads observed records and `EtaPrediction`s through the contracts. |
| `positions.py` | Builds per-pair positions (see methods). |
| `demand.py` | Builds the demand plan and demand scenarios. |
| `simulation.py` | Runs the Monte Carlo and emits `domain_contracts.shortage.ShortageForecast`. |
| `evaluation.py` | Brier score and band calibration against realised known-supply outcomes, with a stock-stress dimension. |

## 3. Methods and design decisions

- **Five mutually exclusive quantity states:** ON_ORDER, IN_TRANSIT, IN_QUALITY, BLOCKED, AVAILABLE. Only AVAILABLE is usable.
  - States are cross-checked against inventory snapshots.
  - Mismatches, duplicate snapshots and unit mismatches are reported, and `simulate` refuses to run on them by default.
- **Demand plan:** CONFIRMED wins over FORECAST (and this is reported). A scenario replaces quantities only on its own dates. There is no implicit unit conversion and no forecasting.
- **Monte Carlo:**
  - Each open supply line's Available-to-Use day is drawn from its ETA quantile grid (inverse-CDF interpolation).
  - Daily balance carries backlog. A day with a negative balance is a shortage day.
  - Outputs: probability, daily curve, expected maximum shortfall, shortage days, first-shortage P10 / P50, and Demand Scenario Impact.
- **Unknown supply (conservative primary value).** Lines without a usable prediction (UNKNOWN, missing, stale or wrong target) are not assumed to arrive. They are counted in `unknown_supply_*`.
- **Optimistic bound (ADR-020).** The same random draws are reused, with unknown supply assumed available on its PO required date, so optimistic ≤ primary. Each record carries the assumption text.
- **Bands are placeholders.** LOW / MEDIUM / HIGH / CRITICAL are the illustrative bands from §7, not calibrated thresholds.
- **Evaluation truth.** Truth is the realised arrival of the supply known at `as_of`, against the same demand.
  - Orders placed after `as_of` are excluded on both sides.
  - Because the unscaled world has few shortages, starting stock is also scaled to ×0.5 and ×0.25, identically in forecast and truth.
  - Comparator: a deterministic plan where every line arrives at its P50.

## 4. How to run and verify

```bash
cd modules/shortage_risk
uv run msa-shortage simulate --dataset DATASET --predictions ETA.jsonl --out shortage.jsonl
uv run msa-shortage evaluate --run DATASET ETA.jsonl [--run ...] --report REPORT.md
uv run pytest
```

## 5. Results and evidence (SYNTHETIC)

Report: `docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md`. Three standard datasets (seeds 1–3), 56-day horizon.

| Group | Observed | Predicted | Brier MC | Brier deterministic |
|---|---|---|---|---|
| All supply has an ETA (396 pairs) | 31.3% | 32.2% | **0.0298** | 0.0429 |
| Some supply UNKNOWN: conservative | 32.5% | 57.1% | 0.2258 | 0.2410 |
| Same pairs: optimistic | 32.5% | 30.2% | 0.0545 | n/a |

**T5 rerun (generator 0.2.0, SYNTHETIC):** On the 396 ETA-covered plant/material/stress pairs, Monte Carlo Brier score is 0.0330 vs 0.0404 for the deterministic P50 plan; observed shortage rate 30.8%. The table above preserves the original 0.1.0 comparison. The current full report and exact run commands are in `docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md`; the original report is `docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC_V010.md`. The generated enterprise labels remain SYNTHETIC.

Scale: `enterprise`, 281 pairs × 10,000 simulations in 8.0 s, 619 MB peak RSS.

## 6. Limitations and open items

- Supply lines are sampled independently, so joint delays are understated.
- Pending inspection quantity is assumed fully accepted.
- There are no transfers or substitutes.
- Demand uncertainty is not evaluated.

## 7. Handover notes

- **Consumers** (P8, UI) read `ShortageForecast` records, never module internals.
- **Bug pattern to avoid.** A stale loop variable once mis-attributed supply to the wrong material; `test_states_non_negative_and_consistent` guards against it. Keep it.

## 8. Commits

`265461d` (P6), `c25e169` (optimistic bound), `2356dbf` (shared contract).

T5 validation report refresh: CA-021.
