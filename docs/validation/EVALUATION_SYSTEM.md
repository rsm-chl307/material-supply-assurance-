# How SpecGuard is evaluated

Overview of the evaluation system. Figures are examples with their source; the linked reports are authoritative.

## 1. Principle

Two errors do not weigh the same. A **false PASS** releases material that does not conform. An item given to a person costs time. So every report states false PASS and decisions on a wrong value first, coverage second.

**Development and measurement are separate.** Known documents are for development. A measurement uses documents the version has not seen, with code, prompt and pass rule fixed before, and is run once. Afterwards these documents are development material.

## 2. Five layers

| Layer | Question | How | Latest result |
|---|---|---|---|
| 1. Automated tests | Is the code broken? | pytest, ruff, mypy; CI on push | `spec_compliance` 970 passed, 2 skipped; backend 255 passed, 15 skipped (CA-117) |
| 2. Regression | Did a change make known cases worse? | `score_spec_dev.py`, item by item against the last version | 56,146 checks, 0 worse (CA-117) |
| 3. Synthetic blind test | Does it hold on new layouts? | layouts by a separate agent, once | AI: 400 of 472, 0 false PASS ([CA-083](SPEC_LLM_BLIND_CA083.md)) |
| 4. Public documents | Does it hold on real supplier documents? | 24 documents, labels checked, locked by hash, once | rules: 2 of 102 decided, both right ([CA-115](SPEC_PUBLIC_DOCUMENTS_BLIND_CA115.md)); AI: 5 of 89, **goal missed** ([CA-116](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA116.md)) |
| 5. Fault injection | What if the AI is wrong? | stored replies broken in eight ways | 3,876 wrong answers, none used without a person ([CA-117](SPEC_ROLE_CHOICE_AND_FAULTS_CA117.md)) |

Failed holdouts are kept: CA-070 (15 false PASS) and CA-074 (9) led to the rule that unexplained text goes to a person (ADR-039).

## 3. Measures

| Measure | Meaning |
|---|---|
| false PASS / false FAIL | decision differs from the answer key |
| wrong basis | decided on a value the document does not state for the item, also if the outcome is right |
| decided of decidable | how much work the system takes over |
| right value shown | AI version: share of the items sent and stated for which the person sees the right value |
| if accepted unread | worst case: every suggestion is accepted without reading |

## 4. Safeguards against fooling ourselves

- Labels and documents are locked by SHA-256; the scorer refuses changed files and a second scoring.
- The pass rule is written down before the run.
- Synthetic and public results are never mixed.
- The scorer is tested on known documents against an independent program first.
- Paid replies are stored, so later checks are free and repeatable.

## 5. What it does not show yet

- Each blind test ran once; the variation between runs is not measured.
- Labels are made and checked by AI, not by a specification expert.
- 24 public documents are few, and all are now known.
- No trial with real users, no measured time saving.
