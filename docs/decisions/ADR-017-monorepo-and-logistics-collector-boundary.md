# ADR-017 — Monorepo with Modular Services; Logistics Collector as an Independent Service

- **Date:** 2026-12-15
- **Status:** CONFIRMED (Owner instruction, 2026-12-15)
- **Decision ID in register:** ADR-017 in [`DECISION_LOG.md` §E](../../DECISION_LOG.md)
- **Affects:** A1 (repository structure — previously PROVISIONAL), B1 (collector repository question), ADR-015 (separate AIS collector repo — already superseded pending B1)
- **Does not change:** any other A1–A9 / B1–B6 decision; B1's data-source evidence gates; all authorization gates in AGENTS.md §7–§8.

## Context

- A1 recorded a hybrid direction: a main product repository plus a separate logistics collector repository, with the collector structure PROVISIONAL and gated on B1 evidence.
- B1 research (2026-12-15) found that AIS is not required for the ETA objective, that the free AIS stream used originally (AISstream.io) shuts down on 2026-12-31, and that the first useful external sources are Taiwan port open data (TIPC XML, MPB dataset 99641) — see [LOGISTICS_DATA_FEASIBILITY.md](../research/logistics/LOGISTICS_DATA_FEASIBILITY.md) and [TECHNICAL_FEASIBILITY_REPORT.md §2](../validation/TECHNICAL_FEASIBILITY_REPORT.md).
- The separate `ais-collector` repository contains no collector code; it was used only for AIS / logistics / ETA feasibility research (Owner statement, 2026-12-15).

## Decision

1. `material-supply-assurance` is the single product repository, organised as a **Monorepo with Modular Services**:
   - `apps/` — user-facing applications (backend API, frontend).
   - `services/` — independently deployable services; first: `services/logistics-collector/`.
   - `packages/` — shared contracts/libraries; first: `packages/logistics-contracts/`.
   - `modules/` — product business capabilities (Spec Compliance, ETA Prediction, Event Intelligence, Shortage Risk, Action Recommendation).
   - `data/`, `docs/` — local data workspace (not committed) and documentation.
2. All future logistics data collection is developed in `services/logistics-collector/` in this repository. **The separate `ais-collector` repository is no longer maintained** for product development; no code is migrated because none exists.
3. The collector keeps an **independent service boundary**: own dependencies, tests, container image and deployment; not run inside the backend process.
4. Cross-module logistics data shapes are defined in **shared contracts** (`packages/logistics-contracts`).
5. **AIS is an optional provider**, not a dependency. Planned phase-1 providers are Taiwan port XML and MPB 99641 monthly data; carrier/container-tracking and AIS providers are optional future additions.
6. No monorepo build tool (Nx, Turborepo, Bazel, etc.) is introduced; no root-level unified `requirements.txt`.

## Rationale

| Question | Reason |
|---|---|
| Why a monorepo? | Single owner; contracts, services and modules evolve together; one place for decisions, validation evidence and CI; atomic changes across producer and consumer of a contract. |
| Why keep the collector as a separate service boundary? | Different runtime profile (scheduled polling, retries, raw payload handling) from request-serving APIs; must scale to zero and be scheduled independently (A2, B5 Q3); failures in collection must not take down the product API; separate credentials/DB role limits blast radius. |
| Why shared logistics contracts? | Prevents each producer/consumer inventing its own event format; makes provenance (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`) and `PLN`/`EST`/`ACT` time semantics consistent; enables contract tests across collector and ETA module. |
| Why is AIS only optional? | B1 owner policy forbids assuming AIS; AIS gives vessel-level data only (**Vessel ≠ Shipment**); it does not cover customs, inland, receipt, IQC/QA stages that drive Available-to-Use ETA; free source ends 2026-12-31; paid sources carry cost and licence restrictions. |
| Why stop maintaining `ais-collector`? | It holds no code; its premise (AIS-centric collection) is not supported by evidence; a second repository would duplicate contracts, CI and documentation for a single owner. |

## Rejected options

- **Keep a separate `ais-collector` / `logistics-data-collector` repository** — duplicate contracts and CI, no code to justify it.
- **Single Python process for everything** — couples collector scheduling and failures to the product API; contradicts independent deployment.
- **Adopt a monorepo tool now** — no build graph complexity yet; adds maintenance without concrete need (AGENTS.md §5 replaceability rule).

## Consequences

- Each app/service/package must remain independently buildable and testable; CI (when added) should run per-component jobs.
- The collector and backend may share the PostgreSQL instance, but with separate roles and schema ownership; the exact schema is **not** decided here.
- Any implementation of providers, schemas, migrations, scheduling or deployment still needs separate Owner authorization.
- Open follow-ups: what happens to the existing `ais-collector` repository on GitHub (archive vs delete — not decided here; this ADR does not delete it); where the missing research files `FINDINGS.md` and `AIS_SOURCE_RESEARCH.md` from that work should live; Python tooling choice per service.

## Validation status

Structure created 2026-12-15 (directories, READMEs, placeholders only). No code, so no build/test evidence yet.
