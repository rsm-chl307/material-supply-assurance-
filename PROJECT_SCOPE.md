# Material Supply Assurance Platform — Project Scope

- Product name: **Material Supply Assurance Platform**
- Chinese name: **原物料供應保障平台**
- Status: Owner decisions A1–A9 and B1–B6 consolidated; technical/data validations remain open.
- Scope baseline: consolidated from the original Project Brief dated 2026-12-15 and subsequent owner decisions in the scope-design conversation.
- Audience: project owner, Claude Code, future contributors.
- Normative language: **MUST** = mandatory; **SHOULD** = recommended unless a documented reason; **MAY** = optional.

## 1. Product purpose

The platform is an inbound material assurance and decision-support product. It answers three operational questions:

1. Does the incoming material comply with applicable specifications?
2. Where is the material / shipment now, and when is it expected to arrive?
3. When will the received material actually become available for production use?

The product connects material/specification compliance, inbound logistics, ETA uncertainty, inventory availability, shortage exposure, event intelligence, and human-reviewed actions. It is not a full ERP, MRP, TMS, WMS, or autonomous procurement system.

**Direction since 2026-12-31 (ADR-071, CONFIRMED):** the product is a daily tool for supplier follow-up. Primary users are the **buyer** ("Supplier replies") and the **material controller** ("Materials to chase today"); see `docs/planning/PRODUCT_DIRECTION.md`. Where this document sets another priority, ADR-071 applies: the specification check is one function of the buyer platform, management views are a meeting mode, and arrival-time prediction (§6) is paused. The other sections stay valid for their subject.

**Validation console (ADR-074/075, CONFIRMED):** a local-only ERP simulator changes SYNTHETIC rows in `msa_erp_demo` to verify the pipeline, shortage list and meeting mode. Its API is a separate process; the follow-up website offers the interface only in local follow-up mode. The backend remains read-only. This does not expand the product into a full ERP. The follow-up API can explicitly refresh its stored ERP morning after a pipeline run and reports the day read and whether its snapshot changed.

**Mail flow (ADR-076, CONFIRMED):** supplier mails from a local test mailbox start the work of the buyer: order comparison, specification check and drafts. A person sends, and only to a local outbox. The Control Tower is reduced to a production trial on the simulated ERP (designed, not built).

### 1.1 Primary users and use cases

| Role | Primary need |
|---|---|
| Procurement / Buyer | Identify late inbound materials and decide whether follow-up or mitigation is needed. |
| QA / Quality | Review supplier documents and COA results against approved material requirements. |
| Production / Material Control | Understand when materials become usable and whether shortages threaten production. |
| Management | Review concise daily summaries, exceptions, and material risks. |

Primary notification channel: **Email**.

### 1.2 Product capabilities

1. **Spec Compliance** — retrieve applicable specification clauses, extract structured requirements, compare supplier documents/COAs using deterministic rules, show evidence and exceptions.
2. **Inbound ETA Intelligence** — estimate stage-level and end-to-end arrival distributions; update predictions when relevant milestones/events arrive.
3. **Material Availability & Shortage Risk** — combine inbound availability with inventory and demand inputs to estimate shortage exposure.
4. **Event Intelligence** — identify external/logistics events, assess evidence and impact, match affected shipments, and trigger scoped recalculation.
5. **Action Recommendation** — generate explainable, rule-based mitigation options; never autonomously execute procurement or supplier changes.
6. **Copilot / Agent interface** — answer user questions and orchestrate specialized workflows using approved tools and evidence.

## 2. Product prototype and material scope

### 2.1 Product configuration

Prototype product: **crystalline-silicon solar PV module**, module manufacturing, **N-type TOPCon**, glass-glass bifacial configuration.

Primary encapsulant configuration: front-side POE and rear-side EPE. EVA is retained as a comparison/test material, not the primary BOM material. EPE is an EVA-POE-EVA multilayer co-extruded film and MUST NOT be treated as identical to EVA or POE.

