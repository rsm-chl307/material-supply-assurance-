# 18: Offline LangGraph workflows (P8-WP3)

## 1. Status and scope

P8-WP3, CA-038: implemented an **offline, read-only** Supervisor and two specialists over existing contract records. The Owner authorized this work on 2026-12-17. It follows `PROJECT_SCOPE.md` §10.1, `DECISION_LOG.md` A5 / ADR-023 D4 and `docs/planning/DEVELOPMENT_PLAN.md` P8-WP3. Evidence class: **SYNTHETIC / Assumption-based** tests only.

## 2. What was built

- `modules/shortage_risk/src/shortage_risk/agents/workflow.py`: specialist summarizes a validated `ShortageForecast`, including primary and optimistic probabilities, evidence class and provisional band warning.
- `modules/action_recommendation/src/action_recommendation/agents/workflow.py`: specialist groups existing advisory `ActionRecommendation` records in stable priority/id order and refuses already decided records.
- `apps/backend/src/msa_backend/workflows.py`: typed request, deterministic task routing, cross-module Supervisor, checkpointed review interrupt/resume and safe in-process `WorkflowRunner` response. Direct risk/action tasks skip the Supervisor. The only language callback is injected by a trusted caller; no provider or HTTP route is installed.
- `apps/backend/tests/test_workflows.py`: mocked-language routing, checkpoint, review, fail-closed and disclosure tests.

## 3. Methods and design decisions

Both specialists receive serialized, contract-validated snapshots; neither runs a numerical engine, fetches a provider, writes a record or changes a recommendation status. Cross-module work requires recommendations that cite the supplied forecast, then runs risk and action before an injected language function. The language output is separate `commentary`; it cannot alter the validated numeric summaries or formal business state. The `WorkflowRunner` withholds commentary during pending review and after rejection. Review here is a publication gate for commentary, **not** formal procurement or QA approval. An injected `BaseCheckpointSaver` supports a future durable implementation; the default `InMemorySaver` only survives within one process.

The graphs live under `modules/<module>/agents` per ADR-023 D4, while the backend owns routing. Dependency locks include LangGraph 1.3.4. No SDK or paid LLM call is wired. API facts checked 2026-12-17 against [LangGraph graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [persistence](https://docs.langchain.com/oss/python/langgraph/persistence), and [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts).

## 4. How to run and verify

```bash
cd apps/backend && MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_workflows.py
scripts/check_all.sh
```

An internal caller creates `WorkflowRunner(narrator=mock_or_guarded_callable)`, invokes `start(WorkflowRequest(...), thread_id=...)` and, for an interrupted cross-module run, `resume(thread_id=..., accepted=True|False)`. Thread IDs must be unique per run. Cross-module work fails closed without an injected language function. Do not connect a live provider without the existing budget, kill-switch and authorization gates.

## 5. Results and evidence

The focused suite passed **7 tests, 0 failed, 0 skipped**. Full regression result is recorded in CA-038 in `CODING_AGENT_LOG.md` and the current `HANDOFF.md`. Tests use synthetic contract records and a mock language function; they establish routing, checkpoint/resume and response boundaries, not explanation accuracy or commercial usefulness.

## 6. Limitations and open items

- The default checkpoint is process-local. `agent_state` exists as a reserved PostgreSQL schema, but a durable saver, reviewed migration, retention policy and writer wiring are still needed before production use.
- No trusted identity, HTTP workflow endpoint, live LLM gateway, event/ETA/spec specialist, UI or production record loader is wired. These integrations require their own authorized units and existing gates.
- The injected language callback can produce inaccurate commentary. A future live integration needs evidence-grounding, output evaluation, quota enforcement and proper human review where required.

## 7. Handover notes

Use `WorkflowRunner`, not the raw graph, for any user-facing response: it hides pending/rejected commentary and rejects duplicate thread IDs. Pass only validated contract records and use a fresh thread ID. Keep checkpoint state separate from authoritative business tables. Do not treat an analysis review response as approval of a commercial recommendation. Preserve CA-029's independent bounded observation.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-038 for the verified `dev/foundation` commit.
