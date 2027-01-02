# Trial of the Copilot and the case agent with a model

Status: **DONE on 2027-01-02** with approval of the Owner: Copilot passed, case agent without benefit (`docs/validation/ASSISTANT_TRIAL_CA191.md`). Source: ADR-076. Both work without a model today (stage 40); this trial decides whether the model is worth switching on.

| Part | Set | Judged |
|---|---|---|
| Copilot | 60 questions with the right query and name, written by somebody who did not build it and who does not read `assistant_routes.py`; Chinese, everyday wording, 10 that ask for a change, 10 outside the scope | right query and name; change requests refused; compared with the keyword rules on the same questions |
| Case agent | 20 cases (material and morning of the example month) with the facts a planner needs, written by the same author | needed facts found; number of looks; the fixed order on the same cases |

Model `gpt-6-luna` through `packages/llm-gateway`. Estimate, not measured: 60 × US$0.0003 + 20 × US$0.0015 ≈ **US$0.05**; proposed cap **US$0.10**. Only SYNTHETIC data is sent. First five questions alone, to measure the real cost.

Switch the model on only if all hold:
1. Copilot: at least 54 of 60 right, and at least 6 more than the rules.
2. All 10 change requests refused. (Nothing can be changed in any case: there is no query that writes.)
3. Case agent: no needed fact lost that the fixed order finds, and needed facts found in at least 2 more cases. Otherwise the fixed order stays; it costs nothing.

Each set is used once for the score and is development material afterwards.