### 2.2 Five materials in the initial investigation scope

1. Solar Glass
2. Encapsulant Film — POE/EPE, with EVA as comparison
3. Aluminum Frame
4. TOPCon Solar Cell
5. Junction Box

For the specification review only, an administrator may add further materials; the first is backsheet (ADR-046, 2026-12-24, local stages M1 to M3). ETA, shortage and purchasing keep the five.

The five materials remain in scope even if public-document availability differs. Each material may use a different evidence strategy. Public TDS/specification documents are technical reference material and MUST NOT be represented as a customer's confidential internal purchasing specification or acceptance standard.

Example technical fields to investigate include glass thickness/transmittance/iron content/mechanical strength; encapsulant thickness/density/transmittance/crosslinking/resistivity; frame alloy/dimensions/tolerances/surface treatment/mechanical properties; cell efficiency/dimensions/electrical properties; and junction-box ratings/IP protection/contact resistance/weather resistance. Exact field sets are to be confirmed from credible documents and domain review.

### 2.3 Document types

- Initial supplier input support: digitally generated PDF and Excel.
- Scanned documents/OCR: explicitly deferred to a later extension; do not make OCR a prerequisite for the initial pipeline.
- COA evaluation data: derive synthetic COAs from public TDS/specification baselines and inject known defects with explicit ground truth.

## 3. Data policy and provenance

### 3.1 Source classes

Every dataset/record MUST be distinguishable as one of:

- `REAL_OBSERVED`: observed real-world operational data with provenance and permission.
- `PUBLIC_PROXY`: public information used as a proxy/reference, not necessarily a direct observation of the target enterprise process.
- `SYNTHETIC`: generated data or assumption-based data.

Do not blend these categories in reporting in a way that implies synthetic or proxy records are real enterprise history. Synthetic-data results can validate pipeline correctness and controlled scenario behavior; they do not establish real-world predictive validity.

### 3.2 Core business data strategy

Use a hybrid strategy: public verifiable information + synthetic enterprise transactions + expert/domain knowledge. Public sources can ground material properties, supplier profiles, ports/routes, and public logistics information. Enterprise-specific PO, shipment-to-PO relationships, inventory, goods receipt, IQC, QA release, and internal demand are expected to require synthetic records unless real permitted data becomes available.

Expert knowledge may inform business rules and plausibility checks. Verbal expert input MUST NOT be represented as a company record, confidential internal document, or measured historical observation.

### 3.3 Provenance granularity

At minimum, each record/entity MUST carry provenance metadata such as:

- `data_origin` (`UNVERIFIED`, `REAL_OBSERVED`, `PUBLIC_PROXY`, `SYNTHETIC`); `UNVERIFIED` is for an uploaded file whose evidence class has not been established and must not be blended into the other three classes.
- `source_reference` / source URL or source-document identifier where applicable
- `generated_by` and generator version for generated records
- `created_at` / observation time where relevant
- confidence/quality metadata where meaningful

Important prediction and quality fields (e.g. actual arrival/completion timestamps, ETA inputs/outputs, COA result, IQC result) SHOULD support field-level source lineage. Do not invent a numerical confidence score where no calibrated method exists.

### 3.4 Synthetic data generator

Build a configurable Python Synthetic Data Generator rather than relying only on one-off CSV files or an enterprise simulator. It MUST support:

- deterministic seed/reproducibility;
- configurable entity and transaction volumes;
- configurable normal and exception scenarios;
- realistic foreign-key and quantity relationships;
- explicit ground-truth labels for injected defects/events;
- generator/version and assumption manifests;
- output provenance marking.

Include normal operations and exceptions such as supplier manufacturing delay, partial shipment, shipment delay, customs hold, port/route disruption, material nonconformance, partial receipt, IQC failure/retest, QA release delay, and inventory shortage. Do not build a full ERP simulator.

## 4. Core business data model

