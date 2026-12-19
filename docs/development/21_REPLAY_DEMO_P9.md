# 21: Versioned offline shipment replay (P9-WP1)

## 1. Status and scope

- **CA-041 (2026-12-18):** artifact 1.0.0, a narrow eight-frame retrospective timeline for one completed shipment line. Superseded by 2.0.0 (still in Git history at `CODING_AGENT_LOG.md` CA-041's commit).
- **CA-050 (2026-12-19):** artifact 2.0.0 extends the replay with coherent, precomputed ETA P50/P80/P90, shortage, recommendation and compliance panels beside the eight-frame timeline. Source: `docs/planning/DEVELOPMENT_PLAN.md` P9-WP1, the Owner's 2026-12-18 offline authorization, `HANDOFF.md` §5 task card.

Evidence class: **SYNTHETIC** throughout. No live LLM, provider or database is used at build or serve time. This is a demo artifact, not an evaluation of real-world accuracy.

## 2. What was built

| File | Role |
|---|---|
| `apps/backend/src/msa_backend/replay.py` | Serving side: pinned artifact SHA-256, `validate_replay` cross-panel checks, `load_replay`. Imports only `domain_contracts` (a test enforces this). |
| `apps/backend/src/msa_backend/replay_build.py` | Offline builder and CLI (`build`, `verify`); calls the public APIs of `eta_prediction`, `shortage_risk`, `action_recommendation`. |
| `apps/backend/src/msa_backend/replay_artifact.json` | Committed artifact 2.0.0 (~90 KB). |
| `apps/backend/replay/decision_source.toml` | Generator config for the decision-point source (same world, different `as_of`). |
| `apps/backend/src/msa_backend/routers/replay.py` | `GET /demo/replay`, `/demo/replay/{step}`, `/demo/replay/view/page`; integrity failure → 503 `replay_unavailable`. |
| `apps/backend/tests/test_replay.py` | 24 tests: kill switch, panel coherence, censoring, tamper cases, byte-identical rebuild. |

Dependency change: `msa-eta-prediction` added to the backend runtime dependencies (used only by the builder), `msa-synthetic-data` to the backend dev group (tests regenerate sources). `apps/backend/uv.lock` was updated offline. No shared contract changed.

Artifact layout (top level): `entity` (shipment, shipment line, PO line, receipt line, plant, material, supplier, mode), `seed`, `sources` (both manifests: per-file SHA-256, config SHA-256, `as_of`, generator version, plus `same_world_truth_sha256`), `versions` (domain-contract schema; ETA / shortage / recommendation module, model and config versions, seeds and simulation counts), `decision_point` (ETA, `ShortageForecast`, `ActionRecommendation` records and a portfolio summary), `compliance`, `outcome` (generator truth) and `frames[8]`. Each frame holds the ETA records forecast *at that frame time*, the IDs of the decision panels once they exist, and the compliance state visible at that time.

## 3. Methods and design decisions

1. **Replayed line: `S-PO-P01-AF-0007-1-L1`** (P01 × MAT-AF-001, ocean, SUP-AF-002). It is an in-transit line whose pair the generator truth marks as a shortage (first shortage 2026-03-09). That lets the replay show cause and effect: ETA → shortage → advice. Artifact 1.0.0's line had completed before any risk existed, so it could not carry meaningful shortage or advice panels.
2. **ETA at every frame, no look-ahead.** For each frame time *t*, `eta_prediction.build_snapshot(timeline_source, t)` censors the world at *t* and the default `McConfig` (seed 20261215, 2000 simulations, empirical estimator) predicts. Physical Arrival and Available-to-Use are separate records. After the physical arrival only Available-to-Use is forecast; after release neither is, and the frame is marked resolved.
3. **Decision point = frame 3 (EXPORT_CUSTOMS complete, 2026-03-01T17:41Z).** The shortage module reads observed inventory, receipts and releases as of its dataset's `as_of` and has no internal censoring for earlier cutoffs. Feeding it the 2026-04-27 timeline source at an earlier time would leak future receipts. The builder therefore uses a second output of the existing generator: same preset, seed and config, only `as_of` moved to the decision frame. It refuses to build unless the configs match except `as_of` and every `truth/` file hash is identical, so the decision source is provably the same synthetic world.
4. **One evidence chain.** The decision-frame ETA records (all open items at *t*) are the exact predictions given to `shortage_risk.simulate`. The builder checks that the replayed line is IN_TRANSIT supply and that its Available-to-Use prediction is `usable` and identical to the frame-3 record. The resulting forecasts go to `action_recommendation.generate`. Recommendations for the pair cite the forecast ID, and those targeting the line cite the frame-3 ETA ID. Commercial actions stay `PENDING_APPROVAL` with human approval required. Nothing is decided or executed.
5. **Compliance = incoming-quality gate.** At each frame the panel shows the specification version in force (by effective interval), whether the receipt exists and which IQC inspections and QA release are visible at that time. The generator's SPEC/COA documents are a separate dataset that is not linked to this lot. The artifact says so (`document_check: NOT_LINKED`) instead of inventing a link. The IQC result is an observed generator record, not a rule-engine verdict.
6. **Fail closed.** Building verifies every source file against its manifest and refuses unlisted files, non-SYNTHETIC or non-generator sources, mismatched worlds and a decision `as_of` that is not the decision frame. It also refuses any shortage or recommendation input problems. Serving checks the artifact bytes against the pinned `ARTIFACT_SHA256`, then re-validates every embedded record with the shared contracts and checks the cross-panel invariants. Any failure returns 503. The pin stops an edit to the JSON alone, but it is not authentication: anyone who can change code can re-pin it.
7. **Separation.** Serving imports no computation module, so the demo stays a file read. The builder is the only place module code runs.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run msa-synthetic generate --preset small --seed 20261218 --out ../../data/synthetic/replay_source_20261218
uv run msa-synthetic generate --config ../../apps/backend/replay/decision_source.toml --out ../../data/synthetic/replay_decision_20260301T1741
cd ../../apps/backend
uv run python -m msa_backend.replay_build build \
  --timeline-source ../../data/synthetic/replay_source_20261218 \
  --decision-source ../../data/synthetic/replay_decision_20260301T1741 \
  --out /tmp/replay_artifact.json          # prints the SHA-256 to pin
cmp /tmp/replay_artifact.json src/msa_backend/replay_artifact.json
uv run python -m msa_backend.replay_build verify
uv run pytest -q tests/test_replay.py
```

The generator refuses an existing output directory; use fresh git-ignored paths. A deliberate rebuild must replace the artifact *and* update `ARTIFACT_SHA256` in `replay.py` in the same change. Open `/demo/replay/view/page` with the backend running.

## 5. Results and evidence

See `docs/validation/REPLAY_V2_COHERENCE_P9.md` for the exact artifact contents, hashes and retrospective comparison. In brief, at the decision point the shortage forecast for P01 × MAT-AF-001 is CRITICAL (P = 0.9905, first-shortage P50 2026-03-09). There are 15 recommendations for the pair, two of them on the replayed line. The actual Available-to-Use time is inside P80 for frames 2–7 and outside P90 for frame 1. One line is not calibration evidence.

Tests: `tests/test_replay.py` 24 passed; backend suite and `scripts/check_all.sh` results are in `CODING_AGENT_LOG.md` CA-050. The rebuild from freshly regenerated sources is byte-identical to the committed artifact.

## 6. Limitations and open items

- One shipment line and one decision point; shortage and advice panels exist only from the decision point on (the shortage module cannot censor earlier without a module change).
- No SPEC/COA documentary compliance for the lot. Linking lot COAs belongs to the later v2 parser/COA benchmark (`HANDOFF.md` §5).
- The viewer is a minimal text page, not the product dashboard; there is no event-intelligence panel because P7 live sources are gated (C11).
- Thresholds (risk bands, rule config) are the modules' illustrative placeholders.
- The SHA-256 pin is an integrity check, not a signature.

## 7. Handover notes

- Keep `replay.py` free of computation-module imports; the test `test_serving_module_does_not_import_computation_modules` enforces it.
- Changing a module's defaults, the generator or the domain contracts will break the byte-identical rebuild test. That is intended: rebuild, re-pin, and record the reason.
- Choosing another line or decision frame needs a matching `decision_source.toml` (its `as_of` must equal the decision frame time) and new constants in `replay_build.py`.
- Do not commit the generated sources; both live under git-ignored `data/synthetic/`.

## 8. Commits

CA-041: see `CODING_AGENT_LOG.md`. CA-050: see `CODING_AGENT_LOG.md` CA-050 (`dev/foundation`).
