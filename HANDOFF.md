# HANDOFF.md — current coding-agent handover

Read after `AGENTS.md`. This file holds only current state, active gates and next task cards. For history use `CODING_AGENT_LOG.md` (read §A, §B, §D and relevant §C2 records), `docs/development/README.md` and the linked stage documents. The root scope, decision and open-question registers remain authoritative.

| Field | Current state |
|---|---|
| Branch / last verified code | `dev/foundation`; CA-071 (check `git log`; extractor 0.3.4 `de3f83b`, assessment 0.2.2). |
| Last full regression | `scripts/check_all.sh`: **1,288 passed, 19 skips (18 optional local DB, 1 scan module without the extra), 0 failed** across 11 components (CA-069; parts run in parallel). |
| Synthetic SPEC | v2: seven draft profiles, 168 linked COAs, three-mode benchmark (CA-051); v1 is historical only; v3.1 corpus is current (stage 26). All limits are assumptions. Domain contracts 0.7.0. |
| Current work | SPEC corpus v3 (stage 26, CA-053 to CA-060: corpora, OCR twins, holdouts, citation truth, rule-based extraction; ADR-030 to ADR-033) and the SPEC MVP (stage 27). **ADR-034 (2026-12-21): SPEC MVP = 13 steps** (`PROJECT_SCOPE.md` §5.4; stage 27); SPEC reading becomes a feature of the Owner's GCP website. Steps 1–4 and 6 are done (CA-061 to CA-065; details, results and reports in stage 27). **CA-066 did steps 7–8 as a local version** (ADR-036): `assessment/review.py`, backend `/spec` routes with file storage, connected page (`scripts/run_spec_review.sh`); 0 false PASS on holdout 4 (`docs/validation/SPEC_REVIEW_STEP7_8_SYNTHETIC.md`). CA-067: website inventory (`docs/planning/WEBSITE_INTEGRATION_INVENTORY.md`). **CA-068: extractor 0.3.2** (ADR-038; `docs/validation/SPEC_EXTRACTOR_0_3_2_SYNTHETIC.md`), 0 wrong decisions on holdout 7 **but an open safety gap: certificate lines "found X, specified Y" yield the limit Y**, and an LLM fallback evaluation (`docs/planning/SPEC_LLM_FALLBACK_EVALUATION.md`, proposal only). **CA-069: extractor 0.3.3** closes that gap on existing documents and reads the three layouts; report `docs/validation/SPEC_EXTRACTOR_0_3_3_SYNTHETIC.md`. **CA-070: 0.3.3 did NOT pass holdout 8** (new layouts, seeds 8201 / 8202): 15 false PASS, 323 wrong bases; with two limit columns it takes the first one (`docs/validation/SPEC_EXTRACTOR_0_3_3_HOLDOUT8_SYNTHETIC.md`). **CA-071: 0.3.4** fixes this on known documents (`docs/validation/SPEC_EXTRACTOR_0_3_4_SYNTHETIC.md`); a blind author is writing `--split holdout5` in worktree `wt/layouts4`, to be scored once with seeds 8301 / 8302. LLM fallback offline part: in progress in worktree `wt/llm-fallback`. |
| Working tree | Clean after the CA-069 commit; recheck after checkout. Preserve any new work. |

## 3. Completed observation and local artifacts

CA-029: **18/24 attempts OK**, six rounds and 18/18 saved-file hashes verified; late and missed rounds limit cadence claims. The deadline has passed. See `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`; preserve git-ignored `data/public/twport_pilot/` until its manifest's retention review. Public observations must not enter synthetic-only `msa_dev`. CA-057 made stop reasons and missed rounds auditable for any future authorized run; the CA-029 manifest was not rewritten. Retention review: 2027-01-18.

Local git-ignored artifacts (regenerate from the recorded seeds; check manifest SHA-256 against the pinned splits):
- **Replay sources (contracts 0.7.0):** `data/synthetic/replay_source_20261218_c070/` and `replay_decision_20260301T1741_c070/` (stage 21 §4; `_c060` and unsuffixed directories are older versions).
- **SPEC v3 corpora:** `data/synthetic/spec-corpus-v3-*-3.2.0` (stage 26 §4).
  - Development: small, standard and challenge-dev, plus the dev scan 3.1.0 (OCR development).
  - v2.0.0 holdout (used once): small-holdout, standard-holdout, challenge-holdout, small-holdout-scan.
  - CA-061 format twins: `-small-formats`, `-small-holdout-formats`.
  - CA-062 v3.0.0 holdout (used once): `-small-holdout-s4001`, `-standard-holdout-s4001`, `-challenge-holdout-s5001`, `-small-holdout-s4001-formats`, `-small-holdout-s4001-scan`; commands in `docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md` §5.
  - Pinned splits: `docs/data/spec_v3_benchmark_splits.json` (v1, 3.1.0), `spec_v3_2_benchmark_splits.json` (v2.0.0), `spec_v3_2_benchmark_splits_v3.json` (v3.0.0).
  - Scan builds need `uv sync --extra scan` and system `tesseract-ocr` (installed); `check_all.sh` removes the extra.