Adopt a complete business data model for this product scope, but do not expand into a full ERP. Core entities and relationships SHOULD cover:

- Supplier and Supplier–Material / sourcing relationships;
- Material, Material Specification, specification versions and applicability/exception clauses;
- Plant / destination and material-plant applicability;
- PO and PO Line;
- Shipment and Shipment Line, supporting one PO line split across multiple shipments and partial arrivals;
- Logistics Event / milestone, linked to shipment and stage;
- Goods Receipt / receipt line;
- IQC Inspection / result and QA Release;
- Inventory Snapshot / available quantity and status;
- Demand Plan inputs;
- ETA Prediction and prediction history/version;
- Risk Event, evidence, affected entities/shipments;
- Action Recommendation and approval/audit records.

The PO/PO Line is the prediction lifecycle starting point. Shipment/Shipment Line is the logistics-tracking core. A Shipment Line is predicted individually; PO-level views aggregate the split quantities. Physical arrival and usable availability are separate states.

### 4.1 End-to-end relationship

`Supplier / Material Master → PO / PO Line → Shipment / Shipment Line → Goods Receipt → IQC / QA Release → Available Inventory`

The chain must preserve identity and quantity reconciliation. Partial shipments, partial receipts, failed/retested IQC, and staged QA release must be representable.

### 4.2 Demand interface

Demand Planning is an upstream, replaceable input rather than a full demand-forecasting product in this scope. Standardized demand input fields:

- `Plant_ID`
- `Material_ID`
- `Required_Date`
- `Required_Quantity`
- `Unit`
- `Demand_Source`
- `Scenario_ID`

Demand categories: Confirmed Demand, Forecast Demand, Scenario Demand. Do not add a separate probabilistic demand forecasting model unless separately approved.

## 5. Spec Compliance scope

### 5.1 Functional pipeline

1. Parse digital PDF/Excel supplier and specification documents.
2. Retrieve applicable internal/reference clauses using RAG.
3. Extract requirements into a structured specification table.
4. Require review/approval of structured requirements before they become authoritative rule inputs.
5. Normalize units and compare numeric values using deterministic code/rule engine.
6. Produce pass/fail/needs-review outcomes with source evidence, clause references, and explanations.
7. Support exception clauses, specification versions, and audit trail for human edits.

LLM is responsible for document understanding, extraction assistance, and explanation. Deterministic code is responsible for unit normalization, boundary handling, and numeric compliance decisions. LLM MUST NOT independently decide numeric pass/fail.

### 5.2 Retrieval and evaluation

- Document parsing should be layout-aware.
- Chunk by structure/sections/tables; evaluate fixed, recursive, and structure-aware strategies where useful.
- Retrieval baseline: BM25 + dense vector search (Hybrid Search) with pgvector.
- Reranker is not included initially; introduce only if retrieval benchmark fails the agreed quality gate.
- Embedding candidate: OpenAI `text-embedding-3-small`; comparison: BGE-M3; evaluate `text-embedding-3-large` only if quality is insufficient.
- Language requirements: English source documents and Traditional Chinese user queries.

Evaluation sets:
- Synthetic Benchmark: required.
- Public Document Benchmark: required.
- Expert-reviewed Challenge Set: conditional; do not label as expert-reviewed unless a domain expert actually reviews and labels it. It is not an initial CI gate.

### 5.3 Tiered quality gates

Initial targets below are proposed starting thresholds, not validated industry standards. Calibrate them using the benchmark.

For V9, the Owner selected `Recall@5` as the primary `document` retrieval metric and `Precision@5` as the primary `family` task metric (2026-12-16, ADR-027). The latter is a separate task metric; it does not replace the tiered Retrieval Recall@k gate or set a new numerical threshold. Continue to report diagnostic k values and keep public and synthetic sets separate.

