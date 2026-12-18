# Material Supply Assurance Platform（原物料供應保障平台）

An inbound material assurance and decision-support product for a **Taiwan-destination** supply chain. It answers:

1. Does incoming material comply with applicable specifications?
2. Where is the shipment, and when will it physically arrive?
3. When will the material actually be **available to use** in production (the primary KPI)?

Prototype product: N-type TOPCon glass-glass bifacial PV module. Material scope: Solar Glass, Encapsulant Film (POE/EPE; EVA comparison), Aluminum Frame, TOPCon Solar Cell, Junction Box.

> **Project status (2026-12-18): local/offline implementation and validation.** The backend, business modules, shared contracts and logistics collector have code and tests. Synthetic evaluations and a bounded Kaohsiung vessel-level observation do not establish real shipment ETA accuracy. Production identity, frontend integration, live LLM and deployment remain open; see [`HANDOFF.md`](HANDOFF.md).

## Authoritative documents

| File | Content |
|---|---|
| [`PROJECT_SCOPE.md`](PROJECT_SCOPE.md) | What the product must do |
| [`DECISION_LOG.md`](DECISION_LOG.md) | Owner-approved decisions and ADR history |
| [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md) | Open questions and validation register (V1–V10, B1–B4) |
| [`AGENTS.md`](AGENTS.md) | Engineering and agent operating rules, including monorepo rules (§12) |

## Repository layout — Monorepo + Modular Services ([ADR-017](docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md))

| Path | Purpose | Current state |
|---|---|---|
| `apps/` | User-facing applications | FastAPI backend and offline replay; frontend pending |
| `services/logistics-collector/` | Independent logistics acquisition and normalization | Offline MPB/TWPort adapters, local synthetic persistence and bounded KHH observation |
| `packages/logistics-contracts/` | Shared logistics event contracts | Versioned Pydantic models and JSON Schemas |
| `modules/` | Spec Compliance, ETA, Event Intelligence, Shortage Risk, Action Recommendation | Implemented offline/synthetic slices; see [`docs/development/README.md`](docs/development/README.md) |
| `data/` | Local data workspace (`public/`, `synthetic/`, `processed/`); contents git-ignored | Local datasets and model files are never committed |
| `docs/architecture/` | Architecture docs — see [MONOREPO_ARCHITECTURE.md](docs/architecture/MONOREPO_ARCHITECTURE.md) | — |
| `docs/decisions/` | Detailed ADRs (indexed in `DECISION_LOG.md`) | ADR-017 and ADR-029 details; other decisions in the root register |
| `docs/research/logistics/` | Logistics / AIS / ETA data research | Feasibility, MPB profile/calibration and source evaluation |
| `docs/validation/` | Validation evidence | Feasibility plus synthetic ETA, shortage, compliance, retrieval and event reports |
| `docs/data/` | Dataset and document protocols | Synthetic SPEC/COA format brief |
| `docs/planning/` | Development plan, scope-control rules, commit cadence | [DEVELOPMENT_PLAN.md](docs/planning/DEVELOPMENT_PLAN.md) |
| `tmp/` | Temporary reports requested by the Owner | — |

### Logistics Collector

The collector is a **data-acquisition service**, separate from the business modules and from the backend process. Offline adapters exist for Taiwan port XML and MPB dataset 99641; only a bounded Kaohsiung observation is authorized. Carrier/container-tracking and AIS remain optional; **AIS is not required**. Vessel-level data never establishes which shipment is aboard (**Vessel ≠ Shipment**). Continuous collection still requires separate Owner authorization.

## Build, run and test

Python 3.12 + [uv](https://docs.astral.sh/uv/), one environment per component (ADR-018). Last full offline regression recorded in CA-043: **895 passed, 18 optional local-DB skips, 0 failed** across 11 components.

```bash
scripts/check_all.sh                       # import guard + ruff + mypy --strict + pytest, every component
cd packages/domain-contracts && uv sync && uv run pytest
cd packages/llm-gateway      && uv sync && uv run pytest
cd packages/synthetic-data   && uv run msa-synthetic generate --preset small --out ../../data/synthetic/small
```

| Component | Purpose |
|---|---|
| `packages/domain-contracts` | Core business contracts with provenance and lineage; generated JSON Schemas |
| `packages/logistics-contracts` | Versioned logistics-event contracts and JSON Schemas |
| `packages/llm-gateway` | Single choke point for paid model calls; spend caps and kill switch (offline, mock client only) |
| `packages/synthetic-data` | Synthetic supply-chain generator with ground truth, scale presets up to ~266k records (all output `SYNTHETIC`) |
| `modules/eta_prediction` | Stage baselines with hierarchical borrowing, Monte Carlo PA / AU predictions, rolling-origin evaluation |
| `modules/shortage_risk` | Available-to-Use positions, demand plans, Plant x Material x Date Monte Carlo shortage risk, evaluation |
| `modules/event_intelligence` | Offline evidence scoring and candidate shipment matching (SYNTHETIC) |
| `modules/spec_compliance` | Unit normalization, value parsing, deterministic compliance rule engine, requirement approval workflow |
| `modules/action_recommendation` | Rule-based, advisory recommendations with traceable evidence |
| `apps/backend` | FastAPI, backend authority boundaries, offline replay, internal tools and local checkpoints |
| `services/logistics-collector` | Offline MPB/TWPort adapters and local synthetic event persistence |

CI: `.github/workflows/ci.yml` (offline; no secrets). Conventions: `docs/architecture/TESTING_CONVENTIONS.md`.

## Guardrails (summary)

- No paid API calls, cloud deployment, billing activation, bulk downloads or continuous data collection without explicit Owner authorization (AGENTS.md §7).
- LLM API ceiling: US$5. Demo defaults to precomputed replay.
- Results from synthetic or proxy data are never presented as real-world predictive performance.
- No secrets, confidential data or copyrighted supplier documents in Git.
