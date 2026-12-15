# 01: Synthetic data generator (P2)

## 1. Status and scope

Done. Plan P2-WP1..4; placement and quality bar from ADR-019 (near-enterprise scale, not an MVP).

Everything produced is **SYNTHETIC**. It validates pipelines, calculations and the detection of injected defects; it says nothing about real-world accuracy.

## 2. What was built

`packages/synthetic-data` (CLI `msa-synthetic`) generates the full chain as `domain-contracts` records:

`suppliers / materials / spec versions → demand → PO / PO lines → shipments / shipment lines (splits) → six-stage timeline → receipts (partial) → IQC (fail + retest) → QA release (delay) → inventory`

Outputs:
- `observed/*.jsonl`: what an operator could see at `as_of`.
- `truth/*.jsonl`: stage timings, bookings, receipt-line outcomes (Physical Arrival / Available-to-Use), scenario labels, shortage labels, disruption windows.
- `manifest.json`: seed, config hash, assumptions, counts, per-file SHA-256.

Presets: `small`, `standard` (≈39k records), `enterprise` (≈274k records in about 6 s).

## 3. Methods and design decisions

- **Order-independent randomness.** Every draw is keyed by `sha256(seed | purpose | entity id)`. Changing one scenario rate never reshuffles unrelated records, so experiments are comparable.
- **Exact scenario counts.** Ten exception types are injected via `select_ids`, with exactly `round(rate × eligible)` per type. Tests check data ↔ label in both directions.
- **Shared drivers only.** Holiday closures and port-disruption windows affect many shipments together. **No correlation coefficients are invented**, because no evidence for them exists (TFR §4.3).
- **Censoring.** The observed view is cut at `as_of`, and open items are kept (right-censored). Ground truth, including the future, lives in separate files, so models can never see labels by accident.
- **Steady state.** Warm-up POs are already in transit on day one, and opening stock equals safety stock. Without this, every plant-material pair showed a shortage at start (bug found and fixed during P2).
- **Fail-closed writing.** Reconciliation, foreign-key and future-leak checks run first. The dataset is then written atomically (staging directory, then rename). Invalid data is never written.
- **Assumptions.** Every duration parameter is a labelled triangular distribution with a rationale. All are `ASSUMPTION`, because Stage 1 found no public shipment-level data.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run msa-synthetic generate --preset standard --seed 20261215 --out ../../data/synthetic/standard
uv run pytest
```

## 5. Results and evidence

| Check | Result |
|---|---|
| Same seed | byte-identical output (test) |
| `standard` preset | 11 of 66 pairs with emergent shortages; all injected shortages materialise |
| Scale | `enterprise` 266–274k records, ≈481 MB peak RSS |

## 6. Limitations and open items

- All parameters are assumptions; holiday dates are marked VERIFY.
- There is no demand uncertainty model (flat plan).
- There is no inter-plant transfer.

## 7. Handover notes

- **Keep the generator free of business logic.** No ETA, risk or compliance code belongs in it (ADR-019).
- **Adding a scenario:**
  1. Add a rate to the config.
  2. Select targets with `select_ids`.
  3. Write a `ScenarioLabel`.
  4. Add a both-direction test.
- **Consumers re-censor.** Consumers that need earlier cutoffs re-censor using `truth/shipment_bookings.jsonl` (see `eta_prediction.history`).
- **Document generator (done, CA-009, subagent; verified).**
  - Command: `msa-synthetic documents --preset standard --seed 20261215 --out DIR`.
  - Output: SPEC / COA documents as PDF (reportlab, `invariant=1`, bundled Vera font) and XLSX (openpyxl), plus truth files per the format brief.
  - The `standard` preset has 375 documents, with exactly 12 of each of the 16 defect types.
  - Expected outcomes form an independent oracle: the generator does not import `spec_compliance`.
  - Deviations from the brief are recorded in `CODING_AGENT_LOG.md` CA-009.

## 8. Commits

`e00116d` (P2), and the bookings truth table in `18618b7`.
