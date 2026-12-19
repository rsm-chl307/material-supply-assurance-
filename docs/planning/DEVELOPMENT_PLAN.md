# Development Plan — Material Supply Assurance Platform

- **Date:** 2026-12-15 · **Status:** PROPOSED (plan document; executing each phase still requires the gates listed below)
- **Basis:** `PROJECT_SCOPE.md` §13 dependency sequence, `DECISION_LOG.md` (A1–A9, B1–B6, ADR-017), `OPEN_QUESTIONS.md`, Stage 1 evidence (`docs/validation/TECHNICAL_FEASIBILITY_REPORT.md`)
- **Principle:** complete approved scope, built in dependency order, in small verified work packages. Nothing here authorizes paid calls, deployment, billing, bulk downloads or continuous collection.

---

## 1. Scope control (applies to every work package)

### 1.1 Scope check before starting a work package (WP)

A WP may start only when all are true:

1. It traces to a specific `PROJECT_SCOPE.md` section (listed in the WP table).
2. Its prerequisites (earlier WPs, Owner decisions, gates) are met.
3. Its **In / Out** list is written in the WP's first commit or issue.
4. It does not require a gated action (§1.4) that has not been explicitly authorized.

### 1.2 Stop rules (scope drift)

Stop and raise an Owner Decision Request instead of continuing when a change would:

- add a capability not in `PROJECT_SCOPE.md` or listed in §14 out-of-scope (full MRP/ERP/WMS/TMS, probabilistic demand forecasting, autonomous procurement, optimization solver, OCR, public MCP, unbounded live LLM, AIS dependency);
- alter a CONFIRMED decision, a metric definition (e.g. A9 P50–P90 width), or a quality gate number;
- introduce a new external provider, paid service, framework or monorepo tool;
- require real enterprise data, supplier contact, or a dataset with unclear licence;
- move/rename existing directories (AGENTS.md §12.5).

Change requests are logged as a new item in `OPEN_QUESTIONS.md` (never by editing a CONFIRMED row) and, once decided, as a new row in `DECISION_LOG.md` §E.

### 1.3 Work-in-progress limits

- One open WP at a time on the working branch; at most one parallel *offline* validation task.
- A WP should be reviewable in one sitting (guide: ≤ ~400 changed lines of code excluding fixtures/docs). Split otherwise.
- No "while I'm here" refactors outside the WP's In list.

### 1.4 Gated actions (always require explicit, per-action Owner authorization)

Paid API calls (any OpenAI call, embeddings included) · GCP/Cloudflare/Neon/Resend/Brevo account creation, billing or deployment · dataset downloads (even free ones like MPB 99641) · continuous/long-running collection (TIPC XML) · supplier or third-party contact · changing confirmed decisions.

### 1.5 Definition of Done (per WP)

- Acceptance criteria in the WP table met with evidence (commands + counts).
- Unit tests for deterministic logic and edge cases; no network in unit tests; existing tests not weakened.
- Provenance and versioning fields present where the WP produces data or predictions.
- Docs updated (component README, registers if status changed).
- `git diff` reviewed for secrets, data files and scope drift.
- Completion report in the AGENTS.md §11 format (status, files, tests, evidence, cost, limitations, decisions, next step).

### 1.5a Quality bar (Owner instruction 2026-12-15, ADR-019)

The target is **near-enterprise grade (準企業級)**, not an MVP: each component is built for realistic volume (scale presets, measured performance, streaming I/O), heterogeneity, reproducibility, auditability and failure handling from its first version. Synthetic data must still operate at meaningful scale. Ambition applies to depth and quality *within* approved scope; it does not expand scope or relax any gate in §1.4.

### 1.6 Commit / push cadence (Owner request 2026-12-15)

- Work on `dev/foundation` (later per-phase branches if the Owner prefers); never push directly to `main`; merging to `main` / PRs only with Owner approval.
- Commit at each completed, verified step within a WP (tests green), and push after each commit. At minimum one push per WP completion and per working session.
- Conventional commit messages (`feat:`, `fix:`, `test:`, `docs:`, `chore:`), referencing the WP ID (e.g. `feat(contracts): core entity models [P1-WP3]`).
- Never commit secrets, `.env`, datasets, supplier PDFs or generated large artifacts.

---

## 2. Phase overview

