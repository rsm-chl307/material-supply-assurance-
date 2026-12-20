# HANDOFF.md — current coding-agent handover

Read after `AGENTS.md`. This file holds only current state, active gates and next task cards. For history use `CODING_AGENT_LOG.md` (read §A, §B, §D and relevant §C2 records), `docs/development/README.md` and the linked stage documents. The root scope, decision and open-question registers remain authoritative.

| Field | Current state |
|---|---|
| Branch / last verified code | `dev/foundation`; CA-058 SPEC coverage audit commit (check `git log`; parent `27acff2`). |
| Last full regression | `scripts/check_all.sh`: **1,001 passed, 19 skips (18 optional local DB, 1 scan module without the extra), 0 failed** across 11 components (CA-058); with `--extra scan`, synthetic-data 170 passed. |
| Synthetic SPEC | v2: seven draft profiles, 168 linked COAs, three-mode benchmark (CA-051); v1 is historical only; v3.1 corpus is current (stage 26). All limits are assumptions. Domain contracts 0.5.0. |
| Current work | SPEC corpus v3 (stage 26). Owner answered CA-052 §7 with 1a–4a and 5 (2026-12-19). CA-053 finished Phase A (58 CTQs) and E (22-document public ledger; PDFs in git-ignored `data/public/spec_documents/`). CA-054 finished Phase B (`msa-synthetic corpus-v3`; `small` = 135 documents). CA-055 finished Phase C (`corpus-v3-scan`; ADR-030). CA-056 finished v3.1 (30 layout families, module BOM genre, CTQ dispersion, page mix, diversity metrics, holdout split; ADR-031). CA-058: coverage audit, challenge batches, pinned splits (ADR-033). |
| Working tree | Clean after the CA-056 commit; recheck after checkout. Preserve any new work. |

## 3. Completed observation and local artifacts

CA-029: **18/24 attempts OK**, six rounds and 18/18 saved-file hashes verified; late and missed rounds limit cadence claims. The deadline has passed. See `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`; preserve git-ignored `data/public/twport_pilot/` until its manifest's retention review. Public observations must not enter synthetic-only `msa_dev`. CA-057 made stop reasons and missed rounds auditable for any future authorized run; the CA-029 manifest was not rewritten. Retention review: 2027-01-18.

CA-050 replay sources (git-ignored, regenerate per `docs/development/21_REPLAY_DEMO_P9.md` §4): `data/synthetic/replay_source_20261218/`, `replay_decision_20260301T1741/`. CA-056/058 (git-ignored): `data/synthetic/spec-corpus-v3-{small,small-holdout,standard,standard-holdout}-3.1.0/`, `-challenge-{dev,holdout}-3.1.0/`, `-small-scan-3.1.0/`, `-small-holdout-scan-3.1.0/`; selection pinned in `docs/data/spec_v3_benchmark_splits.json` (ADR-033; regenerate per stage 26 §4, hashes must match). 3.0.0 fixtures are superseded. Scan needs `uv sync --extra scan` and system `tesseract-ocr` (installed); `check_all.sh` removes the extra. CA-048/051: generated v2 fixtures are git-ignored `data/synthetic/specs-v2-2.0.0/` (7 JSON, 7 PDF, 7 XLSX, manifest) and `data/synthetic/spec-v2-coa-2.0.0/` (specs, 168 COAs, truth, manifest; `msa-synthetic coa-v2 --seed 1`). Its source catalogue and generator are committed in `packages/synthetic-data/`; regenerate if the local fixture is absent. V1 documents remain historical benchmark input only. See `docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`.

## 4. Active gates

| Gate | Current boundary / source |
|---|---|
| CA-029 extension | Any extra time, requests, port or destination database needs Owner approval; ADR-029. |
| C11 live event source | No live P7 ingestion, repeated collection or shipment-impact claim authorized. The Owner must select source, access, attribution, sample/rate and retention conditions. Coverage of the separate `kh-vtc1` subdomain and historical status remains VERIFY. See `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md` and `docs/validation/EVENT_SOURCE_FIT_C11.md`. |
| Paid LLM / embeddings | Each V7–V9 API run needs separate Owner approval with model, token/cost estimate and cap. Budget US$5; application cap US$4.50; kill switch stays on otherwise (ADR-023). |
| Database / deployment | ADR-026 permits feature tables in existing schemas via reviewed Alembic SQL. A new schema, role or database, cloud deployment or V1–V6 infrastructure test needs Owner approval. `msa_dev` is SYNTHETIC-only. |

