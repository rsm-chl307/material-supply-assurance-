# 00: Foundation (Stage 0/1 audit and research, P0 decisions, P1)

## 1. Status and scope

| Item | Status | Reference |
|---|---|---|
| Stage 0 repository and document audit | Done | `CODING_AGENT_LOG.md` CA-001 |
| Stage 1 technical feasibility research (B1–B3, V1–V10) | Done (desk research; paid tests not run) | `docs/validation/TECHNICAL_FEASIBILITY_REPORT.md` (TFR) |
| Monorepo foundation | Done | ADR-017, `docs/architecture/MONOREPO_ARCHITECTURE.md` |
| Development plan | Done | `docs/planning/DEVELOPMENT_PLAN.md` |
| P0 D1/D2/D7 tooling decisions | CONFIRMED | ADR-018 |
| P1-WP1..6: tooling, CI, contracts, provenance, LLM guard, test conventions | Done (see limitations) | plan §6 progress log |

## 2. What was built

- **Layout (ADR-017):**
  - `apps/` for user-facing applications (planned);
  - `services/` for independently deployed services (planned: `logistics-collector`);
  - `packages/` for shared contracts and libraries;
  - `modules/` for business capabilities;
  - `docs/`, plus git-ignored `data/`.

  Reserved directories are created only when real content arrives.
- **`packages/domain-contracts`:** Pydantic v2 records for master data, procurement, logistics, receiving, demand, predictions and risk.
  - Every record inherits `Record`, which carries `provenance` and `schema_version`.
  - JSON Schemas are exported to `schemas/` and kept in sync by a test.
- **`packages/llm-gateway`:** the single path for any future paid LLM or embedding call. Checks run in this order:
  1. kill switch (fail-closed);
  2. known-model price table;
  3. request rules;
  4. preflight estimate;
  5. atomic budget reservation (SQLite reference ledger);
  6. settlement after the call.

  No provider SDK is installed yet.
- **CI:** `.github/workflows/ci.yml` runs a matrix with one job per component, plus repository guards:
  - `scripts/check_llm_imports.py`: only the gateway may import provider SDKs.

  It runs offline with `MSA_LLM_KILL_SWITCH=1`. `scripts/check_all.sh` runs the same checks locally.
- **Docs:** `docs/architecture/GLOSSARY.md` and `TESTING_CONVENTIONS.md`.

## 3. Methods and design decisions

- **Pydantic as the source of truth, JSON Schema as the export (D2).** One definition serves Python validation and non-Python consumers. A stale-schema test catches forgotten regeneration.
- **Provenance per record, plus field lineage for key timestamps.** This supports the evidence hierarchy (AGENTS.md §4) and audit. `SYNTHETIC` records must name their generator and version.
- **Units are never converted implicitly in contracts.** Quantities carry an explicit `Unit`. Conversion for physical measurements lives in `spec_compliance.units`.
- **Vessel ≠ Shipment.** A shipment can name a vessel only with a document-backed reference.
- **Spend guard before any paid call (V10 first).** This keeps the US$5 ceiling enforceable in application code, not only by provider alerts.
- **One `uv` project per component (D1, AGENTS.md §12.3).** There is no root requirements file and no monorepo tool.

## 4. How to run and verify

```bash
scripts/check_all.sh                       # all components: ruff, format, mypy strict, pytest
cd packages/domain-contracts && uv run python -m domain_contracts.schema_export schemas
```

## 5. Results and evidence

- **TFR:** official sources with access dates. Claims are classified as VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED.
- **CI:** P1 run IDs are in the plan progress log. Runs #111 to #116 failed on a type error in a test added by CA-090; fixed in CA-095, run #119 green.

## 6. Limitations and open items

- Canonical ID format is still OPEN (OQ §7 #2). IDs are opaque tokens.
- Logistics-event contract deferred to `packages/logistics-contracts`, which needs a gated sample download and Owner authorization.
- Budget cap values are pending D5.
- The production ledger (PostgreSQL) is not implemented.

## 7. Handover notes

- **Progress navigation (CA-020):** `docs/development/README.md` maps the original Stage checklist to plan phases, execution records, handover tasks and validation questions. Use it before interpreting an identifier as a project milestone.

- **Contract changes:**
  - Make additive changes where possible and bump `SCHEMA_VERSION`.
  - Regenerate schemas, then run every consumer's tests.
  - A breaking change must update all producers and consumers in one change (AGENTS.md §12.2).
- **CI actions (CA-095):** `actions/checkout@v7` and `astral-sh/setup-uv` v10.4.2, both on Node.js 24. setup-uv has had no major tags since v8, so it is pinned by commit SHA; update the SHA and the version comment together. `prune-cache: true` is explicit because the default became `false` in v9.
- **New components:** add the component to the CI matrix and to `scripts/check_all.sh` in the same change.

## 8. Commits

`05dc63d` (TFR), `3a860e4` (monorepo), `971e970` and `631c6f7` (plan, ADR-018), `5763d7b` (contracts), `a378734` (gateway), `2e3315f` (CI, docs), `aacf3d1` (P1 log), `0566380` (CA-095, CI fix).
