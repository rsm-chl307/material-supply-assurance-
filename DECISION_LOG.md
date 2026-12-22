# Material Supply Assurance Platform — Decision Log

- Status: consolidated owner decisions.
- Decision labels: **CONFIRMED** = explicitly selected by owner; **PROVISIONAL / VERIFY** = selected direction but implementation fact, provider availability, quota, or price remains to be verified; **OPEN** = no final owner choice captured.
- Do not silently change a CONFIRMED decision. If implementation evidence requires a change, record the evidence and request owner approval.

## A. Engineering and product decisions

| ID | Decision | Owner choice / confirmed direction | Rationale / constraints | Status |
|---|---|---|---|---|
| A1 | Product identity and repository | Product name: Material Supply Assurance Platform / 原物料供應保障平台. Hybrid repo direction: main product monorepo plus a separate logistics collector repo was the original direction; main repo name tentatively `material-supply-assurance`. | Keep core product modular; do not force logistics collection into core before source strategy is proven. Exact repository naming and whether a separate collector remains are gated by B1 evidence. | Product name CONFIRMED; repo name/collector structure PROVISIONAL |
| A2 | Deployment | Cloud Run backend, preferred `asia-east1`, scale-to-zero; Neon Free PostgreSQL + pgvector; Cloudflare Pages frontend primary; Cloud Run fallback; Jobs/Scheduler subject to validation. | Free-first, low fixed spend, portable Docker services, avoid long request-bound jobs. | Direction CONFIRMED; quotas/costs VERIFY |
| A3 | Embedding | Hosted API first; OpenAI primary candidate `text-embedding-3-small`; compare BGE-M3; test `text-embedding-3-large` only if quality is insufficient. English source docs + Traditional Chinese queries. | Quality threshold at lowest practical cost; benchmark decides final model. | Strategy CONFIRMED; final model VERIFY |
| A4 | Reranker | Do not add initially. Establish BM25 + Dense Hybrid Search baseline; add reranker only if benchmark fails. | Avoid unnecessary latency, cost, and maintenance. | CONFIRMED |
| A5 | Agent framework and writes | LangGraph; task-based Supervisor; simple tasks route directly to specialized workflows; complex cross-module tasks use Supervisor; background events may trigger workflows. Hybrid write model: agents may write Draft/Candidate/Analysis; authoritative records require backend validation; human approval only for defined high-impact/low-confidence cases; audit trail required. | Keep deterministic business logic in Python engines; separate draft and authoritative permissions/storage boundaries. | CONFIRMED |
| A6 | Email | Free-tier-first; Resend first candidate via HTTPS API; Brevo backup; validate domain/DNS and Taiwan deliverability. | Avoid SMTP as primary integration; preserve webhook/idempotency handling. | Direction CONFIRMED; provider acceptance VERIFY |
| A7 | MCP | Internal-first MCP server for LangGraph Agents; follow standard and preserve future external-client compatibility, but do not expose publicly initially. Read + Controlled Write; backend validates authoritative writes. | MCP is an interface, not mandatory for every internal function. | CONFIRMED |
| A8 | Spec quality gates | Tiered Critical / Target / Stretch. Initial thresholds: Retrieval Recall@k 85/95/98%; Extraction Precision 75/85/95%; key-field F1 85/90/95%; evidence citation accuracy 90/95/98%; false Pass with missing critical data = 0; unit/boundary tests = 100%. | Initial proposed targets only; calibrate against benchmark. Critical metrics cannot be averaged away. Synthetic and public benchmark results separate. | Framework CONFIRMED; numeric calibration VERIFY |
| A9 | ETA evaluation | Three core metrics: MAE, P80 calibration, Prediction Interval Width (P50–P90). P90 is output but not separate initial gate. Evaluate Physical Arrival and Available-to-Use separately. Baseline first; ML only if better. | Keep evaluation understandable and avoid excessive metrics. Numeric thresholds set after historical/proxy data backtesting. | CONFIRMED; numeric thresholds VERIFY |

## B. Technical feasibility decisions

### B1 — Logistics / AIS data strategy

**Owner-confirmed policy:** Determine the real logistics data requirement first; do not assume AIS is necessary or make AIS the product objective. Investigate non-AIS alternatives and hybrid options. Do not commit to a paid data provider or long-term AIS dependency before coverage, shipment association, historical data, licensing, and cost are demonstrated. Data collection at scale may be deferred until the relevant Claude Code implementation phase.

