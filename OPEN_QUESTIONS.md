# Material Supply Assurance Platform — Open Questions & Validation Register

This register contains unresolved facts, technical tests, and implementation choices. Owner decisions A1–A9 and B1–B6 are not reopened here. A validation result may expose a conflict, but Claude Code must request owner approval before changing a confirmed decision.

## 1. Execution rules

- Work in **Plan / Research mode first**. Do not implement, deploy, purchase, enable billing, or make paid API calls until the owner authorizes that specific step.
- Research must cite current official documentation and record access date. For provider limits/prices, include the exact plan, region, billing model, and relevant caveats.
- Classify every finding: `VERIFIED`, `PARTIALLY_VERIFIED`, `UNVERIFIED`, `BLOCKED`, or `NOT_APPLICABLE`.
- Separate official documentation review from hands-on integration tests. A documented free tier is not proof that this project remains free under its workload.
- Do not download/annotate large datasets during this scope-validation phase. Define source candidates, fields, feasibility, licensing, and the later Spike protocol; collect at implementation time.
- Never expose secrets. Never use paid API credits unless the owner has explicitly authorized the exact test and spend ceiling.

## 2. V1–V10 infrastructure and AI validation checklist

`Status` keeps the original open/closed state of the question. `Evidence status` uses the §1 vocabulary and was added on 2026-12-15 after Stage 1 documentation research; `TFR` = `docs/validation/TECHNICAL_FEASIBILITY_REPORT.md`. No V item is closed: each still needs an Owner-authorised account check or bounded test.

| ID | Area | Validation question / work | Evidence required | Priority | Status | Evidence status | Checked on | Report ref |
|---|---|---|---|---|---|---|---|---|
| V1 | Cloud Run regional cost | Calculate actual Cloud Run cost for `asia-east1`, request-based billing, min instances 0, max instances guardrail, CPU/memory settings, expected request duration, concurrency, outbound traffic, logs, builds, image storage, and related GCP services. Confirm billing-account/card requirements and what budget alerts do/do not stop. | Official pricing pages + reproducible calculator assumptions + itemized monthly low/expected/high estimates. | High | OPEN | PARTIALLY_VERIFIED | 2026-12-15 | TFR §5.1 V1 |
| V2 | Cloud Run Jobs | Verify current Jobs free-tier treatment, CPU/memory billing, task timeout/retry/concurrency/parallelism limits, networking, storage, and realistic cost for ETA/Monte Carlo/data jobs. | Official docs + one bounded test plan; actual execution only after approval. | High | OPEN | PARTIALLY_VERIFIED | 2026-12-15 | TFR §5.1 V2 |
| V3 | Cloudflare Pages | Validate selected frontend framework/build output, environment variables, custom domain, API/CORS integration with Cloud Run, build quotas, file limits, Functions/Workers usage if any, and fallback deployment approach. | Official docs + build/deploy smoke-test plan and cost implications. | High | OPEN | PARTIALLY_VERIFIED | 2026-12-15 | TFR §5.1 V3 |
| V4 | Neon Free + pgvector | Verify current Free limits: compute, storage, transfer, scale-to-zero, branching, connection limits, backups/retention, pgvector extension/index support and limits. Estimate this project's structured data + embeddings + event/prediction history. Define load test for ingestion, vector search, index build, concurrency, and recovery after suspension/quota exhaustion. | Official plan/docs + schema/volume estimate + test cases; no production data required. | High | OPEN | PARTIALLY_VERIFIED | 2026-12-15 | TFR §5.1 V4 |
| V5 | Scheduler / event mechanism | Verify Cloud Scheduler quotas/pricing and billing-account scope; verify Cloud Run Jobs invocation, Eventarc/Pub/Sub alternatives and any associated charges. Select the smallest architecture that supports periodic refresh plus event-triggered recalculation. | Official docs + proposed job/event topology + monthly cost calculation. | Medium | OPEN | PARTIALLY_VERIFIED | 2026-12-15 | TFR §5.1 V5 |
| V6 | Resend / Brevo email | Verify current free quotas, recipient/domain verification requirements, SPF/DKIM/DMARC setup, API/webhook behavior, rate limits, suppression/bounce handling, terms, and Taiwan recipient deliverability. | Official provider docs + DNS checklist + bounded test plan to common Taiwan mailbox providers. | Medium | OPEN | PARTIALLY_VERIFIED (hands-on test BLOCKED pending Owner domain) | 2026-12-15 | TFR §5.1 V6 |
| V7 | GPT-6 Luna API access | Verify `gpt-6-luna` availability for the owner's API project, supported endpoint, account/region eligibility, rate limits, input/output limits, pricing, and error behavior. Documentation presence alone is insufficient; live API test requires explicit authorization and strict spend cap. | Official model/API docs + access check + approved minimal request result and usage metadata. | High | OPEN | PARTIALLY_VERIFIED (model documented; Owner project access unverified) | 2026-12-15 | TFR §5.2 V7 |
| V8 | GPT-6 Luna structured output/tool calling | Verify exact support and limitations for Responses API, Structured Outputs/JSON Schema, function/tool calling, streaming, retries, and any reasoning/tool constraints. Test one minimal representative tool cycle only after V7 and owner authorization. | Official docs + schema/tool test cases + request/response evidence with secrets redacted. | High | OPEN | PARTIALLY_VERIFIED (documentation only) | 2026-12-15 | TFR §5.2 V8 |
| V9 | Embedding retrieval quality | Benchmark `text-embedding-3-small` vs BGE-M3 on English specification documents queried in Traditional Chinese. Evaluate retrieval Recall@k and other agreed retrieval metrics using separate public and synthetic benchmark sets. Test large model only if small/local fail the gate. | Reproducible benchmark protocol, dataset provenance, metrics by material/document type, cost/latency and model version. | High | OPEN | UNVERIFIED (retrieval quality); prices/specs VERIFIED | 2026-12-15 | TFR §5.2 V9 |
| V10 | US$5 spend protection | Verify provider-side budget controls available to this account and their delay/limitations. Implement/design app-level hard caps, per-user/per-day/global quota, per-agent token accounting, preflight cost estimate, kill switch, and fail-closed behavior for new LLM calls while deterministic features remain available. | Official billing docs + quota design + tests proving calls are blocked at cap; no uncontrolled paid tests. | High | OPEN | PARTIALLY_VERIFIED (offline gateway guard implemented and mocked; live/provider integration unverified) | 2026-12-18 | TFR §5.2 V10; CA-004, CA-040–041 |

