# Context-efficient agent handover

## Status and scope

Completed on 2026-12-17 under the Owner's explicit approval to reduce mandatory reading cost. This changes documentation workflow only. Product scope, CONFIRMED decisions, authorization gates and CA-029 runtime caps are unchanged. Source: `AGENTS.md` §§1, 10.1 and 10.3.

**CA-049 transfer update (2026-12-19):** the Owner is moving subsequent development to Claude Code. `CLAUDE.md` already imports `AGENTS.md` and `HANDOFF.md`; no new entry file or product decision was needed. The handover now identifies verified commit `7bbd9de`, 897 passed / 18 optional DB skips / 0 failed, completed CA-029 and synthetic SPEC v2, current local artifacts, live gates and the first ready P9-WP1 replay-extension card. The development index and plan §7 were reconciled with that state.

## What was built

- `HANDOFF.md` now holds current verified state, the in-flight CA-029 observation, active gates, two complete next-step cards and operational pitfalls. Historical CA summaries and repeated repository rules were removed; their records remain in `CODING_AGENT_LOG.md` and stage documents.
- `AGENTS.md` now instructs agents to consult all three root registers by topic and decision ID, with full reading when a register is changed, a task spans capabilities or applicability is uncertain. It also defines section-based reading of the immutable agent log and a concise handover target.
- `CODING_AGENT_LOG.md` records this Owner-approved workflow adjustment and execution. `docs/development/README.md` indexes this document.

## Methods and design decisions

The handover remains a complete current-state brief, not a parallel decision register. Moving old task details into links avoids loading the same history twice. Topic-directed reading still searches all three authoritative registers and reads every applicable section and linked ADR; it does not let a summary override a CONFIRMED decision. The full log remains intact and newest-first. No file was moved, renamed or deleted.

## How to run and verify

```bash
wc -l -w -c HANDOFF.md AGENTS.md CODING_AGENT_LOG.md
git diff --check
git diff --stat
git status --short
```

Inspect `HANDOFF.md` for the verified commit/test count, completed CA-029 manifest path, C11 and paid-API gates, complete task cards and links. `CLAUDE.md` must still import the two mandatory files. Compare the archived pilot manifest before citing its final counts.

## Results and evidence

Before: `HANDOFF.md` was 155 lines, 2,495 whitespace-delimited words and 19,046 bytes. After: 54 lines, 846 words and 6,533 bytes (65.7% fewer bytes). Evidence class: repository documentation and local file measurements; no model-token count was measured. No implementation tests were needed for this documentation-only change; validation commands and diff review are recorded in CA-037.

CA-049 checked Git history/status, the current stage index and plan, mandatory Claude imports, handover size and Markdown diff. It changed documentation only. The latest implementation regression remains CA-048's 897 passed / 18 optional DB skips / 0 failed; CA-049 did not rerun implementation tests.

## Limitations and open items

Whitespace-delimited words and bytes are proxies for context use; actual tokens vary by model and language. `AGENTS.md` remains a mandatory full read. Agents must still find all applicable requirements, decisions and open questions before a material feature. A later handover may exceed the size target if a complete active task card genuinely requires it.

## Handover notes

Keep `HANDOFF.md` current and short. Add current state, gates and task cards there; write historical execution in `CODING_AGENT_LOG.md` and detailed methods in the relevant stage document. Do not copy an entire past record into the handover. Check the CA-029 manifest and final validation report for archived counts rather than treating the observation as active.

## Commits

- CA-037: this documentation workflow unit on `dev/foundation` (resolve with `git log -1 -- docs/development/17_CONTEXT_EFFICIENT_HANDOFF_P0.md`).
- CA-049: Claude Code transfer refresh on `dev/foundation`; see `CODING_AGENT_LOG.md`.
