# modules/eta_prediction (`msa-eta-prediction`)

The ETA Prediction module: PROJECT_SCOPE.md §6, P5-WP5/6/7 of `docs/planning/DEVELOPMENT_PLAN.md`. It holds deterministic and statistical logic only. It never fetches provider data and never calls an LLM.

| Part | What it does |
|---|---|
| `history.py` | **Input boundary.** Builds a `Snapshot` of everything knowable at `as_of`: completed stage durations, **right-censored** in-progress stages (kept), receipt → release durations, and open items (PO-line unshipped quantity, plus shipment lines not yet fully available). |
| `estimators.py` | `empirical` is the **baseline**: a bootstrap of complete observations (§6.5). `kaplan_meier` is the **candidate**: a survival estimate that uses censored data. Both sample conditional on elapsed time. |
| `model.py` | Hierarchical borrowing per stage (§6.3): `SUPPLIER_ROUTE` → `ROUTE_MODE` → `SIMILAR_ROUTE` → optional labelled prior (`PROXY_OR_SYNTHETIC`). The level used is recorded. With no defensible basis the result is `UNKNOWN` and carries no number. |
| `montecarlo.py` | Samples the remaining stages independently, with no invented correlation. Completed stages are never resampled. Output is separate **Physical Arrival** and **Available-to-Use** `EtaPrediction` records: P50 / P80 / P90, a 21-point quantile grid, P(by required date), seed, simulation count, and model / config / input versions. |
| `evaluation.py` | Rolling-origin chronological evaluation, an unseen-supplier holdout, metrics from §6.6, and a Markdown report. |

## Results on synthetic data (not real-world accuracy)

The full report is `docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md`. It used the `standard` preset (seed 20261215), 4 cutoffs 30 days apart and 2,000 simulations.

| Target | Estimator | n | UNKNOWN | MAE P50 (d) | P80 coverage | P50–P90 width (d) | Naive MAE (required date) |
|---|---|---|---|---|---|---|---|
| Available-to-Use | empirical (baseline) | 1,507 | 2.5% | 3.50 | 86.0% | 8.08 | 11.89 |
| Available-to-Use | kaplan_meier | 1,507 | 0.3% | 3.57 | 85.5% | 7.93 | 11.89 |
| Physical Arrival | empirical (baseline) | 1,365 | 2.6% | 3.37 | 86.5% | 7.99 | 9.35 |
| Physical Arrival | kaplan_meier | 1,365 | 0.3% | 3.43 | 86.4% | 7.85 | 9.35 |

**Decision:** the default stays `empirical`, because Kaplan-Meier does not improve MAE. Its advantage is coverage: fewer `UNKNOWN` results for overdue stages. That is recorded as a reason to revisit on real data, not as evidence for adopting it.

**Diagnostics:**
- AIR shipments are under-covered: AU P80 coverage is about 65% with only 22 samples.
- Unseen suppliers never use `SUPPLIER_ROUTE`.
- Neither estimator models the generator's shared drivers (holiday closures, port disruptions).

## Measured performance

`enterprise` dataset (273,644 records): `msa-eta predict` covers 2,032 open items and writes 3,923 predictions in 3.2 s. The evaluation run on the `standard` preset (7,132 scored predictions) takes 4.1 s.

## Commands

```bash
cd modules/eta_prediction
uv sync
uv run msa-eta predict  --dataset ../../data/synthetic/standard --out ../../data/processed/eta.jsonl
uv run msa-eta evaluate --dataset ../../data/synthetic/standard \
    --report ../../docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md
uv run pytest && uv run ruff check . && uv run mypy src tests
```

## Boundaries and limitations

- **Input adapter:** `history.py` reads the synthetic generator's documented output. Once `packages/logistics-contracts` is authorized (P5-WP1, gated), a production adapter will build the same `Snapshot` from logistics events. The estimator, Monte Carlo and evaluation code stay unchanged.
- The planned lane for unshipped quantity is the supplier's most frequent past lane. This is an assumption.
- Full-quantity targets: a later split remainder makes the true target later than one simulated chain would suggest.
- No ML yet; any ML must beat this baseline on the same harness (§6.2).
- No Critical / Target / Stretch thresholds are derived from synthetic results (§6.6).
