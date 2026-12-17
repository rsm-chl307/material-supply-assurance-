# Material Supply Assurance Platform（原物料供應保障平台）

An inbound material assurance and decision-support product for a **Taiwan-destination** supply chain. It answers:

1. Does incoming material comply with applicable specifications?
2. Where is the shipment, and when will it physically arrive?
3. When will the material actually be **available to use** in production (the primary KPI)?

Prototype product: N-type TOPCon glass-glass bifacial PV module. Material scope: Solar Glass, Encapsulant Film (POE/EPE; EVA comparison), Aluminum Frame, TOPCon Solar Cell, Junction Box.

> **Project status (2026-12-15): foundation / validation stage.** The repository contains scope, decision and validation documents plus a directory skeleton. **No application, service or module code exists yet**, so there is nothing to build, run or test.

## Authoritative documents

| File | Content |
|---|---|
| [`PROJECT_SCOPE.md`](PROJECT_SCOPE.md) | What the product must do |
| [`DECISION_LOG.md`](DECISION_LOG.md) | Owner-approved decisions (A1–A9, B1–B6, ADR-001…017) |
| [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md) | Open questions and validation register (V1–V10, B1–B4) |
| [`AGENTS.md`](AGENTS.md) | Engineering and agent operating rules, including monorepo rules (§12) |

## Repository layout — Monorepo + Modular Services ([ADR-017](docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md))

| Path | Purpose | Current state |
|---|---|---|
| `apps/` | User-facing applications: backend API (FastAPI, planned), frontend (planned) | README only |
| `services/logistics-collector/` | Independent service that acquires external logistics data, normalizes, validates, de-duplicates and stores it with provenance | Skeleton directories + README; **no provider implemented** |
| `packages/logistics-contracts/` | Shared logistics data contracts (event schema, `PLN`/`EST`/`ACT`, provenance) | README (design direction only); **no schema defined** |
| `modules/` | Business capabilities: Spec Compliance, ETA Prediction, Event Intelligence, Shortage Risk, Action Recommendation | README only |
| `data/` | Local data workspace (`public/`, `synthetic/`, `processed/`); contents git-ignored | Placeholders |
| `docs/architecture/` | Architecture docs — see [MONOREPO_ARCHITECTURE.md](docs/architecture/MONOREPO_ARCHITECTURE.md) | — |
| `docs/decisions/` | Detailed ADRs (indexed in `DECISION_LOG.md`) | ADR-017 |
| `docs/research/logistics/` | Logistics / AIS / ETA data research | [LOGISTICS_DATA_FEASIBILITY.md](docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md) |
| `docs/validation/` | Validation evidence | [TECHNICAL_FEASIBILITY_REPORT.md](docs/validation/TECHNICAL_FEASIBILITY_REPORT.md) |
| `docs/data/` | Dataset provenance records | Empty |
| `docs/planning/` | Development plan, scope-control rules, commit cadence | [DEVELOPMENT_PLAN.md](docs/planning/DEVELOPMENT_PLAN.md) |
| `tmp/` | Temporary reports requested by the Owner | — |

### Logistics Collector

The collector is a **data-acquisition service**, separate from the business modules and from the backend process. Planned phase-1 providers are Taiwan International Ports Corp. open-data XML and MOTC Maritime and Port Bureau dataset 99641. Carrier/container-tracking and AIS providers are optional; **AIS is not a required data source**. Vessel-level data never establishes which shipment is aboard (**Vessel ≠ Shipment**). Implementation requires separate Owner authorization.

## Build, run and test

Python 3.12 + [uv](https://docs.astral.sh/uv/), one environment per component (ADR-018). Verified 2026-12-15, locally and in CI:

```bash
scripts/check_all.sh                       # import guard + ruff + mypy --strict + pytest, every component
cd packages/domain-contracts && uv sync && uv run pytest
cd packages/llm-gateway      && uv sync && uv run pytest
cd packages/synthetic-data   && uv run msa-synthetic generate --preset small --out ../../data/synthetic/small
```

| Component | Purpose |
|---|---|
| `packages/domain-contracts` | Core business contracts with provenance and lineage; generated JSON Schemas |
| `packages/llm-gateway` | Single choke point for paid model calls; spend caps and kill switch (offline, mock client only) |
| `packages/synthetic-data` | Synthetic supply-chain generator with ground truth, scale presets up to ~266k records (all output `SYNTHETIC`) |
| `modules/eta_prediction` | Stage baselines with hierarchical borrowing, Monte Carlo PA / AU predictions, rolling-origin evaluation |
| `modules/shortage_risk` | Available-to-Use positions, demand plans, Plant x Material x Date Monte Carlo shortage risk, evaluation |
| `modules/event_intelligence` | Offline, deterministic event and impact evidence scoring (SYNTHETIC P7-WP1) |
| `modules/spec_compliance` | Unit normalization, value parsing, deterministic compliance rule engine, requirement approval workflow |

CI: `.github/workflows/ci.yml` (offline; no secrets). Conventions: `docs/architecture/TESTING_CONVENTIONS.md`.

## Guardrails (summary)

- No paid API calls, cloud deployment, billing activation, bulk downloads or continuous data collection without explicit Owner authorization (AGENTS.md §7).
- LLM API ceiling: US$5. Demo defaults to precomputed replay.
- Results from synthetic or proxy data are never presented as real-world predictive performance.
- No secrets, confidential data or copyrighted supplier documents in Git.