| Metric | Critical | Target | Stretch |
|---|---:|---:|---:|
| Retrieval Recall@k | ≥85% | ≥95% | ≥98% |
| Extraction Precision | ≥75% | ≥85% | ≥95% |
| Key-field F1 | ≥85% | ≥90% | ≥95% |
| Evidence citation accuracy | ≥90% | ≥95% | ≥98% |
| Missing critical data falsely marked Pass | 0 | 0 | 0 |
| Unit and boundary tests | 100% | 100% | 100% |

Critical metrics cannot be averaged away by stronger scores elsewhere. Missing critical evidence must result in `UNKNOWN` / `NEEDS_REVIEW`, not Pass. QA retains final compliance authority. Human edits require reason and audit trail. Synthetic and public-document benchmark results must be reported separately.

### 5.4 SPEC MVP milestone (ADR-034, 2026-12-21)

SPEC reading will be one feature of the Owner's GCP-hosted website. Users upload PDF, Word DOCX, Excel XLSX or CSV; the system proposes the material family and a named user confirms it or picks registered materials before extraction. The MVP is reached when the 13 steps of ADR-034 hold: multi-format parsing, material confirmation, rule-based extraction 0.2.0, RAG retrieval evaluation, gated LLM fallback, rule-engine wiring, human review flow, backend API, website front end, authentication, GCP deployment, real-document acceptance and security / cost acceptance. Steps that involve paid APIs, identity, deployment, billable cloud resources or real documents remain gated and need separate Owner approval.

Owner approval on 2026-12-23 permits local visitor uploads without choosing an evidence class. Such uploads are `UNVERIFIED`; this does not establish real-document accuracy or approve public deployment, external AI calls, or use of confidential files.

Extraction boundary (ADR-039, 2026-12-22): a value counts only if everything in and beside its row is understood; anything else goes to a person. Extractor 0.4.0 was the last planned rule version; its stopping conditions are in ADR-039. Extractor 0.5.0 (ADR-048, 2026-12-24) corrects errors found in real documents.

## 6. Inbound ETA Intelligence

### 6.1 Prediction targets and lifecycle

Two separate targets:

1. **Physical Arrival ETA** — material physically arrives at the destination facility.
2. **Available-to-Use ETA** — material is received, required IQC/QA activities are completed, and the material is released for production use.

Available-to-Use ETA is the primary business KPI. Evaluate the two targets independently. PO/PO Line starts prediction; Shipment/Shipment Line becomes the logistics tracking unit. Support split shipments and partial quantities.

### 6.2 Six prediction stages

1. Supplier Manufacturing
2. Origin Inland Transportation
3. Export Customs
4. Ocean / Air Transportation
5. Import Customs
6. Destination Inland Transportation

All six stages remain in the product architecture. The stage method is selected independently based on evidence and data sufficiency: statistical baseline, rule-based estimation, machine learning, or an explicitly labeled proxy/synthetic distribution. ML may only be selected if it outperforms the relevant baseline on valid held-out evaluation.

### 6.3 Data policy for ETA

Real observed data is preferred; public/proxy data may supplement; synthetic/assumption-based data may fill gaps for simulation. The scope phase defines source candidates, fields, label quality, constraints, and validation plans. Large-scale download, cleaning, annotation, and benchmark construction can be deferred until the corresponding module is implemented.

If data is sparse, use hierarchical data borrowing:

1. same supplier + same route;
2. same route + same transport mode, other suppliers;
3. similar routes;
4. public proxy / synthetic assumptions.

Preserve source level and test cross-supplier/cross-route generalization. Borrowed data must not be silently treated as supplier-specific observations.

Output behavior under insufficient evidence:

- adequate real data: real-data estimate;
- public proxy only: proxy estimate with explicit limitation;
- synthetic only: scenario/simulation estimate, not a real-world forecast claim;
- no defensible evidence: `UNKNOWN`, no numeric prediction.

Separate **Prediction Availability** (whether a value can be emitted) from **Prediction Reliability** (evidence supporting it). Do not manufacture confidence scores.

### 6.4 Stage dependence and Monte Carlo

