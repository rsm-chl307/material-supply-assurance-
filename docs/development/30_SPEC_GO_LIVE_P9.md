# Stage 30: SPEC website, going live (MVP steps 10, 11 and 13)

## 1. Status and scope

- **Public since 2026-12-23 (CA-092) at https://operations-intelligence.pages.dev/specguard.** Open: the older address (section 7) and the AI password flow on the cloud. Source: Owner instruction of 2026-12-23, ADR-034 steps 10, 11 and 13, ADR-040.
- Each action in the cloud needs Owner approval: section 5.

## 2. What was built

| Part | Path | Purpose |
|---|---|---|
| Access gate | `apps/backend/src/msa_backend/spec_gate.py` | website only, limits per visitor |
| Proxy side | website `web/src/proxy/apiProxy.ts` | adds the key and the visitor's address; drops such headers from browsers |
| Image and deployment | `apps/backend/deploy/spec_web/` | `Dockerfile`, `cloudbuild.yaml`, `stage.sh`, `bundle.sh`, `setup.sh` (once), `deploy.sh`, `check.sh` |
| Acceptance | `scripts/accept_spec_web.py` | 22 security and load checks, locally or on the real address |

## 3. Methods and decisions

**Step 10, access**

- The website has no accounts, so there is nothing to reuse. Built: anonymous visitors with a private temporary workspace, a password for the AI version (the same as the Copilot's, to keep one password), and a secret proxy key.
- **Proxy key.** The Cloud Run address is public. Without the key every route except the health check answers 403. On Cloud Run the service does not start without the key and secure cookies.
- **Limits per visitor address:** 20 new workspaces per hour, 200 changes per 10 minutes. The address is trusted only with the key and kept only in memory, as a salted hash.
- **Open Owner decision:** personal accounts. Recommended: not for the public demo, because nothing is stored for longer than 4 hours. They are needed before results count as real QA decisions, since names are self-declared.

**Step 11, deployment**

- Same project, region, registry and build account as `control-tower-api`; a separate runtime account that can read three secrets only.
- Started by hand (`deploy.sh`), no trigger. `stage.sh` takes committed code only and adds the samples, which are not in Git.
- 1 vCPU, 2 GiB, 0 to 1 instance, billing per request. One instance because workspaces live in its memory; that also limits the cost.
- No OpenAI key and the kill switch on: the AI version only replays stored replies.

**Step 13, security and cost**

- One file may use at most 900 MB while it is read (before: 1,500 MB). Normal files need under 500 MB, a 20 MB scan included. With the measured peak of 881 MB this stays below 2 GB.

## 4. How to run and verify

```bash
cd apps/backend && uv run --no-sync pytest -q tests/test_spec_gate.py tests/test_spec_deploy.py
apps/backend/deploy/spec_web/stage.sh /tmp/spec-context      # build context, local only
SPEC_PROXY_KEY=... SPEC_AI_PASSWORD=... python3 scripts/accept_spec_web.py URL --origin https://SITE --direct
```

## 5. Going live, step by step

| # | Who | Action | Undo |
|---|---|---|---|
| 1 | Owner | approve the deployment and its cost limit | |
| 2 | Owner | upload `tmp/spec-web-cloudshell.tar.gz` (made by `bundle.sh`) to Cloud Shell and unpack it. Owner decision of 2026-12-23: steps 2 to 4 run in Cloud Shell, so no credential reaches the agent | delete the folder |
| 3 | Owner, Cloud Shell | `./setup.sh PROJECT_ID` | delete the account, secret and bucket |
| 4 | Owner, Cloud Shell | `./deploy.sh PROJECT_ID`, then `./check.sh PROJECT_ID` | `gcloud run services delete spec-web` |
| 5 | Owner | Cloudflare Pages, production: `SPEC_API_ORIGIN` (service address) and secret `SPEC_PROXY_KEY` (value of `spec-web-proxy-key`) | remove both; the page then says the service is unreachable |
| 6 | after a separate approval | merge `feat/specguard` into `main` of the website repository; this publishes the site | revert the merge |
| 7 | after 6 | acceptance script on the website address, browser check on desktop and phone | |

### Update to the second AI design (done on 2026-12-27, CA-149)

The order matters. Each step needs Owner approval.

| # | Action | State in between |
|---|---|---|
| 0 | Stored replies of the second design for the five standard samples (small paid run), then `build_spec_samples.py` and `bundle.sh` | |
| 1 | `./deploy.sh PROJECT_ID live text`, then `./check.sh PROJECT_ID live text` | published website + new service with the first design: samples and accepting work. A value without a clear basis cannot be accepted there until step 2 |
| 2 | push `feat/specguard` to the website's `main` | new website + first design: works |
| 3 | `gcloud run services update spec-web --region=asia-east1 --update-env-vars=MSA_SPEC_AI_DESIGN=fields`, then `./check.sh PROJECT_ID live` | second design. Undo: the same command with `text` |

- **Never the website first:** the published service refuses `basis`, which the new page sends (422), so no AI value can be accepted.
- **Never `fields` under the published website:** it does not load the document again after a run and would go on showing "pass" for a value the AI did not confirm.
- A page that was open before step 2 is still the old one; it has to be loaded again.
- These two rules were for that update. The next one goes the other way round (below).
- **What people keep:** material settings of an account (Firestore). Documents in review are cleared by every deployment, as the upload page says.

### Earlier update: extractor 0.13.0, prompt 4.0.0 (step 1 done; step 2 replaced by the update of CA-164)

Website first this time. Each step needs Owner approval.

| # | Action | State in between |
|---|---|---|
| 1 | push `feat/specguard` (`1aa610f`; `3b83fba` and `2d5ff73`, the demos of CA-161; `a754304`, navigation and start page of CA-162; `1a39ce4`, Control Tower start and back button of CA-163) to the website's `main` | **done 2026-12-30** (`main` at `1a39ce4`); new website + published service `76a7601`: works, checked on the public address |
| 2 | Owner, Cloud Shell: `./deploy.sh PROJECT_ID live`, then `./check.sh PROJECT_ID live` with bundle `0c5e952ddb0d` (`tmp/spec-web-cloudshell.tar.gz`, SHA-256 `4a3a98ebee24…5582e`) | done. Undo: `gcloud run services update-traffic spec-web --region=asia-east1 --to-revisions=spec-web-00008-zrv=100`, or deploy `tmp/spec-web-cloudshell-76a7601.tar.gz`. After `update-traffic` a later deployment only gets visitors with `--to-latest` |

### Update of CA-164: extractor 0.14.0, ask again (done 2026-12-31)

Service first this time: the old service does not know `again`, `tol_plus` and `tol_minus`. Replaces step 2 above; the old bundle is kept as `tmp/spec-web-cloudshell-0c5e952.tar.gz`.

| # | Action | State in between |
|---|---|---|
| 1 | Owner, Cloud Shell: `./deploy.sh PROJECT_ID live`, then `./check.sh PROJECT_ID live` with bundle `6100fa59dd51` (`tmp/spec-web-cloudshell.tar.gz`, SHA-256 `98c2e55ad216…5108`) | **done by the Owner on 2026-12-31**, `check.sh` 20 of 20 |
| 2 | push `feat/specguard` (`ba6e267`) to the website's `main` | **done 2026-12-31 (Owner approved)**, served after about 35 s. Undo: revert to `1a39ce4`; service: `spec-web-00008-zrv`, as in step 2 above |

Checks (2026-12-31, local, no cost): clean installation of the bundle, 5 visitors at once, **23 of 23** with each design; published website (`1a39ce4`) and new website with the new service at 1300 and 390 px: a sample with its stored AI replies, and an upload with "2.0 -0.05/+0.15" read with both sides, no page error. **On the public address after step 2** (one session, SYNTHETIC upload, 1300 and 390 px): "2.0 -0.05/+0.15" is read with both sides and passes; "2382 ±5%" is read as ± 119.1 mm and goes to a person; the example, the hint in the manual form and the two-sided fields of the settings are there; no page error. Not tested in public: an AI run (password, paid), so neither "read again" nor the filled-in AI value; a real phone.

Before CA-160 was public: the service first would also have worked, but the published page then shows the raw code `UNIT_BY_MODEL` as a question.

## 6. Results and evidence (SYNTHETIC documents only)

- Staged service in a clean environment on one CPU core: **22 of 22 checks passed**, start in about 3 s, memory peak 881 MB with 5 visitors at once. The slowest document in that case took 26 s (22-page catalogue); alone it takes about 4 s.
- **Deployed on Google Cloud by the Owner on 2026-12-23** (version `e7d7468`, build about 2 min). `setup.sh` and `deploy.sh` worked at the first attempt. `check.sh`: at the first attempt Cloud Shell could not look up the address and the script stopped after 17 checks; it now repeats a failed lookup (CA-090). The second run, reported by the Owner: **19 of 19 checks passed**, 5 visitors at once with 20 documents, slowest 2.5 s. The AI password was not part of it.
- **Steps 4 (again) to 7 on 2026-12-23 (CA-092).** The Owner reported the new deployment and the Cloudflare values, then approved step 6. Website `main` moved from `2ffe1d5` to `094af43` (fast-forward); Cloudflare served it about a minute later. `accept_spec_web.py` on the website address: **17 of 17 checks passed**, 5 visitors at once with 20 documents, slowest 6.4 s. Browser at 1440 px and 390 px wide: a sample was followed to its 12 results, with no page error or failed request; no sideways scrolling on the start, confirm and AI pages. Not tested: a real phone, the AI password flow, a second `check.sh` (no result reported).
- **Service version corrected on 2026-12-23 (CA-092).** The first new deployment had used an old bundle (07:10 UTC, 1-page samples). The Owner uploaded the bundle of `68e709bfa710` and deployed again. Checked on the website address at 13:55 UTC: the five standard samples have 8, 9, 8, 9 and 9 pages; **17 of 17 checks passed**, 5 visitors at once with 20 documents, slowest 4.6 s. A run just before the new deployment gave 16 of 17: the test with 5 visitors failed, probably because our own tests had passed the limit of 20 workspaces per hour and address.
- **Website version 2 on 2026-12-24 (CA-104, Owner approved).** Upload-first layout and plain wording; `main` moved from `49e845a` to `6e9bcb8` (fast-forward). Checked on the website address: new texts present, no replay wording, one sample followed to its results, **17 of 17 checks passed** with 3 visitors at once (12 documents, slowest 3.3 s). The service version did not change. The AI password flow was not tested on the public site.
- **Checks before the update (CA-145, 2026-12-27; local, no cost).**
  - Bundle of `30b34fc7f5d7` installed in a clean environment, 3 visitors at once: first design **23 of 23** checks; second design **22 of 23**, the missing one being the stored replies of step 0.
  - The four combinations of published / new website and published / new service in a browser; they gave the order in §5.
  - Settings made with the published service (`274dd7c`: five example materials, one changed limit, one own material in trial mode) and opened with the new one: materials, settings and export identical, new reviews use them. Tested with the folder store; the Firestore code did not change.
  - AI limit per visitor and day (US$0.03): the longest document allowed (60 pages) reserves at most US$0.022 per call, a sample about US$0.006. Not blocked; a second question about a 60-page document on the same day can be.
  - Phone width (390 px): upload, AI, review and sign-off, no sideways scrolling. The label "testing" was hidden there and is shown now. Not tested: a real phone.
  - Known vulnerabilities: website 0; Python still only `pillow` 13.0.0, CVE-2026-137940, without a fixed version.
- **Checks repeated for assessment 0.8.0 (CA-148, 2026-12-27; local, no cost).** Bundle of `b911d26b4b14` in a clean environment: first design **23 of 23**, second design **22 of 23** (the stored replies of step 0 are missing). Published website with the new service: a sample was read and one AI value accepted. New website with the first and with the second design: one document each reviewed from the upload or sample to the sign-off, including two accepted deviations; the person who decided was refused, another name could sign. Vulnerabilities: unchanged (`pillow` only). The order of §5 stays valid. The new website needs the new service: the published one does not know `decision`.
- **Step 0 of the update done (CA-149, 2026-12-27; Owner approved, cap US$0.03, spent US$0.007785).** `scripts/spec_sample_replies.py` asked `gpt-6-luna` once for each of the five standard samples (SYNTHETIC, a demonstration, no performance figure): the values of all 53 items equal the answer key (one of them "not stated"), 24 of them need a person's confirmation because the AI alone read them, 3 because a check refused the right answer of the AI. `build_spec_samples.py` now ships the replies of both designs. Bundle `76a760110547` (`tmp/spec-web-cloudshell.tar.gz`; the bundle of the published version is kept as `tmp/spec-web-cloudshell-274dd7c.tar.gz`): **23 of 23** checks with each design in a clean environment, and all five samples reviewed to the sign-off in a browser. **Step 1 done by the Owner on 2026-12-27** (service `76a760110547`, first design, live; `check.sh`: 20 of 20). From the website address: 18 of 18 with 2 visitors, health says assessment 0.8.0; the published page reads a sample to its results. **Step 2 done on 2026-12-27 (Owner approved):** website `main` from `6ffd6ef` to `1db2268` (fast-forward), served about 40 s later. Checked on the public address: 18 of 18; at 1400 px and 390 px a sample read to its results in the new wording, no page error, no sideways scrolling; at 1400 px one value accepted as "differs from the specification". During the first minute one page load still got the old files. Undo: revert to `6ffd6ef`. Not tested: the AI run on the public site (password, paid). **Step 3 done by the Owner on 2026-12-27:** revision `spec-web-00008-zrv` with `MSA_SPEC_AI_DESIGN=fields`; `check.sh` 20 of 20, checked again from the website address (log CA-149). The update is complete. **AI run on the public site (Owner approved):** sample `glass-standard`, live call, US$0.0016: 6 items agree, 5 read by the AI alone, all equal to the answer key; one accepted through both steps, no page error. The password was read from a file outside the repository, which was deleted afterwards. The password belongs to the Copilot too (`control-tower-api`): after a change both services need a new revision.
- **Checks before the next update (CA-160, 2026-12-30; local, no cost).**
  - Bundle of `0c5e952ddb0d` in a clean environment, 5 visitors at once: **23 of 23** checks with each design. The stored replies of the five samples (prompt 2.0.0) still work.
  - Browser: all five samples to the sign-off with the new website and the new service (second design); one sample each for published website + new service, new website + published service, and the first design. No page error.
  - `UNIT_BY_MODEL` from the service to the accepted value, with a local fake model (no provider call), at 1300 and 390 px: the page names the words in the document and the unit the AI chose, and says so if the system read another unit. No sideways scrolling.
  - Every doubt the service can show has a text in both languages. Refusals without their own text use the general sentence.
  - Reserve for a 60-page document: US$0.0214 per run with one retry (published service on the same file: US$0.0210), below the US$0.03 per visitor and day.
  - Dependencies unchanged; known vulnerabilities as before (website 0, Python only `pillow`). Website: 130 tests, lint, types and build pass; no key pattern in the build.
  - Seen, not changed: converted values show every digit ("≥ 13.5 ksi" becomes "≥ 93.0792195 MPa"). Not tested: Google Cloud, a paid call with prompt 4.0.0 through the service, a real phone.
- **Pitfall:** several documents read at the same moment give "busy" (503); the page says so and the person tries again.
- Known vulnerabilities (2026-12-23): website 0. Python: one, `pillow` 13.0.0, CVE-2026-137940 (crash in `ImageMath`), without a fixed version in PyPI's data. Neither our code nor an installed package calls `ImageMath`. Check again before each deployment (`pip-audit`).
- **Cost.** Request billing in Tier 1 regions: US$0.000024 per vCPU-second and US$0.0000025 per GiB-second after 180,000 vCPU-seconds and 360,000 GiB-seconds free per month and billing account ([price list](https://cloud.google.com/run/pricing), read 2026-12-23; the figures are for us-central1, asia-east1 is in the same tier). A visit with a few documents uses well under a minute, so a demo should stay within the free part. **Upper bound:** one instance busy all month costs about US$70. A budget alert does not stop this; removing the service does.

## 7. Limitations and open items

- There is no Docker and no `gcloud` here: only the Owner can run `setup.sh`, `deploy.sh` and `check.sh`, in Cloud Shell.
- `supplychain-control-tower-dataco.pages.dev` serves an older website version without the product portal and without SPEC (`/api/spec/*` answers 404). It was not changed by step 6. Why it is not updated is unknown. **The Owner decided on 2026-12-25 not to keep it (CA-114):** the Owner deletes the project in Cloudflare; the SPEC service no longer allows it from the next deployment on.
- Cloud Shell can keep an old bundle under the same name. Before `deploy.sh`, compare the SHA-256 with the local file (section 6, CA-092). The acceptance script does not compare page counts.
- A restart of the instance deletes all workspaces and resets the limits and the AI password lockout.
- Visitors behind one company address share the limits.
- Free amounts for builds, image storage and secrets are shared with the website's API and not yet checked for this project.

## 8. Handover notes

- `stage.sh` refuses uncommitted changes. A new local package must be added to its list; a test checks this.
- Live AI needs its own approval: key, kill switch off, and a hard limit at the provider.

## 9. Commits

CA-087 and CA-089 to CA-092: see `git log`. Website: `094af43` on `main`.
