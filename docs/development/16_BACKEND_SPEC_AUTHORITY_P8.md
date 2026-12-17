# Backend specification authority boundary (P8-WP2)

## Status and scope

P8-WP2 implements separate Draft and formal storage using the ADR-026 `work`, `core` and `audit` schemas. It is a backend service boundary, without a public business HTTP route. Owner authorization on 2026-12-17 covers this work while CA-029 runs. Local `msa_dev` tests use SYNTHETIC records only.

## What was built

- `apps/backend/migrations/versions/0004_spec_authority.py`: `work.spec_requirement_draft`, `core.spec_requirement`, and `core.compliance_verdict`. Agent insert privileges are limited to Draft columns. Formal records are append-only for the backend role.
- `apps/backend/src/msa_backend/spec_authority.py`: draft submission, human review and approval, QA-only formal verdict validation, and audit writes in the same transactions.
- `apps/backend/tests/test_spec_authority.py`: offline policy and opt-in local database flow, four-eyes, and privilege tests.

## Methods and decisions

The exact reviewed JSON payload is hashed before approval, so editing a Draft after review invalidates its review. A human is required for formal approval; four-eyes is enforced except in the explicitly configured demo profile (ADR-021). The application reconciles every approved requirement in the spec version against one check, including its parameter and criticality, then recomputes the aggregate verdict. An incomplete extracted SPEC cannot yield PASS. The database also rejects a PASS row marked incomplete. `Principal` is trusted caller context, never an HTTP input field. New HTTP routes remain closed until authentication supplies it.

## How to run and verify

```bash
cd apps/backend
uv run alembic upgrade head --sql
set -a; source ~/.config/material-supply-assurance/secrets.env; set +a
uv run alembic upgrade head
uv run pytest -q tests/test_spec_authority.py tests/test_migrations.py
cd ../..
scripts/check_all.sh
```

The local database URLs enable the optional database tests. `scripts/check_all.sh` deliberately runs offline without them.

## Results and evidence

Evidence class: SYNTHETIC for business records. The focused suite passed 16 tests against local `msa_dev` after revision 0004. No external source or paid API was used. Full regression results are recorded in CA-034 and `HANDOFF.md`.

## Limitations and open items

There is no authenticated HTTP entry or complete shipment/spec master-data API yet. This service checks aggregate consistency and approved requirement identity; the Spec Compliance module remains responsible for deterministic numeric measurement evaluation. Requirement retirement and formal exception lifecycle require later work. The `msa_dev` name check is a local data guard, not a production tenant isolation mechanism.

## Handover notes

Bind `Principal` from a trusted authentication dependency before exposing business routes. Keep agent grants limited to Draft columns, and write formal record plus `audit.event` in one transaction. Use package contracts rather than importing module internals. Continue with P5-WP4 formal milestone intake in existing schemas.

## Commits

- CA-034: this verified work unit on `dev/foundation` (resolve with `git log -1 -- docs/development/16_BACKEND_SPEC_AUTHORITY_P8.md`).
