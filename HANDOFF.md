# HANDOFF.md: coding-agent handover

Read this right after `AGENTS.md`. It lets any coding agent (Claude Code, Codex, others) or developer continue the work without the previous agent's conversation or memory.

It only describes **current state and next work**. Details live in the linked files; if something here disagrees with them, the linked file wins, and you should report the mismatch.

For one progress view and a key to `Stage`, `P/WP`, `CA`, `T` and `V` identifiers, see `docs/development/README.md` §Progress map and identifiers. Task cards currently stop at T6; V9 is a validation question, not a task card.

| Field | Value |
|---|---|
| Last updated | 2026-12-17 |
| Last fully verified commit | CA-028 commit on `dev/foundation`; resolve with `git log -1 --format=%h -- HANDOFF.md` |
| Full-regression counts at that commit | 854 passed, 11 skipped (optional DB tests), 0 failed across ten components; collector 89 passed |

The Owner authorized offline T5/T6 and selected V9 primary metrics on 2026-12-16 (ADR-027). T5 (CA-021) and T6 (CA-022) are complete. The T6 tuning-selected weight did not beat the existing default on held-out synthetic queries, so the default remains. Paid V9 calls remain gated.

CA-023 completed the Stage 2 logistics-contract readiness review while the final schema was gated. `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md` retains the evidence and limitations. CA-024 removed one-time recommendations from repository documents.

CA-025 completed P5-WP1 under ADR-028. `packages/logistics-contracts` 0.1.0 and `docs/development/10_LOGISTICS_EVENT_CONTRACT_P5.md` document the verified result. Stage 2 is complete. Continuous TWPort collection remains gated.

CA-026 completed the offline P5-WP2/3 adapters. `services/logistics-collector` maps existing MPB rows and TWPort Big5 snapshots into vessel-scoped shared events; `docs/development/11_OFFLINE_LOGISTICS_PROVIDERS_P5.md` records the sample check. Handover verification reran the full regression (828 passed, 9 optional DB skips, 0 failed) and the 24 backend endpoint tests (all passed). Stage 3A persistence and freshness remain open.

On 2026-12-17 the Owner selected Stage 3A option C: sequential offline milestone intake, synthetic-only persistence/freshness, then a Kaohsiung TWPort observation capped at 48 hours and 24 requests after stop and retention rules are ready. The local logistics schema/role needed for synthetic tests is authorized. CA-027 completed the P5-WP4 offline candidate validation core (`docs/development/12_MILESTONE_IMPORT_P5.md`); it has no authoritative write or HTTP intake route yet.

CA-028 completed synthetic-only collector storage and evidence-backed freshness (`docs/development/13_LOGISTICS_STORAGE_FRESHNESS_P5.md`). The independent collector migration was applied to `msa_dev`; `MSA_COLLECTOR_DATABASE_URL` now holds a local collector login outside Git. The bounded observation is next. No public data entered `msa_dev`.

## 1. Before you change anything: verify the state

```bash
git status && git log --oneline -5          # 1. compare with "Last verified commit" above
scripts/check_all.sh                        # 2. must pass, with the counts above (or higher)
scripts/secrets_status.sh                   # 3. shows only SET / UNSET; never print secret values
```

Then act on what you found:

- **HEAD is newer than the last verified commit.** Read `git log` and the newest entries in `CODING_AGENT_LOG.md` §C2 first.
- **The working tree has uncommitted changes.** See §3 below. Never discard them; they may be in-flight work.
- **`check_all.sh` fails.** Fix that or report it before starting new work. Never weaken tests (AGENTS.md §9).

## 2. Rules that matter most (full rules: `AGENTS.md`)

- **Authority.** `PROJECT_SCOPE.md`, `DECISION_LOG.md` and `OPEN_QUESTIONS.md` are authoritative. Never change a CONFIRMED decision without the Owner.
- **Gates.** No paid API call, deployment, billing, bulk download or long-running collection without explicit Owner authorization (§4 lists the gates).
- **Synthetic data.** Never present SYNTHETIC results as real-world performance. Vessel ≠ Shipment.
- **Component boundaries.** Each component is its own `uv` project. Components exchange data only through `packages/` contracts and never import another module's internals.
- **Language.** Reports to the Owner are written in **Traditional Chinese**. Repository docs, code comments and commit messages are written in **English**. `CODING_AGENT_LOG.md` keeps its Chinese template.
- **Commits:**
  - commit and push after each verified unit of work, on `dev/foundation` (never merge to `main` without asking);
  - end each commit message with the attribution line for your agent, e.g. `Co-Authored-By: <your agent> <...>`.
