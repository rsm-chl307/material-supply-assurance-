# AGENTS.md — Material Supply Assurance Platform

## 1. Project identity

- **Repository:** `material-supply-assurance`
- **Product:** Material Supply Assurance Platform
- **Chinese name:** 原物料供應保障平台
- **Primary purpose:** provide trustworthy material compliance, inbound shipment visibility, probabilistic arrival / availability estimates, material-shortage risk analysis, event intelligence, and decision support for a Taiwan-destination supply chain.
- **Primary users:** Procurement, QA, Production / Materials Planning, and Management.
- **Development model:** single-owner project, with Claude Code assisting implementation.

This file defines repository-wide engineering and agent operating rules. The authoritative product requirements and decisions are in:

1. `PROJECT_SCOPE.md` — what the product must do.
2. `DECISION_LOG.md` — owner-approved decisions and their rationale.
3. `OPEN_QUESTIONS.md` — unresolved questions, validation tasks, and evidence status.

Before planning or implementing a material feature, consult all three registers. Search their headings and relevant IDs, then read every section that applies to the task and any linked ADR or evidence. Read a register in full when the task changes that register, spans several capabilities, or the search leaves uncertainty about an applicable requirement, decision or gate. Do not rely on a summary to override a CONFIRMED decision. This topic-directed reading rule was approved by the Owner on 2026-12-17 to reduce repeated context loading; it changes no product decision or approval gate.

**Handover:** any agent or developer taking over the work reads [`HANDOFF.md`](HANDOFF.md) next. It holds the current state, in-flight work, gates and task cards, and is kept current under §10.3.

## 2. Authority and decision status

Use these status labels consistently:

- **CONFIRMED:** explicitly approved by the Owner. Do not change without explicit Owner approval.
- **PROVISIONAL:** selected as the current direction but still subject to a stated validation or benchmark.
- **OPEN:** a product or technical decision remains unresolved.
- **VERIFY:** a factual, technical, licensing, availability, or cost claim must be checked against current evidence.
- **BLOCKED:** work cannot proceed until a dependency or Owner decision is resolved.

When documents conflict:

1. Do not silently choose one interpretation.
2. Identify the exact conflict and affected requirements.
3. Preserve existing content and history.
4. Propose a resolution with impact and evidence.
5. Ask the Owner before changing a CONFIRMED decision.

`DECISION_LOG.md` is the record of approved decisions. `PROJECT_SCOPE.md` must reflect those decisions. `OPEN_QUESTIONS.md` tracks validation and unresolved matters; it must not reopen an approved decision merely because implementation is inconvenient.

## 3. Product and scope principles

- Build the complete approved product scope in dependency order; do not reinterpret the project as a two-week MVP.
- The destination market is **Taiwan**.
- The five material families in the approved prototype scope are:
  - Solar Glass
  - Encapsulant Film (POE / EPE; EVA retained as a comparison)
  - Aluminum Frame
  - TOPCon Solar Cell
  - Junction Box
- The inbound ETA design covers six stages:
  1. Supplier Manufacturing
  2. Origin Inland Transportation
  3. Export Customs
  4. Ocean / Air Transportation
  5. Import Customs
  6. Destination Inland Transportation
- Keep stage-level ETA components modular. Select statistical, rule-based, or ML methods according to evidence and data availability.
- Distinguish **Physical Arrival ETA** from **Available-to-Use ETA**. Available-to-Use is the primary business KPI.
- Support PO / PO Line forecasts before shipment creation, then Shipment / Shipment Line tracking, including split and partial deliveries.
- Preserve probabilistic outputs (P50 / P80 / P90) and calibration evaluation. Do not reduce ETA to an unsupported single-point promise.
- Keep Material Shortage Risk, Event Intelligence, and Action Recommendation within the boundaries specified in `PROJECT_SCOPE.md`.
- Do not expand into a full MRP, unrestricted procurement optimizer, autonomous purchasing, or other excluded scope unless the Owner explicitly approves it.

## 4. Data integrity and evidence

Use this evidence hierarchy and label every dataset / result:

1. **Real Observed** — genuine observed operational data with traceable provenance.
2. **Public / Proxy** — public datasets or proxy observations; document how closely they represent the target process.
3. **Synthetic / Assumption-based** — generated data or assumed parameters; explicitly disclose generation logic and assumptions.

Rules:

