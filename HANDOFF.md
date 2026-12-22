# HANDOFF.md — current coding-agent handover

Read after `AGENTS.md`. This file holds only current state, active gates and next task cards. For history use `CODING_AGENT_LOG.md` (read §A, §B, §D and relevant §C2 records), `docs/development/README.md` and the linked stage documents. The root scope, decision and open-question registers remain authoritative.

| Field | Current state |
|---|---|
| Branch / last verified code | `dev/foundation`; CA-064 completion commit (check `git log`; frozen extractor `6fed82a`). |
| Last full regression | `scripts/check_all.sh`: **1,070 passed, 19 skips (18 optional local DB, 1 scan module without the extra), 0 failed** across 11 components (CA-063). |
| Synthetic SPEC | v2: seven draft profiles, 168 linked COAs, three-mode benchmark (CA-051); v1 is historical only; v3.1 corpus is current (stage 26). All limits are assumptions. Domain contracts 0.5.0. |
| Current work | SPEC corpus v3 (stage 26). Owner answered CA-052 §7 with 1a–4a and 5 (2026-12-19). CA-053 finished Phase A (58 CTQs) and E (22-document public ledger; PDFs in git-ignored `data/public/spec_documents/`). CA-054 finished Phase B (`msa-synthetic corpus-v3`; `small` = 135 documents). CA-055 finished Phase C (`corpus-v3-scan`; ADR-030). CA-056 finished v3.1 (30 layout families, module BOM genre, CTQ dispersion, page mix, diversity metrics, holdout split; ADR-031). CA-058: coverage audit, challenge batches, pinned splits (ADR-033). CA-059: v3.2 citation truth (`locations`, `references`; corpus 3.2.0). CA-060: Phase D rule-based extraction baseline (`spec_compliance/v3/`, `msa-spec v3-benchmark`), splits v2.0.0, holdout scored once. **ADR-034 (2026-12-21): SPEC MVP = 13 steps** (`PROJECT_SCOPE.md` §5.4; stage 27); SPEC reading becomes a feature of the Owner's GCP website. CA-061 did steps 1–2: DOCX / CSV format twins (`corpus-v3-formats`) and readers, material detection + `MaterialSelection` confirmation (`msa-spec v3-material`). CA-062 did step 3: extractor 0.2.0 (multi-lot guard, `Query.lot`), new holdout seeds 4001 / 5001, splits v3.0.0 (`docs/data/spec_v3_2_benchmark_splits_v3.json`, used once). CA-063 / CA-064 did step 4: retrieval evaluation, 54 combinations (`docs/validation/SPEC_RETRIEVAL_V3_SYNTHETIC.md`). |
| Working tree | Clean after the CA-064 commit; recheck after checkout. Preserve any new work. |

## 3. Completed observation and local artifacts

CA-029: **18/24 attempts OK**, six rounds and 18/18 saved-file hashes verified; late and missed rounds limit cadence claims. The deadline has passed. See `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`; preserve git-ignored `data/public/twport_pilot/` until its manifest's retention review. Public observations must not enter synthetic-only `msa_dev`. CA-057 made stop reasons and missed rounds auditable for any future authorized run; the CA-029 manifest was not rewritten. Retention review: 2027-01-18.

Local git-ignored artifacts (regenerate from the recorded seeds; check manifest SHA-256 against the pinned splits):
- **CA-050 replay sources:** `data/synthetic/replay_source_20261218/` and `replay_decision_20260301T1741/` (stage 21 §4).
- **SPEC v3 corpora:** `data/synthetic/spec-corpus-v3-*-3.2.0` (stage 26 §4).
  - Development: small, standard and challenge-dev, plus the dev scan 3.1.0 (OCR development).
  - v2.0.0 holdout (used once): small-holdout, standard-holdout, challenge-holdout, small-holdout-scan.
  - CA-061 format twins: `-small-formats`, `-small-holdout-formats`.
  - CA-062 v3.0.0 holdout (used once): `-small-holdout-s4001`, `-standard-holdout-s4001`, `-challenge-holdout-s5001`, `-small-holdout-s4001-formats`, `-small-holdout-s4001-scan`; commands in `docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md` §5.
  - Pinned splits: `docs/data/spec_v3_benchmark_splits.json` (v1, 3.1.0), `spec_v3_2_benchmark_splits.json` (v2.0.0), `spec_v3_2_benchmark_splits_v3.json` (v3.0.0).
  - Scan builds need `uv sync --extra scan` and system `tesseract-ocr` (installed); `check_all.sh` removes the extra.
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

- **SPEC MVP steps 6–8 (next in ADR-034 order that is not gated as a whole):** rule-engine wiring, human review flow, backend API. Present scope, parallel split and any contract change to the Owner before starting.
- **Step 4 follow-ups (Owner decision):**
  - Adopt the recommendation: section chunks + BM25 for stated values, reference rules for delegation, dense retrieval kept as an option.
  - Add a plausibility-range check to the extractor (value with a unit but implausible size → NEEDS_REVIEW); proposed to the Owner on 2026-12-22, not yet approved.
- **Step 3 follow-ups (Owner decision):**
  - Whether holdout layout families may become dev layouts (generator templates inspected) with new families for the next holdout: 0.2.0 did not improve BOM-ANNEX / CAT-CARDS and refuses every COA-MULTILOT.
  - Whether the upload flow asks for the delivered lot (`Query.lot`).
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
