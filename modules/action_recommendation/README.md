# modules/action_recommendation (`msa-action-recommendation`)

Action Recommendation: PROJECT_SCOPE.md §9, P8-WP1 of `docs/planning/DEVELOPMENT_PLAN.md`. It turns shortage-risk and ETA outputs plus observed records into **advisory** `ActionRecommendation` records. The logic is deterministic rules only.

**It never executes anything.** It does not create or change POs, does not contact suppliers and does not change suppliers. It contains no optimization solver and makes no autonomous status change. Commercial actions (`COMMERCIAL_ACTIONS`: `EXPEDITE`, `ASSESS_ALTERNATE_SOURCE`) are always emitted as `PENDING_APPROVAL` with `requires_human_approval=True`; nothing is ever emitted as `APPROVED`. Non-commercial actions are emitted as `DRAFT`.

| Part | What it does |
|---|---|
| `inputs.py` | **Input boundary.** Reads observed records (dataset dir), `ShortageForecast` JSONL and `EtaPrediction` JSONL, all validated through `packages/domain-contracts`. It imports no internals from other modules. |
| `supply.py` | Splits open supply per plant × material into `ON_ORDER` (PO line), `IN_TRANSIT` (shipment line) and `IN_QUALITY` (receipt line not released, per the authoritative inspection). Also holds the ETA lookup (usable = `AVAILABLE`, `predicted_at == as_of`) and the observed order-to-first-release lead times per supplier × material. Missing references, unit mismatches and duplicates are **reported, never repaired**. |
| `rules.py` | The rules, `RuleConfig` (illustrative placeholder thresholds), ranking, deterministic ids. |
| `evaluation.py` | Diagnostic evaluation on SYNTHETIC ground truth, with a Markdown report. |
| `cli.py` | `msa-recommend generate` / `msa-recommend evaluate`. |

## Rules (version 1.0.0)

"At-risk pair" means the forecast's conservative `risk_band` is at or above `min_band` (default `MEDIUM`). LOW pairs get no recommendation. "First shortage" is `first_shortage_p50`.

| rule_id | Action | Trigger | Commercial |
|---|---|---|---|
| `AR-FOLLOW-UP-UNKNOWN-ETA` | SUPPLIER_FOLLOW_UP | At-risk pair; an ON_ORDER / IN_TRANSIT item whose Available-to-Use ETA is missing, UNKNOWN or stale | no |
| `AR-FOLLOW-UP-LATE-ETA` | SUPPLIER_FOLLOW_UP | At-risk pair; an ON_ORDER / IN_TRANSIT item whose AU P50 is after the first shortage + `late_tolerance_days` | no |
| `AR-FOLLOW-UP-PROBABILITY-GAP` | SUPPLIER_FOLLOW_UP (pair level) | At-risk pair; conservative − optimistic probability ≥ `probability_gap_threshold`, and no item-level follow-up was generated | no |
| `AR-RECEIVING-PRIORITY` | CHANGE_RECEIVING_PRIORITY | At-risk pair; an IN_TRANSIT item whose Physical Arrival P50 is on or before the first shortage | no |
| `AR-IQC-PRIORITY` | CHANGE_IQC_PRIORITY | At-risk pair; received quantity that is not released (IQC pending or QA hold) | no |
| `AR-EXPEDITE-LATE-SUPPLY` | EXPEDITE | Band ≥ `commercial_min_band` (default `HIGH`); same late-item condition as `AR-FOLLOW-UP-LATE-ETA` | **yes** |
| `AR-ASSESS-ALTERNATE-SOURCE` | ASSESS_ALTERNATE_SOURCE | Band ≥ `commercial_min_band`, optimistic band ≥ `alternate_min_optimistic_band` (default `MEDIUM`), and another **approved** `SupplierMaterial` exists. One recommendation per alternate supplier. Excluded suppliers: those with flagged (late / unknown) supply, or, if nothing is flagged, all suppliers with open supply | **yes** |