- **Owner preferences (AGENTS.md §13):** near-enterprise quality within scope; commit and push per verified unit; when asking for a decision, explain the concept in plain Traditional Chinese, and keep `tmp/LEARNING_NOTES.md` updated (local, git-ignored).
- **After every stage (mandatory for every agent, including you):**
  - update `CODING_AGENT_LOG.md` (§10.1): checklist, task index, next task, plus a new record using its Chinese template, newest first;
  - write or update a `docs/development/` stage document (§10.2);
  - update **this file** (§7 below);
  - report in the AGENTS.md §11 format.

## 3. In-flight work

| ID | Work | State | Where | How to continue |
|---|---|---|---|---|
| — | MPB 99641 history downloaded (Owner approved) | Done: 81 monthly files 2020-01..2026-10 (the dataset itself lacks 2024-05), 62 MB, git-ignored | `data/public/mpb_99641/raw/`, `manifest.json` (SHA-256 per file) | Task card T2 |

**Uncommitted in-flight work:** None after the CA-026 verified commit. Check `git status` before new work; preserve any later changes.

**Owner decisions received 2026-12-16:** T5 and T6 were authorized offline and are complete. V9 uses `document` Recall@5 and `family` Precision@5 as primary task metrics (ADR-027); thresholds are calibrated after benchmark evidence. The Owner prefers Stage dependency order as the main progress view and permits independent later tasks in parallel after the split is presented and agreed (§8.1). Paid V9 calls still need per-run authorization.

**Owner authorization received:** ADR-028 authorized the local P5-WP1 contract and tests; CA-025 completed them. This authorization did not cover continuous collection, new database objects or paid APIs.

## 4. Gates (do not cross without the Owner)

| Gate | Status |
|---|---|
| V7 / V8 / V9 paid OpenAI calls (`gpt-6-luna`, `text-embedding-3-small`) | Key goes in `~/.config/material-supply-assurance/secrets.env`. Each run needs its own authorization with a cost estimate. Kill switch `MSA_LLM_KILL_SWITCH=1` stays on otherwise. Budget: US$5 total, application cap US$4.50, embeddings included (ADR-023). |
| `packages/logistics-contracts` final schema (P5-WP1) | Authorized by ADR-028 and implemented in CA-025 |
| TWPort XML collector / continuous collection (P5-WP3) | Owner authorized only a bounded Kaohsiung type 5/6/7 observation on 2026-12-17: at most 48 hours and 24 requests, after stop/retention rules are implemented. Any expansion remains gated. |
| New database tables | Approved model (ADR-026): add tables as Alembic SQL revisions in `apps/backend/migrations`, following `PERSISTENCE_PROPOSAL.md` §4. A **new schema, role or database** still needs the Owner. Real or public data must not go into `msa_dev` (SYNTHETIC only). |
| Cloud deployment, V1–V6 infrastructure tests (P9) | Gated |
| `text-embedding-3-large`, rerankers | Only if V9 shows the small model is insufficient |

**Already authorized and available locally:**

| Resource | Details |
|---|---|
| PostgreSQL 17 + pgvector 0.8.0 | localhost only; database `msa_dev` (SYNTHETIC only). Logins in the secrets file: `MSA_DATABASE_URL` (app), `MSA_MIGRATOR_DATABASE_URL` (migrations), `MSA_INDEXER_DATABASE_URL` (retrieval writer), `MSA_COLLECTOR_DATABASE_URL` (collector writer). If needed, start with `pg_ctlcluster 17 main start`. |
| BGE-M3 model | `data/models/bge-m3/` (revision pinned in `docs/data/README.md`). PyTorch CPU installation authorized (ADR-025). Measured on CPU: about 5.9 chunks/s, about 2 GB peak RSS. |
| Public logistics samples | `data/public/logistics_samples/` |

## 5. Task cards (next authorized work, in recommended order)

Each card is a complete brief. Before starting, read the files it names plus AGENTS.md.

### Stage 3A bounded Kaohsiung TWPort observation (next)

