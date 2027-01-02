# 37 — Agent context efficiency (CA-186)

## 1. Status and scope

Process guidance added after the Owner's 2027-01-01 request to investigate rapid agent token use. It changes how agents read, verify and report work; it changes no product behavior, quality gate, approval or test requirement. No token-usage meter was available for this session, so no total or percentage saving is claimed.

## 2. What was built

`AGENTS.md` §8.3 is the standing rule. `HANDOFF.md` points the next agent to it, and `CODING_AGENT_LOG.md` records the request and evidence. The local ignored `tmp/LEARNING_NOTES.md` explains conversation tokens versus test runtime for the Owner.

## 3. Methods and reasons

The CA-184 work showed four avoidable sources of context use:

1. Large file and diff outputs were read when headings, bounded sections or named hunks would answer the question.
2. A full website suite ran while a small final edit was still pending, requiring another full run. Focused red/green tests followed by one frozen-code regression would retain the same coverage.
3. CI status and long-running tests were polled repeatedly. A concise status every 30–60 seconds is enough to keep the Owner informed without repeating job logs.
4. Detailed evidence was repeated across chat, the coding log, stage document and handover. One detailed stage record with short links elsewhere preserves the audit trail.

Running a test consumes time and compute; the conversation pays tokens mainly for the commands, outputs and discussion. Bounded output must never hide a failure or a skipped check. A browser batch should keep one baseline, exercise all required cases, and restore its isolated data in `finally`.

## 4. How to run and verify

For the next approved task: inspect by ID/section, write focused failing tests, fix and run them, freeze code, then run all affected checks once. Review `git diff --stat`, `git diff --check` and relevant hunks. Use concise test summaries and CI status; open full failure details only when needed. Compare any available token meter across similar tasks, recording scope and model alongside counts.

For this documentation-only task, verify the new section and index links with `rg`, inspect `git diff --check`, and check Git status. No implementation tests are required because no implementation changed.

## 5. Results and evidence

Evidence class: local development-process observation, not a measured token benchmark. CA-184's final browser and test results are in [stage 36 §10.1](36_ERP_PIPELINE_AND_MEETING.md#101-website-integration-and-review-fixes-adr-075-ca-182). The token meter was unavailable. This stage provides a repeatable method for later measurement rather than a claimed saving.

## 6. Limitations and open items

These rules may reduce conversational output but their numeric effect is unmeasured. The following options would reduce evidence or change existing project obligations and were **not adopted**:

| Owner decision if considered later | Cost of the shortcut |
|---|---|
| Replace full affected-component regression with focused tests only | More regressions could escape. |
| Drop real-browser acceptance for UI changes | Integration and visual failures could escape. |
| Remove required log, stage or handover updates | Future work loses traceability and transferability. |

The recommended path keeps all three obligations and makes their records shorter through links.

## 7. Handover

Apply `AGENTS.md` §8.3 at the beginning of each task. Use the available usage meter if one appears; otherwise state that numeric usage is unknown. Ask the Owner before adopting any option that removes a required check or record.

## 8. Commits

CA-186: this repository's documentation commit. No website change.
