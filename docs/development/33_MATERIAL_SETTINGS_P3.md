# 33: Material settings by an administrator (P3 / P9)

## 1. Status and scope

- **Status:** M1 done locally (CA-104, 2026-12-24). M2 (new material in four steps, trial mode, names learned in use) and M3 (backsheet trial) are approved and not started. M4 (public site) is a separate decision.
- **Source:** ADR-046, `docs/planning/ADMIN_MATERIAL_SETUP_PROPOSAL.md`.

## 2. What was built

| Part | File |
|---|---|
| Open material code | `packages/domain-contracts` 0.8.0: `SpecRequirement.family` is a `MaterialCode`; `Material.family` stays the list of five |
| Versions | migration `0007_material_settings.py`: `core.material_setting_version`, append-only |
| Rules, service, routes `/api/spec/admin` | `apps/backend/src/msa_backend/spec_admin.py` |
| Password with a limit on wrong entries | `spec_password.py`, shared with the AI version |
| Pinned settings per review | `Configured.pinned` in `routers/spec_cases.py`; `CaseState.register` in `assessment/review.py` |
| Page `/specguard/settings` | website: `SpecSettingsPage.tsx`, `EditItem.tsx` |

## 3. Methods and design decisions

1. **The review still reads a register file.** The service writes the settings in use to `<SHA-256>.json`. Extractor, rules and AI code are unchanged, and without edits the content equals the shipped register.
2. **A confirmed document keeps its settings.** The confirmation event stores the SHA-256. Confirming the material again takes the present settings.
3. **Only versions, no updates.** The highest version is in use. Going back stores the old content as a new version. The database refuses UPDATE and DELETE, and every version has an `audit.event`.
4. **`json`, not `jsonb`,** because the order of items and variants is shown to the user. A hash of each version is checked when it is read.
5. **Trial before saving.** The old and new settings are run on the shipped samples of that material. If an item that was not edited changes, saving is refused.
6. **Refused edits:** a name that another item of the material already uses, contradictory limits, a tolerance of zero, an unknown category form. An unusual number needs an explicit confirmation.
7. **Local only.** The service refuses to start with this function on Cloud Run. The website shows the link only if the service offers it.

## 4. How to run and verify

```bash
service postgresql start
(cd apps/backend && uv run alembic upgrade head)      # MSA_MIGRATOR_DATABASE_URL from the secrets file
scripts/run_spec_web.sh                                # administrator password: local-admin
scripts/check_all.sh apps/backend
```

## 5. Results and evidence

- SYNTHETIC register and samples. Contract tests 111; spec compliance 902 passed, 2 skipped; synthetic data 322 passed, 1 skipped; backend 212 passed, 15 skipped (the migration, authority and settings tests that need PostgreSQL were run separately: 16 passed); website 96 passed.
- The replay artifact was rebuilt for contracts 0.8.0: only version and hash fields changed.
- In the browser: password, list, edit, warning for 32 mm, trial with 3.2 mm (two sample results change from PASS to FAIL, 0.9 s). Saving was tested with the API tests and with a rolled-back PostgreSQL test, not in the browser, because versions in `msa_dev` cannot be deleted.

## 6. Limitations

- The trial covers two sample documents per material. It is not a measure of accuracy.
- The results of the AI blind test (CA-083) hold for the original names. With other names the AI request changes.
- Names of variants and written requirements are shown as stored, in English.
- "Critical" is a label; the overall result needs every item to pass, critical or not.
- The administrator's name is self-declared; one password is shared.
- Items cannot be added or removed yet (M2).

## 7. Handover notes

- A new item needs a plausible range: `check_value` in `assessment/review.py` looks it up without a default.
- Trial mode must be enforced in the assessment, not only on the page.
- If the shipped register changes, version 1 in the database does not. A decision is needed then.

## 8. Commits

CA-104 on `dev/foundation`; website branch `feat/specguard` (settings page, local commit, not published).
