# SPEC v2 + linked COA benchmark (SYNTHETIC) — CA-051

Run 2026-12-19. Sections 1–5 below the generated block document the run configuration, metric definitions, baseline and limitations required by AGENTS.md §6. The generated block is the unedited output of `msa-spec benchmark-v2`.

> SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. Validates parsing and deterministic rules against known, injected defects; it is not real-world accuracy, not expert-reviewed and grants no buyer authority. Parser rules were developed against this fixture.

- Command: `msa-spec benchmark-v2 --dataset ../../data/synthetic/spec-v2-coa-2.0.0 --report ../../docs/validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md`
- Dataset: `spec-v2-coa-2.0.0` (enterprise_synthetic_spec_v2_coa_benchmark 2.0.0, seed 1); structure sha256 `c6ce521e7e2a029ea4b66a8b0af948f0a72aba09fbebfe0c824db69df6b6b060`
- Engine: `spec-v2-0.1.0`; COAs read 168/168 ({'pdf': 84, 'xlsx': 84}); read errors 0

## SPEC parsing

| Mode | Requirements exact | Field accuracy | Missing | Extra | Metadata correct |
|---|---|---|---|---|---|
| parsed_spec_pdf | 85/85 | 1.0 | 0 | 0 | 49/49 |
| parsed_spec_xlsx | 85/85 | 1.0 | 0 | 0 | 49/49 |

## Evaluation

| Mode | Row exact | Row outcome | Row false PASS | Verdict accuracy | Verdict false PASS | Missing-evidence false PASS |
|---|---|---|---|---|---|---|
| truth_spec | 1.0 | 1.0 | 0 | 1.0 | 0 | 0 (of 9 COAs) |
| parsed_spec_xlsx | 1.0 | 1.0 | 0 | 1.0 | 0 | 0 (of 9 COAs) |
| parsed_spec_pdf | 1.0 | 1.0 | 0 | 1.0 | 0 | 0 (of 9 COAs) |

## Verdict by injected defect (truth_spec)

| Defect | n | correct |
|---|---|---|
| ALT_UNIT | 7 | 7 |
| BOUNDARY_VALUE | 7 | 7 |
| CLEAN | 84 | 84 |
| DRAWING_REVISION_MISMATCH | 7 | 7 |
| INFORMATIONAL_AS_PASS | 5 | 5 |
| METHOD_MISSING | 7 | 7 |
| METHOD_REVISION_MISMATCH | 7 | 7 |
| MISSING_CRITICAL_EVIDENCE | 9 | 9 |
| MISSING_ROW | 7 | 7 |
| MISSING_UNIT | 7 | 7 |
| NONCONFORMING_ATTESTATION | 7 | 7 |
| OUT_OF_SPEC | 10 | 10 |
| PROFILE_CONFUSION | 4 | 4 |

## Verdict confusion (expected->got)

- truth_spec: {'FAIL->FAIL': 21, 'NEEDS_REVIEW->NEEDS_REVIEW': 88, 'PASS->PASS': 59}
- parsed_spec_xlsx: {'FAIL->FAIL': 21, 'NEEDS_REVIEW->NEEDS_REVIEW': 88, 'PASS->PASS': 59}
- parsed_spec_pdf: {'FAIL->FAIL': 21, 'NEEDS_REVIEW->NEEDS_REVIEW': 88, 'PASS->PASS': 59}

## Mismatches (0 listed, capped)

- none

---

## 1. Run configuration

| Item | Value |
|---|---|
| Dataset type | SYNTHETIC; `enterprise_synthetic_spec_v2_coa_benchmark` 2.0.0, status `DRAFT_SYNTHETIC_NOT_APPROVED` |
| Generation | `cd packages/synthetic-data && uv run msa-synthetic coa-v2 --seed 1 --out ../../data/synthetic/spec-v2-coa-2.0.0` (git-ignored output) |
| Evaluation | `cd modules/spec_compliance && uv run msa-spec benchmark-v2 --dataset ../../data/synthetic/spec-v2-coa-2.0.0 --report ../../docs/validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md` |
| Versions | generator `msa-synthetic-data` 0.2.0, profile catalogue 2.0.0 (sha256 `b52bd3ca…49a27`), structure 2.0.0 (sha256 `c6ce521e…b6b060`), spec manifest sha256 `6b6a0d57…e93e37`, engine `spec-v2-0.1.0`, domain contracts 0.5.0 |
| Sample | 7 SPEC profiles (each as PDF and XLSX), 82 control rows, 85 structured requirements; 168 COAs (24 per profile; 84 PDF, 84 XLSX); 84 clean, 84 with one injected defect each |
| Expected verdicts | PASS 59, NEEDS_REVIEW 88 (includes clean lots of the three profiles with a HOLD row), FAIL 21 |
| Split | None: this is a deterministic rule and parser check with injected defects, not a learned model. There is no training step. |
| LLM / network / cost | None. Kill switch irrelevant; no paid call. |

## 2. Metric definitions

- **Requirements exact**: parsed structured requirements whose 13 compared fields (kind, criticality, method, drawing need, drawing-relative, value kind, unit, limits, tolerances, allowed values) all equal the authored structure.
- **Row exact / row outcome**: per COA × structured requirement, the evaluator's outcome *and* reason (exact) or outcome only, against `truth/coa_expected.jsonl`.
- **Row false PASS**: evaluator PASS where the expected outcome is not PASS. **Verdict false PASS**: the same for the lot verdict.
- **Missing-evidence false PASS**: PASS verdicts among COAs whose injected defect is a blank evidence reference on a critical row. The acceptance criterion is 0.

## 3. Baseline

The v1 benchmark (`SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`) remains the historical baseline; it is reproduced unchanged by `tests/test_benchmark.py`. v1 had no method, drawing, evidence or applicability fields, so v2 defect types have no v1 comparison. The `truth_spec` mode is the internal baseline that isolates COA reading and rule evaluation from SPEC parsing.

## 4. How to read the perfect scores

All three modes score 1.0 with zero false PASS. This shows that, **on this fixture**, the readers recover every authored field and the evaluator applies the approved attestation rule (Owner decision 2A) consistently. It does not show generalisation:

- the interpreter rules were written against these 82 control rows; the 100% parse rate is a regression check, not extraction accuracy on unseen documents;
- the expected outcomes come from the generator's oracle, which encodes the same precedence order as the evaluator (by design: both implement decision 2A). The independent parts are the numeric checks, which go through the shared rule engine (unit conversion for ALT_UNIT, inclusive limits for BOUNDARY_VALUE), and the file readers;
- the documents are clean digital PDF/XLSX from one generator with one layout. Scans, other layouts, multi-page tables with split rows or supplier wording are untested.

## 5. Limitations

- SYNTHETIC limits only; no buyer-approved requirement exists. Numeric requirements are approved per run through `RequirementWorkflow(four_eyes=False)` (ADR-021 demo profile) and are not persisted.
- HOLD rows (visual atlas, approved model table, master sample) are always NEEDS_REVIEW: the controlled references do not exist. Attestation PASS still needs QA's final release.
- Drawing-relative deviations (`+/- t` against a drawing nominal) are reported by the COA as a deviation; the drawing nominal itself is not modelled.
- The v2 control-plan shapes are module-local (`spec_compliance/v2`, decision 1A) and not a shared contract.
