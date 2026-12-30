# 33: Material settings by an administrator (P3 / P9)

## 1. Status and scope

- **Status:** M1 (CA-104) and M2 (CA-105) done locally, 2026-12-24. M3 (backsheet trial) is approved; its paid calls need a cap first. M4 (public site) is a separate decision.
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
| M2: AI proposal and its checks | `modules/spec_compliance/.../material_setup.py` (prompt `setup-1.2.0`) |
| M2: drafts, files, inbox, routes | `apps/backend/src/msa_backend/spec_setup.py` |
| M2: trial mode | `assessment/bridge.py`, `requirements.py`, `plausibility.py`, `review.py`; progress and end of trial in `spec_admin.py` |
| M2: pages | website: `NewMaterial.tsx`, `NameQuestions.tsx`, supplier field in `ConfirmMaterial.tsx` |

## 3. Methods and design decisions

1. **The review still reads a register file.** The service writes the settings in use to `<SHA-256>.json`. Extractor, rules and AI code are unchanged, and without edits the content equals the shipped register.
2. **A confirmed document keeps its settings.** The confirmation event stores the SHA-256. Confirming the material again takes the present settings.
3. **Only versions, no updates.** The highest version is in use. Going back stores the old content as a new version. The database refuses UPDATE and DELETE, and every version has an `audit.event`.
4. **`json`, not `jsonb`,** because the order of items and variants is shown to the user. A hash of each version is checked when it is read.
5. **Trial before saving.** The old and new settings are run on the shipped samples of that material. If an item that was not edited changes, saving is refused.
6. **Refused edits:** a name that another item of the material already uses, contradictory limits, a tolerance of zero, an unknown category form. An unusual number needs an explicit confirmation.
7. **Local only.** The service refuses to start with this function on Cloud Run. The website shows the link only if the service offers it.

### M2

8. **The model points, the program copies.** The model names a row; the shown source, the item name and the limit are taken from the document. A limit counts only from the company's own document, only if the number stands complete in one cell, and only if the program can read it. The first version compared a quote written by the model; real answers used changing separators and turned Simplified into Traditional Chinese, so correct limits were refused.
9. **Every answer is a person's.** Each limit is typed or confirmed, each name is Yes, No or Not sure. Only Yes enters the settings; Not sure goes to the inbox. Names can also be typed.
10. **Trial mode is enforced in the assessment** (`TRIAL_NOT_CONFIRMED`): no PASS or FAIL without a person, also if the page is bypassed.
11. **Plausible range:** a new item gets a very wide range from its limits (factor 10, resistivity 1000). A value outside goes to a person, never to FAIL.
12. **All sample documents are tried,** not only those of the edited material, also for material detection. A material that disturbs another one cannot start.
13. **Drafts are files, not database rows,** because the uploads have no verified origin and `msa_dev` is SYNTHETIC only. They are deleted when the trial starts.
14. **End of the trial** (PROVISIONAL): 10 documents, 3 suppliers, 50 readings with none wrong among the latest 50, each critical item 5 times. A person ends it. Going back to a version of the other kind always returns to the trial.
15. **Inbox:** accepting an AI value asks once whether the wording in the document is another name of the item. A sentence without a clear name asks nothing.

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
- In the browser: password, list, edit, warning for 32 mm, trial with 3.2 mm (two sample results change from PASS to FAIL, 0.9 s). Saving was tested with the API tests and with a PostgreSQL test, not in the browser, because versions in `msa_dev` cannot be deleted.

### M2 (CA-105)

- Spec compliance 923 passed, 2 skipped; backend 243 passed, including the PostgreSQL tests; website 101 passed.
- **Paid test:** `gpt-6-luna`, 10 calls, **US$0.0073** of the approved US$0.05, three invented backsheet documents (company DOCX, supplier PDF, Simplified Chinese XLSX) and one call with the name only. About US$0.0008 and 5 seconds per proposal.
- The nine answers with documents came from three prompt versions. With the final checks, the company limits with a readable unit were taken over correctly (6 of 6) in the seven answers looked at. The model left out one name of the certificate in 3 of 7; the trial read shows such an item as "not found".
- In the browser: setup, trial start, and a review of two documents. The certificate was read completely (5 of 5) and passed only after five confirmations. The data sheet gave no value by itself.
- This is a functional test on documents written for it. It is not a measure of accuracy.

## 6. Limitations

- Units outside `READABLE_UNITS` cannot be used, for example g/m²·day for water vapour transmission. The page says so; a developer must add the unit.
- A PDF table whose heading row has no visible style is not recognised as having headings. With a further column (test method) no value is read and everything goes to a person. Seen on an invented PDF only, so the extractor stays frozen (ADR-039).
- A word unknown to the safety check in the text before a table ("example") withholds the values of that table.
- A trial can take long for materials with few documents, and the supplier name is typed, so two spellings count as two suppliers.
- A correction typed by a person asks no question about names.
- Items cannot be added to or removed from an existing material.

- The trial covers two sample documents per material. It is not a measure of accuracy.
- The results of the AI blind test (CA-083) hold for the original names. With other names the AI request changes.
- Names of variants and written requirements are shown as stored, in English.
- "Critical" is a label; the overall result needs every item to pass, critical or not.
- The administrator's name is self-declared; one password is shared.

## 7. Handover notes

- **Correction (CA-105):** the PostgreSQL test of M1 was described as rolled back, but it committed two rows `ZZ_TEST` (copies of solar glass) to `msa_dev`. The test is fixed and now checks that nothing stays. The rows were deleted on 2026-12-24 with Owner approval (CA-107), and the protection is on again.
- Try M2 with versions in memory (as `AdminSite` in `test_spec_admin.py` does) so that no trial material stays in `msa_dev`.

- A changed prompt or schema in `material_setup.py` needs a new `PROMPT_VERSION` and a small paid test: the fake model did not show the quoting problem.
- If the shipped register changes, version 1 in the database does not. A decision is needed then.

- The page says "item-by-item confirmation" for trial mode (CA-106); code and API still say `trial`.

- **Step 2 says what is missing (CA-158, website `29cd2cd`, public since 2026-12-30):** found by the Owner on the public page. `needs` in `NewMaterial.tsx` lists name, unit, limit and confirmation for each item, beside the item and above "next". Fault repaired: a new unit withdraws the confirmation of a limit, but the box to confirm it again was shown only for limits read from a document. The box is now there for every filled limit; typing a limit still ticks it. A range or a tolerance with one empty field no longer counts as filled.

## 8. Commits

CA-104, CA-105 and CA-107 (M3: `docs/validation/SPEC_MATERIAL_SETUP_BACKSHEET_M3.md`; an edit is now saved from its own dialog, one version per edit) on `dev/foundation`; website branch `feat/specguard` (settings and setup pages, local commits, not published).
