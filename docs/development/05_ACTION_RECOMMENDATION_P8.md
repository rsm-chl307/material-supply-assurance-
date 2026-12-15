# 05: Action recommendation (P8-WP1)

## 1. Status and scope

| Item | Value |
|---|---|
| Status | **Done (SYNTHETIC)** |
| Plan | P8-WP1, rule-based recommendations (PROJECT_SCOPE.md §9) |
| Out of scope | Optimisation solver, autonomous actions |
| Executed by | A subagent (CA-011, AGENTS.md §8.1); verified and integrated by the main agent |

## 2. What was built

`modules/action_recommendation`, CLI `msa-recommend generate | evaluate`:
- **Input:** observed records, `ShortageForecast` and `EtaPrediction`, all through the contracts.
- **Output:** advisory `ActionRecommendation` records, using the 0.4.0 traceability fields: `target`, `priority`, `rule_id`, `rule_version`, `evidence_ids`.

| File | Role |
|---|---|
| `inputs.py` | Loads and validates inputs |
| `supply.py` | Splits open supply into ON_ORDER / IN_TRANSIT / IN_QUALITY items, looks up ETAs, computes observed lead times |
| `rules.py` | The rules, `RuleConfig` (placeholder thresholds), ranking, deterministic ids |
| `evaluation.py` | Evaluation |

## 3. Methods and design decisions

**Rules.** All seven are version 1.0.0; the module README has the full table. A pair is at risk when its conservative band is ≥ MEDIUM.

| Rule | Action | Commercial |
|---|---|---|
| `AR-FOLLOW-UP-UNKNOWN-ETA` | Supplier follow-up when supply has an unknown or stale ETA | no |
| `AR-FOLLOW-UP-LATE-ETA` | Supplier follow-up when the ETA is later than the first shortage | no |
| `AR-FOLLOW-UP-PROBABILITY-GAP` | Supplier follow-up when conservative and optimistic probabilities differ by ≥ 0.20 | no |
| `AR-RECEIVING-PRIORITY` | Prioritise receiving of in-transit supply | no |
| `AR-IQC-PRIORITY` | Prioritise IQC for received but unreleased lines | no |
| `AR-EXPEDITE-LATE-SUPPLY` | Expedite (band ≥ HIGH) | **yes** |
| `AR-ASSESS-ALTERNATE-SOURCE` | Assess alternate source: band ≥ HIGH and another approved `SupplierMaterial` exists | **yes** |

**Advisory only.**
- Non-commercial actions are emitted as DRAFT.
- Commercial actions are always `PENDING_APPROVAL` with `requires_human_approval=True`.
- Nothing is ever APPROVED by the module.

**No invented numbers.**
- Cost is stated as "cost unknown".
- The only lead times quoted are ETA quantiles and the observed order-to-release median, labelled "history, not a quotation".

**Traceability and determinism.**
- `evidence_ids`: forecast id, then prediction ids, then record ids.
- `recommendation_id` = sha256 of (rule, version, target, evidence, as_of).
- The same inputs give byte-identical output, whatever the input order.

**Module boundary.**
- `src/` imports only `domain_contracts`.
- Tests reach upstream modules only through their public CLIs.

## 4. How to run and verify

```bash
cd modules/action_recommendation && uv run pytest
uv run msa-recommend generate --dataset D --forecasts shortage.jsonl --predictions eta.jsonl --out recs.jsonl
uv run msa-recommend evaluate --dataset D --forecasts F --predictions P --report R.md
```

## 5. Results (SYNTHETIC; rule behaviour, not real-world usefulness)

| Dataset | Pairs | At-risk pairs | Recall | Precision | Recommendations | Commercial | Gating violations |
|---|---|---|---|---|---|---|---|
| `standard` | 66 | 5 | 100% (1 / 1) | 20% | 28 | 14% | 0 |
| Stressed `standard` | 66 | 54 | 100% (35 / 35) | 65% | 634 | 42% | 0 |

- Recall equals the recall of the risk-band filter alone. The rules add no recall beyond the shortage forecast; they add the *what to do*.
- Figures are as reported by the subagent; the main agent re-ran the test suite, not the evaluation.

## 6. Limitations and open items

- **Truth definition.** The generator's shortage label is the first shortage over the whole horizon, so the evaluation recomputes a post-`as_of` realised shortage. That recomputation includes supply ordered after `as_of` and ignores backlog carried into `as_of`.
- **Missing contract data.** There is no cost data, and `SupplierMaterial` has no record id, so alternate-source evidence contains only the forecast id.
- **Volume.** About 10–12 recommendations per pair under stress. Grouping is left to P8-WP3 / the UI.

## 7. Handover notes

- **P8-WP2 / P8-WP3** (LLM explanations, notifications, approval workflow) consume these records. An LLM may explain a recommendation but never change its numbers or status.
- **Lock file.** `uv.lock` is resolved against the committed `packages/synthetic-data`. Re-lock after a synthetic-data dependency change.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-011.