```
P0 Decisions ─┐
              ├─> P1 Foundation & contracts ─> P2 Synthetic data ─┬─> P3 Spec knowledge ─> P4 Spec Compliance slice
              │                                                    ├─> P5 Inbound data & ETA baseline ─> P6 Availability & shortage
              │                                                    │                                   └─> P7 Event Intelligence
              │                                                    └──────────────────────────────────────> P8 Recommendations & Agents
              └─ Validation track (gated): V10 guard (offline, P1) → V7 → V8 → V9 (P3) → V1–V6 (P9)
                                                                                   P9 Hardening & demo (deployment gated)
```

| Phase | Scope ref | Goal | External/gated dependencies |
|---|---|---|---|
| P0 | — | Resolve decisions that block P1 design | Owner answers |
| P1 | §13.1, §3, §4, §11.2, §12 | Tooling, CI, domain contracts, provenance, LLM spend guard (offline), test harness | None (offline) |
| P2 | §3.4, B4 | Configurable synthetic data generator with ground truth | None (offline) |
| P3 | §13.2, §5.1–5.2 | Material/spec foundation, document ingestion, RAG baseline | V7/V9 calls gated; public document use per B2 decisions |
| P4 | §13.3, §5 | Spec Compliance vertical slice + benchmark | V8 calls gated |
| P5 | §13.4, §6 | Logistics contracts, collector phase-1 providers, ETA stage baselines, Monte Carlo | MPB download / TIPC collection gated |
| P6 | §13.5, §7, §4.2 | Receipt/IQC/QA availability, shortage simulation | None (offline) |
| P7 | §13.6, §8 | Event extraction, evidence scoring, matching, scoped recalculation | LLM calls gated; event source licensing (Stage 0 C11) |
| P8 | §13.7, §9, §10 | Rule-based recommendations, LangGraph Supervisor + specialists, internal MCP | LLM calls gated |
| P9 | §13.8, §11 | Deployment, email, access control, replay/live quotas, monitoring, full CI/CD evaluation | V1–V6 tests and deployment gated |

---

## 3. P0 — Owner decisions that block P1 design

| # | Decision | Proposal (not decided) | Blocks |
|---|---|---|---|
| D1 | Python version and per-component tooling | Python 3.12; `uv` per component (`pyproject.toml` + lockfile); `pytest`, `ruff`, `mypy` (or `pyright`) | P1-WP1 |
| D2 | Contract technology | Pydantic v2 models as source of truth, exported JSON Schema for non-Python consumers | P1-WP3 |
| D3 | FastAPI confirmation (Stage 0 C6) | Confirm as backend framework — **CONFIRMED (ADR-023)** | P1-WP2 backend skeleton |
| D4 | Location of LangGraph orchestration and ML code | `apps/backend` for API + orchestration entry; agent graphs under `modules/<module>/agents`; shared ML utilities as `packages/` only when shared — **CONFIRMED (ADR-023)** | P1 layout, P8 |
| D5 | US$5 scope: includes embeddings? (C8) | Yes — single LLM+embedding budget, app cap US$4.50 — **CONFIRMED (ADR-023)** | P1-WP5 config defaults |
| D6 | `tmp/` committed or ignored | Commit reports requested by Owner; ignore scratch — **CONFIRMED (ADR-023)** | Housekeeping |
| D7 | CI provider | GitHub Actions, offline tests only; no secrets in CI initially | P1-WP2 |

P1 can start with D1, D2, D7 decided; others can follow.

---

## 4. Phase details

Each WP lists **In** (what will be built) and **Out** (explicitly not in this WP). Acceptance criteria are the minimum evidence for Done.