## 3. B1 — Logistics / AIS data feasibility

### Questions to resolve

1. What operational data is truly required to estimate shipment-level ETA, and which milestones can be obtained without AIS?
2. Can candidate sources provide historical records, not only current status?
3. Is Taiwan route coverage demonstrated for the intended origin/destination corridors, not inferred from global marketing claims?
4. Can a source be linked to a specific Shipment / Shipment Line? Vessel position or port call alone does not establish shipment identity.
5. Are actual arrival/departure/completion timestamps available with sufficient label quality?
6. What are API access, historical backfill, sampling, licensing, commercial-use, redistribution, retention, and attribution constraints?
7. Does a separate collector repository still provide value? Decide only after evidence whether to retain `ais-collector`, rename to `logistics-data-collector`, or remove it.

### Required comparison

Compare AIS-centric, non-AIS-centric, hybrid, and data-driven modular approaches. Candidate source classes: AIS vendors, carrier schedules/tracking, container tracking, port-call data, public customs/port/transport datasets, and user-entered operational milestones. Include free/low-cost and paid options, but do not purchase anything.

### Required research output

For each candidate source: official URL, date checked, historical coverage, Taiwan route evidence, fields, granularity, update cadence, shipment association, timestamp quality, rate limits, pricing, license, commercial use, redistribution restrictions, retention, and status (`VERIFIED` etc.). Explicitly document the distinction `Vessel ≠ Shipment`.

### Future Spike plan (implementation stage)

- Data availability and historical backfill test;
- Taiwan route coverage sample test;
- Shipment association test;
- ETA predictive value versus carrier schedule/statistical baseline;
- cost/licensing and retention review.

Do not make AIS a hard dependency. Do not start long-running collection or large-scale downloads in the scope phase. Recheck any reported AISstream end-of-service or registration change against current official notices before relying on it.

