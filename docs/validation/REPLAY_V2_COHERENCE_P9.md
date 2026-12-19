# Replay artifact 2.0.0 — coherence and reproducibility record (P9-WP1, CA-050)

**Dataset type:** SYNTHETIC (assumption-based generator output). **Purpose:** show that the precomputed demo panels are consistent, traceable, censored and reproducible. **Not** an accuracy evaluation: one shipment line cannot measure calibration. For the module-level evaluations see `ETA_BASELINE_EVALUATION_SYNTHETIC.md`, `SHORTAGE_RISK_EVALUATION_SYNTHETIC.md` and stage 05.

## 1. Run configuration

| Item | Value |
|---|---|
| Artifact | `apps/backend/src/msa_backend/replay_artifact.json`, version 2.0.0, SHA-256 `010abd01de9aa1a6cbacec276e388a27007f762da4f572c3440bd3e84fd23a86` (pinned in `replay.py`; CA-051 rebuild for domain contracts 0.5.0, see §1a) |
| Generator | `msa-synthetic-data` 0.2.0, preset `small`, seed 20261218, domain contracts 0.5.0 (0.4.0 at CA-050) |
| Timeline source | `as_of` 2026-04-27T08:00Z; config SHA-256 `9d8fe06d…f88741`; manifest SHA-256 `d40fb6a1…ea240509` (CA-050: `93fda814…2be9f54`) |
| Decision source | `as_of` 2026-03-01T17:41Z (`apps/backend/replay/decision_source.toml`); config SHA-256 `b41d3a85…0549291`; manifest SHA-256 `435fbc11…6e2fe7c2` (CA-050: `362e3fc1…7829592`) |
| Same world | configs equal except `as_of`; all six `truth/` file hashes identical (recorded in `sources.same_world_truth_sha256`) |
| ETA | `eta-stage-mc-empirical-0.1.0`, config `4a70c1389cda`, seed 20261215, 2000 simulations; one snapshot per frame time |
| Shortage | `shortage-mc-0.1.0`, config `58d579a96f87`, seed 20261215, 2000 simulations, 56-day horizon |
| Recommendation | `msa-action-recommendation` 0.1.0, rule config `315652f9d9fe` (module defaults) |
| Entity | `S-PO-P01-AF-0007-1-L1` / PO line `PO-P01-AF-0007-L1` / receipt line `GR-S-PO-P01-AF-0007-1-1-L1`; P01 × MAT-AF-001; SUP-AF-002; OCEAN |


### 1a. CA-051 rebuild (2026-12-19)

The additive domain-contracts 0.5.0 change (three new `MeasureUnit` members) changes the `schema_version` field every regenerated record carries, so source file hashes and the artifact bytes change. The rebuilt artifact was compared field by field with the CA-050 artifact: the only differences are 38 `schema_version` strings (`0.4.0` → `0.5.0`) and the hashes under `sources`. Every ETA quantile, shortage figure, recommendation and quality-gate value is unchanged, so the results below still apply.

## 2. Frames (UTC; ETA columns are P50 / P80 / P90 forecast at the frame time)