### P1 — Foundation & contracts (offline)

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P1-WP1 Tooling | `pyproject.toml` per component that has code; lint/format/type config; `Makefile` or documented commands | Root unified requirements; monorepo tool | `ruff`, type check and `pytest` run locally with recorded output |
| P1-WP2 CI | GitHub Actions running lint + unit tests per component on push | Paid API tests; deployment; secrets | Green CI run on `dev/foundation`; workflow has no network-dependent tests |
| P1-WP3 Core domain contracts | `packages/domain-contracts` (name TBD): Supplier, Material, Spec/Spec Version, Plant, PO/PO Line, Shipment/Shipment Line, Logistics Event ref, Goods Receipt, IQC, QA Release, Inventory Snapshot, Demand (Scope §4.2 fields), ETA Prediction, Risk Event, Recommendation; canonical IDs; units | DB migrations; API endpoints; business calculations | Schema validation tests incl. invalid units, duplicate keys, invalid state transitions, split shipment and partial receipt quantity reconciliation |
| P1-WP4 Provenance & versioning | `data_origin`, `source_reference`, `generated_by`/version, observation time, field-level lineage for key fields (B4 Q7–Q8) | Calibrated confidence scores | Tests: every contract record requires provenance; lineage round-trips |
| P1-WP5 LLM gateway spend guard (V10, offline) | Single gateway interface, versioned price table, preflight reservation, caps (global/day/user/agent/request), ledger, kill switch, fail-closed, error-code policy; **mock client only** | Any real OpenAI call; provider-side setup | The 11 mocked tests in TFR §5.2 V10 pass; a lint/test forbids direct `openai` imports outside the gateway |
| P1-WP6 Test harness & glossary | Fixtures conventions, deterministic seed utilities, domain glossary (`docs/architecture/GLOSSARY.md`) | — | Harness used by WP3–WP5 tests |

### P2 — Synthetic data generator (offline)

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P2-WP1 Generator core | Configurable volumes, seed, scenario config, assumption manifest, provenance stamping (`SYNTHETIC`) | Full ERP simulator | Same seed → byte-identical output; manifest records generator version and assumptions |
| P2-WP2 Transaction chain | PO → Shipment Line (splits) → Receipt (partial) → IQC (fail/retest) → QA release (partial) → Available inventory | Demand forecasting model | Quantity reconciliation invariants hold; QA-rejected/unreleased qty never available |
| P2-WP3 Exception scenarios + ground truth | Supplier delay, partial shipment, shipment delay, customs hold, port disruption, nonconformance, IQC failure, QA delay, shortage — each with ground-truth labels | Claims of real-world realism | Each scenario test verifies injected defect appears with correct label |
| P2-WP4 Stage-duration assumptions | Per-stage distributions from Stage 1 evidence, labelled assumption/proxy (TFR §4) | Invented correlation coefficients | Each parameter has source or "assumption" label |

### P3 — Material / specification foundation

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P3-WP1 Material & supplier master | Five materials, spec versions, applicability/exception clauses (data model + seed data) | Real supplier transaction links | Tests for version applicability |
| P3-WP2 Document ingestion (digital PDF/Excel) | Layout-aware parsing, structure/table chunking, `value_kind` (min/max/range/nominal±tol/typical/bin) | OCR / scanned docs (ADR-005); committing supplier PDFs | Parser tests on synthetic documents; typical-only values never become limits |
| P3-WP3 Retrieval baseline | BM25 + pgvector hybrid on local Postgres; embedding provider interface (OpenAI small / BGE-M3 local) | Reranker (A4); `text-embedding-3-large` unless gate fails | Offline tests with stub embeddings; V9 benchmark protocol + datasets ready |
| P3-WP4 V9 benchmark run | **Gated:** OpenAI embedding calls (est. ≈ US$0.04) after V7 and V10 | — | Recall@k per agreed k, separate synthetic/public reports, cost recorded |
| P3-WP5 Structured requirement approval | Draft → reviewed → approved requirement workflow with audit trail | Auto-approval by LLM | State-transition tests; human edit requires reason |

### P4 — Spec Compliance vertical slice

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P4-WP1 Unit normalization & rule engine | Deterministic comparison, boundaries, missing-critical → UNKNOWN/NEEDS_REVIEW | LLM pass/fail | 100% unit/boundary tests (A8) |
| P4-WP2 COA extraction | LLM extraction via gateway with strict schema (Responses API); synthetic COAs with injected defects (ADR-006) | Live calls without authorization | Mocked tests; gated V8 run (< US$0.02) |
| P4-WP3 Evidence & explanation | Clause references, evidence citation, explanation drafts | — | Citation accuracy measured on benchmark |
| P4-WP4 Benchmark & gates | Synthetic and public benchmark sets, A8 tiered gates reported separately | "Expert-reviewed" label without expert | Report per AGENTS.md §6 |