## 4. B2 — Public specification document feasibility

Investigate availability separately for all five materials:

1. Solar Glass
2. Encapsulant Film (POE/EPE; EVA comparison)
3. Aluminum Frame
4. TOPCon Solar Cell
5. Junction Box

For each material, identify credible manufacturers/sources, public TDS/specification formats, available technical fields, version/date/revision metadata, language, download/access conditions, reuse/license terms, and whether at least two distinct supplier documents can be found. At this phase, establish availability and source quality only; actual large-scale collection, parsing, annotation, and benchmark creation may wait until module development.

Classify each material:
- A: sufficient good-quality public documents → Public Document Benchmark;
- B: documents exist but fields/version metadata incomplete → public + synthetic;
- C: very limited documents → synthetic-first, clearly disclosed;
- D: no reliable source → ask owner to reconsider demonstration scope.

Never call a public TDS an internal enterprise acceptance specification.

The 2026-12-19 source-depth follow-up is in `docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md`. It found official EPE supplier specifications and a public government-buyer frame purchase-specification example. The 2026-12-15 "no public EPE TDS found" observation is superseded; B2 evidence remains PARTIALLY_VERIFIED because source revisions, reuse rights and real buyer applicability are unresolved. Material class changes require a separate evidence review; no class or Owner decision is changed here.

## 5. B3 — Six-stage ETA data feasibility

For every stage below, research source candidates, available fields, timestamp labels, historical span/sample size, source licensing/cost, entity association, data freshness, limitations, and suitable baseline. Do not gather large datasets yet.

| Stage | Required evidence to investigate | Initial method candidates (not preselected) |
|---|---|---|
| Supplier Manufacturing | PO confirmation, planned/actual production start and completion, supplier promise/revision, partial completion, supplier identity | Historical quantiles, rule-based lead time, ML only if validated |
| Origin Inland Transportation | Pickup/dispatch/arrival timestamps, origin/destination, mode, carrier, route | Distance/rule baseline, historical distribution |
| Export Customs | Declaration/acceptance/release timestamps, port/country, hold/inspection status where public and lawful | Statistical dwell-time distribution, rules |
| Ocean / Air Transportation | Carrier schedule, departure/arrival actuals, route, transshipment, port/airport events; AIS only if useful and linkable | Schedule baseline + buffer, route/season distribution, ML if justified |
| Import Customs | Arrival/declaration/release timestamps, inspection/hold status, commodity/category and calendar effects where available | Conditional dwell-time distribution; classification only with valid labels |
| Destination Inland Transportation | Port/airport release, dispatch, gate-out, facility arrival, distance/mode/carrier | Rule and historical distribution |

Across all stages:
- confirm Physical Arrival and Available-to-Use dependencies;
- distinguish observed vs proxy vs synthetic records;
- define hierarchical borrowing and cross-route generalization tests;
- initial Monte Carlo assumes independent stages; correlation/common risk factors are future extension;
- retain right-censored records and define how they are handled;
- use grouped chronological splits to avoid shipment leakage;
- establish baseline before ML.

## 6. B4 — Core business data and synthetic-data validation

Owner decisions are complete; validate design during implementation:

- define canonical IDs and referential integrity for Supplier, Material, PO/PO Line, Shipment/Shipment Line, Logistics Event, Goods Receipt, IQC, QA Release, Inventory, Demand, ETA Prediction, Risk Event, Recommendation;
- prove split shipment, partial receipt, partial IQC, retest, and partial QA release quantity reconciliation;
- generator reproducibility with fixed seed and versioned assumptions;
- verify no QA-rejected/unreleased quantity is counted as available inventory;
- preserve record-level provenance and important-field lineage;
- test business rules, schema, units, dates, duplicate keys, and invalid transitions;
- keep public supplier/material facts separate from synthetic enterprise transaction links.

## 7. Cross-cutting questions not yet fully specified

These are implementation-level details, not permission to reopen confirmed architecture:

