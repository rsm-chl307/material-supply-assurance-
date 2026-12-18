# HANDOFF.md — current coding-agent handover

Read after `AGENTS.md`. This file holds only current state, active gates and next task cards. For history use `CODING_AGENT_LOG.md` (read §A, §B, §D and relevant §C2 records), `docs/development/README.md` and the linked stage documents. The root scope, decision and open-question registers remain authoritative.

| Field | Current state |
|---|---|
| Branch / last verified code | `dev/foundation`; CA-038 (this handover commit). Resolve its hash with `git log -1 --format=%h -- HANDOFF.md`. |
| Last full regression | `scripts/check_all.sh`: **890 passed, 17 optional local-DB skips, 0 failed** across 11 components (CA-038). |
| Current work | CA-029 bounded Kaohsiung TWPort observation is **IN PROGRESS**; final validation follows the deadline or early stop. |
| Local Owner reference | CA-039 created `tmp/RESUME_TECH_REFERENCE.md` (Traditional Chinese, git-ignored); stage record: `docs/development/19_RESUME_TECH_REFERENCE.md`. |
| Authorized offline work | CA-040 P9-WP2 offline access/index design done; P9-WP1 replay, P8-WP4 internal MCP and P8-WP3 checkpoint follow-up are in progress under Owner authorization (2026-12-18). |
| Replay | CA-041 added `/demo/replay` and a versioned SYNTHETIC artifact; `docs/development/21_REPLAY_DEMO_P9.md`. |
| Internal tools | CA-042 added in-process MCP-shaped read/draft-write contracts; no transport or public route. See `docs/development/22_INTERNAL_MCP_P8.md`. |
| Working tree | Check `git status` before work. Do not discard any in-flight changes. |

## 3. In-flight observation: CA-029

ADR-029 permits only Kaohsiung TWPort types 5/6/7, at most **48 hours, 24 attempted requests, and four per feed per UTC day**. It started 2026-12-17T03:33:51Z; the original deadline is 2026-12-19T03:33:51Z. At the 2026-12-17 handover check, the local manifest held **6/24 attempts, all OK, two rounds**; the second round was late, at 11:22:10Z. A 60-second sleep bound was added in CA-032 without resetting the manifest or deadline. The sampled gap must appear in the final report.

The live source of truth is git-ignored `data/public/twport_pilot/manifest.json`, plus `pilot.pid` and `pilot.log`. Recheck these before reporting counts. Preserve the manifest, raw snapshots, request cap and retention period. Public observations must not enter synthetic-only `msa_dev`. See `docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`.

## 4. Active gates

| Gate | Current boundary / source |
|---|---|
| CA-029 extension | Any extra time, requests, port or destination database needs Owner approval; ADR-029. |
| C11 live event source | No live P7 ingestion, repeated collection or shipment-impact claim authorized. The Owner must select source, access, attribution, sample/rate and retention conditions. Coverage of the separate `kh-vtc1` subdomain and historical status remains VERIFY. See `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md` and `docs/validation/EVENT_SOURCE_FIT_C11.md`. |
| Paid LLM / embeddings | Each V7–V9 API run needs separate Owner approval with model, token/cost estimate and cap. Budget US$5; application cap US$4.50; kill switch stays on otherwise (ADR-023). |
| Database / deployment | ADR-026 permits feature tables in existing schemas via reviewed Alembic SQL. A new schema, role or database, cloud deployment or V1–V6 infrastructure test needs Owner approval. `msa_dev` is SYNTHETIC-only. |

The four Owner-authorized preparatory units CA-033–036 are committed. P8-WP2 has an internal draft/formal authority service; P5-WP4 has formal milestone storage and a default-closed HTTP route. Production identity and trusted shipment/document indexes are not wired. P7-WP2 has SYNTHETIC-only matching/evaluation; real extraction and P7-WP3 remain gated. See `docs/development/12_MILESTONE_IMPORT_P5.md`, `docs/development/16_BACKEND_SPEC_AUTHORITY_P8.md`, `docs/development/15_EVENT_EVIDENCE_SCORING_P7.md` and `docs/validation/EVENT_MATCHING_SYNTHETIC.md`.