P8-WP2 (authority service), P5-WP4 (default-closed milestone route), P7-WP2 (SYNTHETIC matching) and P8-WP3 (offline LangGraph graphs, local checkpoint saver) are offline slices: production identity, trusted registries, live LLM and P7-WP3 stay gated. See stages 12, 15, 16 and 18.

## 5. Next task cards for Claude Code

`CLAUDE.md` imports `AGENTS.md` and this file. Start with Git status and the reads in §6. Do not infer that a completed offline slice also authorizes production integration.

### Completed: v2 SPEC parser and linked COA benchmark (CA-051)

Details and pitfalls: `docs/development/25_SPEC_V2_COA_BENCHMARK_P3.md` §§3, 7. Changing the v2 profile catalogue requires updating `enterprise_spec_v2_structure.json`; a `domain_contracts` schema bump requires a replay artifact rebuild and re-pin (stage 21 §4).

### Next candidates (need Owner scope review)

- **SPEC corpus v3.2: section and reference-chain truth** (next; ADR-032 (2)–(3), offline, `packages/synthetic-data`): for every fact add the section path and clause / table / note / annex label, and for pointed values every pointing location (scattered clause, table note, annex override, amendment). Extend the locator check to sections; corpus version 3.2.0; rebuild dev, holdout, challenge and scan fixtures and write a new splits version (never edit v1.0.0).
- **SPEC corpus v3 Phase D** (after v3.2): CTQ-targeted extraction baseline in `modules/spec_compliance`, scored against `truth/documents.jsonl` (found / not stated / delegated / conflict; value and context; citations: page, section path, text span and reference chain, scored separately from values) on digital and OCR-text-layer inputs. Per ADR-032 (1) the extractor calls no OCR engine; image-only twins must yield "no text layer, NEEDS_REVIEW". Per-nuisance, per-genre and per-layout reports. Facts with `ocr_value_intact: false` must yield NEEDS_REVIEW, never a guessed value. **Develop on dev and the pinned regression set only; score the fixed holdout, holdout challenge and holdout OCR once, split by seen / unseen layout (ADR-031, ADR-033).** An `EvidenceRef` section field needs Owner contract review first. Stage 26; evidence in `docs/validation/SPEC_CORPUS_V3_*`.
- **v2 follow-ups** (stage 25 §6): shared v2 contract, backend approval/persistence of v2 requirements (P8-WP2), linked COA in replay `document_check`. Each needs its own scope and gate review; limits stay `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED`.
- Other candidates: `docs/development/23_READY_WORK_AUDIT.md`.

### Gated: C11 live event source

- **Source:** `PROJECT_SCOPE.md` §8, plan P7 and `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`.
- **Owner decision needed before live ingestion:** select source/endpoint, allowed access, attribution, sample/rate and retention conditions. Read-only source/terms research is allowed. No recurring collection or shipment-impact claim is authorized.

## 6. Operating checks and pitfalls

- Read `AGENTS.md` and this file first (`CLAUDE.md` imports both), then `docs/planning/DEVELOPMENT_PLAN.md` §6–7, `docs/development/README.md` and the stages linked by the chosen task (21, 25). Read `CODING_AGENT_LOG.md` §A, §B, §D and CA-051/050 as relevant; search the three root registers by topic per AGENTS.md §1. Inspect Git status before edits.
- Preserve the CA-029 local archive. Run `scripts/secrets_status.sh` for SET/UNSET only; never print secret values.
- Local PostgreSQL 17/pgvector and BGE-M3 are already authorized. Database URLs live outside Git in `~/.config/material-supply-assurance/secrets.env`. The backend is at Alembic revision 0006; the collector has its own migration.
- Keep vessel events separate from shipment evidence. TWPort/MPB source times and cross-port behavior still need source-specific verification. Public Taiwan files may be Big5/cp950.
- `uv sync --locked` is used in CI; changing dependencies requires updating affected lock files. Consult `AGENTS.md` for authority, documentation and commit rules.
- Prior subagent worktree isolation failed in this environment and wrote to the main tree. Follow `AGENTS.md` §8.1, verify isolation before delegated edits, and stage only intended paths.