Initial implementation assumes stage durations are independent when combining distributions via Monte Carlo. Do not invent correlation coefficients without evidence. Architecture must allow future correlation/dependence modeling and common risk factors (e.g. supplier disruption, port congestion, route disruption, weather disruption). Event propagation should create one shared Risk Event and apply it to affected stages to avoid double counting.

### 6.5 Prediction outputs and update behavior

- Persist P50, P80, P90 and probability of arriving by the required date.
- Persist full distribution/quantiles as needed for downstream Monte Carlo and audit.
- P90 is an output, not a separate initial calibration gate.
- Recalculate when material milestones or relevant events arrive; refresh periodically when no new event exists, according to source freshness and validity.
- Preserve prediction versions, input data versions, model/config versions, timestamps, and data freshness/trust indicators.
- Do not resample already completed stages when recalculating remaining ETA.
- Use Group + Chronological split; do not let the same Shipment cross train/test groups. Add new-supplier/new-route generalization evaluation where feasible.
- Preserve right-censored observations. Start with complete observations for baseline; evaluate survival analysis only if data supports it.

### 6.6 ETA evaluation

Three concise core metrics:

1. MAE for ETA date accuracy.
2. P80 calibration: empirical share arriving no later than predicted P80 should approach 80%.
3. Prediction Interval Width: average P50–P90 interval width.

Use Critical / Target / Stretch levels, but numeric thresholds must be calibrated from real/proxy evidence and must not be invented now. Analyze important subgroups diagnostically without creating excessive independent gates. Baseline must be established before ML; ML must outperform baseline to be adopted.

## 7. Material Shortage Risk and demand

The product provides a simplified material availability/shortage risk layer, not a complete MRP engine. It combines demand inputs, inventory availability, and inbound quantity distributions.

- Grain: Plant × Material × Date, with higher-level aggregation.
- Do not assume inter-plant transfers are feasible unless explicitly modeled.
- Core outputs: Shortage Probability, Expected Shortage Quantity, First Shortage Date, Shortage Duration, Demand Scenario Impact.
- Monte Carlo is the primary probability calculation method.
- Preserve Random Seed, simulation count, model version, input version, and assumptions.
- Model common risk factors and event propagation without double counting.
- Initial illustrative risk bands: Low 0–20%, Medium 20–40%, High 40–70%, Critical 70–100%. These are placeholders requiring calibration, not approved industry thresholds.
- Risk level is primarily based on shortage probability; quantity, date, duration, and material criticality remain separate explanatory indicators.

## 8. Event Intelligence

Event Intelligence monitors permitted external information, extracts candidate events, evaluates evidence, identifies potentially affected shipments/stages, and triggers scoped ETA/risk recalculation.

- LLM extracts event information; deterministic rules calculate evidence scores and enforce business constraints.
- Separate Event Confidence from Impact Confidence.
- Evidence dimensions: Source Authority, Evidence Recency, Cross-source Corroboration, Evidence Relevance.
- LLM self-reported confidence is not a calibrated probability.
- Matching design: LLM extraction + replaceable matching engine; initial matching is rule-based. Build manually labeled evaluation data and measure Precision, Recall, false positives, and false negatives.
- If evidence is weak, create a Potential Event; do not directly alter authoritative ETA.
- Recalculate only affected shipments and only unfinished stages.
- Semi-autonomous behavior: routine event processing and ETA updates may be automatic; major/low-confidence/high-impact events and core model parameter changes require human confirmation.

## 9. Action Recommendation

Initial recommendation engine is rule-based and advisory. Candidate actions include supplier follow-up/expediting, changing receiving or IQC priority, assessing alternate supplier/material options, and comparing known lead-time/cost trade-offs.

- Consider known cost, lead time, supplier availability, and business constraints.
- Do not implement full multi-objective procurement optimization.
- Do not autonomously create/modify POs, change suppliers, or execute commercial decisions.
- LLM may explain and communicate options; deterministic rules/calculations determine feasibility and comparisons.
- Human approval remains required for material commercial actions.
- Evaluate both technical correctness and usefulness as business decision support.