**Shared conventions**
- Every record carries `target`, `evidence_ids`, `priority`, `rule_id`, `rule_version`, `created_at` and provenance.
  - `evidence_ids`: the forecast id first, then the ETA prediction ids, then the input record ids used.
  - `created_at` is the forecast's `as_of`.
  - Provenance: the forecast's `data_origin` is passed through, and `source_reference = forecast:<id>`.
- The rationale cites the numbers used:
  - probabilities (conservative and optimistic) and bands;
  - first-shortage P10 / P50 and the expected maximum shortfall;
  - unknown supply;
  - P50 / P80 / P90 dates, days late, and quantities.
- **Cost:** there is no cost data. Commercial rationales say "cost unknown"; no cost is ever estimated.
- **Lead times:** only values derivable from inputs are quoted.
  - ETA quantiles.
  - For alternates, the observed historical order-to-first-QA-release median, labelled "history, not a quotation".
- `recommendation_id` = `REC-` + SHA-256 of (rule id, rule version, target, evidence ids, as_of). The same inputs give byte-identical output, independent of input record order.
- **Priority:** 1 = most urgent, ranked over all recommendations. The sort order is:
  1. first-shortage date;
  2. band (higher first);
  3. quantity covering the expected max shortfall (larger first);
  4. rule order;
  5. target.
- Quantities are never converted between units. An item whose unit differs from the forecast unit is skipped and reported.
- Forecasts whose `as_of` or `data_origin` differs from the dataset are skipped and reported.

## Commands

```bash
cd modules/action_recommendation
uv sync
uv run msa-recommend generate --dataset ../../data/synthetic/standard \
    --forecasts ../../data/processed/shortage.jsonl --predictions ../../data/processed/eta.jsonl \
    --out ../../data/processed/recommendations.jsonl \
    [--min-band MEDIUM] [--commercial-min-band HIGH] [--alternate-min-optimistic-band MEDIUM] \
    [--gap-threshold 0.2] [--late-tolerance-days 0] [--overwrite] [--allow-problems]
uv run msa-recommend evaluate --dataset ... --forecasts ... --predictions ... \
    --report REPORT.md [--json METRICS.json]
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && uv run pytest
```

**Exit codes**
- `generate` and `evaluate` exit 3 when input problems are found, unless `--allow-problems` is given.
- `generate` refuses to overwrite an existing output without `--overwrite` (exit 1).
- `evaluate` exits 1 if any commercial action is not approval-gated or any evidence id does not resolve.

## Evaluation (SYNTHETIC only)

`evaluate` reports these metrics:
- **Recall:** pairs with a *realised* shortage after `as_of` within the horizon that received any recommendation. Truth = starting available stock + actual Available-to-Use quantities from `truth/receipt_line_outcomes.jsonl` − demand plan.
- **Comparators:**
  - recall of the band filter alone;
  - the base rate, i.e. the precision of recommending every pair.
- **Volume:** recommendations per pair, counts by action type and rule, share commercial.
- **Governance and traceability checks.**

The generator's `shortage_labels` are not used, because they hold only the first shortage over the whole generated horizon. These results check rule behaviour on generated data. They are **not** evidence of real-world usefulness.

## Limitations

- **Thresholds and bands** are illustrative placeholders, not calibrated policy.
- **No cost or quotation data.** Expedite feasibility, achievable lead-time reduction and alternate-supplier capacity are unknown and are stated as such.
- **Pair-level recall only.** It does not show that an action would have prevented the shortage. Usefulness as decision support (§9) needs review by real users.
- **Item-level output can be voluminous** for heavily stressed pairs (about 10 recommendations per recommended pair on a stressed synthetic dataset). Grouping and summarisation for users is left to the UI and agent layer (P8-WP3).
- **The ETA lookup treats any prediction not made at `as_of` as stale.**
- **Approval workflow is out of scope here.** Persistence, permissions and the approval workflow belong to P8-WP2.
