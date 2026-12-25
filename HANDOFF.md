# HANDOFF.md — current coding-agent handover

Read after `AGENTS.md`. This file holds only current state, active gates and next task cards. For history use `CODING_AGENT_LOG.md` (read §A, §B, §D and relevant §C2 records), `docs/development/README.md` and the linked stage documents. The root scope, decision and open-question registers remain authoritative.

| Field | Current state |
|---|---|
| Branch / last verified code | `dev/foundation`; CA-125 (check `git log`). Extractor 0.7.0, contracts 0.9.0, assessment 0.5.0 (ADR-053; the public site still runs 0.5.0 / 0.3.0); 0.4.0 was frozen at `37df2fc`. |
| Last full regression | 1,795 passed, 19 skips across 11 components at CA-095; CI run #119 green. Run components in parallel. |
| Synthetic SPEC | v2: seven draft profiles, 168 linked COAs, three-mode benchmark (CA-051); v1 is historical only; v3.1 corpus is current (stage 26). All limits are assumptions. Domain contracts 0.9.0. |
| Current work | **SPEC on the website (ADR-040, stage 28): public since 2026-12-23 at `operations-intelligence.pages.dev/specguard` (stage 30 §6).** Both versions work locally; the AI version replays stored replies (CA-084) on the same five standard documents (CA-091, 8 or 9 pages, split `demo`, a demonstration only), local password `local-demo`. Website code: `main` of the website repository at `6ffd6ef` (accounts and material setup, published 2026-12-24); worktree `/workspace/SupplyChain_Control_Tower_DataCo_specguard` (`feat/specguard`). A push to that `main` publishes the site and needs Owner approval. SPEC MVP = 13 steps (ADR-034; stage 27). **AI version (stage 29): blind test passed (CA-083, `docs/validation/SPEC_LLM_BLIND_CA083.md`): right value shown for 85 % of the items sent, 0 false PASS. On real public documents 5 of 89 (CA-116), then 18 of 68 (CA-121). A person accepts every value. Scans and conflicts are not sent. Live AI is on the public site behind the password, also for uploads with consent (ADR-043, stage 31).** |
| Working tree | Clean after CA-125; the website part is only on the local branch `feat/specguard` (ahead of the published `main`). Website uploads are stored as `UNVERIFIED` (ADR-041). Other agents edit the same trees: stage files by name, never `git add -A`. |

## 3. Completed observation and local artifacts

CA-029: **18/24 attempts OK**, six rounds and 18/18 saved-file hashes verified; late and missed rounds limit cadence claims. The deadline has passed. See `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`; preserve git-ignored `data/public/twport_pilot/` until its manifest's retention review. Public observations must not enter synthetic-only `msa_dev`. CA-057 made stop reasons and missed rounds auditable for any future authorized run; the CA-029 manifest was not rewritten. Retention review: 2027-01-18.

Local git-ignored artifacts (regenerate from the recorded seeds; check manifest SHA-256 against the pinned splits):
- **Replay sources (contracts 0.9.0):** `data/synthetic/replay_source_20261218_c090/` and `replay_decision_20260301T1741_c090/` (stage 21 §4; `_c080`, `_c070`, `_c060` and unsuffixed directories are older versions).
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
- **CA-074 holdout 9 (used once):** `-standard-holdout5-s8301` / `s8302` (`--split holdout5`). **CA-076 holdout 10 (used once):** `-standard-holdout6-s8401` / `s8402` (`--split holdout6`). **CA-083 holdout 11 (used once, AI blind test):** `-standard-holdout7-s8501` / `s8502` (`--split holdout7`).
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

