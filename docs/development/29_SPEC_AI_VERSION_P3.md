# Stage 29: AI-assisted SPEC version (MVP step 5)

## 1. Status and scope

- **Status:** backend, OpenAI adapter and pilot tool built and tested offline (CA-079, 2026-12-23). The first real run (CA-080) did not meet the stop rule; after two changes of the checks the **blind test (CA-083, 90 new documents, US$0.10) met it**: right value shown for 85 % of the answerable items, 0 false PASS. The page `/specguard/ai` works locally in replay mode (CA-084); not deployed, never run live from the page.
- **Source:** Owner request of 2026-12-23 to start the LLM version; ADR-034 step 5, ADR-040, ADR-002 (model), ADR-023 (budget).

## 2. What was built

| Part | Where | Purpose |
|---|---|---|
| OpenAI adapter | `packages/llm-gateway/src/llm_gateway/providers/openai_responses.py` | Responses API over plain HTTPS; classifies errors for the ledger |
| Cache write price | `llm_gateway/pricing.py`, `config/price_table.toml` | writing to the provider's cache costs more than normal input and was missing from the cost |
| Website backend | `apps/backend/src/msa_backend/spec_ai.py` | password, limits, suggestions, acceptance by a person |
| Pilot tool | `scripts/spec_llm_pilot.py` | `estimate` (free), `connect` (V7 and V8), `pilot` (60 documents, scored) |
| Password tool | `scripts/set_ai_password.py` | stores only a salted scrypt check value |
| Fake model | `apps/backend/tests/fake_openai.py` | local server for tests and walk-throughs |

| Page | website repository, `web/src/components/specguard/` (`Workspace`, `AiAccess`, `AiRun`, `AiSuggestion`) | password, maximum cost, suggestion beside its source, acceptance |

Routes below `/api/spec`: `GET /ai`, `POST /ai/unlock`, `POST /ai/lock`, `GET` and `POST /cases/{id}/ai`, `POST /cases/{id}/ai/accept`.

## 3. Methods and decisions

- **A suggestion changes nothing by itself.** A person accepts it; it then becomes a normal correction by that person, and the rule engine decides. The history records that the value came from an AI suggestion, with model, prompt version and reply hash. This is the careful choice while the open Owner decision (automatic use of checked values) stands.
- **Two levels of checks (CA-081, Owner approval of 2026-12-23).** Refused: text or number not as written, wrong unit, cut or typical value, a limit offered as a result, another product or lot, implausible value. Warned: name not certain, second value nearby, words such as "example", negation, possible test condition (`WARNINGS` in `llm_fallback/checks.py`). A warned value is only in `FallbackResult.suggestions`; the rule engine never receives it directly. To accept it, the person must send the warning codes back (`confirmed_warnings`, else 409); the history keeps them.
- **Off by default.** It needs the switch and a password. With an API key and an open kill switch it is *live*. Without a key it is *replay*: the paid replies of CA-083 ship with the AI samples (`samples/ai_replies/`) and are shown again. No provider exists in that mode, so it cannot cost anything.
- **Only SYNTHETIC documents may be sent** (`MAY_BE_SENT` in `spec_ai.py`). A visitor's upload is `UNVERIFIED`, and ADR-041 says that this does not approve external AI calls. The backend refuses it; the page explains it.
- **Warnings on the page.** Each is a sentence the person confirms. The two frequent, weak ones (`NAME_NOT_FOUND`, `UNKNOWN_WORD`) stand last. The source stays visible after acceptance.
- **Enlarged source page (CA-085).** A click on the page or "放大原文" opens it large, 50 to 300 %, with the same mark and quote; one button goes back to the mark. Page images are 200 dpi for this (`view.py: DPI`), about 50 to 80 KB per page.
- **Page marking.** `assessment/view.py: locate` prefers a line that holds the numbers of the quote. On 1,130 quotes of 150 documents the marked box holds all numbers in 1,070 cases (before 1,060, none worse); for the 45 AI suggestions of the samples in 45 (before 44).
- **Password as in the Copilot** (scrypt, five attempts, then 15 minutes). Because a visitor can always get a new cookie, 30 wrong attempts by all visitors together also stop unlocking.
- **Three spending limits** (defaults, open to change): US$0.03 per visitor and day, US$0.10 per day, US$0.50 in total. The worst case is reserved before each call.
- **One document is paid once.** The reply is kept with the document and deleted with it.
- **Unknown outcomes keep the full reservation.** A timeout or a 5xx error may have been billed.
- **Provider error texts are never passed on,** because they can quote part of the key.