- Never describe synthetic or proxy results as validated real-world commercial performance.
- Synthetic labels can validate pipelines, calculations, and known injected defects; they do not by themselves establish real-world predictive accuracy.
- Record source, retrieval date, license / terms, geographic and temporal coverage, sample size, label definition, missingness, and known bias where applicable.
- Preserve right-censored observations when relevant; do not silently discard them.
- Do not fabricate shipment-to-vessel associations. A vessel track is not proof that a particular shipment was aboard.
- Do not assume AIS is mandatory. Follow the evidence-based logistics strategy recorded in `DECISION_LOG.md` and `OPEN_QUESTIONS.md`.
- Do not collect, publish, or commit confidential, personal, or restricted third-party data.

## 5. Architecture and engineering boundaries

Follow the architecture selected in `DECISION_LOG.md` and detailed in `PROJECT_SCOPE.md`.

Core principles:

- **Deterministic-first:** numerical calculations, unit conversions, compliance rules, risk calculations, allocation, and validation belong in deterministic code.
- **LLM for language tasks:** document understanding, extraction proposals, evidence-grounded explanations, and notification drafting. An LLM must not be the final authority for numerical compliance decisions.
- **Backend validation:** agents may create drafts / candidates / analyses; formal business-state changes must pass backend validation and retain an audit trail.
- **Human approval:** reserve human approval for material, low-confidence / high-impact, or otherwise explicitly gated actions. Backend validation is not automatically a human approval step.
- **Modularity:** keep domain logic, API layer, agent orchestration, ML, data ingestion, UI, and infrastructure appropriately separated.
- **LangGraph:** use the approved Supervisor + Specialized Agents design. Route simple tasks directly to focused workflows; use the Supervisor for cross-domain tasks and event-driven coordination where appropriate.
- **MCP:** internal-first tool interface, designed to preserve future external MCP-client compatibility. Do not expose it publicly by default.
- **Replaceability:** external providers and data collectors should be behind interfaces where practical. Do not add abstraction without a concrete need.
- **Persistence and traceability:** version important inputs, predictions, model/configuration versions, and business-state changes.

Do not invent directory paths or modules. Inspect the current repository and follow its established conventions before proposing structural changes.

### 5.1 Code for a human reader

Owner instruction, 2026-12-29. Applies to every agent, for new and changed code.

1. **Few wrappers.** Do not extract a function unless there is a clear need to call it more than once. Prefer direct, linear code that the Owner can read line by line from top to bottom. A long function that runs in one straight line is acceptable; mark its steps with short comments.
2. **No excessive defence.** Keep the checks that correctness depends on. Do not add checks, fallbacks or many tests for failures that are very unlikely.
3. **Count the cost of reading.** This matters most in the core architecture. Avoid complicated abstractions and compressed expressions: write out nested comprehensions, chained conditions and clever one-liners as plain steps.

How this fits the other rules:
- Checks that correctness depends on include unit conversion, compliance decisions, human approval, provenance, untrusted uploads, secrets and spending limits (§§4, 5, 7). They stay, with their tests.
- The cases listed in §9 are tested where they can realistically occur. "Robustness" in §13.1 does not ask for more than that.
- An existing test is not deleted or weakened on the strength of this section alone (§9).
- Existing code is brought in line when a task changes it anyway. A separate refactoring needs Owner approval and must not change results.

## 6. Model and evaluation rules

- Establish a simple, reproducible baseline before introducing ML.
- Adopt an ML model only when evaluation demonstrates value over the appropriate baseline.
- Use group-aware and chronological splits for shipment prediction; prevent records from the same shipment leaking across splits.
- Add unseen supplier / route generalization tests where the available data supports them.
- Evaluate Physical Arrival and Available-to-Use predictions separately.
- Core ETA evaluation includes MAE, P80 calibration, and prediction-interval width. Keep diagnostic subgroup analysis without multiplying unnecessary acceptance gates.
- Preserve the approved tiered quality-gate approach for Spec Compliance. Initial numeric targets are provisional until calibrated against benchmark evidence.
- Keep Synthetic Benchmark and Public Document Benchmark results separate. Do not call a set “Expert-reviewed” unless an actual qualified expert reviewed it.
- Include reproducibility controls such as random seeds, input versions, model versions, and simulation settings for Monte Carlo workflows.
- Test calibration, interval coverage, and convergence; do not rely only on point-error metrics.
- Every evaluation report must state dataset type, sample size, split strategy, metric definition, baseline, limitations, and exact run configuration.

## 7. Security, privacy, and cost controls

