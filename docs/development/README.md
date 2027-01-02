# Development documentation

Stage-by-stage record of **what was built and how**, written so that a new agent or developer can understand the current state and continue the work (AGENTS.md §10.2, ADR-022).

## How to read this

1. **Requirements and decisions.** Root registers: `PROJECT_SCOPE.md` (requirements), `DECISION_LOG.md` (decisions) and `OPEN_QUESTIONS.md` (open items and validation). These are authoritative.
2. **Plan.** `docs/planning/DEVELOPMENT_PLAN.md`: phases P0–P9, work packages, scope guards and the progress log.
3. **Stages.** The documents below: what each stage delivered, the methods used and why, how to verify, limitations and handover notes.
4. **Detail.** Component READMEs hold the commands and API detail. Evaluation numbers are in `docs/validation/`.
5. **Agent log.** `CODING_AGENT_LOG.md` is the per-task execution log (Chinese template).

## Progress map and identifiers

Use this section as the entry point for current progress. These identifiers describe different levels; their numbers are not a shared sequence.

| Identifier | Meaning | Where to check status |
|---|---|---|
| `Stage 0–6` (including `3A`/`3B`) | Original capability checklist; a checked item may cover only synthetic work | `CODING_AGENT_LOG.md` §A |
| `P0–P9`, `P*-WP*` | Planned phase and work package; the formal scope and dependency reference | `docs/planning/DEVELOPMENT_PLAN.md` |
| `CA-001` etc. | Completed or attempted coding-agent execution record | `CODING_AGENT_LOG.md` §§B–C2 |
| `T1–T6` | Historical handover task cards, completed as work was sequenced; they are not phases | `CODING_AGENT_LOG.md` §B/C2; `HANDOFF.md` §5 holds current cards |
| `V1–V10` | Validation questions and evidence gates, not implementation tasks | `OPEN_QUESTIONS.md` §2 |

| Capability | Checklist | Plan / current evidence | Current state and next work |
|---|---|---|---|
| Foundation and synthetic data | Stages 0–2 | P0–P2; CA-001–005, CA-025 | Foundation, generator and logistics-event contract done |
| Logistics and ETA | Stage 3A | P5; CA-006, CA-013, CA-016, CA-021, CA-025–029, CA-032, CA-035, CA-047 | Synthetic ETA baseline, adapters, formal milestone intake and local collector storage verified; bounded KHH observation audited with cadence limitations |
| Spec compliance and retrieval | Stage 3B | P3–P4; CA-008A, CA-009, CA-010, CA-012, CA-017, CA-022, CA-046, CA-048 | Historical v1 parser benchmark retained; English synthetic SPEC v2 draft fixture done; v2 parser/COA benchmark and V9 paid comparison pending |
| Event intelligence and shortage risk | Stage 4 | P6–P7; CA-007, CA-030, CA-036 | Synthetic shortage engine, offline event evidence scoring and synthetic candidate matching/evaluation done; source selection, live extraction and recalculation pending |
| Action recommendation | Stage 5 | P8-WP1; CA-011 | Synthetic rule-based advice done; supplier alternatives assessment pending |
| Platform integration and deployment | Stage 6 | P8–P9; CA-014–015, CA-034, CA-038, CA-040–043, CA-050 | Backend authority boundary, offline risk/action graphs, local durable checkpoints, coherent multi-panel SYNTHETIC replay and internal tool contracts done; production identity, product dashboard, notifications and deployment pending |

`T1–T6` are complete handover tasks; the Owner selected V9's primary metrics (ADR-027). No `T7–T9` task cards are defined. A `V9` reference means the retrieval validation question, not task nine or completion of P9. Synthetic completion never claims real-world predictive accuracy. Latest verified unit: CA-050 (P9-WP1 replay 2.0.0), full offline regression 920 passed / 18 optional DB skipped / 0 failed. See `HANDOFF.md` for current gates and task cards.

**Stage 2 dependency:** its final item, the P5-WP1 logistics-event contract, is done under ADR-028 (CA-025). Offline adapters (CA-026), milestone candidate validation (CA-027) and synthetic-only collector persistence/freshness (CA-028) passed regression. ADR-029 authorized a bounded 48-hour/24-request Kaohsiung observation; CA-047 audited the completed window with sampling gaps. Source timezone and other-port behavior remain VERIFY. Any parallel delegation still follows AGENTS.md §8.1's proposed-split review.

## Stage documents

