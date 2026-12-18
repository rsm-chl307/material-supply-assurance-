# 21: Versioned offline shipment replay (P9-WP1)

## 1. Status and scope

CA-041 implements the Owner-authorized P9-WP1 offline replay. It uses generated SYNTHETIC records and has no live LLM or database dependency. The first slice replays one completed shipment line's retrospective lifecycle, not a live forecast dashboard.

## 2. What was built

- `apps/backend/src/msa_backend/replay.py`: deterministic artifact builder and version check.
- `replay_artifact.json`: committed, precomputed eight-frame shipment timeline, generator version, seed, config hash and source manifest hash.
- `routers/replay.py`: JSON artifact/frame endpoints and a simple browser viewer at `/demo/replay/view/page`.
- `tests/test_replay.py`: verifies replay remains available when the LLM kill switch blocks the live probe.

## 3. Methods and design decisions

The artifact was built from `msa-synthetic-data` version 0.2.0, preset `small`, seed `20261218`. The local generator output remains under git-ignored `data/synthetic/replay_source_20261218`; only the narrow replay artifact is committed. Stage completion, Physical Arrival and Available-to-Use are explicit separate frames. All timestamps are synthetic retrospective outcomes; the viewer makes no ETA accuracy claim. Routes never call the gateway, provider or database.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run msa-synthetic generate --preset small --seed 20261218 --out ../../data/synthetic/replay_source_20261218
cd ../../apps/backend
uv run python -c 'from pathlib import Path; from msa_backend.replay import write_replay, ARTIFACT_PATH; write_replay(Path("../../data/synthetic/replay_source_20261218"), ARTIFACT_PATH)'
uv run pytest -q tests/test_replay.py
uv run pytest -q
```

Open `/demo/replay/view/page` with the backend running. The source generation command refuses an existing output directory; use a fresh ignored directory for a rebuild and compare the resulting artifact bytes before replacing the committed file.

## 5. Results and evidence

Evidence class: **SYNTHETIC**. One focused replay test passed; backend suite: 94 passed, 13 optional local-DB skips, 0 failed. Ruff, format and mypy passed. The artifact contains the generator seed/config and SHA-256 of its source manifest. No paid API or cloud resource was used.

## 6. Limitations and open items

The viewer is a narrow shipment timeline, not the complete five-capability demo. It does not show probabilistic ETA, compliance, risk or recommendation panels. Those require additional precomputed artifacts and product design. The artifact is not real operational evidence.

## 7. Handover notes

Preserve the source seed, generator version and hashes when extending the demo. Keep the replay route independent of invite admission and LLM availability. Do not commit the generated source dataset.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-041.
