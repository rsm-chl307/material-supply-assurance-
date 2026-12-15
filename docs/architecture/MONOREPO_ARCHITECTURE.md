# Monorepo Architecture

- **Date:** 2026-12-15
- **Decision:** [ADR-017](../decisions/ADR-017-monorepo-and-logistics-collector-boundary.md)
- **Status of components:** all components below are **planned**; as of this date the repository contains only documentation and empty directory placeholders.

## 1. Repository layout

```
material-supply-assurance/
├── AGENTS.md  PROJECT_SCOPE.md  DECISION_LOG.md  OPEN_QUESTIONS.md  README.md
├── apps/                       # user-facing applications (planned: backend/, frontend/)
├── services/
│   └── logistics-collector/    # independent data-acquisition service (skeleton only)
├── packages/
│   └── logistics-contracts/    # shared logistics data contracts (design direction only)
├── modules/                    # business capabilities (planned: spec_compliance, eta_prediction, …)
├── data/                       # local data workspace — contents git-ignored
│   ├── public/  synthetic/  processed/
├── docs/
│   ├── architecture/  data/  decisions/  research/logistics/  validation/
└── tmp/                        # temporary reports requested by the Owner
```

## 2. Component and dependency diagram

```mermaid
flowchart LR
    subgraph EXT["External sources (Owner-gated)"]
        TW["TIPC port XML<br/>(planned phase 1)"]
        MPB["MPB dataset 99641<br/>(planned phase 1)"]
        CAR["Carrier / container tracking<br/>(optional)"]
        AIS["AIS provider<br/>(optional, not required)"]
        USR["Owner / forwarder milestones<br/>(B/L, booking, ASN)"]
    end

    subgraph SVC["services/"]
        LC["logistics-collector<br/>providers → ingestion → normalization → validation"]
    end

    subgraph PKG["packages/"]
        LCT["logistics-contracts<br/>event schema · PLN/EST/ACT · provenance"]
    end

    subgraph MOD["modules/"]
        SC["Spec Compliance"]
        ETA["ETA Prediction"]
        EI["Event Intelligence"]
        SR["Shortage Risk"]
        AR["Action Recommendation"]
    end

    subgraph APPS["apps/"]
        BE["backend (FastAPI)"]
        FE["frontend"]
    end

    DB[("PostgreSQL (Neon)<br/>separate roles / schema ownership")]

    TW --> LC
    MPB --> LC
    CAR -.-> LC
    AIS -.-> LC
    LC -- "conforms to" --> LCT
    LC -- "writes collector-owned tables" --> DB
    USR --> BE
    ETA -- "reads via contract" --> LCT
    EI -- "reads via contract" --> LCT
    DB --> ETA
    ETA --> SR --> AR
    EI --> ETA
    BE --> SC & ETA & EI & SR & AR
    FE -- "HTTPS API" --> BE
```

Dashed arrows are optional providers that are not authorized or planned for phase 1.

## 3. Responsibility boundaries

| Layer | Owns | Must not |
|---|---|---|
| `apps/` | HTTP API, UI, authentication, request handling, orchestration entry points | Fetch from external logistics providers; hold domain calculations that belong to modules |
| `services/` | Independently deployed background capabilities (first: logistics data acquisition) | Compute ETA/risk/compliance; import module internals; share a process with the backend |
| `packages/` | Versioned shared contracts and small shared libraries | Contain business logic or provider-specific code |
| `modules/` | Deterministic domain logic and module workflows | Call external data providers directly; bypass backend validation for authoritative writes |

## 4. Runtime and deployment (direction only — nothing deployed)

- Backend: container on Cloud Run `asia-east1`, scale to zero (A2).
- Logistics collector: separate container; expected to run as a scheduled Cloud Run Job (V2, V5 findings) — **not configured; deployment requires Owner authorization**.
- Frontend: Cloudflare Pages (A2, B5 Q2).
- Database: shared Neon PostgreSQL instance with separate roles/schemas per writer (schema not defined).

## 5. Vessel ≠ Shipment

The collector produces vessel- and port-level events. Linking a shipment to a vessel requires a document-backed reference (B/L, booking, carrier event). That linkage is a business concern handled in the ETA module / backend with provenance, never inferred inside the collector.