- **CA-065 step 6 holdouts (used once):** `-small-holdout-`, `-standard-holdout-s6001` / `s6101`, `-challenge-holdout-s7001` / `s7101` / `s7102`, `-small-holdout-s6101-formats`; hashes in the results JSON.
- **CA-066 holdouts (used once):** `-standard-holdout-s6201` / `s6301` / `s6302`, `-challenge-holdout-s7201` / `s7301` / `s7302`. Local reviews: `data/processed/spec-review/`.
- **CA-067 holdout 5 (used once):** `-standard-holdout2-s8001` / `s8002` (`--split holdout2`, generator at `f01e86a`).
- **CA-068 holdouts 6 and 7 (used once):** `-standard-holdout3-s8101` to `s8104` (`--split holdout3`). Read cache and baselines: `data/processed/spec-dev/`.
- **CA-070 holdout 8 (used once):** `-standard-holdout4-s8201` / `s8202` (`--split holdout4`).
- **CA-063 retrieval:** vectors / exports in `data/processed/spec-retrieval-kaggle*-20261222/`; run JSON files and `build_report.py` in `data/processed/spec-retrieval-runs-20261222/`.
- **v2 fixtures:** `data/synthetic/specs-v2-2.0.0/` and `spec-v2-coa-2.0.0/` (`msa-synthetic coa-v2 --seed 1`; `docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`). V1 documents are historical benchmark input only.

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

- **Score 0.3.4 once on holdout 9:** review and merge `wt/layouts4`, build seeds 8301 / 8302, no read cache, target 0 false PASS and 0 wrong basis; do not change rules in between.
- **LLM fallback, offline part (needs Owner scope review):** prompt, schema, program checks and reply store with a fake model; order and conditions in `docs/planning/SPEC_LLM_FALLBACK_EVALUATION.md` §8.
- **LLM pilot (gated, step 5):** `gpt-6-luna`, 60 synthetic documents, estimate US$0.07, proposed cap US$0.25; first V7 and V8, and a clean run on unseen layouts (0.3.3 failed it). Needs explicit Owner approval.
- **Page:** the Owner's site front end is a React / MUI app served by Cloudflare Pages; the API is FastAPI on Cloud Run. Facts and merge issues: `docs/planning/WEBSITE_INTEGRATION_INVENTORY.md`. That repository is read-only for us; connect only after the Owner confirms the local version.
- **Gated MVP steps** (ADR-034): 5 LLM fallback (V8, per-run approval), 9 front end (needs site details), 10 auth, 11 GCP deployment, 12 real documents, 13 security / cost acceptance.
- **v2 follow-ups** (stage 25 §6): shared v2 contract, backend approval/persistence of v2 requirements (P8-WP2), linked COA in replay `document_check`. Each needs its own scope and gate review; limits stay `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED`.
- Other candidates: `docs/development/23_READY_WORK_AUDIT.md`.

### Gated: C11 live event source

- **Source:** `PROJECT_SCOPE.md` §8, plan P7 and `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`.
- **Owner decision needed before live ingestion:** select source/endpoint, allowed access, attribution, sample/rate and retention conditions. Read-only source/terms research is allowed. No recurring collection or shipment-impact claim is authorized.

## 6. Operating checks and pitfalls

- Read `AGENTS.md` and this file first (`CLAUDE.md` imports both), then `docs/planning/DEVELOPMENT_PLAN.md` §6–7, `docs/development/README.md` and the stages linked by the chosen task (26, 27). Read `CODING_AGENT_LOG.md` §A, §B, §D and CA-051/050 as relevant; search the three root registers by topic per AGENTS.md §1. Inspect Git status before edits.
- Preserve the CA-029 local archive. Run `scripts/secrets_status.sh` for SET/UNSET only; never print secret values.
- Local PostgreSQL 17/pgvector and BGE-M3 are already authorized. Database URLs live outside Git in `~/.config/material-supply-assurance/secrets.env`. The backend is at Alembic revision 0006; the collector has its own migration.
- Keep vessel events separate from shipment evidence. TWPort/MPB source times and cross-port behavior still need source-specific verification. Public Taiwan files may be Big5/cp950.
- `synthetic_data/__init__.py` sets `OPENPYXL_LXML=False`: python-docx brings lxml, which would change XLSX bytes and every pinned SHA. Keep it.
- `uv sync --locked` is used in CI; changing dependencies requires updating affected lock files. Consult `AGENTS.md` for authority, documentation and commit rules.
- Prior subagent worktree isolation failed in this environment and wrote to the main tree. Follow `AGENTS.md` §8.1, verify isolation before delegated edits, and stage only intended paths.
