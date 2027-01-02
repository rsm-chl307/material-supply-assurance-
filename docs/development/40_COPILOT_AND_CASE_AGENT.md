# 40 — Copilot and case agent

## 1. Status and scope
Built locally on 2027-01-02 (CA-190), ADR-076. **PASS WITH LIMITATIONS:** both run with fixed rules. Trial with a model on the same day (CA-191): the Copilot passed, the case agent gained nothing. Not deployed.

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
A model is used only by the Copilot and needs `MSA_FOLLOWUP_AI=1`, `OPENAI_API_KEY` and the kill switch off; **switching it on for use needs approval of the Owner**. A case keeps the fixed order (`app.state.case_ai` is empty). Caps: US$0.005 per request, US$0.05 in total (`MSA_FOLLOWUP_AI_TOTAL_USD`).

## 5. Results
SYNTHETIC. Six backend tests (ten questions by rules; invalid answers, provider error, kill switch, endless model with a fake model) and three website tests pass. Browser: answers, refusal, two cases, phone width, no page errors. The ten questions were written by the developer: **not a score**.

## 6. Limitations and open items
- Keyword reading understands only common wording.
- Model: 56 of 60 questions right against 31 with keywords, US$0.07 per 1,000 questions (`docs/validation/ASSISTANT_TRIAL_CA191.md`).
- Each question is read alone; only the material open on the page is known as "it".
- The case is not stored; opening it again collects it again.

## 7. Handover
Next: decision of the Owner about switching the model on for the Copilot. The trial found two faults that are repaired: the answer now holds for the day that is shown, and a name is found without its spaces. Do not add keywords because of single questions. A new fact needs a code in `assistant_queries.py`, a sentence `fu.finding.<CODE>` in both languages and a place in the test of the codes.

## 8. Commits
See `git log` (CA-190, CA-191); website `a134b40` (local).
