# Stage 29: AI-assisted SPEC version (MVP step 5)

## 1. Status and scope

- **Status:** backend, OpenAI adapter and pilot tool built and tested offline (CA-079, 2026-12-23). The first real run (CA-080) did not meet the stop rule; after two changes of the checks the **blind test (CA-083, 90 new documents, US$0.10) met it**: right value shown for 85 % of the answerable items, 0 false PASS. The website page is still the preview of stage 28.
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

Routes below `/api/spec`: `GET /ai`, `POST /ai/unlock`, `POST /ai/lock`, `GET` and `POST /cases/{id}/ai`, `POST /cases/{id}/ai/accept`.

## 3. Methods and decisions

- **A suggestion changes nothing by itself.** A person accepts it; it then becomes a normal correction by that person, and the rule engine decides. The history records that the value came from an AI suggestion, with model, prompt version and reply hash. This is the careful choice while the open Owner decision (automatic use of checked values) stands.
- **Two levels of checks (CA-081, Owner approval of 2026-12-23).** Refused: text or number not as written, wrong unit, cut or typical value, a limit offered as a result, another product or lot, implausible value. Warned: name not certain, second value nearby, words such as "example", negation, possible test condition (`WARNINGS` in `llm_fallback/checks.py`). A warned value is only in `FallbackResult.suggestions`; the rule engine never receives it directly. To accept it, the person must send the warning codes back (`confirmed_warnings`, else 409); the history keeps them.
- **Off by default.** It needs the switch, a password, an API key and an open kill switch.
- **Password as in the Copilot** (scrypt, five attempts, then 15 minutes). Because a visitor can always get a new cookie, 30 wrong attempts by all visitors together also stop unlocking.
- **Three spending limits** (defaults, open to change): US$0.03 per visitor and day, US$0.10 per day, US$0.50 in total. The worst case is reserved before each call.
- **One document is paid once.** The reply is kept with the document and deleted with it.
- **Unknown outcomes keep the full reservation.** A timeout or a 5xx error may have been billed.
- **Provider error texts are never passed on,** because they can quote part of the key.

## 4. Run and verify

```bash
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

- Next: connect the page (unlock, maximum cost, run, suggestion with quote and warnings, accept), first with `tests/fake_openai.py`. The rule stays: 0 false PASS, 0 wrong basis, right value shown for at least 50 %. `pilot --stored` scores the known replies in seconds.
- Then connect the page `/specguard/ai` to the routes. On 2026-12-23 another agent was changing the website files in `feat/specguard`; check `git status` there first.
- Change `PROMPT_VERSION` with every prompt change; stored replies depend on it.

## 8. Commits

CA-079 to CA-083: see `git log`.
