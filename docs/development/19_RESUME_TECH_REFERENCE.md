# 19: Resume technology reference (documentation task)

## 1. Status and scope

CA-039, Owner-requested documentation task. The deliverable is the Traditional Chinese, git-ignored `tmp/RESUME_TECH_REFERENCE.md`. It maps technologies to implemented locations, functions, evidence and resume wording. It does not implement a planned work package or change a product decision.

## 2. What was built

- A technology map covering the current Python components, backend, database, retrieval, document parsing, ETA and shortage analysis, logistics collector, offline LangGraph workflows, LLM guard and CI.
- Resume sentence examples, metric-use notes and a list of planned capabilities that should not be claimed as delivered.
- The private reference file is intentionally not committed, per ADR-023 D6. This stage document records its purpose and location for handover.

## 3. Methods and design decisions

The map was checked against component manifests and source paths, current `HANDOFF.md`, stage documents and validation reports. The evidence class accompanies every benchmark claim. Current implementation is separated from planned integration, and suggested resume sentences require the Owner to select only their actual personal contribution. No benchmark was rerun for this documentation task.

## 4. How to run and verify

```bash
test -s tmp/RESUME_TECH_REFERENCE.md
git diff --check
```

Review the local file against `docs/development/README.md`, the linked validation reports and the current `HANDOFF.md`. The local file is ignored by Git.

## 5. Results and evidence

This is a document review, not a new evaluation. Referenced synthetic metrics come from `docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`, `ETA_BASELINE_EVALUATION_SYNTHETIC.md`, `SHORTAGE_RISK_EVALUATION_SYNTHETIC.md` and `RETRIEVAL_BASELINE_SYNTHETIC.md`. The latest recorded full regression remains CA-038: 890 passed, 17 optional local database skips, 0 failed.

## 6. Limitations and open items

- The reference file exists only in the Owner's local workspace. Recreate or explicitly request a committed copy if the workspace changes.
- Resume wording is a template. It cannot establish who personally authored or led each repository component.
- Live provider integration, UI, deployment and real operational predictive accuracy remain unverified or incomplete.

## 7. Handover notes

Use the linked source and validation documents to refresh metrics before using the material externally. Do not treat the root `README.md`'s old initial-state table as the current implementation status; use `HANDOFF.md` and this index.

**Update 2026-12-24 (CA-098).** `tmp/RESUME_CAPABILITY_INVENTORY.md` (Traditional Chinese, git-ignored) replaces the older reference. It covers this project and the planning website, separates live from offline work, and groups the capabilities by job type. Retrieval is not part of the live SPEC flow (the model receives the whole document), so the file does not describe that flow as RAG. Figures were copied from existing reports; nothing was rerun.

**Update 2026-12-25 (CA-113).** The same file now starts with a skills overview (Chinese and English) with the evidence and status of each skill. It adds the work after CA-098 (library search, material settings, accounts, real backsheet sheets) and the procurement decision project, whose LLM, RAG and user interface parts have not started. Skills that come only from the Owner's CV are marked as not checked. Figures were copied from existing reports; nothing was rerun.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-039 for the documentation commit on `dev/foundation`. `tmp/RESUME_TECH_REFERENCE.md` is not committed.
