# modules/spec_compliance (`msa-spec-compliance`)

Spec Compliance: PROJECT_SCOPE.md §5, P3-WP1 / P3-WP5 / P4-WP1 of `docs/planning/DEVELOPMENT_PLAN.md`. This module is deterministic. It makes **no LLM calls**, and no numeric pass/fail decision is made anywhere else.

| Part | What it does |
|---|---|
| `units.py` | Exact Decimal unit conversion with dimension checks and the temperature offset. Free text is mapped to a unit through an explicit alias table. **Unrecognised or case-ambiguous spellings are refused** (`mpa`, `MOHM`), never guessed. `%` and plain numbers are different dimensions, so `0.915` never silently becomes `91.5 %`. |
| `values.py` | Parses written values into intervals: `3.2 ± 0.2 mm`, `3.2 +0.2/-0.1`, `≥ 91.5 %`, `0.5 mm max`, `<0.5 ppm`, `1.5 ~ 2.0`, `-40 ~ +85 °C`, `1.2×10¹⁵ Ω·cm`, `1,000 h`. Typical values (`typ.`, `approx.`, `nominal`) are **never an interval**. A decimal comma (`3,2`) is refused as ambiguous. `30 min` means minutes, while `0.5 mm min` means a minimum. |
| `rules.py` | The rule engine. Each requirement and each measurement becomes an interval; see the outcome rules below. |
| `workflow.py` | Requirement approval workflow, described below. |
| `catalogue.py` | Canonical parameters and units for the five material families. These are **ASSUMPTIONS** taken from the scope's example fields: no limits, pending domain review. |

**Rule engine outcomes** (`rules.py`):
- Comparison:
  - measured interval entirely inside the acceptance interval → PASS;
  - disjoint → FAIL;
  - partial overlap (e.g. `<0.5` against a maximum of 0.3) → NEEDS_REVIEW.
- Missing value → UNKNOWN.
- Unit missing, unrecognised or incompatible, or a value that is ambiguous, non-numeric or only typical → NEEDS_REVIEW.
- A value that was only an LLM proposal → NEEDS_REVIEW.
- TYPICAL requirements → INFORMATIONAL, never judged.
- Exceptions: an approved exception replaces the acceptance criterion within its scope and validity window. Two exceptions at once, or an exception of the wrong form → NEEDS_REVIEW.
- Specification version: exactly one approved version must apply; zero or several is an error.
- Verdict:
  - any FAIL → FAIL;
  - otherwise any UNKNOWN or NEEDS_REVIEW → NEEDS_REVIEW;
  - otherwise PASS.
  
  QA keeps final authority.

**Requirement workflow** (`workflow.py`), DRAFT → REVIEWED → APPROVED → RETIRED:
- Agents may only create and edit drafts. Every status change is a human action.
- Human edits require a reason. Editing a reviewed requirement sends it back to DRAFT.
- Approved requirements are immutable: to change one, retire it and create a new one.
- Four-eyes approval is on by default: the approver cannot be the creator or an editor.
- Every action is recorded in an append-only `RequirementAudit`.

Contracts live in `packages/domain-contracts` (`domain_contracts.spec`, schema 0.3.0).

## A8 gates covered here (SYNTHETIC test cases)

| Gate | Result |
|---|---|
| Unit and boundary tests = 100% | 170 / 170 pass: inclusive/exclusive bounds, tolerance edges, unit-converted edges, temperature offset, censored values |
| Missing critical data falsely marked Pass = 0 | 0 in 2,000 randomised cases (seed 20261215) plus targeted tests |
| Mutation check | 4 injected defects (exclusive bound, trusting LLM values, missing value, skipped unit conversion), all caught |

Retrieval, extraction and citation gates need the gated benchmark (P3-WP4 / P4-WP2–4).

## Commands

```bash
cd modules/spec_compliance
uv sync
uv run pytest && uv run ruff check . && uv run mypy src tests
```

## Boundaries and limitations

- **Persistence:** the workflow is deterministic logic with in-memory state. Storage, authentication and roles belong to the backend (D3, not authorized yet).
- **Not done here:** document parsing (P3-WP2, next), retrieval and embeddings (gated: V9 / BGE-M3), and LLM extraction (gated: V8).
- **Locale assumption:** English-convention numbers (see `values.py`).
- **Categorical values:** compared case- and width-insensitively. IP ratings are matched exactly, not ordered (IP68 does not automatically satisfy IP67).
