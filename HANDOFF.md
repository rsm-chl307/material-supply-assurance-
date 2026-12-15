# HANDOFF.md: coding-agent handover

Read this right after `AGENTS.md`. It lets any coding agent (Claude Code, Codex, others) or developer continue the work without the previous agent's conversation or memory.

It only describes **current state and next work**. Details live in the linked files; if something here disagrees with them, the linked file wins, and you should report the mismatch.

| Field | Value |
|---|---|
| Last updated | 2026-12-15 |
| Last verified commit | the commit that last changed this file: `git log -1 --format=%h -- HANDOFF.md` (branch `dev/foundation`) |
| Verified test counts at that commit | domain-contracts 110 · llm-gateway 41 · synthetic-data 113 · eta_prediction 28 · shortage_risk 29 · spec_compliance 289 · action_recommendation 40 (0 failed, 0 skipped) |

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

## 4. Gates (do not cross without the Owner)

| Gate | Status |
|---|---|
| V7 / V8 / V9 paid OpenAI calls (`gpt-6-luna`, `text-embedding-3-small`) | Key goes in `~/.config/material-supply-assurance/secrets.env`. Each run needs its own authorization with a cost estimate. Kill switch `MSA_LLM_KILL_SWITCH=1` stays on otherwise. Budget: US$5 total, application cap US$4.50, embeddings included (ADR-023). |
| `packages/logistics-contracts` final schema (P5-WP1) | Needs Owner authorization (see its README) |
| TWPort XML collector / any continuous collection (P5-WP3) | Gated |
| Database schema / migrations for the backend | Propose a design and get Owner approval first |
| Cloud deployment, V1–V6 infrastructure tests (P9) | Gated |
| `text-embedding-3-large`, rerankers | Only if V9 shows the small model is insufficient |

**Already authorized and available locally:**

| Resource | Details |
|---|---|
| PostgreSQL 17 + pgvector 0.8.0 | localhost only; database `msa_dev`. Connection is `MSA_DATABASE_URL` in the secrets file. If needed, start with `pg_ctlcluster 17 main start`. |
| BGE-M3 model | `data/models/bge-m3/` (revision pinned in `docs/data/README.md`) |
| Public logistics samples | `data/public/logistics_samples/` |

## 5. Task cards (next authorized work, in recommended order)

Each card is a complete brief. Before starting, read the files it names plus AGENTS.md.

### T1: End-to-end spec-compliance benchmark on the synthetic documents

- **Source:**
  - ADR-006; plan P4-WP2 and P4-WP4;
  - interface brief `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md` (the contract between generator and parser).
- **State:** the generator (CA-009, `msa-synthetic documents`) and the parser (CA-010, `msa-spec parse`) are committed. The generator's cross-check found 18 generator label variants that the parser cannot map (listed in `CODING_AGENT_LOG.md` CA-009), causing 104 verdict mismatches on the `standard` set; apart from those, parser + rules agreed with every expected outcome.
- **Steps:**
  1. Decide per label: add realistic variants to `spec_compliance/parsing/labels.py` (`VARIANTS`). Do **not** change the generator to fit the parser; that would make the test circular. Report parser label coverage as its own metric, measured before and after.
  2. **End-to-end benchmark:** generator → `spec_compliance.parsing.parse_document(path, family=<truth family>)` → `rules.evaluate`, compared with `truth/expected_outcomes.jsonl` and `expected_verdicts.jsonl`.
     - Approve the parsed SPEC drafts through `RequirementWorkflow(four_eyes=False)`, the demo profile (ADR-021).
     - Report per defect type: parse success, outcome accuracy, unmapped labels, and false PASS (must be 0).
     - Write it to `docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`, labelled SYNTHETIC (keep it separate from Public Document Benchmark results, A8).
     - Put the benchmark code in `modules/spec_compliance` (e.g. `benchmark.py` plus the CLI `msa-spec benchmark`). Tests build documents through the synthetic_data public API (dev dependency; re-lock).
  3. Note the brief deviations the generator recorded (CA-009): clean categorical rows expect `PASS / ALLOWED`; PDFs write exponents as `×10^15` because the bundled font lacks superscripts 4–9. Update `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md` to match (main-agent file).
- **Acceptance:**
  - all tests pass;
  - false PASS = 0;
  - every unmapped label is either added to `spec_compliance/parsing/labels.py` (`VARIANTS`) or reported.
- **Docs:** `docs/development/04_SPEC_COMPLIANCE_P3_P4.md` and `01_SYNTHETIC_DATA_P2.md`.

### T2: Profile the MPB 99641 history (real public data layer, analysis only)

- **Source:** ADR-024(d); `docs/research/logistics/PUBLIC_DATA_SOURCE_EVALUATION.md` §4–5.
- **Input:** `data/public/mpb_99641/raw/*.csv|*.ods`.
  - The CSVs are Big5 (decode as `cp950`) and their cells are padded with spaces.
  - 2020 files are ODS and need an ODS reader (e.g. `odfpy` via pandas, MIT / Apache — check the licence).
- **Do:**
  - a reproducible profiling script plus a report covering:
    - calls per month by ship type;
    - fill rates;
    - IMO coverage;
    - port-stay (in → out) distributions by ship type;
    - origin-port mix for cargo ship types;
    - visible disruptions (Lunar New Year, 2021–2022);
  - store the report in `docs/research/logistics/`, labelled REAL_OBSERVED (vessel level).
- **Do not:**
  - link vessels to shipments;
  - build a collector or define the logistics-contracts schema (gated).
- **Placement:** propose where the reusable parser lives (planned: `services/logistics-collector` MPB provider, P5-WP2) before you create a new component.

### T3: Retrieval baseline (P3-WP3, offline)

- **Source:** plan P3-WP3; A3; B6 Q2; ADR-024.
- **Do:**
  - BM25 baseline over the `DocumentChunk`s from `spec_compliance.parsing`;
  - an embedding provider interface with a local BGE-M3 implementation (`data/models/bge-m3/`, CPU);
  - pgvector storage in `msa_dev`, with one table per embedding model and version, never overwriting;
  - hybrid retrieval;
  - Recall@k on the synthetic documents.
  - The OpenAI provider is written but **not called** (that is V9, gated).
- **Watch:**
  - 7 GB RAM, no GPU: embed in small batches;
  - database tables need an Owner-approved design (§4): propose the DDL first.

### T4: Backend skeleton (D3 / D4 confirmed, ADR-023)

- **Do:**
  - `apps/backend` FastAPI skeleton: health endpoint, settings from environment, kill-switch check;
  - no business logic: it calls the modules and validates through the contracts;
  - persistence design proposal (schemas per writer role, migration tool) **for Owner approval before implementing**.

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