1. Final main repository name and whether a separate logistics collector repository remains (dependent on B1).
2. Exact source-to-entity mapping and canonical ID strategy.
3. Exact data retention, backup, restore, and recovery objectives within free-tier constraints.
4. Exact authentication/invite-code implementation and abuse protection for the demo.
5. Exact update cadence and freshness thresholds per data source (must be evidence-driven).
6. Exact ETA Critical/Target/Stretch numeric thresholds after backtesting.
7. Exact shortage-risk threshold calibration; current percentage bands are illustrative only.
8. Exact cost/latency gates for document processing and agent calls.
9. Exact CI/CD evaluation gate behavior for paid API tests; default CI must not spend API credits.
10. Exact model drift monitoring/retraining policy once sufficient real observations exist.
11. Exact role-specific report templates and email content/recipients.
12. Whether/when to integrate with the existing Supply Chain Control Tower as an MCP client/server; feasibility is to be researched, not assumed.
13. Verify official Claude Code instruction-file precedence and choose how `AGENTS.md` and `CLAUDE.md` reference one another before authoring repository instructions.

## 8. Recommended validation execution order

### Phase 0 — Read-only repo and documentation audit

- Inspect current repository, branch, uncommitted changes, existing docs, tests, and runtime configuration.
- Do not overwrite existing user work.
- Compare repository state with `PROJECT_SCOPE.md` and `DECISION_LOG.md`.
- Produce a gap list and proposed validation plan.

### Phase 1 — Official-document research (no paid calls, no deployment)

- B1 logistics/AIS source research.
- B2 five-material document availability research.
- B3 six-stage ETA data feasibility research.
- V1–V6 and V7–V10 official documentation review.
- Record URLs, access dates, source quotes/claims, plan/region caveats, and verification status.

### Phase 2 — Local/offline design validation

- Review data contracts, synthetic generator design, schema/business rules, test architecture, embedding benchmark protocol, graceful-degradation design, cost-guard design.
- Use synthetic or small public samples only where licensing permits.
- No live paid API calls, cloud deployment, or billing activation.

### Phase 3 — Owner approval gates

Request explicit owner approval before:
- creating/enabling cloud billing resources or deploying;
- using paid API credits or running LLM/embedding benchmark calls;
- downloading data with unclear licensing or redistribution rights;
- starting continuous AIS/logistics collection;
- changing any confirmed decision.

### Phase 4 — Bounded implementation tests

Only after approval, run minimal tests in this order: V7 API access → V8 structured/tool call → V10 spend cap → V9 embedding benchmark; infrastructure V1–V6 can be tested independently after deployment approval. Record exact inputs, versions, commands, results, and cost.

## 9. Required research deliverable

Create `docs/validation/TECHNICAL_FEASIBILITY_REPORT.md` (or an owner-approved equivalent) with:

- executive summary;
- verified / partially verified / unverified findings;
- B1, B2, B3 source matrices;
- V1–V10 evidence and cost tables;
- assumptions, limitations, and blockers;
- recommended next steps and owner approval requests;
- source URLs and access dates.

Update this register only when evidence changes a status. Do not mark a validation complete based only on an untested assumption or a marketing statement.

## 10. Validation status log

