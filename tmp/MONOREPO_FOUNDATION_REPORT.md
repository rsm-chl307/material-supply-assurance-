# Monorepo Foundation Report

- **Date:** 2026-12-15
- **Status:** PASS WITH LIMITATIONS — structure, documentation and boundaries established; no code exists, so no build/test could be executed.
- **Decision:** ADR-017 (CONFIRMED by Owner instruction, 2026-12-15)

## 1. Original repository structure (before this task)

```
.
├── AGENTS.md                         (tracked)
├── DECISION_LOG.md                   (tracked)
├── OPEN_QUESTIONS.md                 (tracked; modified in Stage 1 — V-table evidence columns + status log)
├── PROJECT_SCOPE.md                  (tracked)
├── LOGISTICS_DATA_FEASIBILITY.md     (untracked; placed by Owner)
└── docs/validation/TECHNICAL_FEASIBILITY_REPORT.md   (untracked; Stage 1)
```

Inspection findings: one commit (`5111bb7 PROJECT START`) on `main`; no backend, frontend, modules, tests, data, infrastructure, Python dependency management (`pyproject.toml` / `requirements*.txt`), Dockerfile, CI or GitHub Actions. No existing directory duplicated the requested structure, so nothing had to be moved other than the research report.

## 2. Resulting structure

```
.
├── .gitignore                                   NEW
├── README.md                                    NEW
├── AGENTS.md                                    MODIFIED (appended §12)
├── DECISION_LOG.md                              MODIFIED (appended §E, ADR-017)
├── OPEN_QUESTIONS.md                            MODIFIED (status-log row appended)
├── PROJECT_SCOPE.md                             unchanged
├── apps/README.md                               NEW  (backend/, frontend/ reserved, not created)
├── modules/README.md                            NEW  (5 module paths reserved, not created)
├── packages/logistics-contracts/README.md       NEW  (design direction only)
├── services/logistics-collector/
│   ├── README.md                                NEW
│   ├── src/logistics_collector/
│   │   ├── providers/{twport,mpb,carrier,ais}/.gitkeep
│   │   ├── ingestion/.gitkeep
│   │   ├── normalization/.gitkeep
│   │   └── validation/.gitkeep
│   └── tests/.gitkeep
├── data/README.md + {public,synthetic,processed}/.gitkeep   NEW (contents git-ignored)
├── docs/
│   ├── architecture/MONOREPO_ARCHITECTURE.md    NEW (Mermaid diagram)
│   ├── data/README.md                           NEW
│   ├── decisions/ADR-017-monorepo-and-logistics-collector-boundary.md  NEW
│   ├── research/logistics/LOGISTICS_DATA_FEASIBILITY.md            MOVED
│   └── validation/TECHNICAL_FEASIBILITY_REPORT.md                   (Stage 1)
└── tmp/MONOREPO_FOUNDATION_REPORT.md            NEW (this file)
```

### Actually created vs reserved

| Created (with real content) | Created as empty placeholder (`.gitkeep`) | Reserved in documentation only (not created) |
|---|---|---|
| READMEs, ADR-017, architecture doc, `.gitignore` | collector `providers/*`, `ingestion/`, `normalization/`, `validation/`, `tests/`; `data/public|synthetic|processed/` | `apps/backend/`, `apps/frontend/`, `modules/<five modules>/`, collector `pyproject.toml`, contracts source code |

**No Python, schema, migration, provider, or configuration code was created.** An empty `pyproject.toml` was deliberately not created: there is no package code to build, and the Python tooling choice (e.g. uv vs pip) is not yet decided.

## 3. Files added, modified, moved

| Action | Path |
|---|---|
| Moved | `LOGISTICS_DATA_FEASIBILITY.md` → `docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md` |
| Modified (append only) | `AGENTS.md` (+§12 Monorepo structure and boundaries), `DECISION_LOG.md` (+§E with ADR-017), `OPEN_QUESTIONS.md` (+1 status-log row) |
| Added | `.gitignore`, `README.md`, `apps/README.md`, `modules/README.md`, `data/README.md`, `data/*/.gitkeep` (3), `packages/logistics-contracts/README.md`, `services/logistics-collector/README.md`, collector `.gitkeep` (8), `docs/architecture/MONOREPO_ARCHITECTURE.md`, `docs/data/README.md`, `docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md`, `tmp/MONOREPO_FOUNDATION_REPORT.md` |
| Deleted | none |

## 4. Research report move

- Method: filesystem `mv` (the file was untracked, so `git mv` was not applicable).
- Integrity: SHA-256 `3657985326844f2f060d75c92f7d37759290a3567dfbac5cbff48776dcbc16a7`, 561 lines, 36,092 bytes — **identical before and after**. Content not edited.
- Target path did not exist before the move (checked).
- References to the file elsewhere in the repository: none existed; new references added from README.md, ADR-017 and the collector README.
- **Broken internal links (pre-existing, not caused by the move):** the report links to `../docs/FINDINGS.md` (line 7) and `../docs/AIS_SOURCE_RESEARCH.md` (lines 8, 261, 510); it also cites `AIS_SOURCE_RESEARCH.md` in plain text (lines 213, 425). These links were already broken at the root location (they appear to be relative to the former `ais-collector` layout). Per instruction, the files were **not** created and the report text was **not** rewritten.

### Missing documents