## 4. Run and verify

```bash
scripts/run_spec_web.sh   # both versions; AI version in replay mode, local password: local-demo
# website: stage 28, section 4; another port: SPECGUARD_ORIGIN=http://127.0.0.1:8772 npx vite --port 5174

cd packages/llm-gateway && uv run --no-sync pytest -q
cd apps/backend && uv run --no-sync pytest -q tests/test_spec_ai.py
cd modules/spec_compliance && uv run --no-sync python ../../scripts/spec_llm_pilot.py estimate
```

Paid, only with Owner approval of the run (`MSA_LLM_KILL_SWITCH=0` for that command only): `connect --approved-cap-usd 0.03`, then `pilot --approved-cap-usd 0.40`.

## 5. Results

- Tests: gateway 58 passed; backend 170 passed, 14 skipped (local database, opt-in); `spec_compliance` 867 passed, 2 skipped.
- **Pilot estimate** (tokens estimated from characters, US$, low / likely / high reasoning length):

| Set | Documents | Open items | Answerable | Cost |
|---|---:|---:|---:|---:|
| Pilot (20 scans, 20 unknown layouts, 20 mostly "not stated") | 60 | 360 | 193 | 0.067 / 0.088 / 0.148 |
| Full round on holdout 10 layouts | 520 (424 calls) | 2,306 | 1,302 | 0.45 / 0.60 / 1.02 |

The worst case the gateway would reserve for the whole pilot is US$0.37.

**Real run (CA-080):** V7 and V8 passed. Pilot: 6 of 193 filled, 0 false PASS, 0 wrong basis. Report: `docs/validation/SPEC_LLM_PILOT_CA080.md`.

## 6. Limitations and open items

- On the digital documents already seen, right values are shown for 67 % of the answerable items (goal 50 %). Not a blind result. Report sections 9 and 10.
- **Blind test:** `docs/validation/SPEC_LLM_BLIND_CA083.md`. 85 % counts only items sent to the model, about a third of the values in new layouts; conflicts go straight to a person. Every shown value carries a warning.
- Scans are not sent (`SCANNED_DOCUMENT`, Owner decision of 2026-12-23). Page images: possible with this model, not built; needs its own cost check and another way to verify a value.
- Website ledger, unlock state and failure counters live in one instance. On Cloud Run they start again after a restart, so the total limit there is not durable. A dedicated OpenAI project with its own hard limit must be the final barrier.
- Holdouts 4001-scan and 10 are used for the pilot. They are not new for the rules, but the model and prompt have never seen them. A pass still needs a new blind set.
- Synthetic documents only.

## 7. Handover notes

- Next: Owner review of the page and the samples. A live run from the page needs its own approval, the password (`scripts/set_ai_password.py`) and a spending limit. The rule stays: 0 false PASS, 0 wrong basis, right value shown for at least 50 %. `pilot --stored` scores the known replies in seconds.
- The page sends no `data_origin`; the backend stores such an upload as `UNVERIFIED` (ADR-041, committed with CA-085).
- A change of prompt, schema, model or AI sample changes the reply key: update `REPLY_KEYS` in `scripts/build_spec_samples.py`, otherwise the page says that no stored reply exists.
- Change `PROMPT_VERSION` with every prompt change; stored replies depend on it.

**Update 2026-12-25 (CA-116).** On 21 real public documents the unchanged version showed the right value for 5 of 89 answerable items (goal 50 %). Main cause: the role check. See `docs/validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA116.md`.

## 8. Commits

CA-079 to CA-085: see `git log`. Website: `feat/specguard`, local only.

## 9. Demo samples and why they were chosen (CA-084)

Owner request of 2026-12-23: standard documents for all five materials in both versions. Candidates: all 260 supplier documents of the standard corpus for the rules, and the 64 new-layout documents of the blind test for the AI (only they have paid replies). In every one of them each PASS and FAIL agrees with the answer key, for the AI also after accepting all suggestions; so the choice does not hide errors of the others. Criteria: one per material, different document types, at least one failure in most, and visible limits.

Results as pass / fail / person / not found.