**Options to compare:** AIS-centric, non-AIS-centric, hybrid, and data-driven modular. Candidate source classes include vessel/AIS providers, carrier schedules and tracking, port calls, public port/customs/transport data, and shipment-level user-entered milestones. `Vessel ≠ Shipment`: vessel position alone does not prove the location/status of a particular material shipment.

**Collector repo:** retain `ais-collector`, rename to `logistics-data-collector`, or remove it only after B1 evidence. AISstream service lifecycle and any reported shutdown/registration changes must be rechecked against current official notices before relying on it.

Status: owner policy CONFIRMED; final source/architecture/repository decision OPEN pending evidence.

### B2 — Public specification documents for five materials

**Owner-confirmed:** retain all five materials in investigation scope: Solar Glass; Encapsulant Film (POE/EPE; EVA comparison); Aluminum Frame; TOPCon Solar Cell; Junction Box. Use different data strategies per material based on actual public document availability. Public TDS is not internal purchasing specification or an enterprise acceptance standard. Actual large-scale document collection and benchmark annotation may wait until the corresponding module is developed.

Feasibility classification:
- A: sufficient high-quality public documents → Public Document Benchmark;
- B: documents exist but fields/version metadata incomplete → public + synthetic supplementation;
- C: very limited public documents → synthetic-first, explicitly disclosed;
- D: no reliable source → reconsider that material's demonstration scope.

Status: CONFIRMED.

### B3 — Six-stage ETA data feasibility

**Q1 data strategy:** Real observed data preferred; public proxy and synthetic/assumption data may supplement.

**Q2 model strategy:** Select method per stage based on evidence: statistical baseline, rule-based estimation, ML, or synthetic/proxy distribution. ML only if it beats baseline.

**Q3 insufficient data:** Real data → real-data estimate; public proxy → labeled proxy estimate; synthetic-only → scenario simulation, not a real-world predictive claim; no defensible basis → `UNKNOWN`, no numeric output.

**Q4 inter-stage dependency:** Initial implementation assumes independent stage durations; architecture must support future correlations/common risk factors. Do not invent correlations without evidence.

**Q5 borrowing data:** Hierarchical borrowing: same supplier+route; same route/mode other suppliers; similar routes; proxy/synthetic. Preserve provenance and evaluate cross-supplier/cross-route generalization.

**Q6 study depth:** Deep feasibility study for all six stages, including actual availability, historical coverage, fields, timestamp/label quality, entity association, cost/licensing, baseline feasibility, and future Spike plan. No large-scale data download/cleaning/annotation in scope-design phase.

Stages: Supplier Manufacturing; Origin Inland Transportation; Export Customs; Ocean/Air Transportation; Import Customs; Destination Inland Transportation.

Status: CONFIRMED.

### B4 — Core business data strategy

| Decision | Owner choice | Confirmed direction |
|---|---|---|
| Q1 data source strategy | C | Public data + synthetic business data + expert/domain knowledge |
| Q2 entity linkage | B | Complete end-to-end relationship across PO, Shipment, receipt, IQC/QA, and available inventory |
| Q3 synthetic realism | C | Industry/business logic + exception scenarios + ground truth |
| Q4 data model scope | B | Complete product business data model, not full ERP |
| Q5 public data use | B | Public verified data as factual base; synthetic records fill enterprise transaction gaps |
| Q6 synthetic generation | B | Configurable Python Synthetic Data Generator |
| Q7 provenance granularity | B | Record-level provenance plus field-level lineage for important fields |
| Q8 versioning | B | Version important data, generator settings, inputs, predictions, and model/config artifacts |
| Q9 data quality | B | Schema validation + business-rule validation; leave room for broader framework later |

Additional constraints: Generator must support seed/reproducibility, configurable volumes/scenarios, referential integrity, ground truth, and explicit provenance. Expert knowledge is not an observed enterprise record. Public supplier identity does not imply access to that supplier's PO/shipment/IQC records.

Status: CONFIRMED.

### B5 — Infrastructure and operations

| Decision | Owner choice | Confirmed direction |
|---|---|---|
| Q1 infrastructure cost | B | Free-tier-first; paid service/upgrade requires prior owner approval |
| Q2 frontend | A | Cloudflare Pages primary; Cloud Run fallback |
| Q3 background processing | B | Scheduled + event-triggered hybrid; only affected shipments/stages recalculated |

