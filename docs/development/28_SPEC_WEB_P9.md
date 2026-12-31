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

## 9. Second design of the AI version on the local website (CA-142, ADR-061)

- **Status:** local only. The public site runs the first design; `MSA_SPEC_AI_DESIGN` is `text` unless set.
- **Service** (`spec_ai.py`): `design = "fields"` uses `run_combined` and `dry_run_combined`. The plan counts every item, not only the open ones. Each item carries the printed words (`name`, `limit`, `worth`, `condition`). `readings` holds both values of a `TWO_VALUES` item, and `accept` then needs `reading` (`RULES` or `AI`). `RULES_NOT_READ` and `RULES_ONLY` are not shown as doubts, because a person cannot check anything with them.
- **Withdrawn results:** `_withdraw` appends a `SECOND_READING` event with the items the AI did not confirm; `assess_case` treats them as `NEEDS_REVIEW` (`SECOND_READING_DIFFERS`). Items a person has already reviewed stay as they are. A new material confirmation clears it. The answer of the run carries the new `seq`; the page then loads the document again.
- **Same number, other nature:** `same_worth` makes this a difference too. It changed none of the 335 known items.
- **Page:** `AiSuggestion.tsx` (two cards, printed words), `AiRun.tsx`, `Workspace.tsx`; texts in both languages.
- **Words and labels (CA-143, Owner request 2026-12-27):** the page says "keyword search" (關鍵字搜尋) instead of "the rules". After the AI has answered, "not found" becomes "read by the AI, please confirm" (`AI_READ`) or "not found by keyword search or AI" (`BOTH_MISSED`); a refused or unclear answer is "needs review". `shownAs` in `format.ts` decides this for the display only; the outcome of the service is unchanged.
- **Labels by the next action (CA-144, Owner approval 2026-12-27):** this replaces the split of CA-143. `AI_READ`: the AI gave one answer (a value or the text), and the person compares it with the source, whether or not keyword search had found the item. `NEEDS_REVIEW`: the readings differ, only keyword search read a value, both agree but the promise lies partly outside the requirement, a written statement, or the AI has no usable answer. On the 335 known items: 202 `AI_READ`, 41 `NEEDS_REVIEW`, 86 `BOTH_MISSED`, 6 `PASS`. Display only. The text of `NEEDS_REVIEW` is 無法判定，需使用者自行判斷 ("Undecided, needs your judgement"), because both labels ask for a person; the reason stays in the panel on the right (Owner, 2026-12-27). An `AI_READ` item shows the page only once, beside the suggestion of the AI; if keyword search had cited another passage, its words stay without a picture (`EvidencePanel.tsx`). The text of the item only asks to compare it with the source; whether keyword search had found the item is not said (Owner).
- **Look at it (free, stored replies):**

```bash
cd modules/spec_compliance; T=/workspace/spec-independent-testset/13-label-v5; P=../../data/processed
uv run --no-sync python ../../scripts/build_spec_local_demo.py $P/spec-web-fields-demo \
  $T/final-1=$P/spec-fields-v5-half1/replies $T/final-2=$P/spec-public-ai-blind-v5-half2-fields/replies \
  --register $T/ctq_register.json --docs IP-3 CA-3 AH-3 ZO-3 ZO-1 IP-2 CC-3 PV-3 FT-1 PO-1
cd ../..; SPEC_AI_DESIGN=fields SPEC_SAMPLES_DIR=$PWD/data/processed/spec-web-fields-demo \
  MSA_SPEC_WEB_ORIGINS=http://localhost:5181 scripts/run_spec_web.sh 8772          # terminal 1
cd /workspace/SupplyChain_Control_Tower_DataCo_specguard/web
SPECGUARD_ORIGIN=http://127.0.0.1:8772 npx vite --port 5181 --strictPort          # terminal 2
# open http://localhost:5181/specguard/ai, password local-demo
```