| Document | Referenced by | Suggested location when supplied |
|---|---|---|
| `FINDINGS.md` (AISstream investigation) | LOGISTICS_DATA_FEASIBILITY.md | `docs/research/logistics/FINDINGS.md` |
| `AIS_SOURCE_RESEARCH.md` (AIS sources, Taiwan port data, licensing, cost) | LOGISTICS_DATA_FEASIBILITY.md | `docs/research/logistics/AIS_SOURCE_RESEARCH.md` |

**Update 2026-12-15:** the Owner confirmed both files no longer exist and approved removing the references; the five references were deleted from the report (links and citations only; no findings text removed).

## 5. Architecture notes

- Monorepo + Modular Services without a monorepo tool; per-component dependency files; no root `requirements.txt`.
- Collector is an independent service: own dependencies, tests, container, deployment; separate DB role/schema ownership if it shares PostgreSQL.
- Shared contracts in `packages/logistics-contracts`; schema intentionally not defined.
- AIS optional; phase-1 providers planned: TIPC XML, MPB 99641 (implementation not authorized).
- `.gitignore` excludes data contents, `.env*` and credential-like files.

### Consistency issues found in `LOGISTICS_DATA_FEASIBILITY.md` (reported, not edited)

The report predates this repository's scope baseline and was written from the `ais-collector` workspace (its own §"本報告的限制" says so). These points differ from CONFIRMED decisions or from Stage 1 evidence; they must be resolved before the report's recommendations are used as requirements:

| # | Report statement | Conflicts with | Impact |
|---|---|---|---|
| L1 | Spike 4 metric "P10–P90 區間寬度" | A9 CONFIRMED: Prediction Interval Width = **P50–P90** | Use P50–P90 for acceptance; P10–P90 only as an extra diagnostic if the Owner wants it |
| L2 | Assumes internal ERP/WMS/QMS history ("你們自己的歷史 PO…") as the primary source | ADR-001 / B4: imaginary customer; enterprise transactions are synthetic unless real permitted data becomes available | Spikes 1, 3, 4 that require internal history can only run on synthetic data unless the Owner supplies real data |
| L3 | Frames materials as raw materials incl. **bulk** cargo; example routes Japan/Korea/SEA/Australia | PROJECT_SCOPE §2: five PV module components (mostly containerized; origins mostly China/SEA per Stage 1) | Bulk-cargo sections are low relevance; route sample for Spike 2 should be re-selected |
| L4 | Spike 4 success threshold "MAE 降幅 ≥10% (or ≥0.5 day)" | A9: numeric thresholds VERIFY after backtesting | Treat as a proposal, not an approved gate |
| L5 | "99641 沒有港口欄位" | Stage 1 TFR §4 lists departure/destination port fields for 99641 | Resolve in the MPB profiling spike |
| L6 | Recommends starting TIPC XML collection immediately | AGENTS.md §7 / OQ: long-running collection requires explicit authorization | Still gated |

## 6. Tests and verification

| Check | Command / method | Result |
|---|---|---|
| Existing tests | Searched for test configuration and test files | **None exist — 0 run, 0 passed, 0 failed, 0 skipped.** No test was claimed to pass. |
| Existing backend/frontend config intact | Inspection | None existed; nothing to break |
| All pre-existing files present | `find` listing | PASS — AGENTS.md, DECISION_LOG.md, OPEN_QUESTIONS.md, PROJECT_SCOPE.md, TECHNICAL_FEASIBILITY_REPORT.md, moved report all present |
| Append-only edits | `git diff` deletion count | PASS — AGENTS.md −0, DECISION_LOG.md −0, PROJECT_SCOPE.md unchanged |
| Decision / validation IDs retained | `grep` for A1–A9, B1–B6, V1–V10 | PASS |
| Report integrity | `sha256sum` before/after | PASS — identical |
| Relative Markdown links | Python link checker over all `*.md` (excluding `tmp/`) | 4 broken links, all the pre-existing references listed in §4; all new links resolve |
| `.gitignore` rules | `git check-ignore -v` | PASS — `data/public/x.csv` ignored; `data/README.md`, `data/*/.gitkeep` tracked |
| Secrets | Manual review; no credentials created | None |
| Cloud / API usage | — | None; cost US$0 |

## 7. Unresolved issues

1. Missing research files `FINDINGS.md`, `AIS_SOURCE_RESEARCH.md` (§4).
2. Report conflicts L1–L6 (§5).
3. Fate of the GitHub `ais-collector` repository (archive vs delete) — not acted on.
4. GitHub remote name ends with `-` (`material-supply-assurance-`) while documents say `material-supply-assurance` — not renamed.
5. Python tooling per component (uv / pip-tools / Poetry) and Python version — undecided.
6. Location of agent orchestration (LangGraph) and ML code in the new layout (inside `apps/backend`, `modules/`, or a new top-level) — undecided; earlier suggested `agents/`, `ml/`, `infrastructure/`, `tests/` were not created because the confirmed structure did not include them.
7. Whether `tmp/` should be committed or git-ignored.
8. Stage 1 Owner decisions (TFR §10) remain pending.

## 8. Recommended next stage

See the development plan (`docs/planning/DEVELOPMENT_PLAN.md`, created after this report). Immediate next step: Stage 2 offline design — core domain contracts, synthetic data generator design, and the LLM spend guard with mocked tests — without paid calls, downloads or deployment.