- **Do not tune the extractor.** Rules change only for an error found in a real document or a new Owner-approved scope (ADR-039). `v3/vocabulary.py` is a safety list: adding a word weakens the check.
- **Owner decisions open:** changes after the review of stage 28; whether a checked LLM value may decide PASS / FAIL (recommend: a person first). In a real-document trial a person confirms every PASS.
- **Live AI (first):** live (stage 31 §6). Open: Owner confirms the enforced OpenAI project limit and changes the password. **Independent test set:** work in `/workspace/spec-independent-testset` (outside Git), authored by Codex. The first 120 synthetic documents were rejected before locking (one wording per item, sets A and B share it); the second version was also rejected; Codex redid both sets (`FEEDBACK-4.md`); `audit.py` passes 82 of 84. The Owner accepted the two failures (item names without an opened public source) as a known limitation on 2026-12-24, so the set cannot show that real supplier wording is understood. Public documents: 11 original PDFs (`4-originals/ledger.jsonl`); web pages converted by Claude: 18 PDFs ready, 4 excluded (`2-sources/converted.jsonl`, `SOURCES.md`; ignore `build/failed/`); 4 official PDFs added on 2026-12-24 (J-004, J-006, G-005; J-002 was seen before, so not unseen). A PDF and a web page of the same product count once. T-003 PDF deleted: marked as an internal document. **Rules version scored once on the 24 public documents (CA-115, `docs/validation/SPEC_PUBLIC_DOCUMENTS_BLIND_CA115.md`):** 2 of 102 items decided, both right, nothing wrong accepted; 6 of 131 stated values read. Main cause: item names of real suppliers. The labels were checked in full (22 of 273 corrected) and are locked. **AI version on the same documents (CA-116, `SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA116.md`, US$0.0139): goal missed,** right value shown for 5 of 89; 63 refused because the model did not call the value a guarantee. **Done locally in CA-117 (ADR-049):** such values are shown and a person chooses their worth; the reader defect is fixed; free replay shows 26 (development figure). Fault injection: `docs/validation/SPEC_ROLE_CHOICE_AND_FAULTS_CA117.md`; overview `EVALUATION_SYSTEM.md`. **Next, needs Owner approval:** deployment (not recommended now); any further paid blind run needs new unseen documents and is judged by the fixed rule in `EVALUATION_SYSTEM.md` §3a (ADR-050). Prompt 1.1.0 and the second reading are ready (CA-119, `SPEC_SECOND_READING_CA119.md`, known documents 51 of 93). **26 new documents are labelled and locked (CA-120, `SPEC_PUBLIC_TESTSET_V2_CA120.md`)** in `/workspace/spec-independent-testset/7-label-v2/label-final` (outside Git). **Scored once (CA-121, `SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA121.md`, US$0.0172): goal missed,** right value shown 18 of 68 (26 %), nothing wrong used; now development only. Causes: checks refuse about 38 right answers, table reader loses cells (E-101), 5 documents wrongly taken for scans, and two rule misreadings (lost power of ten, other product). **Repaired locally in CA-122 (ADR-051, `SPEC_EXTRACTOR_0_6_0.md`):** 39 of 68 on these known documents (CA-123: a remark "for reference only" on the whole document makes reference values; two documents asked again, US$0.0015). **CA-125 (ADR-053):** more units, doubtful answers shown with a warning or as text, complete breakdown first in every report (`SPEC_UNITS_AND_ANSWER_LEVELS_CA125.md`). **Third real test set locked (CA-124, `SPEC_PUBLIC_TESTSET_V3_CA124.md`):** 35 documents of ten other materials in two halves, `/workspace/spec-independent-testset/9-label-v3/final-1` and `final-2`, neither scored. The scorer is ready and the code is frozen (CA-126; set `MSA_SCORE_REGISTER` to `9-label-v3/ctq_register.json`). **Next, needs Owner approval of the amount:** one paid blind run on half 1, US$0.02 likely, proposed cap US$0.10; half 2 stays closed. Do not change `modules/spec_compliance` before it. Whoever changes the program must not read these documents. Not deployed; proof needs a third set of new documents. The 24 documents are now for development only; a new version needs unseen real documents. The synthetic sets A and B are finished by Codex but not locked: somebody who does not score must first look at the layouts L03, L06, L09 (both sets), A-L10, B-L02, B-L08, B-L12. Whoever scores them must not read `1-author/DESIGN.md`, `build/`, truth files or set B. Checks and prompt stay frozen; a change needs a new blind set.
- **RAG specification review (stage 32, ADR-044/045):** R1 library and R2 local search done (`docs/validation/SPEC_LIBRARY_RETRIEVAL_SYNTHETIC.md`): enough to go on, precision on the edge; reading the whole scope of an item is a serious alternative. Rules: `docs/validation/RAG_EVALUATION_PROTOCOL.md`. Do not read or score the `final` questions before R4 has fixed the method. Vectors can be computed on Kaggle (`library-eval --export-texts`). R3 (paid embeddings) and R4 (LLM) need separate approval; proposed cap US$0.60.
- **Material settings by an administrator (ADR-046, stage 33):** M1 (CA-104) and M2 (CA-105) done locally: four-step setup, AI proposals, trial mode, names inbox. Public since CA-112. **M3 (CA-107, CA-108):** setup from real sheets works; extractor 0.5.0 reads 21 of 30 values of the three known sheets, nothing wrong accepted (`docs/validation/SPEC_EXTRACTOR_0_5_0.md`). On 24 unseen public documents it decided 2 of 102 items (CA-115).
- **Accounts (ADR-047, stage 34):** public since 2026-12-24 (CA-112): Google sign-in, settings in Firestore, AI proposals for a new material after sign-in, demo notice removed. Open: the Owner confirms on the public site that a new material is still there after signing out and in. Switch off: `setup_accounts.sh PROJECT off` (settings are kept). Local preview: `localhost:5180/specguard`, service on 8771 (AI live, total cap US$0.05).
- **SPEC website:** live, 17 of 17 checks on the public address (stage 30 §6). Service version `68e709bfa710` with the 8 or 9 page samples. Open: the Owner tests the AI password flow on the site; delete the old Cloudflare project `supplychain-control-tower-dataco` (decided 2026-12-25; only the Owner has access), afterwards remove its address from the website API (`api/cloudbuild.yaml` and its test); personal accounts (recommended: not for the demo). A new service version is deployed by the Owner in Cloud Shell (stage 30 §5). Local start: stage 28 §4.
- **Gated MVP steps** (ADR-034): 12 real documents.
- **v2 follow-ups** (stage 25 §6): shared v2 contract, backend approval/persistence of v2 requirements (P8-WP2), linked COA in replay `document_check`. Each needs its own scope and gate review; limits stay `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED`.
- Other candidates: `docs/development/23_READY_WORK_AUDIT.md`.