- **Source:** `docs/planning/DEVELOPMENT_PLAN.md` P5-WP3; Owner's 2026-12-17 option C authorization; `docs/development/11_OFFLINE_LOGISTICS_PROVIDERS_P5.md` and `13_LOGISTICS_STORAGE_FRESHNESS_P5.md`.
- **Steps:** verify current official TWPort endpoint and terms. Implement a local one-shot fetch with an atomic manifest, hard deadline and request counter. Run at most four fetches per feed per day for type 5/6/7 at Kaohsiung, for at most 48 hours and 24 attempted requests total. Stop on source errors/rate limiting; keep raw bytes and hashes in git-ignored `data/public/`, not `msa_dev`. Profile observed update intervals, field shapes, repeated/corrected values and gaps. Record source evidence and limitations.
- **Allowed paths:** `services/logistics-collector/`, `data/public/` (git-ignored), `docs/development/`, `docs/validation/`; main agent alone edits root registers, planning and scripts. No other port, large download, paid provider, cloud deployment or public-data database write.
- **Acceptance:** offline tests prove the hard cap, deadline, atomic manifest and error stop; full regression passes; the bounded observation stops within both caps; report exact attempts, successful snapshots, hashes, change counts and missing evidence. Keep raw files locally for 30 days after observation, then request an explicit retention decision; no automatic purge.
- **Gates:** any expansion beyond the stated Kaohsiung cap requires new Owner authorization. Source timezone, cross-port behavior and shipment linkage remain VERIFY unless supported by evidence.

### Done since the last handover update

- **Collector synthetic-only persistence/freshness** (CA-028): independent migration, local collector writer, cross-batch event revisions, evidence-backed freshness; full regression 854 passed/11 optional skips. Six temporary synthetic test snapshots were cleaned up after a rollback-test fix.
- **P5-WP4 offline candidate validation core** (CA-027): manual/CSV rows validated against trusted shipment, line and document indexes; synthetic tests pass. Storage and HTTP intake remain open.
- **P5-WP2/3 offline provider adapters** (CA-026): MPB/TWPort snapshots map to vessel-scoped shared events; full regression passed 828 tests with 9 optional DB skips. No polling or storage.
- **P5-WP1 logistics-event contract** (CA-025): shared package 0.1.0, versioned JSON Schemas and 14 offline tests; Stage 2 complete under ADR-028.
- **Stage 2 readiness** (CA-023): existing public sample/profile review and confirmed-decision reconciliation are in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`; ADR-028 later authorized the contract.
- **T6** held-out hybrid retrieval tuning (CA-022): `docs/validation/RETRIEVAL_TUNING_SYNTHETIC.md`; tuning chose BM25 weight 0.5 but the held-out six-cell mean was 0.896 vs 0.913 for equal RRF. No default change.
- **T5** synthetic ETA and shortage validation rerun (CA-021): current reports use generator 0.2.0; previous 0.1.0 reports retained as `_V010.md` files.
- **T3** retrieval baseline (CA-017): `docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md`. `msa_dev` holds the standard set's chunks and BGE-M3 vectors. The indexer login is `MSA_INDEXER_DATABASE_URL`.
- **T2b** MPB calibration (CA-016): `scenario.port_disruption_length` is PUBLIC_PROXY 1-2-4 d (generator 0.2.0). The ETA / shortage validation reports were rerun in T5.
- **Persistence foundation** (ADR-026, CA-015): bootstrap, Alembic revisions 0001–0003 applied to `msa_dev`. `MSA_MIGRATOR_DATABASE_URL` is in the secrets file.
- **T2** MPB 99641 reader + profile: `services/logistics-collector`, report `docs/research/logistics/MPB_99641_PROFILE.md` (CA-013).
- **T4** backend skeleton: `apps/backend`, in CI (CA-014).
- **T1** end-to-end spec-compliance benchmark: `docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`; 0 false PASS. The incomplete-SPEC cap must also be enforced by the backend approval workflow (P8-WP2).

## 6. Known pitfalls

- **Worktree isolation.** Subagent worktree isolation did not take effect in this environment; parallel agents wrote to the main tree. Commit only your own paths (`git add <paths>`), and verify on a clean `git worktree add --detach` copy before committing.
- **Lock files.** Changing a package's dependencies makes dependent components' `uv.lock` stale, and CI uses `uv sync --locked`.
- **Encoding.** Public Taiwan data is Big5 / cp950. Python's XML parser rejects `encoding="BIG5"`: decode first, then strip the declaration.
- **reportlab fonts.** The bundled font lacks superscripts ⁴–⁹. Use a local TTF (no downloads) or avoid those glyphs.
- **JSON Schemas.** After any contract change, regenerate them: `cd packages/domain-contracts && uv run python -m domain_contracts.schema_export schemas`.
- **Agent tool assumptions.** Claude-specific tools (memory, SendMessage, subagents) are not available to other agents. Everything needed is in the repository.

## 7. Keeping this file current

Update this file in the same commit that completes any stage or changes state:
- last verified commit and test counts;
- in-flight work;
- gates;
- task cards: remove the finished ones and add new ones from `docs/planning/DEVELOPMENT_PLAN.md`.

Leave nothing important only in uncommitted files: commit at every safe stopping point.