### P5 — Inbound data & ETA baseline

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P5-WP1 Logistics contracts | `packages/logistics-contracts`: event schema, PLN/EST/ACT, provenance, idempotency key | Vessel→shipment inference | Contract tests; fixtures from synthetic + documented sample formats |
| P5-WP2 Collector: MPB provider | Parser/normalizer for 99641 CSV using small hand-made fixtures | **Download** (gated) | Unit tests offline; after authorization, profiling spike report |
| P5-WP3 Collector: TIPC XML provider | Parser/normalizer (Big5 XML), dedup across overlapping windows | **Continuous collection / scheduling** (gated) | Unit tests offline |
| P5-WP4 Milestone import | Manual/CSV import of forwarder/supplier milestones with document-backed shipment↔vessel link | Carrier API, AIS | Validation tests incl. stale, duplicate, out-of-order events |
| P5-WP5 Stage baselines | Per-stage rule/statistical baselines (TFR §4.2), hierarchical borrowing with recorded level, UNKNOWN when no basis | ML models | Tests per stage; borrowing level persisted |
| P5-WP6 Monte Carlo ETA | Independent-stage simulation, P50/P80/P90 + P(on time), seed/config persisted, no resampling of completed stages | Correlation coefficients | Convergence and reproducibility tests |
| P5-WP7 Evaluation harness | Grouped chronological split, MAE, P80 calibration, P50–P90 width; PA and AU separately | Accuracy claims from synthetic data | Evaluation report with dataset type labels |

### P6 — Availability & shortage risk

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P6-WP1 Receipt/IQC/QA availability | Available-to-Use state machine and quantities | — | No unreleased qty counted as available |
| P6-WP2 Demand interface | Scope §4.2 fields; Confirmed/Forecast/Scenario | Demand forecasting | Validation tests |
| P6-WP3 Shortage simulation | Plant × Material × Date Monte Carlo: probability, expected qty, first date, duration | Inter-plant transfers; MRP | Reconciliation and seed reproducibility tests; bands labelled illustrative |

### P7 — Event Intelligence

Prerequisite: Owner decision on permitted event sources and licensing (Stage 0 C11).

The Owner authorized a source-neutral, SYNTHETIC-only P7-WP1 preparation unit on 2026-12-17 (CA-030), then a SYNTHETIC-only P7-WP2 matching/evaluation slice (CA-036). C11 remains required before live source onboarding, LLM extraction against a real source, or P7-WP3 scoped recalculation; see `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`.

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P7-WP1 Event model & evidence scoring | Event vs Impact confidence, deterministic scoring dimensions | LLM confidence as probability | Unit tests |
| P7-WP2 Extraction & matching | LLM extraction (gateway), rule-based matching, labelled eval set | Authoritative ETA change from weak evidence | Precision/recall/FP/FN reported |
| P7-WP3 Scoped recalculation | Shared Risk Event, affected shipments/unfinished stages only, idempotent triggers | — | No double counting test |

### P8 — Action Recommendation & Agents

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P8-WP1 Rule-based recommendations | Advisory options with known cost/lead time | Optimization solver; autonomous actions | Feasibility/traceability tests |
| P8-WP2 Draft/authoritative boundary | Separate storage/permissions, backend validation, approval & audit | `draft=true` flag only | Permission tests |
| P8-WP3 LangGraph workflows | Direct routing for simple tasks; Supervisor for cross-module; checkpointing | Wrapping deterministic functions as agents | Mocked-LLM graph tests |
| P8-WP4 Internal MCP server | Read + controlled write tools (Scope §10.3) | Public exposure | Tool contract tests |

### P9 — Production hardening & demo (deployment gated)

| WP | In | Out | Acceptance criteria |
|---|---|---|---|
| P9-WP1 Replay demo | Precomputed, versioned replay artifacts | Live LLM by default | Replay works with LLM disabled |
| P9-WP2 Access & quotas | Invite codes, per-invite/daily caps, kill switch UI | Unmetered endpoints | Tests at cap |
| P9-WP3 Infra tests V1–V6 | **Gated** T1–T6 (each ≤ US$1) | — | Per TFR §5.1 test plans |
| P9-WP4 Deploy | **Gated** Cloud Run/Jobs/Scheduler, Pages, Neon, email | Paid plans without approval | Deployment checklist + cost record |
| P9-WP5 Monitoring & CI/CD evaluation | Cost/usage logs, data freshness, evaluation gates in CI (offline by default) | Drift detection claims before real data | — |

---

## 5. Validation track (gated, in documented order)