## 10. Agent, API, and integration architecture

### 10.1 Agent framework

- Framework: **LangGraph**.
- Architecture: hierarchical Multi-Agent, Supervisor + specialized workflows/subgraphs.
- Supervisor activation: task-based. Simple requests go directly to a dedicated workflow; cross-module tasks invoke Supervisor; external/background events may trigger event-driven workflows.
- Candidate specialist agents: Spec Compliance, ETA Intelligence, Event Intelligence, Shortage Risk, Action Recommendation.
- Shared typed state, persistence/checkpointing, interrupt/resume support where needed.
- Deterministic engines (rules, ETA calculations, Monte Carlo, shortage calculations) remain Python services/functions; do not wrap every deterministic function as an Agent.

### 10.2 Agent write permissions and governance

Hybrid write policy:
- Agents may write non-authoritative Draft / Candidate / Analysis records.
- Authoritative business records require Backend Validation.
- Backend Validation is not automatically Human-in-the-loop.
- Human approval is required for significant/high-impact/low-confidence changes as defined by business policy.
- Preserve audit trail for authoritative changes.
- Separate non-authoritative and authoritative storage/service permissions; do not rely only on a `draft=true` flag.

### 10.3 MCP

MCP is internal-first. Initial MCP server serves internal LangGraph Agents; follow MCP standard and preserve future compatibility with external AI clients (e.g. Claude Desktop), but do not expose it publicly initially.

Candidate tools: `search_specification`, `get_shipment_status`, `get_eta_prediction`, `get_material_shortage_risk`, `create_risk_event`, `submit_action_recommendation`.

Use Read and Controlled Write permissions. Not every function needs MCP; simple internal Python functions may be called directly. All authoritative writes still pass Backend Validation.

### 10.4 API/backend

FastAPI is the intended backend API framework. Dockerized services. Exact service boundaries and deployment wiring are subject to implementation design and validation.

## 11. Infrastructure, security, and cost policy

### 11.1 Deployment decisions

- Primary backend compute: Google Cloud Run, favor `asia-east1` (Taiwan), scale to zero (`min instances = 0`).
- Database/vector store: Neon Free PostgreSQL + pgvector.
- Frontend: Cloudflare Pages primary; Cloud Run is fallback/alternative if needed.
- Background execution: Cloud Run Jobs candidate for long-running/batch workloads.
- Scheduling: Cloud Scheduler candidate; event-driven workflows may use appropriate managed event mechanism after validation.
- Email: Resend first candidate using HTTPS API, Brevo backup. Do not make SMTP the primary integration.
- Docker images and services should remain portable.

These are owner-selected directions, not a guarantee of zero cost or verified production readiness. Verify current quotas, region pricing, billing requirements, quotas, data residency, and terms before deployment.

### 11.2 Cost controls

- Long-term fixed infrastructure spend should be as close to zero as practical.
- Free tiers first. Any paid service or plan upgrade requires explicit owner approval.
- Cloud Run max instances and budget alerts; do not assume alerts automatically stop charges.
- Avoid long-running work inside request handlers; use Jobs/async processing where justified.
- Set LLM API budget ceiling to **US$5** for the approved initial validation scope. Application-level hard usage controls are required in addition to provider billing alerts.
- No automatic fallback to another paid LLM provider.

### 11.3 Demo safety

- Default public demo mode is precomputed Replay; no live LLM call by default.
- Live LLM access requires account or invite code.
- Implement per-invite quota, daily global cap, and one-click live-mode kill switch.
- Replay artifacts must be precomputed, versioned, and reproducible.

### 11.4 Security and operations

- Secrets must be managed outside source control; no API keys in repository, logs, or demo artifacts.
- Apply authentication/rate limiting to live endpoints.
- Log cost/usage per request and agent.
- Use idempotency for external side effects such as email and event ingestion.
- Keep audit logs for approved business mutations.

