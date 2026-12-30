# Files the Owner reviews

Standard and rules: `AGENTS.md` §8.2. At most 10 files. Read only the named parts; an AI reviews the rest.

Status: `NOT REVIEWED`, `REVIEWED` (only the Owner sets it, with commit and date) or `CHANGED` (business behaviour changed since the review).

| # | File | Read | Question for the Owner | Status | Reviewed at |
|---|---|---|---|---|---|
| | **Specification compliance** (`modules/spec_compliance/src/spec_compliance/`) | | | | |
| 1 | `rules.py` | `compare`, `_judge_set`, `check_requirement` | When is a value PASS, FAIL or for a person? A promised range that only partly fits goes to a person. | NOT REVIEWED | – |
| 2 | `assessment/bridge.py` | `_payloads`, `assess`, `overall` | Which values may never be decided automatically? How does the document get its overall result? | NOT REVIEWED | – |
| 3 | `assessment/review.py` | `fold`, `allowed_actions`, `may_be_judged` | What may a person change or overrule, and what is closed after the sign-off? | NOT REVIEWED | – |
| | **Shortage risk** (`modules/shortage_risk/src/shortage_risk/`) | | | | |
| 4 | `positions.py` | `build_positions` | Are stock, transit, quality hold and open orders counted as in practice? | NOT REVIEWED | – |
| 5 | `demand.py` | `build_demand` | Is it right that confirmed demand replaces the forecast of the same day? | NOT REVIEWED | – |
| 6 | `simulation.py` | `ILLUSTRATIVE_BANDS`, `simulate` | Are the risk levels (20 / 40 / 70 %) right? Demand of today and overdue demand is left out: is that right? | NOT REVIEWED | – |
| | **Arrival prediction** (`modules/eta_prediction/src/eta_prediction/`) | | | | |
| 7 | `montecarlo.py` | `_predict_item` | Are the six stages added up as they happen? Is "arrived" kept apart from "available to use"? | NOT REVIEWED | – |
| | **Recommended actions** (`modules/action_recommendation/src/action_recommendation/`) | | | | |
| 8 | `rules.py` | `R_*` rules, `RuleConfig` | When should we follow up, expedite or look for another source? The thresholds are placeholders. | NOT REVIEWED | – |
| | **Spending** (`packages/llm-gateway/src/llm_gateway/`) | | | | |
| 9 | `gateway.py` | `kill_switch_active`, `call` | Does every paid call stop at the limit and at the off switch? | NOT REVIEWED | – |

Changes since a review: `git diff <reviewed commit> -- <file>`. For reading offline, ask an agent for a fresh package in `tmp/`; copies are not kept in Git.