- Never commit API keys, passwords, tokens, private certificates, or `.env` secrets.
- Use environment variables or the approved local secret mechanism. Keep secret files outside the repository and document required variable names without values.
- Do not print secrets in logs, test output, screenshots, or reports.
- The LLM API spend ceiling is **US$5** unless the Owner explicitly changes it. ChatGPT subscription access is not API credit.
- Before any API call, identify the model, estimated token usage, estimated cost, and applicable cap. Use small samples first.
- Do not make paid API calls, activate billable cloud resources, deploy, or start long-running external data collection without explicit Owner authorization.
- Implement application-level quotas and a kill switch for live demo / LLM features. Do not rely solely on provider-side budget alerts.
- Demo defaults to precomputed replay. Live LLM functionality must be access-controlled and quota-limited.
- Prefer zero recurring fixed cost. Treat free-tier limits, card requirements, regional pricing, egress, build, storage, and background execution as items to verify rather than assume.
- Do not send private or restricted data to external LLM providers.

## 8. Implementation workflow

For each approved task:

1. **Inspect:** read the relevant scope, decision, open-question, code, tests, and current Git status.
2. **Plan:** state the intended change, files likely affected, dependencies, risks, and acceptance criteria.
3. **Bound:** implement only the authorized scope; avoid unrelated refactoring.
4. **Test early:** run focused tests after the smallest meaningful change.
5. **Regress:** run all affected tests and relevant project regression tests.
6. **Review:** inspect the diff for unintended changes, secrets, data leakage, and scope drift.
7. **Document:** update relevant documentation and validation records, and **always update `CODING_AGENT_LOG.md`** (§10.1), the stage document in `docs/development/` (§10.2) and `HANDOFF.md` (§10.3) before the work counts as done. This applies to every agent, including agents taking over the work (for example Codex), and to work delegated to subagents.
8. **Report:** state files changed, commands run, exact pass / fail / skipped counts, limitations, and remaining blockers.

If the Owner asks for Plan Mode or research only, do not edit implementation code. If a task is blocked, stop at that boundary and report the precise blocker; do not bypass it or continue dependent stages.

Do not commit, push, publish, or deploy unless explicitly requested.

### 8.1 Parallel development with subagents

Owner instruction, 2026-12-15. Applies from the start of the next work progress (CA-008 Part B onwards).

**1. Analyse (main agent).** At the start of each work progress, identify tasks that can run in parallel without interfering. Typical candidates:
- unblocked work that can continue while gated items wait for Owner authorization;
- independent components;
- tests or benchmarks for a stable interface.

A task is parallel-safe only if all of the following hold:
- it is confined to its own directories / files;
- it depends on no unfinished change made by another task, especially a contract change;
- it needs no gated action.

**Only planned work is delegated.** Every delegated task must trace to an approved source:
- a work package in `docs/planning/DEVELOPMENT_PLAN.md`;
- a CONFIRMED decision;
- an explicit Owner request.

Cite that source in the proposal. Never invent or split off work just to keep subagents busy. Preparatory work counts only when a planned task needs it (e.g. an interface brief, or a shared contract that a planned consumer requires).

**2. Discuss before delegating.** Present the proposed split to the Owner. For each task, state:
- scope (directories), inputs and acceptance criteria;
- what stays sequential or blocked, and why;
- the expected interaction risk.

Delegate only after the Owner agrees.

**3. Delegate (subagents).** Give each subagent a complete brief: goal, allowed paths, contracts to use, acceptance criteria, test commands, and these AGENTS.md rules. Subagents that change files work in an isolated git worktree.

Subagents never:
- commit, push or merge;
- edit files outside their assigned paths;
- perform gated actions (paid API calls, model / data downloads, deployment, billing).

**4. Shared files are main-agent only.** Only the main agent edits these:
- `PROJECT_SCOPE.md`, `DECISION_LOG.md`, `OPEN_QUESTIONS.md`, `AGENTS.md`;
- `CODING_AGENT_LOG.md`, `docs/planning/`;
- CI configuration, `scripts/`;
- `packages/` contracts.

A contract change needed by several tasks is made and merged by the main agent before the dependent subagents start.

**5. Integrate and verify (main agent).**
- Review each subagent's diff for scope drift, secrets and data leakage.
- Rerun every affected component's tests and `scripts/check_all.sh`.
- Treat subagent reports as claims to verify, not as evidence.
- Then commit and push per the commit cadence.

**6. Record.**
- Each delegated task gets its own `CODING_AGENT_LOG.md` entry, marked as executed by a subagent.
- The §11 completion report states which work was delegated and how it was verified.