- **Demonstration data:** ten public documents (git-ignored, this computer only) and `two-readings`, a SYNTHETIC document with a reply written by hand, because the rules and the AI never differ in the stored replies. It shows the screen, not the model.
- **Limits:** new uploads get no AI answer in replay mode. The five samples of the website have stored replies of the first design only; new ones need a small paid run. The hint above the sample list describes the website's own samples, not these. Two services on `localhost` share one cookie: use one at a time.
- **Pitfall:** a new check code needs its texts in both language files; a test lists the codes.

## 10. Two steps in the panel, and "fail" by a person (CA-146, ADR-062)

- **Status:** local only (assessment 0.7.0). Reason: the first live local trial of the Owner with a SYNTHETIC junction box sheet (one paid call, US$0.000925).
- **Rules** (`assessment/review.py`): a review may carry `meets: false` with `CORRECT` or `CONFIRM`. `assess_case` turns the finding into `FAIL` / `JUDGED_NOT_MET` only if the rules said `PARTIAL_OVERLAP`; `check_judgement` refuses it otherwise before anything is stored. `CONFIRM` with `meets: false` after a typed value keeps that value. `Finding.check` and the verdict of the rule engine are not changed.
- **Service** (`spec_ai.py`): `accept` takes `decision` (`NOT_MET` or `ASK_SUPPLIER`; the latter keeps the value that was seen in `origin.shown_value`). `_previewed` adds to every value what the rules would decide if it were taken over. It uses the same `assess_case` and is not stored.
- **Page:** `AiSuggestion.tsx` asks one yes/no question for each doubt (or one about the value if there is none), then shows the comparison and the decision. "No" opens `ReviewForm` with "correct the value". Only one form is on the page at a time. "Read by the AI: … (not used yet)" replaces "no usable value". A reason is needed for fail, correction and asking the supplier. For a plain confirmation it is optional, and the history then says that the system filled it in.
- **Changed tests:** the page tests that ticked warnings now answer questions, because the approved design replaced the boxes. All warnings still have to be confirmed one by one, and the service still checks them by name.
- **Update order:** as in stage 30 §5, service first. The new page sends `decision` only when a person chose it; the published service would refuse that field.
- **Found, repaired in CA-147 (§11):** `_titles` in `llm_fallback/checks.py` takes the first row of a table for a second title row if its value starts with a word (`min. 1500`). The words `min.` or `max.` of that row then count for the whole column. In the trial this refused two right answers of the AI: `typ. 45` (`LIMIT_LEFT_OUT`) and `max. 5` (`LIMIT_CONTRADICTED`). A trial repair outside the repository gives `REFERENCE` for the first, and for the second a value with the warning that the document also says 8 mΩ. **Correction (CA-147):** this section first said that a replay of the 37 known documents showed no change. That replay had not run (wrong path of the register; copied results were compared with themselves). The real figures are in §11.
- **Live local trial:** `SPEC_SAMPLES_DIR=$PWD/data/processed/spec-web/samples SPEC_LIVE_USD=0.05 SPEC_AI_DESIGN=fields MSA_SPEC_WEB_ORIGINS=http://localhost:5181 scripts/run_spec_web.sh 8772` (PAID, needs Owner approval). Without `SPEC_SAMPLES_DIR` the Google sign-in is on and a new visitor has no materials.

## 11. "Pass, differs from the specification", and the repair of the titles (CA-147, ADR-063)