### Gated: C11 live event source

- **Source:** `PROJECT_SCOPE.md` §8, plan P7 and `docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md`.
- **Owner decision needed before live ingestion:** select source/endpoint, allowed access, attribution, sample/rate and retention conditions. Read-only source/terms research is allowed. No recurring collection or shipment-impact claim is authorized.

## 6. Operating checks and pitfalls

- Read `AGENTS.md` and this file first (`CLAUDE.md` imports both), then `docs/planning/DEVELOPMENT_PLAN.md` §6–7, `docs/development/README.md` and the stages linked by the chosen task (26, 27). Read `CODING_AGENT_LOG.md` §A, §B, §D and CA-051/050 as relevant; search the three root registers by topic per AGENTS.md §1. Inspect Git status before edits.
- Preserve the CA-029 local archive. Run `scripts/secrets_status.sh` for SET/UNSET only; never print secret values.
- Local PostgreSQL 17/pgvector and BGE-M3 are already authorized. Database URLs live outside Git in `~/.config/material-supply-assurance/secrets.env`. The backend is at Alembic revision 0007; the collector has its own migration.
- Keep vessel events separate from shipment evidence. TWPort/MPB source times and cross-port behavior still need source-specific verification. Public Taiwan files may be Big5/cp950.
- `synthetic_data/__init__.py` sets `OPENPYXL_LXML=False`: python-docx brings lxml, which would change XLSX bytes and every pinned SHA. Keep it.
- Before a push, run `scripts/check_all.sh <component>` for each changed component, not only pytest: CI also runs ruff and mypy strict on the tests (CA-095).
- `uv sync --locked` is used in CI; changing dependencies requires updating affected lock files. Consult `AGENTS.md` for authority, documentation and commit rules.
- Prior subagent worktree isolation failed in this environment and wrote to the main tree. Follow `AGENTS.md` §8.1, verify isolation before delegated edits, and stage only intended paths.