Cost guardrails: scale to zero; maximum instances; budget alerts; no assumption that alerts automatically stop spend; long jobs off request path; disable schedule/live functions when needed. Verify all current quotas and regional costs.

Status: CONFIRMED direction; actual cost/quotas VERIFY.

### B6 — AI model and API

| Decision | Owner choice | Confirmed direction |
|---|---|---|
| Q1 LLM | A | Fixed GPT-6 Luna (`gpt-6-luna`); no automatic multi-provider fallback initially |
| Q2 Embedding | B | Hosted API first, preserve Local Embedding capability; compare OpenAI small vs BGE-M3; large only if needed |
| Q3 API outage/quota | B | Graceful Degradation; keep deterministic/non-LLM functions and Replay demo working |

Budget: initial LLM API ceiling US$5. Application-level usage caps and per-agent token/cost tracking required. If fixed model unavailable or inaccessible, stop and report blocker; do not silently substitute another paid model.

Status: CONFIRMED direction; model access, API feature support, live price/limits and spend controls VERIFY.

## C. Prior ADRs retained from original brief

| ADR | Decision | Current status / note |
|---|---|---|
| ADR-001 | Imaginary customer; public + synthetic data, transparently disclosed | Superseded/refined by B4 hybrid public + synthetic + expert strategy; CONFIRMED |
| ADR-002 | External OpenAI LLM API, GPT-6 Luna | CONFIRMED; fixed model choice refined by B6 |
| ADR-003 | Internal/reference specification documents + RAG → approved structured requirements | CONFIRMED |
| ADR-004 | Deterministic rule engine for numeric comparison; LLM reads/extracts/explains | CONFIRMED by A5/spec design |
| ADR-005 | Initial document ingestion supports digital PDF and Excel; OCR deferred | CONFIRMED |
| ADR-006 | Synthetic COA from public TDS with injected known defects and ground truth | CONFIRMED |
| ADR-007 | Destination Taiwan | CONFIRMED |
| ADR-008 | Real data preferred; proxy/synthetic where needed with disclosure | CONFIRMED/refined by B3/B4 |
| ADR-009 | Original two-week / week-3–4 delivery proposal | Do not treat the schedule as a hard scope limit; user explicitly wants full project scope with dependency-based execution |
| ADR-010 | Near-zero long-term fixed infrastructure; US$5 LLM API budget | CONFIRMED/refined by B5/B6 |
| ADR-011 | Replay by default; invite/account gated live LLM with quotas and kill switch | CONFIRMED |
| ADR-012 | Email notification channel | CONFIRMED |
| ADR-013 | Neon Free PostgreSQL + pgvector | CONFIRMED direction; capacity/limits VERIFY |
| ADR-014 | Original Cloudflare Pages + Render + Neon recommendation | Superseded: current owner decision is Cloud Run backend + Cloudflare Pages frontend + Neon; Render is not primary |
| ADR-015 | Separate AIS collector repo and start collection | Superseded pending B1; do not assume AIS collector is retained or active |
| ADR-016 | Stage-based ETA distributions and event-driven updates | CONFIRMED/refined by B3 |

## D. Change control

1. Claude Code MUST preserve all CONFIRMED decisions.
2. A technical constraint does not authorize silent scope/architecture substitution.
3. If a confirmed decision is infeasible, document evidence, impact, alternatives, and ask the owner before changing it.
4. Record new decisions with ID, date, context, selected option, rejected options, consequences, and validation status.
5. Distinguish decision completion from technical verification completion.

## E. Decisions recorded after the baseline

New decisions are appended here with date and status; earlier rows above are not edited. Detailed records live in `docs/decisions/`.

