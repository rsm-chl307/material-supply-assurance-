# 02: ETA prediction (P5-WP5..7)

## 1. Status and scope

| Work package | Status |
|---|---|
| P5-WP5 stage baselines | Done |
| P5-WP6 Monte Carlo ETA | Done |
| P5-WP7 evaluation harness | Done (SYNTHETIC only) |
| P5-WP1 logistics contract | Done (ADR-028, CA-025; see `10_LOGISTICS_EVENT_CONTRACT_P5.md`) |
| P5-WP2..4 collector adapters and milestone import | Pending; continuous collection remains gated |

Scope reference: PROJECT_SCOPE.md §6.

## 2. What was built

`modules/eta_prediction` (CLI `msa-eta predict | evaluate`):

| File | Role |
|---|---|
| `history.py` | Input boundary. Builds a `Snapshot` at any cutoff: complete and right-censored stage durations, receipt → release durations, and open items (PO-line unshipped quantity plus open shipment lines). |
| `estimators.py` | `empirical` (baseline: bootstrap of complete observations) and `kaplan_meier` (candidate that uses censored data). Both sample conditional on elapsed time. |
| `model.py` | Hierarchical borrowing per stage, with the level used recorded. |
| `montecarlo.py` | Samples the remaining stages and emits Physical Arrival and Available-to-Use `EtaPrediction` records. |
| `evaluation.py` | Rolling-origin and unseen-supplier evaluation, plus the Markdown report. |

Contract 0.2.0 added the 21-point `quantiles` grid and `quality_borrowing_level` to `EtaPrediction`.

## 3. Methods and design decisions

- **Two targets, always separate.** Physical Arrival and Available-to-Use (the business KPI) are predicted and evaluated separately.
- **Baseline before ML (§6.2).** The empirical bootstrap is the baseline; Kaplan-Meier is a candidate. ML may be added only if it beats the baseline on this harness.
- **Hierarchical borrowing:**
  - SUPPLIER_ROUTE → ROUTE_MODE → SIMILAR_ROUTE → a configured, labelled prior (none by default).
  - If no level has enough data (min samples 15, min conditional 5), the result is **UNKNOWN with no number**. A guess is never presented as a forecast.
- **Monte Carlo with independent stages.** Completed stages are never resampled; an in-progress stage is sampled conditional on elapsed time. Seed, simulation count, config version and input version are stored on every record, and per-item seeds make results order-independent.
- **Evaluation design:**
  - Four chronological cutoffs, 30 days apart.
  - 20% of suppliers held out entirely.
  - Metrics: MAE of P50, P80 / P90 coverage, P50–P90 width, bias, UNKNOWN share.
  - Naive comparator: the PO required date.

## 4. How to run and verify

```bash
cd modules/eta_prediction
uv run msa-eta predict  --dataset ../../data/synthetic/standard --out ../../data/processed/eta.jsonl
uv run msa-eta evaluate --dataset ../../data/synthetic/standard --report ../../docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md
uv run pytest
```

## 5. Results and evidence (SYNTHETIC)

Report: `docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md`.

| Target | Estimator | MAE P50 | P80 coverage | Naive MAE |
|---|---|---|---|---|
| Available-to-Use | empirical | 3.50 d | 86.0% | 11.89 d |
| Physical Arrival | empirical | 3.37 d | 86.5% | 9.35 d |

**T5 rerun (generator 0.2.0, SYNTHETIC):** Available-to-Use empirical MAE 3.52 d, P80 coverage 86.2%, naive MAE 11.65 d (n=1,491); Physical Arrival empirical MAE 3.35 d, P80 coverage 86.8%, naive MAE 9.19 d (n=1,365). The table above is the original 0.1.0 run for history; the current full report and exact run commands are in `docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md`, and the original report is `docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC_V010.md`. The 0.2.0 generator changes the port-disruption length assumption using PUBLIC_PROXY vessel-level data; the evaluation remains SYNTHETIC.

- **Kaplan-Meier is not adopted.** Its MAE is slightly higher, although it produces fewer UNKNOWNs (0.3% vs 2.5%).
- **Unseen suppliers** never use SUPPLIER_ROUTE.
- **Scale:** the `enterprise` preset predicts 2,032 open items in 3.2 s.

## 6. Limitations and open items

- The input adapter reads the synthetic generator's files. Once `packages/logistics-contracts` is authorized, a production adapter must build the same `Snapshot` from logistics events.
- AIR shipments are under-covered (AU P80 about 65%, n = 22).
- Shared delay drivers are not modelled.
- The planned lane for unshipped quantity is the supplier's modal lane (an assumption).
- No Critical / Target / Stretch thresholds may be derived from synthetic results.

- Public shipment-level data for a proxy benchmark was verified in CA-150: `docs/research/logistics/ETA_PUBLIC_DATA_SOURCES_CA150.md`. Not imported yet.

## 7. Handover notes

- Keep `history.py` as the only place that knows the input format.
- New estimators register in `ESTIMATORS` and must run through `msa-eta evaluate` against the baseline before adoption.
- Never fabricate shipment↔vessel links; AIS stays optional (ADR-017).

## 8. Commits

`18618b7`.

T5 validation report refresh: CA-021.