| # | Time | Event | Physical Arrival ETA | Available-to-Use ETA | ATU check: P50 error d / ≤P80 / ≤P90 | Compliance |
|---|---|---|---|---|---|---|
| 1 | 2026-02-12T22:34 | SUPPLIER_MANUFACTURING done | 02-28 00:50 / 03-02 19:00 / 03-04 15:31 | 03-02 14:19 / 03-06 13:08 / 03-09 06:14 | 11.21 / no / no | AWAITING_RECEIPT |
| 2 | 2026-02-28T03:51 | ORIGIN_INLAND done | 03-14 12:26 / 03-19 21:08 / 03-25 04:42 | 03-17 19:22 / 03-24 04:28 / 03-28 03:01 | −4.00 / yes / yes | AWAITING_RECEIPT |
| 3 ◆ | 2026-03-01T17:41 | EXPORT_CUSTOMS done (decision point) | 03-13 00:42 / 03-16 01:33 / 03-18 01:34 | 03-15 23:57 / 03-20 07:37 / 03-22 12:28 | −2.19 / yes / yes | AWAITING_RECEIPT |
| 4 | 2026-03-07T16:46 | MAIN_CARRIAGE done | 03-13 11:01 / 03-15 15:10 / 03-16 13:35 | 03-16 09:21 / 03-19 12:16 / 03-21 09:19 | −2.58 / yes / yes | AWAITING_RECEIPT |
| 5 | 2026-03-09T15:48 | IMPORT_CUSTOMS done | 03-12 18:00 / 03-14 17:25 / 03-15 09:20 | 03-15 18:34 / 03-18 12:08 / 03-21 00:20 | −1.97 / yes / yes | AWAITING_RECEIPT |
| 6 | 2026-03-11T22:22 | DESTINATION_INLAND done | resolved | 03-14 02:22 / 03-16 22:01 / 03-19 05:57 | −0.29 / yes / yes | RECEIVED_IQC_PENDING |
| 7 | 2026-03-11T22:22 | PHYSICAL_ARRIVAL | resolved | same as frame 6 | −0.29 / yes / yes | RECEIVED_IQC_PENDING |
| 8 | 2026-03-13T19:22 | AVAILABLE_TO_USE | resolved | resolved | — | QA_RELEASED (IQC PASS 2026-03-12T11:02) |

Outcome (generator truth): physical arrival 2026-03-11T22:22Z, available 2026-03-13T19:22Z, 18330 PCS accepted, 0 rejected. Specification `SPEC-MAT-AF-001` version 1 in force throughout. `document_check: NOT_LINKED`: no SPEC/COA document belongs to this lot.

**How to read:** a negative error means the material became available earlier than the P50. At frame 1 only manufacturing had finished, and the lane's history at that time gave intervals that were too short and narrow; the actual time fell beyond P90. Later frames include the real origin dwell and contain the outcome. This is one trajectory: it illustrates re-forecasting but says nothing about calibration.

## 3. Decision point (frame 3)

- **Shortage, P01 × MAT-AF-001:** P(shortage within 56 d) 0.9905, band CRITICAL (conservative); optimistic bound band MEDIUM; first-shortage P50 2026-03-09. Truth label for the pair: first shortage 2026-03-09, 14 shortage days, max shortfall 15244 PCS. Bands are the module's illustrative placeholders.
- **Recommendations for the pair:** 15 in total, 8 `SUPPLIER_FOLLOW_UP` (DRAFT) and 7 `EXPEDITE` (PENDING_APPROVAL, human approval required). Two target the replayed line, and both cite the forecast ID and the frame-3 Available-to-Use prediction ID. Portfolio at that time: 15 pairs (CRITICAL 6, HIGH 1, MEDIUM 1, LOW 7), 78 recommendations for 8 at-risk pairs.
- The frame-3 ETA records are byte-for-byte the records the shortage simulation consumed. The builder checks this, and it is re-checked at serve time.

## 4. Integrity and reproducibility checks (tests in `apps/backend/tests/test_replay.py`)

| Check | Result |
|---|---|
| Rebuild from freshly regenerated sources equals committed bytes | pass |
| Tampered source file / unlisted source file / non-SYNTHETIC manifest | build refused |
| Decision source from another seed, or at a non-decision time | build refused |
| Artifact byte change (pin mismatch) | 503 `replay_unavailable` on `/demo/replay` and `/demo/replay/{step}`; missing file → 503 |
| Re-hashed but inconsistent artifact (eight mutation cases + forecast entity) | rejected by `validate_replay` |
| LLM kill switch on (`/live-llm/probe` 503) | replay served |
| Serving module imports no computation module | pass |

## 5. Limitations

There is one line and one decision point, and SYNTHETIC parameters are assumptions. No documentary SPEC/COA compliance is included, and there is no event-intelligence panel (C11 gated). The SHA-256 pin is an integrity check, not a signature. See `docs/development/21_REPLAY_DEMO_P9.md` §6.