| ID | Date | Decision | Supersedes / refines | Status |
|---|---|---|---|---|
| ADR-017 | 2026-12-15 | Single repository `material-supply-assurance` organised as **Monorepo + Modular Services** (`apps/`, `services/`, `packages/`, `modules/`, `data/`, `docs/`). Logistics data collection is developed as the independent service `services/logistics-collector/` with shared contracts in `packages/logistics-contracts/`. The separate `ais-collector` repository (no collector code; research only) is no longer maintained. AIS is an optional provider; planned phase-1 providers are Taiwan port XML and MPB dataset 99641. No monorepo build tool. Detail: [`docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md`](docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md). | Resolves the PROVISIONAL repository/collector structure in A1 and the repository question in B1; ADR-015 remains superseded. B1 source/architecture evidence gates and all authorization gates are unchanged. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-018 | 2026-12-15 | Development tooling and contracts: **D1** Python 3.12 with `uv` per component (`pyproject.toml` + `uv.lock` per component), `pytest`, `ruff`, `mypy`; **D2** Pydantic v2 models are the source of truth for shared contracts, with exported JSON Schema for non-Python consumers; **D7** GitHub Actions CI running offline lint/type/unit tests only (no secrets, no paid API calls). Source: `docs/planning/DEVELOPMENT_PLAN.md` §3 proposals accepted by Owner. | Implements AGENTS.md §12.3 per-component dependency rule; no monorepo tool. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-019 | 2026-12-15 | **D8** The synthetic data generator (PROJECT_SCOPE.md §3.4) lives in `packages/synthetic-data` (import `synthetic_data`). It consumes `packages/domain-contracts`, emits `SYNTHETIC` records plus separate ground-truth tables and an assumption manifest, and contains no ETA / risk / compliance logic. Generated datasets are written under `data/synthetic/` (git-ignored). **Quality bar:** components target near-enterprise scale and robustness (Owner instruction: 準企業級, not MVP) within approved scope. | Places P2 within ADR-017 layout; does not change scope or gates. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-020 | 2026-12-15 | **Shortage optimistic bound.** Next to the conservative shortage probability (open supply without a usable Available-to-Use ETA is not assumed to arrive), `ShortageForecast` carries `*_optimistic` fields that ASSUME such supply becomes available on its PO line required date (next day if overdue). Both are shown; the assumption text travels with every record. Evidence: `docs/validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md` (SYNTHETIC: conservative 57.1% / optimistic 30.2% / observed 32.5% on UNKNOWN-supply pairs). | Refines PROJECT_SCOPE.md §7 outputs; risk bands remain illustrative; no calibration claim. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-021 | 2026-12-15 | **Four-eyes approval of specification requirements.** Default ON: the approver must not have created or edited the requirement content. The single-operator **demo profile turns it OFF**; a self-approval is then annotated in the `RequirementAudit` record (`four-eyes disabled (demo profile, ADR-021)`), so the trail shows the control was off. All other workflow rules (human-only transitions, edit reasons, immutable APPROVED) stay on in every profile. | Implements PROJECT_SCOPE.md §5.1 steps 4 and 7; production profile keeps four-eyes ON. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-022 | 2026-12-15 | **Development process rules.** Owner instructions recorded in `AGENTS.md`: §8.1 parallel development with subagents (main agent analyses, discusses with the Owner, delegates only planned work; shared files and contracts main-agent only); §10.1 `CODING_AGENT_LOG.md` updated after every stage; §10.2 stage documentation in `docs/development/`; §11 reporting language (terminal reports in Traditional Chinese, repository documents in English). | Process only; no scope, architecture or gate change. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-023 | 2026-12-15 | **P0 decisions D3–D6** (`docs/planning/DEVELOPMENT_PLAN.md` §3): **D3** FastAPI is the backend framework (`apps/backend`). **D4** `apps/backend` holds the API and orchestration entry points; LangGraph agent graphs live under `modules/<module>/agents`; shared ML utilities go to `packages/` only when actually shared. **D5** the US$5 ceiling covers LLM **and** embedding API calls together; the application global cap is US$4.50 (`packages/llm-gateway/config/budget.example.toml`). **D6** scratch files under `tmp/` are git-ignored; a report the Owner asks for is committed only on request. | Resolves Stage 0 C6 (FastAPI) and C8 (embedding budget scope); no scope change. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-024 | 2026-12-15 | **Local environment authorizations.** (a) Local PostgreSQL with pgvector installed on the development machine (localhost only; no cloud resource). (b) BGE-M3 (`BAAI/bge-m3`, MIT licence, revision pinned) downloaded to the git-ignored `data/models/` for the V9 retrieval comparison and as the local-embedding capability of B6 Q2. (c) API key handling: a temporary OpenAI key is supplied by the Owner in `~/.config/material-supply-assurance/secrets.env` (outside the repository, mode 600); the kill switch stays ON until a specific V7/V8/V9 run is authorized with its cost estimate. (d) Public Taiwan logistics data (TWPort XML, MPB dataset 99641): evaluate whether it can serve directly as a REAL_OBSERVED / PUBLIC_PROXY project data source, using small samples only, before any collector is built. | Does not authorize paid API calls, cloud resources, or long-running collection. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-025 | 2026-12-15 | **PyTorch (CPU) installation authorized** for running BGE-M3 locally (P3-WP3). Owner asked for the `msa_dev` retrieval design to be presented before any table is created (`docs/architecture/RETRIEVAL_STORAGE_PROPOSAL.md`, PROPOSAL). Parallel split approved: T2 (MPB 99641 profiling in a new `services/logistics-collector` component) and T4 (backend skeleton) delegated to subagents, T1 by the main agent. | No DDL, paid API or cloud resource authorized. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-026 | 2026-12-15 | **Persistence and retrieval storage** (Owner: "1–9 as recommended"). (1) Retrieval schema per `docs/architecture/RETRIEVAL_STORAGE_PROPOSAL.md`: one embedding table per model version, insert-only. (2)+(5) Migrations: **Alembic with hand-written SQL only** (no autogenerate, no ORM models); one environment per writer component. (3)+(6) `msa_dev` holds **SYNTHETIC / development data only**; REAL_OBSERVED or PUBLIC_PROXY documents and records go to a separate database later. (4) Schemas and roles per writer: `core`, `work`, `audit`, `prediction`, `logistics` + `logistics_api` views, `llm_ledger`, `retrieval`, plus (8) a separate `agent_state` schema for LangGraph checkpoints. (7) `audit.event` is append-only with a **SHA-256 hash chain** for tamper evidence. (9) Roles and schemas may be created in the local `msa_dev` database. Business tables are added with the features that use them. **MPB 99641:** the 26 low-volume months are **excluded** from analyses and calibration until explained. | Local database only; no cloud resource. The `logistics` schema gets no tables until `packages/logistics-contracts` is authorized. | CONFIRMED (Owner instruction 2026-12-15) |
| ADR-027 | 2026-12-16 | Owner authorized offline T5 and T6. For V9 retrieval evaluation, use `Recall@5` as the primary `document` metric and `Precision@5` as the primary `family` task metric; also report diagnostic k values. A8's tiered Retrieval Recall@k framework remains in force, and numerical thresholds remain provisional pending benchmark calibration. | This fixes the metric definition for the two retrieval tasks without authorizing paid V9 API calls or changing A8 thresholds. | CONFIRMED (Owner instruction 2026-12-16) |
| ADR-028 | 2026-12-16 | Owner authorized P5-WP1: implement and test the versioned local logistics-event shared contract after the Stage 2 evidence review. Scope is Pydantic v2 models, exported JSON Schema, and synthetic/documented fixture-shape tests in `packages/logistics-contracts`. | Resolves the package README's separate final-schema gate. Continuous collection, new database objects, paid APIs and live shipment linkage remain outside this authorization. | CONFIRMED (Owner instruction 2026-12-16) |
| ADR-029 | 2026-12-17 | Owner selected Stage 3A option C: sequential P5-WP4 offline candidate intake, synthetic-only local collector persistence/freshness, and a bounded Kaohsiung TWPort type 5/6/7 observation (at most 48 hours, 24 attempted requests, four per feed per UTC day). The local collector login uses a secret outside Git. Detail: [`docs/decisions/ADR-029-bounded-stage-3a-observation.md`](docs/decisions/ADR-029-bounded-stage-3a-observation.md). | Refines ADR-024/028's collection gate for this bounded observation only. No other port, longer collection, paid call, cloud deployment or public-data write to `msa_dev` is authorized. | CONFIRMED (Owner instruction 2026-12-17) |
| ADR-030 | 2026-12-19 / 2026-12-20 | **SPEC corpus v3** (Owner answers to `docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md` §7). (1a) A buyer CTQ register defines the key indicators to extract; extraction is target-list based. (2a) Nine genres, 1–60 pages; `small` (~135 documents) first, `standard` (~600) after validation. (3a) Scan/OCR realism: Augraphy (MIT) and Tesseract 5 (Apache-2.0, system package `tesseract-ocr` with `eng`, `chi_sim`, `chi_tra`), via the optional `scan` extra of `packages/synthetic-data` (augraphy, pytesseract Apache-2.0, pypdfium2 BSD-3/Apache-2.0); scanned variants for all hard-tier and about 20 % of realistic-tier PDFs, each with image-only and OCR-text-layer twins. (4a) Public specification PDFs kept locally (git-ignored) as a Public Document Benchmark with a committed ledger; agent-annotated, not expert-reviewed. (5) The NY DPS reference is not required. Everything generated stays `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED`. Details: `docs/development/26_SPEC_CORPUS_V3_P3.md`. | Refines ADR-019 (synthetic generator scope) and the v2 SPEC work (stage 25) | CONFIRMED |
| ADR-031 | 2026-12-20 | **SPEC corpus v3.1: layout diversity and holdout split** (Owner answers 1a and 2a after reviewing v3.0 samples). (1a) Before Phase D, v3 gains two to five layout families per genre, a module bill-of-materials genre covering all five materials, CTQs dispersed across long documents (scattered clauses, cross-referenced annexes, supersession, notes), varied filler with distractor numbers, a page mix closer to real documents (about 35–40 % of PDFs with 10 pages or more, about 25–30 % with one page, some with 40 or more) and diversity metrics in the manifest. (2a) About 20 % of layout families (6 of 30) and a separate seed form a holdout split used only for final evaluation; Phase D development must not use it. Corpus version 3.1.0; still `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED`. Details: `docs/development/26_SPEC_CORPUS_V3_P3.md`, `docs/validation/SPEC_CORPUS_V3_1_SYNTHETIC.md`. | Extends ADR-030 (2a corpus shape) | CONFIRMED |
| ADR-032 | 2026-12-20 | **SPEC Phase D input scope and citations** (Owner answers after CA-056 discussion). (1) OCR option 1: Phase D extraction reads digital documents and the OCR-text-layer scanned twins through their existing text layer only; `modules/spec_compliance` does not call an OCR engine. Image-only twins must be reported as "no text layer; needs human review or OCR" with no extracted value. ADR-005 (OCR deferred) is unchanged; adding OCR to the extractor needs a new Owner decision. (2) Order: commit v3.1, then corpus v3.2 adds to the truth, for every fact, the section path (heading chain) and clause / table / note / annex label, before Phase D starts. Phase D outputs and scores page, section and quoted text span as citations, separately from value accuracy. (3) Reference chains are recorded: when a value is reached through a pointer ("see clause 1.4.2", "see Note n", annex cross-reference, amendment or annex override), the truth and the extractor output carry both the value location and every pointing location. Adding a `section` (or similar) field to the shared `EvidenceRef` contract is a contract change and needs Owner review before it is made. | Extends ADR-030, ADR-031; keeps ADR-005 | CONFIRMED |
| ADR-033 | 2026-12-20 | **SPEC corpus v3.1 coverage audit, challenge batches and pinned benchmark splits** (Owner task "Synthetic SPEC Dataset Coverage Audit & Incremental Expansion" and instruction to proceed after review when nothing needs separate authorization). A read-only audit (`tmp/SPEC_SYNTHETIC_COVERAGE_AUDIT.md`, local) found: dev and holdout share byte-identical documents (11 small, 50 standard: drawings and an amendment notice that do not depend on the world seed) and all doc ids; PLACEHOLDER has 1 fact, missing units and references to a missing attachment are absent, XLSX is thin, and there is no scanned holdout. Without regenerating any existing corpus: (1) two challenge batches built by the existing builders plus targeted IR transforms (`corpus-v3-challenge`; dev seed 2001, holdout seed 3001, 30 documents each, batch ids `V3C-dev-2001` / `V3C-holdout-3001`); state meanings unchanged: placeholders are PLACEHOLDER, missing attachments are DELEGATED with nuisance `MISSING_ATTACHMENT`, missing units are STATED with nuisance `UNIT_MISSING` and no `unit_as_written`. (2) Scan twins of the small holdout with the existing command (scan seed 1001). (3) A pinned, deterministic split file `docs/data/spec_v3_benchmark_splits.json` (`corpus-v3-splits`): regression set (dev-derived, tuning allowed), fixed synthetic holdout (small holdout minus dev-identical documents, topped up from the standard holdout, plus a rare CONFLICT stratum), holdout challenge and holdout OCR (score once, no tuning); documents are identified by corpus, doc id and SHA-256; every source manifest hash is pinned. (4) The locator verifier now also checks PLACEHOLDER tokens. (5) A latent generator bug (typical-value column written in a different unit from its unit cell) is fixed without changing RNG use: the persisted small corpora and the standard holdout stay byte-identical; one standard-dev document (`V3-AF-DS-07-S01`, truth unchanged) differs, and the standard corpora are now persisted from the corrected build. Deferred as larger changes: Traditional-Chinese-only documents, full-revision supersession chains, a blur profile. Public document benchmark unchanged. | Extends ADR-031, ADR-032 | CONFIRMED |
| ADR-034 | 2026-12-21 | **SPEC MVP milestone definition** (Owner approved the 13-step plan proposed on 2026-12-21; direction of the same day: SPEC reading becomes one feature of the Owner's existing GCP-hosted website). The SPEC MVP is reached when all of these hold: (1) multi-format parsing of uploaded PDF, Word DOCX, Excel XLSX and CSV (CSV in UTF-8 / UTF-8 BOM / cp950); (2) material family detection with user confirmation: the system proposes the family (several for a multi-material document), a named user confirms or picks registered materials, with an audit trail; extraction runs only after confirmation; (3) rule-based CTQ extraction 0.2.0 (multi-lot COA guard, unseen-layout robustness) scored on a new, once-only holdout; (4) RAG retrieval evaluation (structure-aware chunks; BM25, BGE-M3 dense, hybrid) against v3.2 truth locations, no LLM; (5) LLM fallback for unresolved fields, compared on the same splits (V8; each paid run separately approved, ADR-023); (6) extracted values wired to the deterministic compliance rule engine; (7) human review flow draft -> confirmed -> authoritative with audit (P8-WP2); (8) backend API; (9) front end integrated into the Owner's website (needs the site's technology details); (10) authentication, reusing the site's accounts if suitable (Owner decision); (11) GCP deployment (for example Cloud Run, Cloud SQL with pgvector, Cloud Storage); (12) acceptance on real documents labelled by qualified annotators; (13) security and cost acceptance (quotas, kill switch, no restricted data to external providers). This is a milestone inside the approved scope, not a reduction of it (AGENTS.md §3) and not an authorization: steps 5, 9-13 keep their own gates (paid API, identity, deployment, billable cloud, real documents) and each needs Owner approval before it starts. Synthetic results never establish real-world accuracy. | Refines PROJECT_SCOPE §5.1 (adds DOCX / CSV input and material confirmation); ADR-030 to ADR-033 | CONFIRMED |
| ADR-035 | 2026-12-22 | **SPEC MVP step 6: retrieval choice, `EvidenceRef.section`, plausibility check and a local page design** (Owner answered "照建議開始做步驟 6，接上規則引擎" to options 1a, 2a, 3a, and authorized page design). (1) Stated values use section chunks + BM25; delegated requirements use the reference rules; dense retrieval stays an option. (2) The shared `EvidenceRef` gets an optional `section` (heading path); domain contracts 0.6.0, additive; a section alone is not a locator. This closes the contract review left open by ADR-032. (3) Values outside an assumed plausible physical range go to human review, are never corrected automatically and never become FAIL; the ranges are separate from acceptance limits. (4) A SPEC page may be designed as a local version; it is connected to the Owner's website only after the local MVP is finished. Deployment, authentication and paid APIs stay gated (ADR-034). | Refines ADR-032, ADR-034 | CONFIRMED |
| ADR-036 | 2026-12-22 | **SPEC MVP steps 7–8 as a local version; units month and %/degC** (Owner answered "1.A 2.A"). (1a) `MeasureUnit` gains `month` and `%/degC`; domain contracts 0.7.0, additive; replay artifact rebuilt. (2a) The human review flow and backend API are built as a local version, so the page can upload, store reviews and re-evaluate. Data is kept in local files; the database schema does not change. Implementation details (append-only events with a hash chain, loopback-only access, self-declared names, sign-off that is not a QA verdict, no real supplier documents) are in `docs/development/27_SPEC_MVP_P3.md` §3. Deployment, authentication, real documents and paid APIs stay gated (ADR-034). | Refines ADR-034, ADR-035; ADR-021 four-eyes rule applied | CONFIRMED |