| Date | Item | Change | Evidence |
|---|---|---|---|
| 2026-12-19 | B2 five-material SPEC depth | Found substantially richer supplier/government document structures for all five families, including official EPE examples; earlier no-EPE finding superseded. Public technical sheets remain proxy evidence, not buyer limits. Reuse rights and applicability remain unresolved; prior provisional classes are unchanged pending review. | `docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md` |
| 2026-12-23 | V10 | A durable ledger for the SPEC website exists (`llm_gateway/gcs_ledger.py`, tested against a local server only). OpenAI documents an optional enforced project limit ("Enforce a hard limit"); it acts with a delay, so spending can slightly pass it. Status stays OPEN until both are confirmed on the deployed service | ADR-043, stage 31 |
| 2026-12-18 | V10; §7 #4 | Corrected stale guard status: offline gateway caps/kill switch and process-local invite admission are implemented and tested; replay works while live LLM is disabled. Provider-side budget behavior, production identity, shared quota ledger and live binding remain OPEN. | `packages/llm-gateway/README.md`; `docs/development/20_DEMO_ACCESS_P9.md`; `docs/development/21_REPLAY_DEMO_P9.md` |
| 2026-12-16 | V9 metric selection | Owner selected `document` Recall@5 and `family` Precision@5 (ADR-027). V9 remains OPEN; paid comparison and public-document evidence have not run. | Owner instruction; ADR-027 |
| 2026-12-15 | V1–V10 | Evidence status recorded from official-documentation review; original Status unchanged (OPEN) | TFR §5–§6 |
| 2026-12-15 | B1 | AISstream.io shutdown on 2026-12-31 (UTC) and disabled sign-ups VERIFIED; MPB vessel arrival/departure dataset (2020-01 → 2026-10, OGDL v1) VERIFIED; final source/architecture/repository decision remains OPEN (Owner) | TFR §2 |
| 2026-12-15 | B2 | Provisional classes: Solar Glass B, Encapsulant B, Aluminum Frame C, TOPCon Cell B, Junction Box B (PARTIALLY_VERIFIED; Owner confirmation requested) | TFR §3 |
| 2026-12-15 | B3 | Stage 4 Taiwan-side vessel actuals VERIFIED as REAL_OBSERVED (vessel-level); Stages 1, 2, 3, 5, 6 and Available-to-Use are proxy or synthetic-only on current evidence | TFR §4 |
| 2026-12-15 | §7 #13 | Claude Code reads AGENTS.md natively only when no CLAUDE.md exists (VERIFIED); proposal to add CLAUDE.md with `@AGENTS.md` awaits Owner approval | TFR §5.2 C17 |
| 2026-12-15 | §7 #1; B1 Q7 | Repository question resolved by Owner: single monorepo `material-supply-assurance`; collector developed as `services/logistics-collector/`; separate `ais-collector` repository no longer maintained (ADR-017). Questions retained for history. B1 source/architecture evidence questions remain OPEN. | `docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md` |
| 2026-12-16 | B1 Q1–6; Stage 2 P5-WP1 | Reviewed existing MPB history and Kaohsiung TWPort samples: vessel event shapes and published cadence are documented, but shipment linkage, other-port consistency, source timezone basis and real shipment ETA value remain VERIFY. Confirmed Physical Arrival and contract technology were reconciled; final logistics-event contract still needs separate Owner authorization. | `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md` |
| 2026-12-16 | Stage 2 P5-WP1 | Owner authorized the bounded local contract implementation (ADR-028). Contract 0.1.0 is implemented and tested; B1 shipment linkage, other-port consistency, source timezone basis and real ETA value remain VERIFY. Continuous collection remains gated. | `docs/development/10_LOGISTICS_EVENT_CONTRACT_P5.md` |
| 2026-12-16 | B1 Q2/5; Stage 3A P5-WP2/3 | Offline MPB/TWPort adapters passed invented-fixture tests; the three existing KHH snapshots parsed read-only and emitted vessel-scoped events. This verifies only the sampled field shapes. Longitudinal freshness, cross-port identity, source timezone basis and shipment linkage remain VERIFY; continuous collection is still gated. | `docs/development/11_OFFLINE_LOGISTICS_PROVIDERS_P5.md` |
| 2026-12-17 | B1 Q2/5; Stage 3A P5-WP3 | ADR-029 authorized a bounded KHH observation. Initial type 5/6/7 fetches succeeded and parsed (63/80/36 vessel rows); 48-hour observation is in progress. No change to B1 status: measured cadence, source timezone, cross-port identity, shipment linkage and predictive value remain VERIFY. | `docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md` |
| 2026-12-17 | C11; P7 event sources | Read-only MPB Navigation Notices inspection found 1,916 distinct notices represented by 7,612 GeoJSON features. It supports maritime-hazard candidates but does not directly prove port suspension or shipment impact. Official Kaohsiung port-control status is a more direct interruption candidate; its reuse terms and historical coverage are VERIFY. C11 remains OPEN for Owner source/use selection. | `docs/validation/EVENT_SOURCE_FIT_C11.md`; `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md` |
| 2026-12-17 | C11; port-control terms | TIPC general website declaration states OGDL v1 with attribution and exceptions; the Kaohsiung status page exposes current inbound/outbound controls. Coverage of the separate `kh-vtc1` subdomain, automated access and historical status remain VERIFY. No C11 source was authorized for recurring ingestion. | `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md` |