### 8.2 Human review

Owner instruction, 2026-12-30. The Owner reviews only the files in `docs/HUMAN_REVIEW.md` (at most 10; open it only when a task touches one of them). A file belongs there only if **both** hold:
1. it decides a business result, a human approval or a spending limit;
2. only business knowledge can tell whether it is right; tests or an AI review cannot.

AI review is enough for everything else; login and permission code also needs a security review.

- If a change alters the business behaviour of a listed file, set a `REVIEWED` entry to `CHANGED` and explain the change in plain words in the report. Refactoring with proven equal output does not count.
- Only the Owner sets `REVIEWED` or changes the list; agents may propose.
- Open entries do not block `dev/foundation`. Remind the Owner of them before a merge to `main` or a deployment that includes the file.

### 8.3 Keep agent context small without reducing verification

Owner instruction, 2027-01-01. This concerns conversation/tool-output tokens, not the product's LLM API quota in §7. It does not reduce the tests, browser checks, documentation or review required elsewhere in this file.

1. **Read once, by topic.** Start from Git status, the relevant IDs and headings, then bounded file sections. Reuse already-read facts in the same task; reopen a file only when it changed or a specific question remains. Keep the authoritative-register rule in §1.
2. **Freeze before broad checks.** Use focused red/green tests during edits. Run each affected component's full required checks after the last implementation edit. If a later edit can change a result, rerun the affected checks; avoid a full suite while another build or editor is changing its files.
3. **Return small tool outputs.** Ask for a diff summary, named hunks or a test summary first. Bound search and command output; inspect detailed failures only when needed. Keep evidence available in ignored `tmp/` when appropriate, but never store or print secrets there. Do not hide a failed or skipped check.
4. **Batch browser work and CI observation.** Put related browser cases in one isolated run with a recorded baseline and guaranteed cleanup. Poll CI with a concise status at sensible intervals rather than streaming repeated job logs. Continue to perform every authorized acceptance case.
5. **Link instead of copying history.** Keep `HANDOFF.md` current and short; put detailed evidence in the stage document, and make the coding log a concise record that links to it. Preserve all three required updates (§10) and report exact results (§11).
6. **Measure honestly.** If a token-usage meter is available, record before/after counts for a comparable task. If it is unavailable, report qualitative causes and do not invent a token total or savings percentage.

Skipping a required test, browser case, review, or documentation update to save tokens is a scope change and requires the Owner's explicit decision before doing so.

## 9. Testing and quality

- Follow the repository's existing test framework and commands; do not invent commands before inspecting project configuration.
- Add unit tests for deterministic business logic and edge cases.
- Add integration tests for API, database, agent, and provider boundaries using mocks or local fixtures where possible.
- External network calls must not be required for ordinary unit tests.
- Test failure paths, missing data, stale data, malformed units, duplicate events, idempotency, partial shipments, and invalid state transitions where relevant.
- Tests must not consume paid API quota unless explicitly authorized.
- Do not weaken, delete, skip, or rewrite existing tests merely to obtain a passing result.
- Report skipped tests explicitly. Never claim full acceptance if required tests were skipped or failed.

## 10. Documentation and change management

- Keep `PROJECT_SCOPE.md`, `DECISION_LOG.md`, and `OPEN_QUESTIONS.md` synchronized.
- Do not erase decision history. Record superseding decisions with date, rationale, affected decision ID, and Owner approval.
- Record external research with official source URL and access date; distinguish verified facts from estimates and assumptions.
- Keep implementation reports in the repository's established documentation location. Use `tmp/` for temporary reports when requested by the Owner.
- Prefer small, reviewable changes over broad rewrites.
- Before modifying an existing user-authored file, inspect its current content and Git diff.

### 10.1 Coding Agent log (`CODING_AGENT_LOG.md`)

Owner instruction, 2026-12-15:

- **Update after every completed stage.** When a stage or task finishes, update `CODING_AGENT_LOG.md` before starting the next one:
  - tick the checklist items in §A that the evidence supports;
  - update the task index in §B;
  - add a record using the §C template, newest first;
  - update the next planned task in §D.
  - Blocked or aborted work is logged too, with its blocker.