1. **V10** guard built and tested offline in P1-WP5 (no spend).
2. **V7** — Owner sets up provider project/limits (TFR §5.2), then one minimal request (< US$0.01).
3. **V8** — T8-1/T8-2 (< US$0.02).
4. **V9** — embedding benchmark during P3 (≈ US$0.04).
5. **V1–V6** — during P9, each test ≤ US$1 cap.

Each run records purpose, environment, versions, command, data, result, token usage/cost, limitations, PASS/FAIL/BLOCKED.

## 6. Progress log

| Date | Item | Status | Evidence |
|---|---|---|---|
| 2026-12-15 | P0 D1, D2, D7 | CONFIRMED by Owner → ADR-018 | `DECISION_LOG.md` §E |
| 2026-12-15 | P1-WP1 Tooling | DONE | `pyproject.toml` + `uv.lock` per package; `scripts/check_all.sh` |
| 2026-12-15 | P1-WP2 CI | DONE | GitHub Actions run 49521961175 green on `dev/foundation` (guards, domain-contracts 71 passed, llm-gateway 41 passed) |
| 2026-12-15 | P1-WP3 Core domain contracts | DONE WITH LIMITATIONS | `packages/domain-contracts`; logistics-event contract deferred to `packages/logistics-contracts` (P5, needs the evaluation in its README); canonical ID format still OPEN (OQ §7 #2) |
| 2026-12-15 | P1-WP4 Provenance & versioning | DONE | record provenance, field lineage, JSON round-trip test |
| 2026-12-15 | P1-WP5 LLM gateway spend guard | DONE WITH LIMITATIONS | 11 TFR V10 scenarios covered by mocked tests; the "deterministic endpoints still work with the switch on" half of test 7 awaits the backend (P9); cap values pending D5 |
| 2026-12-15 | P1-WP6 Test harness & glossary | DONE (seed utilities deferred to first stochastic code, P2) | `docs/architecture/GLOSSARY.md`, `TESTING_CONVENTIONS.md` |
| 2026-12-15 | D8 placement + quality bar | CONFIRMED by Owner → ADR-019 | `DECISION_LOG.md` §E; §1.5a |
| 2026-12-15 | P2-WP1 Generator core | DONE | `packages/synthetic-data`: presets small/standard/enterprise, order-independent seeded RNG, manifest; same seed → byte-identical output (test) |
| 2026-12-15 | P2-WP2 Transaction chain | DONE | PO → split shipments → partial receipts → IQC (retest) → QA release (one release per receipt line; delay / ON_HOLD) → inventory; reconciliation, FK and future-leak checks pass at 5 observation times and on the complete view |
| 2026-12-15 | P2-WP3 Exception scenarios + ground truth | DONE | all 10 scenario types injected with labels; tests check data↔label in both directions |
| 2026-12-15 | P2-WP4 Stage-duration assumptions | DONE WITH LIMITATIONS | every parameter labelled; all are ASSUMPTION (no public shipment-level data, TFR §4); holiday dates VERIFY |
| 2026-12-15 | P2 scale check | MEASURED | enterprise preset: 266,113 records, 7.2 s, 481 MB peak RSS (README) |
| 2026-12-15 | Contract 0.2.0 | DONE | `EtaPrediction.quantiles` (21-point grid) + `quality_borrowing_level` (Scope §6.5); additive; schemas regenerated; all consumers tested |
| 2026-12-15 | P5-WP5 Stage baselines | DONE | `modules/eta_prediction`: empirical baseline + Kaplan-Meier candidate, hierarchical borrowing with recorded level, UNKNOWN without basis |
| 2026-12-15 | P5-WP6 Monte Carlo ETA | DONE | PA / AU separately; completed stages fixed; seed/config/input versions persisted; reproducibility, order-independence and convergence tests |
| 2026-12-15 | P5-WP7 Evaluation harness | DONE (SYNTHETIC) | `docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md`: rolling origin, unseen-supplier holdout; baseline kept (KM not better on MAE) |
| 2026-12-15 | P5-WP1..4 Logistics contracts / collectors / milestone import | BLOCKED (gated) | logistics-contracts README requires a separately authorized schema step and gated sample profiling |
| 2026-12-15 | P6 Shortage Risk | DONE (SYNTHETIC) | `modules/shortage_risk`: positions (5 states, cross-checked), demand plan + scenarios, Monte Carlo on ETA quantile grids, `docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md` (ETA-covered Brier 0.0298 vs deterministic 0.0429; UNKNOWN-supply pairs over-predicted — Owner decision D9) |
| 2026-12-15 | P6 optimistic bound | DONE (SYNTHETIC) | Owner decision: `*_optimistic` fields assume UNKNOWN supply arrives on its PO required date; UNKNOWN-supply pairs: conservative 57.1% / optimistic 30.2% / observed 32.5% |
| 2026-12-15 | P3-WP1 / P3-WP5 / P4-WP1 Spec rule engine | DONE | Contracts 0.3.0 (`domain_contracts.spec`); `modules/spec_compliance`: units, value parsing, rule engine, approval workflow, parameter catalogue (ASSUMPTION); A8 unit/boundary 100%, false-pass 0 (2,000 randomised cases) |
| 2026-12-15 | Contract 0.4.0 + format brief | DONE | `ShortageForecast` shared (`domain_contracts.shortage`); `ActionRecommendation` traceability fields; `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md` |
| 2026-12-15 | ADR-020 / ADR-021 / ADR-022 | CONFIRMED by Owner | optimistic bound; four-eyes off in demo profile (self-approval annotated in audit); process rules incl. `docs/development/` stage docs |
| 2026-12-15 | Stage documentation | DONE | `docs/development/` 00–04 + index (AGENTS.md §10.2) |
| 2026-12-15 | P3-WP2 Document parsing | DONE (subagent, verified) | `spec_compliance.parsing`, `msa-spec parse`; spec_compliance 289 tests; end-to-end with generator pending (CA-009) |
| 2026-12-15 | D3–D6 | CONFIRMED by Owner → ADR-023 | FastAPI; orchestration layout; US$5 covers embeddings (cap 4.50); `tmp/` scratch ignored |
| 2026-12-15 | Local env authorizations | CONFIRMED → ADR-024 | PostgreSQL + pgvector local, BGE-M3 download, API key file outside repo, public logistics data evaluation |
| 2026-12-15 | P8-WP1 Rule-based recommendations | DONE (SYNTHETIC; subagent, verified) | `modules/action_recommendation`, 40 tests; commercial actions PENDING_APPROVAL; added to CI |
| 2026-12-15 | P4-WP2 (part) Synthetic COA / SPEC documents | DONE (subagent, verified) | `synthetic_data.documents`; 16 defect types with ground truth; LLM extraction part of P4-WP2 remains gated (V8) |
| 2026-12-15 | Handover | DONE | `HANDOFF.md`, `CLAUDE.md`, AGENTS.md §10.3 |
| 2026-12-15 | MPB 99641 history | DOWNLOADED (Owner approved) | 81 monthly files, 62 MB, `data/public/mpb_99641/manifest.json` |
| 2026-12-15 | P4-WP4 (synthetic part) End-to-end benchmark | DONE (SYNTHETIC) | `docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`: 0 false PASS; incomplete-SPEC cap added |
| 2026-12-15 | Backend skeleton (ADR-023) | DONE (subagent, verified) | `apps/backend` FastAPI; in CI; persistence PROPOSAL awaiting Owner |
| 2026-12-15 | P5-WP2 (part) MPB reader + profile | DONE (subagent, verified) | `services/logistics-collector`; `docs/research/logistics/MPB_99641_PROFILE.md` (REAL_OBSERVED, vessel level); shared contract still gated |
| 2026-12-15 | Persistence foundation (ADR-026) | DONE (local) | roles, schemas, append-only hash-chained audit, retrieval tables; Alembic 0001–0003 applied to `msa_dev` |
| 2026-12-16 | P2-WP4 extension (T2b) MPB calibration | DONE WITH LIMITATIONS | `scenario.port_disruption_length` → PUBLIC_PROXY 1-2-4 d (generator 0.2.0); LNY and vessel stay not calibrated (reasons in `docs/research/logistics/MPB_99641_CALIBRATION.md`) |
| 2026-12-16 | P3-WP3 Retrieval baseline (T3) | DONE (SYNTHETIC) | BM25 / BGE-M3 / RRF hybrid on pgvector; `docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md`; V9 benchmark protocol and datasets ready, paid run still gated |
| 2026-12-16 | T5 follow-up to P5-WP7 / P6 | DONE (SYNTHETIC) | Generator 0.2.0 reruns in the ETA and shortage validation reports; original 0.1.0 reports retained as `_V010.md` (CA-021) |
| 2026-12-16 | T6 follow-up to P3-WP3 | DONE (SYNTHETIC) | Parameter-group held-out fusion comparison; tuning-selected weight did not beat equal RRF on test, so default unchanged; `docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md` (CA-022) |
| 2026-12-16 | P5-WP1 Stage 2 contract readiness | DONE; final schema BLOCKED | Existing MPB/TWPort samples, arrival meaning, shipment-link limits and ADR-018 technology reconciled in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md` (CA-023); separate Owner authorization still required |
| 2026-12-16 | P5-WP1 logistics-event contract | DONE (local contract) | ADR-028 authorized; Pydantic 0.1.0 models, JSON Schemas and contract tests in `packages/logistics-contracts` (CA-025). Provider adapters, persistence and continuous collection remain separate work. |
| 2026-12-16 | P5-WP2/3 offline provider adapters | DONE (offline scope) | MPB and TWPort local snapshot adapters emit vessel-scoped shared events; in-memory revision/dedup tests and read-only KHH sample check (CA-026). Full regression: 828 passed, 9 optional DB skips; no polling, database writer or cross-port/timezone validation. |
| 2026-12-17 | P5-WP4 offline candidate intake | DONE (validation core) | Backend manual/CSV intake against trusted shipment, line and document indexes (CA-027); synthetic tests cover link rejection, split line validation, stale/duplicate/revised and out-of-order events. Persistence and API integration remain follow-up. |
| 2026-12-17 | P5-WP4 formal milestone intake | DONE (backend boundary) | Append-only backend table, transactional cross-batch revision/audit, and default-closed manual/CSV HTTP route (CA-035). Production authentication and trusted shipment/document registry remain later integration. |
| 2026-12-17 | P7-WP2 synthetic candidate matching/evaluation | DONE (synthetic slice) | Structured fixture proposals, port/window/stage and documented-vessel matching, 14 labelled synthetic pairs with TP/FP/FN/TN and precision/recall (CA-036). No LLM call, real source or authoritative ETA change; C11/live extraction remain open. |
| 2026-12-17 | P8-WP2 draft/formal backend boundary | DONE (internal service) | Existing work/core/audit schemas now hold Draft requirements, approved requirements and QA formal verdicts (CA-034). Authenticated HTTP binding remains follow-up. |
| 2026-12-17 | P5-WP3 local persistence/freshness | DONE (synthetic-only) | Collector-owned Alembic environment and logistics tables; transactional cross-batch revisions and evidence-backed freshness; local PostgreSQL test with collector role (CA-028). Bounded Kaohsiung observation remains next. |
| 2026-12-17 | P5-WP3 bounded KHH observation | IN PROGRESS | ADR-029 authorized at most 48 hours/24 attempts; hard-capped collector pilot (CA-029). CA-032 recovered an overdue second round (6/24 attempts successful), bounded local sleep to 60 seconds and passed seven focused tests. Final observation/evaluation pending; actual sampling gap must be disclosed. |
| 2026-12-18 | P9-WP2 offline access/index design | DONE WITH LIMITATIONS | Process-local invite/UTC-day caps tested; kill-switch UI and trusted indexes designed (CA-040). Production identity, shared ledger and UI binding open. |
| 2026-12-18 | P9-WP1 replay demo | DONE (narrow synthetic slice) | Versioned 8-frame shipment lifecycle artifact and viewer work with LLM disabled (CA-041); broader product panels open. |
| 2026-12-18 | P8-WP4 internal MCP tools | DONE (offline contract slice) | In-process tools/list, tools/call-shaped read and controlled draft-write boundary tested (CA-042); no transport/public server. |
| 2026-12-18 | P8-WP3 durable checkpoint follow-up | DONE (local) | Existing agent_state schema/role, hand-written SQL migration and PostgresSaver 3.3.0; cross-runner resume tested locally (CA-043). Production identity/retention open. |
| 2026-12-18 | Cross-stage ready-work audit | DONE (documentation) | CA-044 corrected stale current-state records and ranked offline follow-ups; see `docs/development/23_READY_WORK_AUDIT.md`. No gate changed. |
| 2026-12-19 | B2 five-material SPEC source-depth review | DONE (research only) | CA-046 reviewed public supplier/government document structures and proposed a controlled English SPEC v2 in `docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md`; no code, limit or authority change. |
| 2026-12-19 | P5-WP3 bounded KHH observation final audit | DONE WITH LIMITATIONS | CA-047 reconciled 18/24 successful attempts and all raw hashes; late and missed rounds limit cadence inference. See `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`. No extension authorized. |
| 2026-12-19 | P3/P4 synthetic SPEC v2 fixture | DONE WITH LIMITATIONS | CA-048 generated seven English draft profiles, 82 controls and reproducible JSON/PDF/XLSX; v1 SPEC/COA is historical benchmark only. V2 parser/COA benchmark and buyer QA authority are pending. See `docs/development/24_ENTERPRISE_SYNTHETIC_SPECS_P3.md`. |
| 2026-12-19 | Cross-agent Claude Code handover | DONE (documentation) | CA-049 reconciled current status, last verified commit/tests, local artifacts, gates and next task cards in `HANDOFF.md`, this plan and the development index. No implementation or authorization changed. |
| 2026-12-19 | P9-WP1 replay extension | DONE (synthetic slice) | CA-050: artifact 2.0.0 adds per-frame ETA P50/P80/P90 (Physical vs Available-to-Use), decision-point shortage and advice from one evidence chain, and quality-gate panels; same-world decision source, pinned SHA-256, fail-closed serving; 920 passed / 18 optional DB skipped. See `docs/development/21_REPLAY_DEMO_P9.md`. |
| 2026-12-19 | P3/P4 SPEC v2 parser + linked COA benchmark | DONE (synthetic slice) | CA-051, Owner decisions 1A–4A: module-local `spec_compliance/v2` readers/interpreter/evaluator, `msa-synthetic coa-v2` (168 COAs, 12 defect types), three benchmark modes with 0 false PASS; additive contracts 0.5.0 (`N/cm`, `deg`, `mm2`); replay artifact re-pinned (no value change); 952 passed / 18 optional DB skipped. See `docs/development/25_SPEC_V2_COA_BENCHMARK_P3.md`. |

## 7. Immediate next step

**Current:** Stage 2 P5-WP1 (CA-025), Stage 3A offline P5-WP2/3 adapters (CA-026), P5-WP4 candidate and formal intake (CA-027/035), and collector synthetic-only persistence/freshness (CA-028) are complete within their stated boundaries. The ADR-029 bounded Kaohsiung observation was audited with cadence limitations (CA-047). P8-WP2 internal specification authority (CA-034), P7-WP2 synthetic candidate matching/evaluation (CA-036), and the separate English synthetic SPEC v2 draft fixture (CA-048) are complete within their stated boundaries. Production authentication, trusted shipment/document registry, live event source extraction, v2 parser/COA benchmark and scoped recalculation remain later work. The source evidence review remains in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`.

**Claude Code handover (2026-12-19):** CA-029 final audit and CA-048 English synthetic SPEC v2 are complete with documented limits. CA-050 completed the P9-WP1 SYNTHETIC replay extension (artifact 2.0.0). CA-051 completed the SYNTHETIC v2 SPEC parser and linked COA benchmark (stage 25); `scripts/check_all.sh` passed 952 tests with 18 optional local-DB skips and no failures. `HANDOFF.md` §5 holds the next task cards. Shared v2 contract promotion, formal v2 approval/persistence and replay `document_check` integration need Owner scope review; C11 live source, paid API runs and production integration retain their gates. `docs/development/23_READY_WORK_AUDIT.md` lists other candidates. Do not extend CA-029's collection bounds.

*Earlier text (before P2):* P2 synthetic generator (offline, no external gate) — blocked on placement: ADR-017's layout had no slot for a generator and AGENTS.md §5 forbids inventing paths.

| # | Decision | Proposal (not decided) | Blocks |
|---|---|---|---|
| D8 | Location of the synthetic data generator | `packages/synthetic-data` — **CONFIRMED by Owner 2026-12-15 (ADR-019)** | P2 |

D3–D6 remain open: D3 before the backend skeleton, D4 before agent/ML code, D5 before real cap values, D6 for `tmp/` handling.

*Original text (2026-12-15, before P1):*

**P0:** Owner answers D1, D2, D7 (minimum). Then **P1-WP1 → WP2 → WP3** on `dev/foundation`, committing and pushing after each verified step.