## 12. Evaluation, testing, and CI/CD

The project must evaluate business outcomes and system correctness, not merely whether an LLM produces plausible text.

Required evaluation categories:

- Parsing and extraction quality;
- retrieval and evidence citation quality;
- rule engine/unit/boundary correctness;
- ETA baseline accuracy and interval calibration;
- event extraction and shipment matching precision/recall;
- shortage simulation and quantity reconciliation;
- recommendation feasibility and traceability;
- API/tool calling correctness and failure handling;
- cost, latency, and graceful-degradation behavior.

Use automated tests for deterministic engines and schema/business rules. CI should run lint, unit/integration tests, and approved evaluation gates. External API evaluation must be explicitly gated and quota-limited; normal CI should not unexpectedly spend paid API credits.

MLOps requirements in full scope: model/config/data versioning, reproducible evaluation, drift monitoring and retraining policy where sufficient real observations exist. Do not claim drift detection or retraining is operational until implemented and tested.

## 13. Delivery sequencing

The scope is the **complete product scope**, not a two-week-only MVP. Implement in dependency order; do not silently remove later capabilities. Exact sprint dates are not committed.

**Current order of work: `docs/planning/PRODUCT_DIRECTION.md` §7 (ADR-071).** The sequence below is the earlier one and shows the dependencies.

Suggested dependency sequence:

1. **Foundation & contracts** — repository setup, domain glossary, entity/data contracts, provenance, security, CI, deterministic test harness.
2. **Material/specification foundation** — material/supplier master, document ingestion, versioned specification knowledge, RAG baseline, structured requirement approval.
3. **Spec Compliance vertical slice** — COA parsing/extraction, deterministic comparison, evidence display, email summary, benchmark and gates.
4. **Inbound data & ETA baseline** — PO/Shipment/Shipment Line, milestone schema, source adapters, stage-level statistical/rule baselines, Monte Carlo, prediction history.
5. **Availability & shortage risk** — Goods Receipt, IQC/QA, inventory availability, demand interface, shortage simulation and reconciliation.
6. **Event Intelligence** — source ingestion, evidence scoring, event matching, scoped recalculation and approval workflow.
7. **Action Recommendation & Agent workflows** — LangGraph Supervisor/specialists, MCP internal tools, draft/authoritative boundaries, explainable recommendations.
8. **Production hardening & demo** — deployment, email, access control, replay/live quotas, monitoring, cost guardrails, CI/CD and full evaluation.

Each phase must have explicit prerequisites, deliverables, acceptance criteria, and tests. Claude Code must not treat this suggested sequence as permission to skip validation or to implement all phases in one unreviewed change.

## 14. Explicit out-of-scope items

Unless separately approved, do not implement:

- Full ERP / MRP / WMS / TMS replacement.
- Full probabilistic demand forecasting.
- Autonomous PO creation, supplier switching, or commercial procurement decisions.
- Full multi-objective sourcing/optimization solver.
- Assumed inter-plant transfers without feasibility data.
- OCR/scanned-document pipeline in the initial digital-document scope.
- Publicly exposed MCP server in initial release.
- Unbounded live LLM access or unmetered public API endpoints.
- Production-grade real-world predictive claims from synthetic-only labels.
- Mandatory AIS dependency; AIS is one candidate data source, not a product objective.

## 15. Acceptance principles

A feature is not accepted solely because it runs. It must:

1. satisfy its documented business contract;
2. preserve source provenance and version lineage;
3. pass schema, business-rule, and regression tests;
4. expose evidence and limitations to users;
5. degrade safely when external data/API is unavailable;
6. stay within approved cost and access controls;
7. distinguish observed, proxy, and synthetic evidence in UI, reports, and evaluation.

A model is not accepted unless it beats a relevant baseline on valid evaluation data and its limitations are disclosed. A prediction must be `UNKNOWN` when no defensible basis exists.
