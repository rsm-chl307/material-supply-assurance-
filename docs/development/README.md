# Development documentation

Stage-by-stage record of **what was built and how**, written so that a new agent or developer can understand the current state and continue the work (AGENTS.md §10.2, ADR-022).

## How to read this

1. **Requirements and decisions.** Root registers: `PROJECT_SCOPE.md` (requirements), `DECISION_LOG.md` (decisions) and `OPEN_QUESTIONS.md` (open items and validation). These are authoritative.
2. **Plan.** `docs/planning/DEVELOPMENT_PLAN.md`: phases P0–P9, work packages, scope guards and the progress log.
3. **Stages.** The documents below: what each stage delivered, the methods used and why, how to verify, limitations and handover notes.
4. **Detail.** Component READMEs hold the commands and API detail. Evaluation numbers are in `docs/validation/`.
5. **Agent log.** `CODING_AGENT_LOG.md` is the per-task execution log (Chinese template).

## Stage documents

| # | Document | Plan phases | Status (2026-12-16) |
|---|---|---|---|
| 00 | [Foundation: audit, research, monorepo, contracts, LLM guard, CI](00_FOUNDATION_P0_P1.md) | Stage 0/1, P0, P1 | Done |
| 01 | [Synthetic data generator](01_SYNTHETIC_DATA_P2.md) | P2 | Done |
| 02 | [ETA prediction: baselines, Monte Carlo, evaluation](02_ETA_PREDICTION_P5.md) | P5-WP5..7 | Done (synthetic). P5-WP1..4 blocked (gated). |
| 03 | [Shortage risk](03_SHORTAGE_RISK_P6.md) | P6 | Done (synthetic) |
| 04 | [Spec compliance: contracts, rule engine, approval workflow](04_SPEC_COMPLIANCE_P3_P4.md) | P3-WP1/5, P4-WP1 (+ prep for P3-WP2) | Parts A, B1–B3 done (parsing, synthetic documents, end-to-end benchmark: 0 false PASS) |
| 05 | [Action recommendation (rule-based, advisory)](05_ACTION_RECOMMENDATION_P8.md) | P8-WP1 | Done (synthetic) |
| 06 | [Backend skeleton (FastAPI)](06_BACKEND_SKELETON_P9.md) | ADR-023, P9 prep | Skeleton + persistence foundation (roles, schemas, audit, retrieval tables) done |
| 07 | [Public logistics data: MPB 99641 reader and profile](07_PUBLIC_LOGISTICS_DATA_P5.md) | P5-WP2 (part), ADR-024/025 | Done (REAL_OBSERVED, vessel level); T2b calibration done |
| 08 | [Retrieval baseline: BM25, BGE-M3, hybrid](08_RETRIEVAL_BASELINE_P3.md) | P3-WP3, ADR-024/025/026 | Done (SYNTHETIC) |

## Current state at a glance

| Component | Path | Purpose |
|---|---|---|
| Domain contracts (0.4.0) | `packages/domain-contracts` | Pydantic v2 records with provenance; JSON Schemas |
| LLM gateway | `packages/llm-gateway` | Offline spend guard / kill switch (no provider SDK yet) |
| Synthetic data | `packages/synthetic-data` | Supply-chain world plus ground truth |
| ETA prediction | `modules/eta_prediction` | Physical Arrival / Available-to-Use P50/P80/P90 |
| Shortage risk | `modules/shortage_risk` | Plant × Material × Date shortage probability |
| Spec compliance | `modules/spec_compliance` | Units, value parsing, rule engine, approval workflow, PDF/XLSX parsing |
| Logistics collector | `services/logistics-collector` | MPB 99641 reader + profile (no collection yet) |
| Backend | `apps/backend` | FastAPI skeleton: health / ready / version, kill-switch guard |
| Action recommendation | `modules/action_recommendation` | Advisory, traceable recommendations (commercial actions gated) |

Verify everything with `scripts/check_all.sh`, which mirrors CI: offline, with the LLM kill switch on.

## Blocked / gated (needs Owner authorization)

- `packages/logistics-contracts` final schema and continuous collection. MPB 99641 history has already been downloaded and profiled; TWPort XML collection remains gated.
- V7, V8 and V9 paid API tests.
- Cloud deployment and infrastructure tests V1–V6.

The BGE-M3 local model, PostgreSQL 17 with pgvector, FastAPI backend skeleton, and ADR-023 D4–D6 decisions are already authorized or completed. See `HANDOFF.md` §§4–5 for the current gates and task cards.

## Conventions every stage follows

- **Evidence labels:** every dataset and result is labelled `REAL_OBSERVED`, `PUBLIC_PROXY` or `SYNTHETIC`. Synthetic results are never presented as real-world performance.
- **Deterministic-first:** numbers, compliance and risk are computed in deterministic code. An LLM only proposes; it never decides.
- **Packaging:** one `uv` project per component. Components exchange data only through `packages/` contracts.
- **Reproducibility:** fixed seeds, order-independent randomness, and versioned config and input.
- **Fail-closed validation:** problems are reported, never silently fixed.
- **Reporting:** terminal reports in Traditional Chinese; repository documents in English.