| # | Document | Plan phases | Status (2026-12-19) |
|---|---|---|---|
| 00 | [Foundation: audit, research, monorepo, contracts, LLM guard, CI](00_FOUNDATION_P0_P1.md) | Stage 0/1, P0, P1 | Done |
| 01 | [Synthetic data generator](01_SYNTHETIC_DATA_P2.md) | P2 | Done |
| 02 | [ETA prediction: baselines, Monte Carlo, evaluation](02_ETA_PREDICTION_P5.md) | P5-WP5..7 | Done (synthetic). P5-WP1 contract and P5-WP4 formal milestone intake done; production provider/index integration pending. |
| 03 | [Shortage risk](03_SHORTAGE_RISK_P6.md) | P6 | Done (synthetic) |
| 04 | [Spec compliance: contracts, rule engine, approval workflow](04_SPEC_COMPLIANCE_P3_P4.md) | P3-WP1/5, P4-WP1 (+ prep for P3-WP2) | Parts A, B1–B3 done; v1 synthetic benchmark historical; v2 draft fixture in stage 24; 0 false PASS in the v1 benchmark |
| 05 | [Action recommendation (rule-based, advisory)](05_ACTION_RECOMMENDATION_P8.md) | P8-WP1 | Done (synthetic) |
| 06 | [Backend skeleton (FastAPI)](06_BACKEND_SKELETON_P9.md) | ADR-023, P9 prep | Skeleton + persistence foundation (roles, schemas, audit, retrieval tables) done |
| 07 | [Public logistics data: MPB 99641 reader and profile](07_PUBLIC_LOGISTICS_DATA_P5.md) | P5-WP2 (part), ADR-024/025 | Done (REAL_OBSERVED, vessel level); T2b calibration done; later adapters in 11 |
| 08 | [Retrieval baseline: BM25, BGE-M3, hybrid](08_RETRIEVAL_BASELINE_P3.md) | P3-WP3, ADR-024/025/026/027 | Baseline and T6 held-out tuning done (SYNTHETIC); default retained |
| 09 | [Logistics-event contract readiness](09_LOGISTICS_CONTRACT_READINESS_P5.md) | Stage 2, P5-WP1 preparation | Evidence review done; ADR-028 later authorized implementation |
| 10 | [Logistics-event shared contract](10_LOGISTICS_EVENT_CONTRACT_P5.md) | Stage 2, P5-WP1, ADR-028 | Done (local contract 0.1.0); later offline adapters in 11 |
| 11 | [Offline logistics provider adapters](11_OFFLINE_LOGISTICS_PROVIDERS_P5.md) | Stage 3A, P5-WP2/3 | Done (offline adapters; 828 passed, 9 optional DB skips in full regression) |
| 12 | [Milestone candidate and formal intake](12_MILESTONE_IMPORT_P5.md) | Stage 3A, P5-WP4 | Done (synthetic validation core, formal persistence, default-closed API; production identity/index wiring pending) |
| 13 | [Collector event persistence and freshness](13_LOGISTICS_STORAGE_FRESHNESS_P5.md) | Stage 3A, P5-WP3 (local storage) | Done (synthetic-only DB, cross-batch revisions and freshness); bounded KHH observation audited in stage 14 |
| 14 | [Bounded Kaohsiung TWPort observation](14_TWPORT_BOUNDED_OBSERVATION_P5.md) | Stage 3A, P5-WP3, ADR-029 | Done with limitations: 18 successful attempts; late and missed rounds; see final validation report; CA-057 added stop-reason and missed-round recording (offline) |
| 15 | [Offline event evidence scoring and matching](15_EVENT_EVIDENCE_SCORING_P7.md) | Stage 4, P7-WP1 and P7-WP2 synthetic slice | Done (SYNTHETIC-only); C11 source-fit decision open |
| 16 | [Backend specification authority boundary](16_BACKEND_SPEC_AUTHORITY_P8.md) | Stage 6, P8-WP2 | Done (internal service and local SYNTHETIC tests; authenticated HTTP binding pending) |
| 17 | [Context-efficient agent handover](17_CONTEXT_EFFICIENT_HANDOFF_P0.md) | Cross-stage documentation workflow | Done; CA-049 refreshed Claude Code transfer, verified state and next task cards |
| 18 | [Offline LangGraph workflows and local durable checkpoint](18_LANGGRAPH_WORKFLOWS_P8.md) | Stage 6, P8-WP3 | Offline graph and local PostgreSQL saver done; production identity/retention pending |
| 19 | [Resume technology reference](19_RESUME_TECH_REFERENCE.md) | Owner-requested documentation task | Done; local Traditional Chinese reference at `tmp/RESUME_CAPABILITY_INVENTORY.md` (git-ignored) |
| 20 | [Offline demo access and trusted-index design](20_DEMO_ACCESS_P9.md) | P9-WP2 | Offline policy and design done; production identity/UI binding open |
| 21 | [Versioned offline shipment replay](21_REPLAY_DEMO_P9.md) | P9-WP1 | Artifact 2.0.0 done (CA-050): eight frames with per-frame ETA, decision-point shortage/advice and quality-gate panels, pinned hash; product dashboard and SPEC/COA link open |
| 22 | [Internal MCP tool contracts](22_INTERNAL_MCP_P8.md) | P8-WP4 | In-process tool contracts done; actual SDK transport and trusted loaders open |
| 23 | [Offline work readiness and record audit](23_READY_WORK_AUDIT.md) | Cross-stage documentation audit | Done; ranked offline candidates and exact gates |
| 24 | [Enterprise-depth synthetic specifications](24_ENTERPRISE_SYNTHETIC_SPECS_P3.md) | P3/P4 synthetic document fixture; Owner 2026-12-19 request | Done with limitations; 7 English draft profiles, 82 controls, PDF/XLSX/JSON; v1 benchmark historical |
| 25 | [SPEC v2 parser and linked COA benchmark](25_SPEC_V2_COA_BENCHMARK_P3.md) | P3/P4; Owner decisions 1A–4A (2026-12-19) | Done with limitations; SYNTHETIC 168 COAs, 3 modes, 0 false PASS; contracts 0.5.0 |
| 26 | [SPEC corpus v3](26_SPEC_CORPUS_V3_P3.md) | P3; Owner answers 1a–4a, 5 to CA-052 research (2026-12-19); 1a, 2a (2026-12-20, ADR-031) | In progress: A CTQ register (58), E public ledger (22 PDFs), B corpus, C scanned twins and v3.1 done (30 layout families, module BOM genre, dispersion, holdout split; `small` dev 150 docs, 1,478 pages, locator check 0 missing); CA-058 coverage audit, challenge batches, pinned splits (ADR-033); CA-059 v3.2 citation truth (section paths, anchors, reference chains; six corpora 0 missing, all chains resolved); CA-060 Phase D rule-based extraction baseline (holdout scored once: seen 97.7 % / unseen 69.5 % value accuracy; OCR text layer 25.2 %) and splits v2.0.0 |
| 29 | [AI-assisted SPEC version](29_SPEC_AI_VERSION_P3.md) | P3 / P9; ADR-034 step 5, ADR-040 | In progress (CA-079): adapter, website backend and pilot tool built; first real pilot (CA-080) did not meet the stop rule; checks now have two levels (CA-081), scans left out (CA-082); blind test passed (CA-083, 85 %); page works locally in replay mode (CA-084); a person decides what a value is worth (CA-117, local) |
| 30 | [SPEC website, going live](30_SPEC_GO_LIVE_P9.md) | P9; ADR-034 steps 10, 11, 13 | Public since 2026-12-23 (CA-092); AI password flow on the cloud and the older address are open |
| 31 | [Live AI on the SPEC website](31_SPEC_LIVE_AI_P9.md) | P9; ADR-043, ADR-034 step 5 | Live on the public site since 2026-12-23 (CA-094) |
| 32 | [RAG specification review](32_RAG_SPEC_REVIEW_P3.md) | P3; ADR-044, ADR-045 | R1 library done (CA-100), R2 local search evaluated (CA-101); paid stages not approved |
| 33 | [Material settings](33_MATERIAL_SETTINGS_P3.md) | P3 / P9; ADR-046 | M1 and M2 done locally (CA-104, CA-105): versioned settings, new materials in four steps with trial mode; M3 (CA-107): setup works on real sheets, reading does not yet |
| 34 | [Accounts](34_ACCOUNTS_P9.md) | P9; ADR-047 | Sign in with Google and settings per person; built locally, not published (CA-107) |
| 35 | [Supplier follow-up](35_SUPPLIER_FOLLOWUP.md) | ADR-071 | In progress: chase list, supplier replies and pages built, local only; four QA rounds done, waiting for the trial by the Owner (CA-165 to CA-169) |
| 38 | [Mail flow with SpecGuard](38_MAIL_FLOW_AND_SPECGUARD.md) | ADR-076 | Built locally (CA-185); CA-191 blind AI reading missed safety, CA-192 replay repair on known stored answers. New blind test pending. |
| 36 | [Simulated ERP, pipeline and meeting mode](36_ERP_PIPELINE_AND_MEETING.md) | ADR-072–075 | Built locally: pipeline, follow-up and seven meeting pages; realistic month and actions (CA-172–179); ERP simulation API and local website page with truthful refresh (CA-181/182), corrected form lifecycle and numeric needs (CA-184). Owner trial remains open. |
| 39 | [Production trial](39_PRODUCTION_TRIAL.md) | ADR-076 | Built locally (CA-188); equals the meeting mode without a change on 30 mornings; independent hand-calculated cases open. |
| 40 | [Copilot and case agent](40_COPILOT_AND_CASE_AGENT.md) | ADR-076 | Built locally (CA-190); Copilot trial passed (CA-191) and local opt-in enabled with a persistent cap (CA-192). Case keeps fixed order. |
| 37 | [Agent context efficiency](37_AGENT_CONTEXT_EFFICIENCY.md) | Owner process request; CA-186 | Standing guidance in `AGENTS.md` §8.3; no product or verification scope change. Numeric token savings unmeasured. |
| 28 | [SPEC review for the website](28_SPEC_WEB_P9.md) | P9; ADR-040, ADR-034 steps 9 and 11 | Built locally, not deployed (CA-077): rules version for anonymous visitors, AI version as a labelled preview; later deployed (stage 30). Second AI design (CA-142, §9) and the two-step panel (§§10-11) public since 2026-12-27 (CA-149) |
| 27 | [SPEC MVP](27_SPEC_MVP_P3.md) | P3; ADR-034 SPEC MVP definition (2026-12-21) | In progress: CA-061 steps 1–2 done (DOCX / CSV format twins and readers, material detection with confirmation). CA-062 step 3 done: extractor 0.2.0 with the multi-lot guard; holdout wrong values 33 → 4, format twins 67 → 2; unseen PDF layouts not improved; splits v3.0.0. CA-063 / CA-064 step 4 done: retrieval evaluation, 54 combinations; section chunks + BM25 recommended for stated values. CA-065 step 6 done: rule-engine wiring, 0 false PASS on the second holdout; local page design. CA-066 steps 7–8 done as a local version: review rules, file-backed API, connected page; 0 false PASS on the fourth holdout. CA-067: extractor 0.3.0, decided correctly 70.2 % → 79.8 % on holdout 5 (new layouts). CA-068: extractor 0.3.2 with the value-before-name guard, 0 false PASS on holdout 7; LLM fallback evaluated, not started. CA-069: extractor 0.3.3 and the wrong-basis metric; existing documents only. CA-070: 0.3.3 failed holdout 8 (15 false PASS on a two-limit layout). CA-071 / CA-072: extractors 0.3.4 and 0.3.5. CA-073: LLM fallback, offline part. CA-074: 0.3.5 failed holdout 9 (9 false PASS, competing numbers). CA-075 / CA-076: extractor 0.4.0 frozen (ADR-039); holdout 10 without a wrong decision, 5.4 % decided on unseen layouts. CA-108: extractor 0.5.0 for errors found in real sheets (ADR-048) |

