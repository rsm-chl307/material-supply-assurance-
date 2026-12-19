# HANDOFF.md — current coding-agent handover

Read after `AGENTS.md`. This file holds only current state, active gates and next task cards. For history use `CODING_AGENT_LOG.md` (read §A, §B, §D and relevant §C2 records), `docs/development/README.md` and the linked stage documents. The root scope, decision and open-question registers remain authoritative.

| Field | Current state |
|---|---|
| Branch / last verified code | `dev/foundation`; `7bbd9de` (CA-048), before this documentation handoff commit. |
| Last full regression | `scripts/check_all.sh`: **897 passed, 18 optional local-DB skips, 0 failed** across 11 components (CA-048). |
| Synthetic SPEC | Seven English v2 draft profiles and 82 controls; v1 SPEC/COA is historical benchmark only. All limits are assumptions. See stages 04 and 24. |
| Current work | No implementation in flight. CA-029 final audit and CA-048 synthetic SPEC v2 are complete with documented limitations. |
| Authorized offline work | CA-040–043 completed the four 2026-12-18 units; stage details: `docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`, `20_DEMO_ACCESS_P9.md`, `21_REPLAY_DEMO_P9.md`, `22_INTERNAL_MCP_P8.md`. |
| Working tree | Clean before CA-049 documentation update; recheck after checkout. Preserve any new work. |

## 3. Completed observation and local artifacts

CA-029: **18/24 attempts OK**, six rounds and 18/18 saved-file hashes verified; late and missed rounds limit cadence claims. The deadline has passed. See `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`; preserve git-ignored `data/public/twport_pilot/` until its manifest's retention review. Public observations must not enter synthetic-only `msa_dev`.

CA-048: the current generated v2 fixture is git-ignored `data/synthetic/specs-v2-2.0.0/` (7 JSON, 7 PDF, 7 XLSX, manifest). Its source catalogue and generator are committed in `packages/synthetic-data/`; regenerate if the local fixture is absent. V1 documents remain historical benchmark input only. See `docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`.

## 4. Active gates

| Gate | Current boundary / source |
|---|---|
| CA-029 extension | Any extra time, requests, port or destination database needs Owner approval; ADR-029. |
| C11 live event source | No live P7 ingestion, repeated collection or shipment-impact claim authorized. The Owner must select source, access, attribution, sample/rate and retention conditions. Coverage of the separate `kh-vtc1` subdomain and historical status remains VERIFY. See `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md` and `docs/validation/EVENT_SOURCE_FIT_C11.md`. |
| Paid LLM / embeddings | Each V7–V9 API run needs separate Owner approval with model, token/cost estimate and cap. Budget US$5; application cap US$4.50; kill switch stays on otherwise (ADR-023). |
| Database / deployment | ADR-026 permits feature tables in existing schemas via reviewed Alembic SQL. A new schema, role or database, cloud deployment or V1–V6 infrastructure test needs Owner approval. `msa_dev` is SYNTHETIC-only. |

P8-WP2 has an internal draft/formal authority service; P5-WP4 has a default-closed formal milestone route. Production identity and trusted shipment/document registries are not wired. P7-WP2 has SYNTHETIC-only matching; P7-WP3 remains gated. See stages 12, 15 and 16 in `docs/development/README.md`.

CA-038/043 added offline P8-WP3 risk/action graphs, Supervisor routing and a local PostgreSQL checkpoint saver. The default remains process-local; production identity/thread ownership, retention and live LLM integration remain open. See `docs/development/18_LANGGRAPH_WORKFLOWS_P8.md`.

## 5. Next task cards for Claude Code

`CLAUDE.md` imports `AGENTS.md` and this file. Start with Git status and the reads in §6. Do not infer that a completed offline slice also authorizes production integration.

### First ready unit: extend P9-WP1 offline replay

- **Source/authorization:** `docs/planning/DEVELOPMENT_PLAN.md` P9-WP1; Owner's 2026-12-18 offline authorization; `docs/development/21_REPLAY_DEMO_P9.md` §6.
- **Inputs and steps:** inspect existing replay code/tests and stage 21. Use only existing SYNTHETIC generator and validated module outputs. Precompute coherent ETA P50/P80/P90, shortage, compliance and recommendation panels beside the eight-frame shipment timeline. Preserve entity IDs, source-file hashes, seed, versions and evidence class; distinguish Physical Arrival from Available-to-Use. LLM kill switch stays ON.
- **Allowed paths:** `apps/backend/` replay files/tests; existing module public APIs when needed; relevant `docs/development/`, `docs/validation/`, `CODING_AGENT_LOG.md` and `HANDOFF.md`. A shared contract change is a separate main-agent review step.
- **Acceptance:** all panels agree on IDs and provenance; tampered input/artifact fails closed; replay works without live LLM; focused tests and `scripts/check_all.sh` pass. Record exact results and limits, then commit/push per AGENTS.md §13.2.
- **Interaction risk:** no CA-029 collection, public-data write or production identity binding is needed.

### Later candidate: v2 SPEC parser and linked COA benchmark

- **Source:** `PROJECT_SCOPE.md` §5 and `docs/development/24_ENTERPRISE_SYNTHETIC_SPECS_P3.md` §6. This is a proposed follow-up, not an accepted v2 benchmark or formal buyer-rule integration.
- **Preparation:** review `docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`, v1 format contract, parser and shared contracts; define applicability/evidence fields and exact test scope before implementation. Keep the v1 benchmark reproducible. Tests should cover missing method/evidence, drawing revision mismatch, POE/EPE confusion and informational-only rows; zero false PASS on missing critical evidence.
- **Boundary:** all v2 limits remain `SYNTHETIC` and `DRAFT_SYNTHETIC_NOT_APPROVED`. Do not copy supplier values into buyer authority or call a synthetic set expert-reviewed. Raise any new schema/role/database gate before implementing it.

### Gated: C11 live event source

- **Source:** `PROJECT_SCOPE.md` §8, plan P7 and `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`.
- **Owner decision needed before live ingestion:** select source/endpoint, allowed access, attribution, sample/rate and retention conditions. Read-only source/terms research is allowed. No recurring collection or shipment-impact claim is authorized.

## 6. Operating checks and pitfalls

- Read `AGENTS.md` and this file first (`CLAUDE.md` imports both), then `docs/planning/DEVELOPMENT_PLAN.md` P9-WP1 and §6–7, `docs/development/README.md`, stage 21 and any stage linked by the chosen task. Read `CODING_AGENT_LOG.md` §A, §B, §D and CA-049/048/047 as relevant; search the three root registers by topic per AGENTS.md §1. Inspect Git status before edits.
- Preserve the CA-029 local archive. Run `scripts/secrets_status.sh` for SET/UNSET only; never print secret values.
- Local PostgreSQL 17/pgvector and BGE-M3 are already authorized. Database URLs live outside Git in `~/.config/material-supply-assurance/secrets.env`. The backend is at Alembic revision 0006; the collector has its own migration.
- Keep vessel events separate from shipment evidence. TWPort/MPB source times and cross-port behavior still need source-specific verification. Public Taiwan files may be Big5/cp950.
- `uv sync --locked` is used in CI; changing dependencies requires updating affected lock files. Consult `AGENTS.md` for authority, documentation and commit rules.
- Prior subagent worktree isolation failed in this environment and wrote to the main tree. Follow `AGENTS.md` §8.1, verify isolation before delegated edits, and stage only intended paths.
