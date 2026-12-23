# Stage 28: SPEC review for the website (rules version and AI preview)

## 1. Status and scope

- **Status:** built and tested locally (CA-077, 2026-12-23). **Not deployed.** The Owner reviews it first.
- **Source:** ADR-040; ADR-034 steps 9 and 11 (preparation only).
- **Two versions:** "Specification check" works without an LLM and without a password. "AI-assisted specification check" is a design preview marked "in development"; later it needs a password, like the Control Tower's Copilot.

## 2. What was built

| Part | Where | Purpose |
|---|---|---|
| Web service | `apps/backend/src/msa_backend/spec_web.py` | separate small app under `/api/spec`, one temporary workspace per visitor |
| Trial read | `msa_backend/spec_probe.py` | reads an uploaded file in its own process with memory, CPU and time limits |
| Shared routes | `msa_backend/routers/spec_cases.py` | the local version and the web service use the same review routes; only the access rule differs |
| Samples | `scripts/build_spec_samples.py` | five SYNTHETIC documents, one per material, with hashes |
| Start script | `scripts/run_spec_web.sh` | service on port 8770, this computer only |
| Website | repository `SupplyChain_Control_Tower_DataCo`, branch `feat/specguard`, folder `/workspace/SupplyChain_Control_Tower_DataCo_specguard` | pages `/specguard` and `/specguard/ai`, portal card, proxy rule, both languages |

## 3. Methods and decisions

- **Separate service.** A large PDF must not slow down the planning tool, and the two repositories stay independent.
- **No accounts, no permanent storage.** A random cookie names a workspace; only its hash is stored. The workspace is deleted on request, after 4 hours without activity, or when the service restarts. This avoids a database and its cost, but nothing is kept.
- **Protection of an open address:** HttpOnly cookie limited to `/api/spec`, CSRF token, allowed origins, 10 MB and 60 pages per file, 10 documents per visitor, 50 visitors, 400 MB in total, one untrusted file read at a time.
- **Visitor uploads after Owner review (2026-12-23):** the page no longer asks visitors to classify their file. The API records a missing source choice as `UNVERIFIED`, while bundled samples remain `SYNTHETIC`. The page still asks visitors to confirm that a file is not confidential. `UNVERIFIED` is not a claim of real, public, or synthetic provenance.
- **The AI page calls nothing.** All controls are disabled and the example values are marked as invented.
- **LLM input:** text rows, not vectors; no embedding model (`docs/planning/SPEC_LLM_FALLBACK_EVALUATION.md` §4).

## 4. Run and verify

```bash
scripts/run_spec_web.sh                                                   # terminal 1
cd /workspace/SupplyChain_Control_Tower_DataCo_specguard/web && npm run dev   # terminal 2
# open http://localhost:5173/specguard

cd apps/backend && uv run --no-sync pytest -q tests/test_spec_web.py tests/test_spec_cases.py
cd /workspace/SupplyChain_Control_Tower_DataCo_specguard/web && npm test && npm run typecheck && npm run lint
```

## 5. Results

- Backend 160 passed, 14 skipped (local database, opt-in); 14 tests are new. `spec_compliance` 867 passed, 2 skipped. Website 76 passed, 8 new.
- Browser walk-through (Chromium, desktop and phone width): sample, confirmation, results with source, review, Excel certificate, own upload, lost workspace, deletion, AI page. The AI page sent no request.
- Time on the development computer, upload to result: 1 page 0.5 s, 10 pages 1.0 s, 27 pages 5.4 s, 25 pages 7.1 s. Service memory about 330 MB after these. A cloud CPU may be slower; not measured.

## 6. Limitations and open items

- The extractor is unchanged (0.4.0): documents in an unknown layout mostly go to a person.
- Local review of visitor files does not establish real-document acceptance or a formal QA verdict. The real-document benchmark, identity, deployment, and security gates remain open.
- `UNVERIFIED` is confined to temporary review workspaces for this local version. Any future database persistence needs a matching provenance constraint and migration before it stores this class.
- After the material is confirmed, the rules run inside the service without a time limit of their own.
- Reviewer names are self-declared, so the second-person rule is only a demonstration.
- **Before going live** (each needs Owner approval): container image for the service, a Cloud Run service with its own limits, `SPEC_API_ORIGIN` in Cloudflare Pages, `MSA_SPEC_WEB_ORIGINS`, a cost limit, a test on the real address, merge of `feat/specguard`. A push to that repository's `main` publishes the site.
- One instance only: workspaces live in its memory.

## 7. Handover notes

- Do not deploy, push `feat/specguard` or merge it without Owner approval.
- The website's other folders contain unfinished work of the Owner; do not touch them.
- The page does not open: check that both ports answer on `127.0.0.1` (8770 and 5173) and that VS Code forwards 5173. "Address already in use" means the service is already running.
- Texts are in `web/src/locales/specguard.*.json`; a test checks that both languages have the same keys.
- The website fixture `web/src/test/fixtures/specguard.json` holds real answers of the service; renew it when the API changes.

## 8. Commits

CA-077, CA-078: see `git log`; website commit on `feat/specguard` (local only).