## Current state at a glance

| Component | Path | Purpose |
|---|---|---|
| Domain contracts (0.4.0) | `packages/domain-contracts` | Pydantic v2 records with provenance; JSON Schemas |
| Logistics contracts (0.1.0) | `packages/logistics-contracts` | Vessel/shipment event envelope with provenance and versioned JSON Schemas |
| LLM gateway | `packages/llm-gateway` | Offline spend guard / kill switch (no provider SDK yet) |
| Synthetic data | `packages/synthetic-data` | Supply-chain world plus ground truth |
| ETA prediction | `modules/eta_prediction` | Physical Arrival / Available-to-Use P50/P80/P90 |
| Shortage risk | `modules/shortage_risk` | Plant × Material × Date shortage probability |
| Spec compliance | `modules/spec_compliance` | Units, value parsing, rule engine, approval workflow, PDF/XLSX parsing |
| Logistics collector | `services/logistics-collector` | MPB/TWPort adapters, synthetic-only local event persistence/freshness, bounded KHH observation audited |
| Backend | `apps/backend` | FastAPI, default-closed milestone intake, internal SPEC authority and tools, multi-panel synthetic replay, local PostgreSQL checkpoint; production identity/index wiring pending |
| Action recommendation | `modules/action_recommendation` | Advisory, traceable recommendations (commercial actions gated) |
| Event intelligence | `modules/event_intelligence` | Offline event/impact scoring and source-neutral candidate matching; SYNTHETIC-only |

Verify everything with `scripts/check_all.sh`, which mirrors CI: offline, with the LLM kill switch on.

## Blocked / gated (needs Owner authorization)

- Continuous TWPort XML collection beyond the Owner's completed bounded 48-hour/24-request Kaohsiung observation remains gated. The P5-WP1 shared contract is complete; MPB 99641 history has already been downloaded and profiled.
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
