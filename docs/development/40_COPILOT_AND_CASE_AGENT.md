# 40 — Copilot and case agent

## 1. Status and scope
Built locally on 2027-01-02 (CA-190), ADR-076. **PASS WITH LIMITATIONS:** trial with a model on the same day (CA-191): the Copilot passed, the case agent gained nothing. CA-192 enables the model for the Copilot locally with explicit opt-in and a US$0.10 lifetime cap; the case remains in fixed order. Not deployed.

## 2. What was built
- **Copilot** (button in the header of every follow-up page): answers a question with facts and a button to the page that shows them. It changes nothing.
- **Case** (`/followup/case?material=…`): collects what belongs to one shortage: the stop, deliveries, supplier record, waiting mails, other approved suppliers, documents, customer orders, and the draft message.
- Backend `apps/backend/src/msa_backend/followup/`: `assistant_queries.py` (look-ups), `assistant_routes.py` (reading a question, loop of the case), `assistant_ai.py` (gateway). API: `docs/architecture/FOLLOWUP_API.md`.
- Website: `components/followup/assistant/`, `pages/CasePage.tsx`.

## 3. Methods and reasons
- **The model only fills a form.** For a question: which query, which name. For a case: which look-up next, which facts matter. Code finds every number and the page writes the sentence from a code and values, so a model cannot invent a figure.
- **Read only.** No query writes; a request to order or send is answered with the page where a person does it.
- **Names are resolved by code.** Several matches: the person chooses.
- **The case is a LangGraph loop** (`choose` → `look up` → …), at most six looks, each at most once. A choice that is not offered hands over to the fixed order.
- **Without a model** keywords read the question and the fixed order is used. The page says so.
- The draft is the text of the hand-over list, so both always say the same.

## 4. How to run and verify
`scripts/run_followup.sh 8780` with the ERP example; the website worktree with `VITE_FOLLOWUP=1`. Tests: `apps/backend/tests/test_followup_assistant.py` (needs the local database), website `src/pages/Assistant.test.tsx`.
A model is used only by the Copilot. Start it with `MSA_FOLLOWUP_AI=1 scripts/run_followup.sh 8780`, or use `MSA_FOLLOWUP_AI=1 scripts/run_local_site.sh` for the whole local site. To keep it off, omit the variable or set it to `0` when starting either script. The launcher takes only `OPENAI_API_KEY` and `OPENAI_PROJECT` from `~/.config/material-supply-assurance/secrets.env`; its saved kill switch stays `1`, and the process overrides it to `0`. The whole-site launcher still leaves SpecGuard's kill switch on. A case keeps the fixed order (`app.state.case_ai` is empty). Caps: US$0.005 per request, US$0.10 lifetime by default (`MSA_FOLLOWUP_AI_TOTAL_USD`). The persistent, git-ignored ledger is `data/processed/followup/ai-ledger.sqlite3`; do not delete or reset it.

## 5. Results
SYNTHETIC. Six backend tests (ten questions by rules; invalid answers, provider error, kill switch, endless model with a fake model) and three website tests pass. Browser: answers, refusal, two cases, phone width, no page errors. The ten questions were written by the developer: **not a score**.

CA-192: one more fake-model test proves an exhausted cap falls back to keywords without sending a request. Database-backed `tests/test_followup_assistant.py`: 9 passed, 0 failed, 0 skipped. `scripts/check_all.sh apps/backend`: 360 passed, 0 failed, 36 skipped (database opt-in); ruff and mypy passed. Default-off service returned `{"ai":false}`. The local opt-in service returned `{"ai":true}` and a case returned `chosen_by: RULES`. Four browser questions reached the AI; see the cost and refusal under §6. No cloud resource was activated.

## 6. Limitations and open items
- Keyword reading understands only common wording.
- Model: 56 of 60 questions right against 31 with keywords, US$0.07 per 1,000 questions (`docs/validation/ASSISTANT_TRIAL_CA191.md`). CA-192 local browser trial: four questions at `http://localhost:5181`, all routed to the intended query; "幫我改資料" was refused on screen. `GET /api/followup/assistant` returned `{"ai":true}`. Four calls cost US$0.000291 in the persistent ledger. This is a smoke test, not an independent score.
- Each question is read alone; only the material open on the page is known as "it".
- The case is not stored; opening it again collects it again.

## 7. Handover
Next: the Owner's local synthetic trial. The CA-191 trial found two faults that are repaired: the answer now holds for the day that is shown, and a name is found without its spaces. Do not add keywords because of single questions. A new fact needs a code in `assistant_queries.py`, a sentence `fu.finding.<CODE>` in both languages and a place in the test of the codes. Keep `assistant_ai.py` frozen until task 4 finishes.

## 8. Commits
See `git log` (CA-190, CA-191); CA-192 local opt-in code is `6527470` (frozen until task 4); website `a134b40` (local, unchanged here).