- **Status:** public since 2026-12-27 (stage 30 §6). Assessment 0.8.0, extractor 0.12.1 (checks of the AI answers only; the keyword search did not change).
- **Accept a deviation:** `meets: true` with `CORRECT` or `CONFIRM` turns a `PARTIAL_OVERLAP` into `PASS` / `JUDGED_MET`; `accept` takes `decision: "MET"`. `check_judgement` refuses it where the rules decide. The result of the document is worked out again by `overall()` in `bridge.py`. The sign-off stores `accepted_deviations`. The page never shows such an item as a plain pass (`deviates` in `format.ts`). A consumer of `outcome` must read `reason` too.
- **Titles:** `_titles` in `llm_fallback/checks.py` no longer takes a row for a title row if a cell holds a word and a number (`min. 1500`, `typ. 45`). A row that the reader marked as header always counts as title.
- **Effect on the trial document (SYNTHETIC):** reverse voltage `typ. 45` is offered as a reference value, contact resistance `max. 5` as a value with the question about the other 8 mΩ in the document. Both were refused before.
- **Effect on known real documents (stored replies, US$0):** old and new rule give the same result for every item: second design on 335 items of 37 documents, first design on 842 items of the third to fifth sets. No harm, and no evidence of a gain on real documents.
- **Pitfall:** `score_labelled_ai.py --stored` writes `stored.json` into `--out`. Copy only `replies/` into a new folder, use an absolute `MSA_SCORE_REGISTER`, and check the exit code; an old `stored.json` otherwise looks like a fresh result.
- **Open, small:** a doubt can show a cut word ("Repetiti"), because the unit "V" is removed inside a word. Not repaired.
- **Changed tests:** three assertions said that a person can never pass such a value. They were changed because ADR-063 changes that rule; the refusals where the rules decide are now tested for both answers.

## 12. Back navigation and a shorter start page (CA-162)

Website `a754304`, public since 2026-12-30. One rule for the whole site, in `web/src/lib/navigation.ts`:

| Action | In the history |
|---|---|
| Open a page, document, material, setup step, main tab or chapter | a new step; Back leaves it |
| Filter, scenario or small switch | the address is corrected, no step |
| "Back to ..." link or header arrow | returns to the earlier step and its scroll position, adds none |
| Picture, form, menu, guide drawer, item panel on a phone | a step without a new address; Back closes it |

- Addresses: `?doc=ID` (with `&change=1` to choose the material again), `/specguard/settings?setup=ID&step=N` and `?material=CODE`. A document belongs to the session, so its address is of no use to anybody else.
- `NewMaterial.tsx` saves typed answers also when the person leaves a step with Back. A step whose earlier answers are missing is not shown.
- The start page has no material block and no sample list. The service suggests the material of an upload; a person confirms it before anything is read, as before.
- Control Tower (CA-163, website `1a39ce4`): the back button of its header goes to the step before, or without one to the overview and then the products. Without a plan its pages offer "load demo" and "import data"; nothing is loaded unasked.
- Pitfall: new views must use these helpers instead of `useState`, or Back skips them again. In tests, a step back is asynchronous (`waitFor`).
- Not covered: small confirmation dialogs; the column settings of an own CSV plan are still lost when the person leaves the data page.

## 13. Asking the AI again, filled-in values, two-sided tolerances (CA-164, ADR-070)

Public since 2026-12-31: service `6100fa59dd51`, website `ba6e267` (stage 30 §5).

- **Agreement box:** it vanished after an error because the page hid it whenever nothing was to be sent (`calls` = 0), while the service still demanded it. Now the service asks only if something is really sent, and the page keeps the box after `ai_consent_required`.
- **Ask again:** `POST .../ai` with `again: true`; the result carries `again` (`max_usd`, `consent_required`) and `runs`. The new reply is written to its own folder and replaces the stored one only if it is usable (else 502 `ai_again_failed`). `_keep_decided` keeps the reading of items a person decided. An earlier agreement for the same document is enough. Replay mode offers no button.
- **Manual form:** `ReviewForm` takes `read` (`AiRead`): value and page or cell of the AI are filled in; a value the program refused only after a click.
- **Settings:** limits are `{nominal, tol}` or `{nominal, tol_plus, tol_minus}`; all variants of an item are stored in the same form, because they are laid over a shared requirement.
- **Order of a deployment:** service first, then website. The old service does not know the fields `again`, `tol_plus` and `tol_minus`; without `again` in the result the new page shows no button.
- Pitfall: the fake model answers with the second design only while `says` is set; certificates are asked with the first design, so set `says = None` for them.