- **Record only what actually happened.** Every record carries the commit, test commands, exact results, limitations and Owner decisions. A test that was not run is written as "未執行" with the reason.
- **Read by section.** For a handover, read §A (current checklist), §B (task index), §D (next task), the newest relevant §C2 record, and any older records named by the task. Search the headings for IDs instead of loading all historical §C2 records. Preserve the complete log; do not rewrite past records.
- **The checklist does not have to match the actual flow 1:1.** Existing log content (stage checklist, next-task section) may be changed **only** in two cases:
  1. development shows that the original flow does not fit the actual needs; or
  2. the flow has to be extended.
  
  Every such change is recorded in the log's "流程調整紀錄" note with date and reason. Convenience, or making progress look complete, is not a valid reason. Past task records are never rewritten.

### 10.2 Stage documentation (`docs/development/`)

Owner instruction, 2026-12-15 (ADR-022). Whenever a stage is completed, record what was done and how it was done in `docs/development/`, so that a future agent or developer can quickly understand the current progress and the methods used, and continue the work.

- **One document per stage or batch of related work**, e.g. `03_SHORTAGE_RISK_P6.md`. Add a new file for new work; update an existing file when a stage is extended.
- **Index.** `docs/development/README.md` lists every stage document with its status and links. Update it in the same change.
- **Required sections:**
  1. Status and scope (plan work packages, decisions);
  2. What was built (components, key files, contracts);
  3. Methods and design decisions, with the reason for each;
  4. How to run and verify (exact commands);
  5. Results and evidence (evidence class; links to `docs/validation/` reports);
  6. Limitations and open items;
  7. Handover notes: where to continue, pitfalls, conventions to keep;
  8. Commits.
- **Language and scope.** Written in English (§11). Summarise and link; do not duplicate component READMEs, validation reports or the root registers.
- **Completeness.** A stage is not complete until its development document is written or updated, together with `CODING_AGENT_LOG.md` (§10.1).
- **Delegated work.** For work done by subagents, the main agent writes or verifies the document.

### 10.3 Handover file (`HANDOFF.md`)

Owner instruction, 2026-12-15. The work must be transferable at any moment to another coding agent (for example Codex) or a developer, without the previous agent's conversation or memory.

- `HANDOFF.md` describes only the **current state**: last verified commit and test counts, in-flight work, gates, next task cards and known pitfalls. It links to authoritative files instead of copying them.
- Keep it concise enough to read at every handover; aim for about 8 KB or less while preserving complete active task cards. Do not repeat completed-task history, detailed test reports, or repository-wide rules already in this file. Link to `CODING_AGENT_LOG.md`, the relevant stage document and validation report. Runtime files such as a pilot manifest are the source of truth for changing counts.
- Update it in the same commit that completes a stage or changes any of those items.
- In that same commit, update `CODING_AGENT_LOG.md` too (§10.1): tick checklist items, update the task index and next task, and add a record. Any agent that takes over keeps this log; it is the shared progress record across agents.
- Commit at every safe stopping point; never leave important state only in uncommitted files or in agent-specific memory.
- A task card is a complete brief: source (plan / decision), steps, allowed paths, acceptance criteria and documentation to update.

## 11. Completion report format

**Language (Owner instruction, 2026-12-15):**
- Reports and replies shown to the Owner in the terminal / chat are written in **Traditional Chinese (繁體中文)**.
- Repository documentation (docs, READMEs, ADRs, code comments, commit messages) is written in **English**.
- `CODING_AGENT_LOG.md` keeps its existing Chinese template.
- Identifiers, commands, paths and metric names stay as-is.


At the end of each stage or task, report:

1. **Status:** PASS / PASS WITH LIMITATIONS / BLOCKED / FAIL.
2. **Scope completed:** what was actually done.
3. **Files changed:** exact paths.
4. **Tests:** exact commands and pass / fail / skipped counts.
5. **Evidence:** official URLs, benchmark outputs, or reproducible artifacts.
6. **Cost:** API and cloud usage; state zero only when verified.
7. **Limitations and risks:** what remains unverified.
8. **Owner decisions required:** concise, specific questions only.
9. **Next authorized step:** do not assume approval for gated work.
10. **Log and docs updated:** confirm `CODING_AGENT_LOG.md` (§10.1) and the stage document in `docs/development/` (§10.2) were updated.

A task is not complete merely because code was written. It is complete only when its acceptance criteria and evidence are reported.

## 12. Monorepo structure and boundaries

Recorded by ADR-017 (2026-12-15, CONFIRMED). See `docs/architecture/MONOREPO_ARCHITECTURE.md`.

### 12.1 Directory responsibilities

