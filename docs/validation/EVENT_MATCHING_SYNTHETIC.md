# Event-to-shipment candidate matching: synthetic evaluation

## Run configuration

- Evidence class: **SYNTHETIC / Assumption-based**; 14 hand-labelled fixture pairs, not expert-reviewed and not sampled from real operations.
- Input: `modules/event_intelligence/tests/fixtures/matching_cases.csv`; fixed event and shipment windows on 2026-12-17/18 with explicit +08:00 offsets. Blank cells use the versioned defaults in `event_intelligence.benchmark.DEFAULTS`.
- Rule: `event-match-0.1.0`; no model, training, random seed, threshold tuning or external API call. Split strategy: one fixed evaluation set, no train/test split. This set tests logic and known injected gaps only.
- Command:

```bash
cd modules/event_intelligence
uv run python -m event_intelligence.benchmark tests/fixtures/matching_cases.csv
```

## Metric definitions and result

Positive means the rule flags a possible event-to-shipment exposure. The independent synthetic label represents actual impact in the fixture narrative. Precision = TP/(TP+FP); recall = TP/(TP+FN); undefined denominators return null.

| TP | FP | FN | TN | Precision | Recall |
|---:|---:|---:|---:|---:|---:|
| 5 | 2 | 1 | 6 | 0.7143 | 0.8333 |

An always-negative baseline on these same 14 cases gives TP=0, FP=0, FN=6, TN=8, undefined precision and recall=0. The baseline is a reference for fixture behavior, not a commercial comparator.

The errors are `FP1` (berth-only closure), `FP2` (exit-only restriction) and `FN1` (true impact outside an incorrect forecast shipment window). These details are deliberately absent from matcher inputs. No code was tuned to hide them. All outputs retain `POTENTIAL` status and cannot update ETA.

## Limitations

The labels and route windows are synthetic assumptions. A 14-case fixture has no basis for population precision, recall, calibration, source availability, shipment-vessel association quality or ETA uplift. The structured proposals stand in for extraction outputs; no LLM extraction, gateway call, source licensing check or live matching was executed. Real source onboarding requires the C11 decision and separate verification of terms, ground truth and exposure windows.
