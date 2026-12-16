# HANDOFF.md: coding-agent handover

Read this right after `AGENTS.md`. It lets any coding agent (Claude Code, Codex, others) or developer continue the work without the previous agent's conversation or memory.

It only describes **current state and next work**. Details live in the linked files; if something here disagrees with them, the linked file wins, and you should report the mismatch.

For one progress view and a key to `Stage`, `P/WP`, `CA`, `T` and `V` identifiers, see `docs/development/README.md` §Progress map and identifiers. Task cards currently stop at T6; V9 is a validation question, not a task card.

| Field | Value |
|---|---|
| Last updated | 2026-12-16 |
| Last verified commit | the commit that last changed this file: `git log -1 --format=%h -- HANDOFF.md` (branch `dev/foundation`) |
| Verified test counts at that commit | domain-contracts 110 · llm-gateway 41 · synthetic-data 113 · eta_prediction 28 · shortage_risk 29 · spec_compliance 310 + 2 skipped (opt-in DB) · action_recommendation 40 · backend 61 + 7 skipped (opt-in local-DB tests; 68 pass with the DB) · logistics-collector 68 (0 failed) |

The development index's stale gate list and the backend stage document's outdated persistence wording were corrected in CA-019. No product gate or task authorization changed.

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

No uncommitted in-flight work as of the last verified commit.

**Waiting for the Owner (asked 2026-12-16, no answer yet):**

1. **Primary k for the V9 retrieval gate** (C7). Proposed: Recall@5 for the `document` task and Precision@5 for the `family` task; the thresholds are set after V9.
2. **Start T5 and T6?** Both are offline and need no new gate. Proceed if the Owner says so.

## 4. Gates (do not cross without the Owner)

| Gate | Status |
|---|---|
| V7 / V8 / V9 paid OpenAI calls (`gpt-6-luna`, `text-embedding-3-small`) | Key goes in `~/.config/material-supply-assurance/secrets.env`. Each run needs its own authorization with a cost estimate. Kill switch `MSA_LLM_KILL_SWITCH=1` stays on otherwise. Budget: US$5 total, application cap US$4.50, embeddings included (ADR-023). |
| `packages/logistics-contracts` final schema (P5-WP1) | Needs Owner authorization (see its README) |
| TWPort XML collector / any continuous collection (P5-WP3) | Gated |
| New database tables | Approved model (ADR-026): add tables as Alembic SQL revisions in `apps/backend/migrations`, following `PERSISTENCE_PROPOSAL.md` §4. A **new schema, role or database** still needs the Owner. Real or public data must not go into `msa_dev` (SYNTHETIC only). |
| Cloud deployment, V1–V6 infrastructure tests (P9) | Gated |
| `text-embedding-3-large`, rerankers | Only if V9 shows the small model is insufficient |

**Already authorized and available locally:**

| Resource | Details |
|---|---|
| PostgreSQL 17 + pgvector 0.8.0 | localhost only; database `msa_dev` (SYNTHETIC only). Logins in the secrets file: `MSA_DATABASE_URL` (app), `MSA_MIGRATOR_DATABASE_URL` (migrations), `MSA_INDEXER_DATABASE_URL` (retrieval writer). If needed, start with `pg_ctlcluster 17 main start`. |
| BGE-M3 model | `data/models/bge-m3/` (revision pinned in `docs/data/README.md`). PyTorch CPU installation authorized (ADR-025). Measured on CPU: about 5.9 chunks/s, about 2 GB peak RSS. |
| Public logistics samples | `data/public/logistics_samples/` |

## 5. Task cards (next authorized work, in recommended order)

Each card is a complete brief. Before starting, read the files it names plus AGENTS.md.

### T5: Re-run synthetic validation reports with generator 0.2.0

- **Source:** CA-016 follow-up.
- **Do:** re-run the ETA baseline and shortage-risk evaluations, which still show generator 0.1.0, with the regenerated standard datasets. Update `docs/validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md` and `SHORTAGE_RISK_EVALUATION_SYNTHETIC.md` with the exact commands; keep earlier numbers in the history.

### T6: Hybrid retrieval tuning (P3-WP3 follow-up)

- **Source:** `docs/development/08_RETRIEVAL_BASELINE_P3.md` §6.
- **Do:** split the query set into tuning and test parts, then compare weighted RRF with "BM25 only for Latin terms". Report on the test split only.
- **Primary k for V9:** awaits the Owner (C7).

### Done since the last handover update

- **T3** retrieval baseline (CA-017): `docs/validation/RETRIEVAL_BASELINE_SYNTHETIC.md`. `msa_dev` holds the standard set's chunks and BGE-M3 vectors. The indexer login is `MSA_INDEXER_DATABASE_URL`.
- **T2b** MPB calibration (CA-016): `scenario.port_disruption_length` is PUBLIC_PROXY 1-2-4 d (generator 0.2.0). Follow-up: re-run the ETA / shortage validation reports, which still show generator 0.1.0.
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
