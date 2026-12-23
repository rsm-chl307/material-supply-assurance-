# Stage 31: live AI on the SPEC website

## 1. Status and scope

- **Live since 2026-12-23 (CA-094)** at https://operations-intelligence.pages.dev/specguard/ai, behind the password. Built in CA-093.
- Source: ADR-043 (Owner approval of 2026-12-23), ADR-034 step 5, ADR-023 (budget). Prompt, schema, checks and model are unchanged (stage 29).

## 2. What was built

| Part | Path | Purpose |
|---|---|---|
| Durable ledger | `packages/llm-gateway/src/llm_gateway/gcs_ledger.py` | limits and kill switch survive a restart |
| Live rules | `apps/backend/src/msa_backend/spec_ai.py` | consent, live samples, one repeat, stored reply as the way out |
| Preparation | `apps/backend/deploy/spec_web/setup_ai.sh` (once), `deploy.sh PROJECT_ID live` | key as a secret, ledger bucket, live switch |
| Page | website `web/src/components/specguard/` (`AiRun`, `Workspace`) | upload in the AI version, consent, notes on stored replies |
| Checks | `scripts/accept_spec_web.py --live`; `SPEC_LIVE_USD=0.05 scripts/run_spec_web.sh PORT` | acceptance without a paid call; local live service (paid) |

## 3. Methods and decisions

- **Ledger as one object.** Each transaction downloads the SQLite file, changes a copy and writes it back only if the object is unchanged (`ifGenerationMatch`). Any doubt refuses the call. A missing object is an error, because deleting it must not reset the limits. A settlement that cannot be written keeps the full reservation. This suits one instance and few calls; a database would be the choice for more.
- **On Cloud Run the service does not start live without the durable ledger.**
- **Consent is enforced by the service.** Everything except a shipped sample needs it, whatever origin the client declares. It is stored with the result and with each accepted value. `REAL_OBSERVED` is never sent.
- **Samples are asked live.** A stored reply is shown only after a failure and is marked (`stored_because`).
- **One repeat.** The model sometimes names the right passage but leaves every value empty; the checks refuse that. If a run has no usable value for this reason, the same question is sent once more. The maximum cost on the page covers both calls. This changes neither prompt nor checks, so the blind test stays valid.
- **Too long:** a document whose worst case exceeds US$0.03 for one call is not offered.
- **Live needs the word `live`** at each deployment. Without it, a deployment goes back to stored replies.

## 4. How to run and verify

```bash
cd packages/llm-gateway && uv run --no-sync pytest -q tests/test_gcs_ledger.py
cd apps/backend && uv run --no-sync pytest -q tests/test_spec_ai.py tests/test_spec_deploy.py
```

## 5. Going live

| # | Who | Action |
|---|---|---|
| 1 | Owner, OpenAI | a dedicated project: only `gpt-6-luna` allowed, spend limit with **"Enforce a hard limit"** on, auto-reload off; a restricted key for the Responses API |
| 2 | Owner, Cloud Shell | new bundle, compare SHA-256, `./setup_ai.sh PROJECT_ID` (asks for the key, hidden) |
| 3 | Owner, Cloud Shell | `./deploy.sh PROJECT_ID live`, then `./check.sh PROJECT_ID live` |
| 4 | after approval | push the website branch to `main`; acceptance with `--live`; one sample and one upload by hand |

Service before website: the old page works with the new service for samples, but it does not send the consent, so uploads stay refused.

**Stop paid calls at once:** `gcloud run services update spec-web --region=asia-east1 --update-env-vars=MSA_LLM_KILL_SWITCH=1`. After a billing error of the provider the switch in the ledger closes by itself and stays closed after a restart.

## 6. Results and evidence (SYNTHETIC documents only)

- Real calls on 2026-12-23: 30 calls, **US$0.0122** of the approved US$0.05. A run took 1 to 6 s and cost US$0.0002 to US$0.0015.
- A script compared 23 runs with the answer key by their numbers (not by comparator): 0 wrong values shown. The other seven were only looked at.
- **The answers vary.** The cell sample came back with all values empty in 5 of the first 7 runs and in 0 of 6 a few minutes later. The repeat was therefore only tested with the fake model.
- Three documents of holdout 7, uploaded like a visitor's file: refused without consent, answered with it. Browser at 1440 px and 390 px: sample and upload without errors.
- **Public site (CA-094).** The Owner deployed `dcaf133e7924` with `live`; `check.sh` 19 of 19. After Owner approval the website `main` moved from `094af43` to `49e845a`. On the public address: acceptance with `--live` and the password **18 of 18**; browser at 1440 px (sample, 5 suggestions, US$0.0009) and 390 px (uploaded SYNTHETIC document, run possible only after consent, 8 suggestions, 1 refused, US$0.0015), no errors. These two runs also show that the ledger in Cloud Storage can be written, because no call happens without a stored reservation.
- These are checks of the function, not a measurement of accuracy. For that see `docs/validation/SPEC_LLM_BLIND_CA083.md`.

## 7. Limitations and open items

- That the limits survive a restart was tested only against a local stand-in for Cloud Storage. The Owner has not yet confirmed the enforced limit of the OpenAI project.
- **Real supplier documents were never measured.** The service cannot tell whether a file is confidential; it relies on the visitor.
- The visitor limit belongs to a cookie, so a new workspace gets a new one. The daily and total limits hold for everybody.
- When US$0.50 is used up, the AI stops until the Owner raises the limit.
- OpenAI keeps abuse monitoring logs for up to 30 days ([data controls](https://developers.openai.com/api/docs/guides/your-data)). The enforced limit acts with a delay ([projects](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform)). Both read 2026-12-23.

## 8. Handover notes

- `_KILL_SWITCH` and `_LIVE_SECRETS` in `cloudbuild.yaml` belong together; `deploy.sh` sets them.
- Never replace the ledger object by hand: that resets the limits.

## 9. Commits

CA-093 and CA-094: see `git log`. Website: `49e845a` on `main`.
