# 23: Offline work readiness and record audit

## 1. Status and scope

CA-044, Owner-requested read-only implementation audit on 2026-12-18. It checked the current branch, work plan, authority gates, stage records and relevant code after CA-040–043. No implementation code, paid API, deployment or pilot collector state was changed. The working tree was clean at the start.

## 2. What was built

This audit corrected stale current-state text in the root README, development index, handover and agent-log next-task section. The tables below identify concrete follow-up units. They are a readiness assessment, not evidence that the listed work has been implemented.

| Order | Work | Source and current inputs | Can proceed now | Acceptance boundary |
|---|---|---|---|---|
| 1 | Extend the P9-WP1 offline replay | Plan P9-WP1; CA-041 artifact; synthetic generator, existing ETA/shortage/compliance/recommendation public interfaces | **Yes, within the Owner's 2026-12-18 offline P9-WP1 authorization** | Versioned, linked entity IDs; precomputed PA/AU P50/P80/P90, risk, compliance and advisory views; source hash verification; LLM-off replay and tamper-failure tests. No commercial performance claim. |
| 2 | Integrate P9-WP2 local invite admission with mock gateway | Plan P9-WP2; CA-040 `DemoAccess`, existing SQLite gateway ledger and kill switch | **Yes, offline/mock within the Owner's P9-WP2 authorization** | Trusted invite ID reaches gateway cost preflight; attempt and micro-USD caps independently reject; replay remains available with live disabled. No public live endpoint. |
| 3 | Harden P8-WP3 local checkpoint ownership and retention behavior | Plan P8-WP3; CA-043 `agent_state` saver and existing Principal type | **Yes, offline/local within the Owner's P8-WP3 authorization** | Distinct principals cannot resume one another's thread; bounded cleanup never deletes active/pending threads; cross-runner recovery and role tests. A production identity binder remains separate. |
| 4 | P4-WP3 synthetic evidence/citation evaluation | Plan P4-WP3; existing parser, rule engine and synthetic SPEC/COA truth | **Technically ready as a separate planned unit** | Clause and document references evaluated against independent synthetic truth; false citation and missing evidence reported. Any real/public document use retains source and licence gates. |
| 5 | P9-WP5 offline monitoring/evaluation gates | Plan P9-WP5; current audit, freshness and evaluation outputs | **Technically ready as a separate planned unit** | Offline run metadata, cost/freshness status and CI evidence checks; no live drift or cloud monitoring claim. |

## 3. Methods and design decisions

Readiness means the implementation can be scoped to existing local code, synthetic fixtures and approved schemas without unfinished cross-component contracts or a gated external action. Work 1–3 continue capabilities already authorized by the Owner on 2026-12-18; work 4–5 are planned but need a separate, bounded task selection before implementation under the plan's one-WP-at-a-time rule. CA-029 remains an independent, time-bounded observation. The first replay extension touches backend files, while CA-029 writes only under the collector's ignored public-data workspace; no interaction is expected if no shared contract changes are introduced.

The following cannot start as implementation under current gates:

| Work | Exact blocker |
|---|---|
| CA-029 final evidence report | Wait for the 2026-12-19T03:33:51Z deadline or an earlier documented stop; current manifest is live and must be rechecked. Read-only preparation is possible. |
| P7-WP3 scoped event recalculation and live P7 source extraction | Plan P7 explicitly requires the C11 source/use decision; synthetic P7-WP1/2 authorization did not extend to WP3. |
| P3-WP4 / V9 and live P4-WP2 / V8 | Separate paid API authorization and, for V8/V9, preceding validation gates. |
| P9-WP3/4 infrastructure tests and deployment | Separate cloud/account/billing authorization. |
| Production identity, public MCP or unrestricted live controls | Trusted identity and abuse controls are not wired; public MCP is excluded in the initial release. |

## 4. How to run and verify

```bash
git status --short --branch
rg -n 'P9-WP1|P9-WP2|P8-WP3|P8-WP4|P4-WP3|P9-WP5|P7-WP3' docs/planning/DEVELOPMENT_PLAN.md
git diff --check
```

For changing CA-029 counts, read only `data/public/twport_pilot/manifest.json`; never treat a documentation snapshot as the live counter. The last full offline regression was CA-043: 895 passed, 18 optional DB skips, 0 failed. This documentation audit does not rerun code tests.

## 5. Results and evidence

Evidence class: repository source, tests and current-state documents; no new predictive evaluation. Existing SYNTHETIC evidence for proposed replay panels is in the [ETA](../validation/ETA_BASELINE_EVALUATION_SYNTHETIC.md), [shortage](../validation/SHORTAGE_RISK_EVALUATION_SYNTHETIC.md) and [specification](../validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md) reports. At audit time the ignored pilot manifest reported 9 attempts, 3 completed rounds and no stop reason. This is an interim observation, not a final report. The identified stale records were the root README's initial skeleton claim, `HANDOFF.md`'s backend migration 0005, dynamic pilot counts in the development index and past-next-task wording in the log.

## 6. Limitations and open items

The work ranking may change if CA-029 ends or the Owner selects another planned unit. Ready status does not grant a paid call, new data source, deployment or a change to a confirmed decision. The P9-WP1 replay extension must remain SYNTHETIC and use coherent IDs; it may need a main-agent contract review if a shared contract change is found during implementation.

## 7. Handover notes

The next safe offline unit is the P9-WP1 replay extension. Its complete brief is in `HANDOFF.md` §5. Keep CA-029's request cap and deadline independent. Recheck `OPEN_QUESTIONS.md` C11 and V7–V10 before any external integration. Preserve the established one-WP-at-a-time limit unless the Owner approves a specific parallel split under `AGENTS.md` §8.1.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-044 for the documentation commit.