| Version | Material | Chosen | Result | Reason | Other candidates |
|---|---|---|---|---|---|
| Rules | Glass | `GL-CAT-05-S05`, catalogue, 9 pages | 11/0/0/1 | Owner choice of 2026-12-23; finds the right product among many | `GL-COA-01-S01` (first pick; 1 page, 4/1/0/7), `GL-QS-05-S05` (12/0/0/0) |
| Rules | Encapsulant | `EN-CAT-13-S01`, matrix, 22 pages | 10/1/1/0 | long tables of many products, one failure | `EN-QS-01-S01` (6 pages, 10/1/1/0), `EN-DS-07-S01` (9/1/1/1) |
| Rules | Frame | `AF-CAT-03-S03`, catalogue, 13 pages | 11/0/0/1 | finds the right product among many | `AF-DS-04-S04` (short side, 9/0/1/2), `AF-COA-02-S02` (7/0/1/4) |
| Rules | Cell | `CE-QS-09-S03`, clauses, 11 pages | 4/1/5/0 | shows honestly that half goes to a person | `CE-CAT-06-S06` (8/1/0/1), `CE-QS-12-S06` (9/1/0/0) |
| Rules | Junction box | `JB-CAT-03-S03`, catalogue, 10 pages | 9/2/0/1 | Owner choice of 2026-12-23; two failures in a long document | `JB-DS-09-S03` (first pick; 1 page, 9/2/0/1), `JB-QS-03-S03` (10/2/0/0) |
| AI | Glass | s8502 `GL-CAT-03-S03`, questions and answers | 0/0/1/11 → 9/0/2/1 | ten suggestions, two results still need a person | s8501 `GL-QS-09-S03` (9/0/0/3), s8501 `GL-COA-01-S01` (5/0/0/7) |
| AI | Encapsulant | s8501 `EN-COA-03-S03`, field codes | 0/0/0/12 → 7/1/0/4 | certificate with a failure and one refused answer | s8501 `EN-QS-03-S03` (10/1/1/0), s8502 `EN-QS-07-S01` (12/0/0/0) |
| AI | Frame | s8502 `AF-QS-09-S03`, two grades in one sentence | 0/0/0/12 → 9/0/0/3 | the typical-value check refuses one answer | s8501 `AF-CAT-07-S01` (7/0/0/5, four refused), s8501 `AF-QS-05-S05` (9/0/1/2) |
| AI | Cell | s8502 `CE-QS-11-S05`, two grades in one sentence | 0/0/0/10 → 8/1/0/1 | the AI finds a failure (18 instead of 16 busbars) | s8502 `CE-QS-03-S03` (7/0/2/1), s8502 `CE-CAT-01-S01` (6/0/2/2) |
| AI | Junction box | s8502 `JB-CAT-11-S05`, questions and answers | 0/0/0/12 → 8/1/0/3 | a failure and two items that are not found | s8502 `JB-CAT-07-S01` (9/0/1/2), s8502 `JB-QS-09-S03` (8/0/3/1) |

**Shown since CA-091 (Owner approval and request of 2026-12-23): five new catalogues of 8 or 9 pages that the rules read half and the AI completes.** Layout `CAT-TABLEFAQ`, split `demo`, seed 9001 (`layouts_demo.py`): on page 3 every other value is in a table, the rest in answers to customer questions. The other pages hold the product range, one or two other types with their own values, quality, packaging, use and ordering. The documents are the same in both versions and were fixed before the model was asked. Model and prompt unchanged: 25 items asked, 24 of them stated in the document; 22 right values shown, 2 refused by the checks, 1 rightly answered "not stated", 0 wrong. Cost US$0.0044. A first version with one page each (CA-090) cost US$0.0026; together US$0.0070 of the approved US$0.05.

| Material | Document | Pages | Rules alone | After all suggestions are accepted |
|---|---|---|---|---|
| Glass | `GL-CAT-03-S03` | 8 | 6/0/0/6 | 11/0/0/1 |
| Encapsulant | `EN-CAT-04-S04` | 9 | 5/1/0/5 | 10/1/0/0 |
| Frame | `AF-CAT-03-S03` | 8 | 6/0/0/6 | 10/0/0/2 |
| Cell | `CE-CAT-10-S04` | 9 | 4/0/0/6 | 8/0/0/2 |
| Junction box | `JB-CAT-10-S04` | 9 | 5/0/1/6 | 8/1/1/2 |

**This is a demonstration, not a measurement.** The layout was written with the limits of the rules in mind, so these figures say nothing about accuracy. The blind test CA-083 does. To build again: `uv run msa-synthetic corpus-v3 --split demo --preset standard --seed 9001 --out ../../data/synthetic/spec-corpus-v3-demo-s9001-3.2.0` in `packages/synthetic-data`, then `scripts/build_spec_samples.py`.

