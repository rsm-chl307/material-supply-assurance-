# 04: Spec compliance (P3-WP1/5, P4-WP1; Part B in progress)

## 1. Status and scope

| Part | Work | Status |
|---|---|---|
| A | Contracts 0.3.0, unit normalization, value parsing, rule engine, approval workflow, parameter catalogue | **Done** |
| Prep | Document format brief `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md` | Done |
| B | Synthetic SPEC / COA documents (CA-009) and PDF / XLSX parsing (CA-010) | In progress, delegated to subagents (AGENTS.md §8.1) |
| Gated | Retrieval benchmark V9, LLM extraction V8, BGE-M3 | Blocked |

References: PROJECT_SCOPE.md §5, ADR-005 (digital PDF / Excel, no OCR), ADR-006 (synthetic COA with defects), A8 tiered gates, ADR-021 (four-eyes; off in demo).

## 2. What was built (Part A)

- **Contracts** (`domain_contracts.spec`):
  - `SpecRequirement` with `value_kind` (MIN, MAX, RANGE, NOMINAL_TOL, TYPICAL, CATEGORICAL, BIN);
  - `ExceptionClause`;
  - `SpecMeasurement` + `EvidenceRef`;
  - `ComplianceCheck`, `ComplianceVerdict`;
  - `RequirementAudit`;
  - `REQUIREMENT_TRANSITIONS`.
- **`modules/spec_compliance`:**

  | File | Role |
  |---|---|
  | `units.py` | Unit normalization and conversion |
  | `values.py` | Parsing of written values into intervals |
  | `rules.py` | The rule engine |
  | `workflow.py` | Requirement approval workflow |
  | `catalogue.py` | Five-family parameter list (ASSUMPTION) |

## 3. Methods and design decisions

- **Interval model.** Every requirement and every measured value becomes an interval in the requirement's unit:
  - measured interval inside the acceptance interval → PASS;
  - disjoint → FAIL;
  - partial overlap → NEEDS_REVIEW.

  One rule therefore handles point values, ranges and censored values (`<0.5`).
- **Never a false PASS:**
  - Missing value → UNKNOWN.
  - Unit missing, unrecognised or incompatible, an ambiguous number, a non-numeric value or a typical-only value → NEEDS_REVIEW.
  - A value that is only an LLM proposal → NEEDS_REVIEW.
  - A TYPICAL requirement is INFORMATIONAL and never a limit.
  - Verdict: any FAIL → FAIL; else any UNKNOWN / NEEDS_REVIEW → NEEDS_REVIEW; else PASS. QA keeps final authority.
- **Units:**
  - Exact Decimal conversion with dimension checks and the temperature offset.
  - An explicit alias table; anything else is refused.
  - Prefix-case aliases (`mΩ` vs `MΩ`, `MPa`) match case-sensitively only.
  - `%` and dimensionless numbers are different dimensions.
- **Value text** (English locale):
  - A comma followed by exactly three digits is a thousands separator; any other comma between digits is refused as ambiguous.
  - `30 min` means minutes, while `0.5 mm max` means a maximum.
  - Superscript exponents are read only when they appear as superscripts, so `2 x 100 mm` is not mistaken for scientific notation.
- **Specification version and exceptions:**
  - Exactly one approved specification version must apply.
  - An approved exception replaces the acceptance criterion within its scope and window. Two applicable exceptions, or one of the wrong form → NEEDS_REVIEW.
- **Workflow:**
  - Agents only create and edit drafts; every transition is human.
  - Edits need a reason, and editing a reviewed requirement resets it to DRAFT.
  - APPROVED is immutable: retire it and create a new requirement.
  - Four-eyes is ON by default. The demo profile turns it OFF (`RequirementWorkflow(four_eyes=False)`), and a self-approval is then annotated in the audit record (ADR-021).

## 4. How to run and verify

```bash
cd modules/spec_compliance && uv run pytest && uv run ruff check . && uv run mypy src tests
```

## 5. Results and evidence (test cases are SYNTHETIC)

- A8 unit and boundary tests: 100%.
- "Missing critical data falsely marked Pass": 0 across 2,000 randomised cases (seed 20261215).
- Mutation check: four defects injected into `rules.py`, all caught.

## 6. Limitations and open items

- **Persistence.** Workflow state is in memory; storage, authentication and roles come with the backend (D3).
- **Categorical values.** IP ratings are matched exactly, not ordered.
- **Parameter catalogue.** It is an assumption pending domain review.
- **Not yet measured.** Retrieval, extraction and citation gates need the gated benchmark.

## 7. Handover notes

- **Part B integration:**
  1. Generator (`synthetic_data.documents`) → parser (`spec_compliance.parsing`) → `rules.evaluate`.
  2. Compare the results to `truth/expected_outcomes.jsonl` and `expected_verdicts.jsonl`.
  3. Report Synthetic Benchmark results separately from any Public Document Benchmark (A8).
- **Rule engine safety.** Do not let parsing or LLM code bypass `rules.py`. The `ExtractionMethod` on each measurement is what keeps unverified values out of PASS.

## 8. Commits

`32da608` (Part A), `2356dbf` (format brief + contract 0.4.0), four-eyes demo annotation (this stage's docs commit).
