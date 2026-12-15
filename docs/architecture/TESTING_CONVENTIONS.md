# Testing conventions

Applies to every Python component (ADR-018). Rules come from AGENTS.md §6 and §9.

## Running tests

- Each component has its own environment: `cd <component> && uv sync && uv run pytest`.
- `scripts/check_all.sh [component …]` runs the same checks as CI: import guard, ruff, ruff format, mypy strict, pytest.
- CI (`.github/workflows/ci.yml`) runs those checks for every component listed in its matrix. Add a new component to **both** the matrix and `scripts/check_all.sh`.

## Rules

1. **Offline.** Unit tests never use the network or a paid API. Provider boundaries are tested with mocks or local fixtures (e.g. `MockClient` in `packages/llm-gateway/tests/conftest.py`). CI sets `MSA_LLM_KILL_SWITCH=1` as an extra safeguard.
2. **Explicit time.** Use fixed, timezone-aware timestamps (`T0` / `NOW` in each `conftest.py`); inject clocks instead of reading the wall clock in the code under test.
3. **Explicit randomness.** Any stochastic code takes a seed or `numpy.random.Generator` argument; tests pass a fixed seed and assert reproducibility. Seed utilities are added with the first stochastic code (P2 synthetic generator / P5 Monte Carlo), not before.
4. **Label the evidence.** Test records carry provenance. Fixtures are `SYNTHETIC` (helper `synthetic()` in `packages/domain-contracts/tests/conftest.py`). Never present a synthetic-data result as real-world performance.
5. **Failure paths first-class.** Test missing data, malformed units, duplicates, idempotency, partial / split quantities and invalid state transitions, not only the happy path.
6. **No weakening.** Do not delete, skip, loosen or rewrite an existing test only to get a pass. Report skipped tests with their reason.
7. **Generated artefacts are checked.** If code generates committed files (e.g. JSON Schemas), a test fails when they are stale.
8. **No real or restricted data** in fixtures: no supplier PDFs, personal data or confidential records. Small hand-made fixtures only.

## Layout

```
<component>/
  pyproject.toml   uv.lock
  src/<package>/
  tests/
    conftest.py    # fixtures and helpers; imported in tests as `from conftest import ...`
    test_*.py
```

## Reporting

Report the exact command and the pass / fail / skipped counts (AGENTS.md §11). An evaluation report additionally states dataset type, sample size, split strategy, metric, baseline, limitations and run configuration (AGENTS.md §6).