**Before that (CA-088, Owner request): one document per material, the same in both versions.** "Standard samples" are the five "AI" rows: the rules decide almost nothing there, so the difference made by the AI is visible. The table shows the result before and after all suggestions are accepted. The five "Rules" rows are no longer offered: no item was open for the AI (checked), so both versions gave the same result. They can come back by adding them to `scripts/build_spec_samples.py`. The basic samples stay in the rules version and show what the rules can read. The page shows only type, format and page count. Looked for and not found (CA-089): documents that the rules read half and the AI completes. Of 86 documents with stored replies only 4 come close, with at most 2 more items decided, and none for glass or encapsulant.

The AI samples show the AI where it helps. They are not a measure of its accuracy: that is the blind test, including the one wrong suggestion (`CE-DS-13-S01`, cell length), which is not among the samples.

## CA-117: a person decides what a value is worth (local, not deployed)

- **Why:** on public documents 63 of 89 values were refused only because the model did not call them a guarantee (CA-116). Decision: ADR-049.
- **How:** `checks.py` keeps the worth in `Extraction.authority`: `GUARANTEED`, `UNDECLARED` or `TYPICAL`. The runner turns the last two into the results `BASIS_OPEN` and `REFERENCE`, which are never in `extractions`. `bridge.py` also withholds `UNDECLARED` (`BASIS_NOT_DECLARED`), so a mistake elsewhere cannot decide with it.
- **Accepting:** `POST …/ai/accept` needs `basis`. `SUPPLIER_SPEC` becomes a correction by the person; `REFERENCE` becomes "ask the supplier" with the shown value in the history. Only this route can declare a bare number a specification.
- **Page:** `AiSuggestion.tsx`; the warnings appear only after "supplier specification" is chosen.
- **Local test with a public document (free):** `SPEC_SAMPLES_DIR=<copy of the samples with the CA-116 replies in ai_replies/> scripts/run_spec_web.sh 8771`, website with `SPECGUARD_ORIGIN=http://127.0.0.1:8771 npx vite --port 5180`.
- **Results and limits:** `docs/validation/SPEC_ROLE_CHOICE_AND_FAULTS_CA117.md`.
- **Pitfall:** `written_value` returns nothing for `TYPICAL`; the service replaces the authority before writing the text, and `may_be_spec` carries the real state.
- **Next blind test (CA-118, ADR-050):** the pass rule is fixed in `docs/validation/EVALUATION_SYSTEM.md` §3a. Prompt, reply format, label rules and scorer have the class `NOT_DECLARED` since CA-119.
- **Prompt versions (CA-119):** a change of the prompt changes the key of every stored reply. Keep the old text in `request._SENT`, so the website samples and old runs still replay.
- **Next blind set (CA-120):** 26 new public documents, see `docs/validation/SPEC_PUBLIC_TESTSET_V2_CA120.md`. Scored once in CA-121: 18 of 68 shown right, goal missed (`SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA121.md`).
- **Extractor 0.7.0 (CA-125, ADR-053):** a new check code must be placed in one level: `WARNINGS` / `STRONG` (value, confirmed by a person), `AS_WRITTEN` (text only) or neither (refused). `as_written()` checks again that the text is not about another product. A new code also needs its sentence in both language files of the website (`sg.ai.w`, `sg.ai.y`, `sg.ai.no`). A new unit goes into `MeasureUnit`, `units.py` and `v3/values.py`, and the replay file is rebuilt (stage 21 §4). Report: `docs/validation/SPEC_UNITS_AND_ANSWER_LEVELS_CA125.md`.
- **Extractor 0.8.0 (CA-128, ADR-054):** four repairs, for answers of the model only (module README). A unit goes into `ASKED` if a person must confirm it, into `ALT` only if the rules may read it alone. A unit found near the number counts only if no other unit stands at the same place. Fourth blind test: 32 of 65 right values shown, goal missed by one item ([report](../validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA128.md)). Next causes: a unit stuck to the name in a column title (a limit in wt% was shown in ppm), documents with one column for each thickness, a remark "for reference only" on a table that keeps the items from being sent. No unseen real documents are left.
- **Extractor 0.9.0 (CA-129, ADR-055):** these three causes are repaired locally ([report](../validation/SPEC_EXTRACTOR_0_9_0.md)): half 2 from 83 to 102 of 155 handled right, a development figure. Pitfall: if a repair changes which items are open, the stored reply of that document no longer matches and has to be matched again by its quotes.
- **Fifth blind test (CA-131):** 37 of 109 right values shown, goal missed ([report](../validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA131.md)). Replayed on the same answers, 0.8.0 shows 49: a repair that removes wrong values must also be checked for the right ones it removes, on documents it was not made for.
- **Extractor 0.10.0 (CA-132, ADR-056):** units, method numbers, test conditions, limits in other cells and number spellings ([report](../validation/SPEC_EXTRACTOR_0_10_0.md)). The CA-131 set moves from 38 to 75 right values, the four other known sets together by 3: a development figure. Method to keep: score all five known sets with the old and the new code on the same replies, and look at every item that changed. A new warning code needs its texts `sg.ai.w.*` and `sg.ai.y.*` in both website locales. Pitfall: "min" at the end of `g/10 min` is a time, not a limit.
- **Sixth blind test (CA-133):** 49 of 102 right values shown, goal missed by two items ([report](../validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA133.md)). On the same replies 0.9.0 shows 39, so the repairs of CA-132 carried over. Next cause: a line naming the material or the product family is taken for another product's title (21 of 58 missed items, 3 documents; `v3/layouts.py`). No unseen real documents are left.
- **Extractor 0.11.0 (CA-134, ADR-057):** material names, units and second values ([report](../validation/SPEC_EXTRACTOR_0_11_0.md)). The CA-133 set moves from 49 to 68 right values, the five other known sets do not move: a development figure. Pitfall: a code *below* our product's title may begin the sheet of another product, so only a common material name is accepted there. `tests/test_v3_extract_060.py` guards this.
- **Seventh blind test (CA-137):** 41 of 102 right values on ten new materials, goal missed ([report](../validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA137.md)). The repairs of CA-134 gave one value. The model's answer holds the right number for 79 of 102: the loss is mostly in the checks and in what the rules do not send. Next causes: Spanish limit words, specific gravity without a unit, unit and limit sign in the row label.
- **Second design (CA-138, ADR-058):** separate answer fields and all items sent ([report](../validation/SPEC_AI_FIELDS_DESIGN_CA138.md)). On the 19 known documents 130 of 172 items are handled right, before 87; US$0.97 per 1,000 documents, before 0.64. A development figure. Code: `fields_request.py` (prompt and answer), `fields_checks.py` (checks; `_LOW` and `_HIGH` only notice contradictions, a missing word costs a warning), `combined.py` (`run_combined`, merges with the rules). Start with `score_labelled_ai.py --design fields`. The first design is the default and must keep its request keys. Open: the website has no texts for the codes in `NEW_WARNINGS` and cannot list two readings.
- **Warning levels (CA-139, ADR-059):** `NOTES` in `fields_checks.py` lists the light notes, everything else is an alarm (`is_alarm`) ([report](../validation/SPEC_WARNING_LEVELS_CA139.md)). Of 82 right values 48 have only notes. Pitfall: a wrong name that the program does not know ends at the light level (23 of 487 injected faults shown, and the one real wrong value; 5 more took the "2" of Na₂O), so the page must show the printed name beside the item. Never add a code to `NOTES` because it is frequent, only because it says nothing about an error.
- **Eighth blind test (CA-140):** the second design passed on 18 unseen documents of known materials ([report](../validation/SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA140.md)): 60 of 89 right values shown, 0 of 37 reference values called a guarantee, 128 of 163 handled right. The warning levels did not hold (7 of 11 values that were not right had only a light note). Next causes: a measured result joined with the limit sign in the name of the row (PV-3), rows wrongly taken for another product (IP-2, FT-3), unit and limit in one cell.
- **Extractor 0.12.0 (CA-141, ADR-060):** limit sign in the name of the row, drawn lines and version marks, torn "% w/w" ([report](../validation/SPEC_EXTRACTOR_0_12_0.md)). Both known halves: 258 → 280 of 335 handled right, a development figure. Pitfall: `_statement` moves `p.start` and `p.end` into the clause, so never slice a whole cell with them; use the found number.
- **Second design on the local website (CA-142, ADR-061):** stage 28 §9.
- **Frozen, final blind test (CA-151, ADR-064):** not passed ([report](../validation/SPEC_FINAL_TEST_RESULT_CA151.md)): 87 of 160 right values shown, 199 of 281 handled right, 0 wrong values used without a person, but 11 of 90 reference values called a guarantee. Cause: the model follows a limit sign beside the value and misses the sentence "for information only" elsewhere. Known limitation, no tuning; a repair needs Owner approval and new documents.
- **A/B test of methods (CA-152, ADR-065):** `scripts/spec_ab_test.py`, beside the product ([result](../validation/SPEC_AB_TEST_RESULT_CA152.md)). Statements first: fault 12 and 16 → 0 on 20 known documents. Effort `medium`, asking twice and a unit parser did not help. Method to keep: repeat today's question as the baseline, because the same question varied between 12 and 16.
- **Statements first is in the local version (CA-153, ADR-066):** prompt 3.0.0 in `fields_request.py` (`Statement`, `_SENT`, replies to 2.0.0 stay usable), `apply_statements` in `fields_checks.py`, `Audit.statements`. Regression on 66 known documents: fault 15 → 4 of 170, not passed ([result](../validation/SPEC_REGRESSION_RESULT_CA153.md)). Pitfall: the titles "typical" and "guaranteed" of two columns are no statements about both. Most right values are lost in the program's checks, not by the model (section 3 there). Not deployed; a deployment needs new replies for the five samples or keeps the old ones.
- **Unit from a list, two units, open worth (CA-154, ADR-067):** prompt 4.0.0. `unit_choices.py` holds the list and the only conversion for a chosen unit; add a unit there, not in `v3/values.py`, unless the rules may read it alone. `one_of_two_units` and `leave_worth_open` in `fields_checks.py`. Passed on 66 known documents: fault 0 of 170, 274 of 376 right values shown ([result](../validation/SPEC_REGRESSION_RESULT_CA154.md)). Fault injection has the new fault `choice_changed`. Open: a text for `UNIT_BY_MODEL` on the website, a blind run. The figures of `spec_ab_test.py report` move with the checks; CA-152 belongs to `541f015`.
- **Blind test of the local version (CA-155, ADR-068):** passed on 32 unseen documents of eight new materials: 0 of 76 reference values called a guarantee, 107 of 175 right values shown, 186 of 256 handled right ([result](../validation/SPEC_BLIND_TEST_RESULT_CA155.md)). Reservation: in TI-2 the model called 6 values a guarantee although the document is "without commitment"; `leave_worth_open` knows reference remarks only. Open faults: a full-page background picture counts as a scan (AK-1, GY-3); Fe2O3 is shown as Fe. The set is now development material (`MSA_SCORE_REGISTER=17-label-v7/ctq_register.json`).
- **Extractor 0.13.0 (CA-157, ADR-069):** the three faults of CA-155 are repaired locally ([report](../validation/SPEC_EXTRACTOR_0_13_0.md)): `NOT_A_CONTRACT` and `other_form_of_iron` in `v3/explained.py`, used by the rules and by `fields_checks.py`; fonts in `reader._printed_text`. On 98 known documents 693 of 872 items are handled right, as before; wrong values shown 15 → 12, the 6 guarantees of TI-2 are open now. AK-1 and GY-3 are readable but have no reply yet. New code `OTHER_CHEMICAL_FORM` (`AS_WRITTEN`): the website shows its general sentence for it (Owner decision, CA-158); `UNIT_BY_MODEL` still needs a text. Pitfall: do not convert Fe2O3 to Fe while the settings name both forms; a wrong guess makes the value too low.
- **Extractor 0.14.0 (CA-164, ADR-070):** `tolerance.one_form` turns every spelling of a tolerance with two sides, or in per cent, into one form before either value parser reads it ([report](../validation/SPEC_EXTRACTOR_0_14_0.md)). In `fields_checks.py` the signs in the document decide the sides (`_side_of`, `_two_sides`). No change on 98 known documents. The public version still reads "300 mm ±5%" as ± 5 mm.
- **Fourth public test set (CA-130):** 38 unseen documents of nine new materials in two locked halves ([report](../validation/SPEC_PUBLIC_TESTSET_V4_CA130.md)). Method for a next set: fix items, rules and programs before the search, hide the buyer limits from the annotators, let the judge label a sample blind, and check that an item unit is the one suppliers use.
- **Extractor 0.6.0 (CA-122, ADR-051):** most refusals in the blind test came from the reader, not from the checks. Look at the rows first (`read_document`), then at a check. A change of the reader changes the text sent, so stored replies of the affected documents no longer match by key. Run `score_spec_dev.py` with `--workers 8` and one corpus at a time: 16 or more workers exhaust 8 GB of memory. Results: `docs/validation/SPEC_EXTRACTOR_0_6_0.md`.
- **Second reading (CA-119):** `spelling.py` holds rewrites with one meaning only. Add one only with a real document that shows it, never for a guess; results in `docs/validation/SPEC_SECOND_READING_CA119.md`.