CA-038 added offline P8-WP3 risk/action specialist graphs and backend Supervisor routing with mock-language tests. It uses process-local checkpoints; production durable checkpoint and live LLM integration remain open. See `docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`.

## 5. Next task cards

### CA-029 final verification

- **Source:** ADR-029; `docs/planning/DEVELOPMENT_PLAN.md` P5-WP3; `docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`.
- **When:** the 2026-12-19T03:33:51Z deadline, or an earlier documented stop. Do not claim a final observation before then.
- **Steps:** inspect manifest, PID/log and every raw-file hash; reconcile attempt/success/error counts, duration and per-feed daily caps. Parse each saved snapshot; report per-feed row/field changes, observed intervals and the late-sample gap. Label results REAL_OBSERVED at vessel level; make no shipment or ETA accuracy claim.
- **Allowed paths:** read local `data/public/twport_pilot/`; write `docs/validation/`, `docs/development/` and current-state registers. Change service code only for a demonstrated defect. Do not reset caps or delete raw files before the retention review.
- **Acceptance:** exact counts and hashes reconcile; status is PASS / PASS WITH LIMITATIONS / BLOCKED from evidence; affected tests and `scripts/check_all.sh` pass; update `CODING_AGENT_LOG.md`, the stage document and this file; commit/push the verified unit.
- **Gate:** any extension needs separate Owner authorization.

### C11 live source (Owner decision)

- **Source:** `PROJECT_SCOPE.md` §8; `docs/planning/DEVELOPMENT_PLAN.md` P7; `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`.
- **Decision needed:** source class and specific endpoint, allowed access method, sample/rate and retention bounds, attribution. Explain the alternatives and licence uncertainty to the Owner before asking.
- **After approval:** verify effective terms, field/time semantics and a small permitted sample protocol; keep vessel and shipment evidence separate. No live adapter or collector before this gate.
- **Allowed preparation now:** read-only official source/terms research and updates to the C11 brief or open-question register.
- **Acceptance / documentation:** record the Owner's selected conditions in `DECISION_LOG.md`, synchronize `PROJECT_SCOPE.md` and `OPEN_QUESTIONS.md`, and update the C11 brief, relevant stage document, `CODING_AGENT_LOG.md` and this handover. Verify rights and sample protocol before any live implementation.

### Other offline work available for Owner selection

- **P9-WP1:** synthetic-data, precomputed replay demo; define a narrow UI/replay task card before implementation. No live API or cloud service is required.
- **P9-WP2:** access and quota design (invite identity, per-invite/daily limits, kill-switch UI), plus trusted shipment/document index design for the existing default-closed backend routes. Production binding and deployment remain gated.
- **P8-WP4:** offline internal MCP read and controlled-write tool contracts with mock backend validation; no public exposure. Scope and authorization should be selected before implementation.
- **P8-WP3 follow-up:** durable `agent_state` checkpointer design/migration and additional specialists after their inputs and review rules are scoped. Keep checkpoints separate from formal records.

## 6. Operating checks and pitfalls

- At handover: `git status`, latest commits and relevant log entries; inspect the CA-029 manifest. Run `scripts/secrets_status.sh` for SET/UNSET only; never print secret values.
- Local PostgreSQL 17/pgvector and BGE-M3 are already authorized. Database URLs live outside Git in `~/.config/material-supply-assurance/secrets.env`. The backend is at Alembic revision 0005; the collector has its own migration.
- Keep vessel events separate from shipment evidence. TWPort/MPB source times and cross-port behavior still need source-specific verification. Public Taiwan files may be Big5/cp950.
- `uv sync --locked` is used in CI; changing dependencies requires updating affected lock files. Consult `AGENTS.md` for authority, documentation and commit rules.
- Prior subagent worktree isolation failed in this environment and wrote to the main tree. Follow `AGENTS.md` §8.1, verify isolation before delegated edits, and stage only intended paths.