| Path | Responsibility | Must not |
|---|---|---|
| `apps/` | User-facing applications (planned: `apps/backend/` FastAPI API, `apps/frontend/`) — HTTP/UI, auth, request handling, orchestration entry points | Fetch from external logistics providers; hold domain calculations that belong to modules |
| `services/` | Independently deployed background services (first: `services/logistics-collector/`) — data acquisition, normalization, validation, dedup, storage with provenance | Compute ETA / risk / compliance; import module internals; run inside the backend process |
| `packages/` | Versioned shared contracts and small shared libraries (first: `packages/logistics-contracts/`) | Contain business logic or provider-specific code |
| `modules/` | Product business capabilities: Spec Compliance, ETA Prediction, Event Intelligence, Shortage Risk, Action Recommendation | Call external data providers directly; bypass backend validation for authoritative writes |
| `data/` | Local data workspace (`public/`, `synthetic/`, `processed/`); contents are git-ignored | Hold committed datasets, supplier PDFs, secrets |
| `docs/` | `architecture/`, `data/`, `decisions/`, `development/` (stage documentation, §10.2), `planning/`, `research/`, `validation/` | Duplicate the authoritative registers kept at the repository root |
| `tmp/` | Temporary reports requested by the Owner | Hold durable documentation |

Root registers (`PROJECT_SCOPE.md`, `DECISION_LOG.md`, `OPEN_QUESTIONS.md`) stay at the repository root and remain authoritative; `docs/decisions/` holds detailed ADRs that are listed in `DECISION_LOG.md`.

### 12.2 Shared contracts

- Data exchanged between a service and a module, or between modules, is defined in `packages/`, not re-declared privately.
- Contracts are versioned. A breaking change updates every producer and consumer in the same change, with tests for each.
- Contracts carry provenance (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`) and must not encode a shipment↔vessel association that is not document-backed.
- Do not define a final schema without the evaluation listed in the package README and Owner authorization.

### 12.3 Independent build, test, and deployment

- Each app, service and package keeps its own dependency file, tests and (where deployable) container/deploy configuration. Do not create a root-level unified `requirements.txt` or force all components into one Python process.
- Do not introduce Nx, Turborepo, Bazel or similar tools without a concrete, documented need and Owner approval.
- Services and the backend may share the PostgreSQL instance, but each writer uses its own role and owns its own schema/tables; consumers read through documented tables/views.

### 12.4 Cross-component changes

- A change that touches more than one top-level component must state the affected components, run each component's tests, and run contract tests where a contract changed.
- Do not import another component's internal modules; use the documented interface or contract.

### 12.5 Structural changes

- Do not move, rename or delete existing directories or files to fit a preferred layout. Propose the change with impact first and get Owner approval.
- Create a reserved directory only when its first real content is added; record planned-but-absent paths in the relevant README instead of creating empty code.

## 13. Owner working preferences (standing instructions)

Recorded 2026-12-16 so that every agent follows them. Until then, some of these lived only in one agent's private memory.

### 13.1 Quality bar: near-enterprise

Owner instruction, 2026-12-15 (準企業級).

- Be ambitious on depth, scale, robustness and auditability **within** the approved scope; do not stop at a toy MVP.
  - Examples: scale presets, performance measurement, reproducible seeded runs, provenance, audit.
- This is not a licence to expand scope or to cross gates (§3, §7).

### 13.2 Commit and push cadence

Owner instruction, 2026-12-15. This is the standing, explicit request that §8 requires before committing.

- Commit and push after every completed, verified unit of work, on branch `dev/foundation`.
- Ask before merging to `main` or opening a pull request.
- Never commit secrets, data files or unverified claims.

### 13.3 Explain decisions so the Owner can learn

Owner instruction, 2026-12-16. The Owner is learning database design, AI agents, MCP and related topics alongside the project.

- **When asking for a decision:**
  - explain in plain Traditional Chinese what the object being decided is and what it does;
  - say why you recommend an option, and what the alternatives cost.
  - Example: not just "use a hash chain?", but what a hash chain is, what it protects against and its limits.
- **Learning notes:**
  - keep `tmp/LEARNING_NOTES.md` (Traditional Chinese, for the Owner) up to date;
  - when new concepts come up in your work, add or extend entries in its structure: what it is → its use in this project → why this choice;
  - also add short "how to read these results" notes for new evaluation results.
- **Location:** `tmp/` is git-ignored (ADR-023 D6), so the file exists only on the Owner's machine. If it is missing, create it; never commit it.
- **Report to the Owner:** in the §11 completion report, say which concepts you added to the notes.
