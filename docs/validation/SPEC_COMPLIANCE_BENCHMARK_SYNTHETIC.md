# Spec Compliance Synthetic Benchmark (documents → parser → rule engine)

> **Dataset type: SYNTHETIC.** Generated SPEC/COA documents with injected defects and generator ground truth (`docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`). This validates the deterministic pipeline and the detection of known defects. It is **not** a measure of real-world extraction accuracy, and it is reported separately from any Public Document Benchmark (A8). No LLM is involved.

## Run configuration

- Command: `msa-synthetic documents --preset standard --seed 20261215 --out data/synthetic/docs_standard` then `msa-spec benchmark --dataset data/synthetic/docs_standard --report docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md`
- Dataset: `docs_standard`, seed 20261215, generator 0.1.0
- Documents: COA/pdf 180, COA/xlsx 180, SPEC/pdf 8, SPEC/xlsx 7
- Split: none (rule-based pipeline, no training).
- `truth_spec`: approved requirements from the truth file (isolates COA parsing + rules).
- `parsed_spec`: requirements parsed from SPEC documents and approved through `RequirementWorkflow(four_eyes=False)` (ADR-021 demo profile); spec versions from truth. A SPEC with unresolved rows is incomplete and cannot support PASS (`verdict_outcome`).
- Metric definitions: *outcome match* = same `ComplianceOutcome`; *reason match* = same outcome and `ReasonCode`; *false PASS* = PASS where truth is not PASS (target 0).

## Parsing

- Document-level parse errors: 0
- Table rows with a mapped parameter label: 2587 / 2587 (100.0%)
- SPEC requirements parsed exactly (all compared fields equal): 86 / 87 (98.9%); missing 1, unexpected 0

## Mode `truth_spec`

- Checks: outcome match 2088/2088 (100.0%), reason match 2088/2088 (100.0%), **false PASS 0**, no check produced 0
- Document verdicts: match 360/360 (100.0%), **false PASS 0** (PASS capped to NEEDS_REVIEW because the SPEC parse was incomplete: 0)

| Defect type | Checks | Outcome match | Reason match | False PASS | Mismatch from unmapped label |
|---|---|---|---|---|---|
| (clean) | 1896 | 100.0% | 100.0% | 0 | 0 |
| ALT_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |
| BOUNDARY_VALUE | 12 | 100.0% | 100.0% | 0 | 0 |
| CATEGORICAL_MISMATCH | 12 | 100.0% | 100.0% | 0 | 0 |
| CENSORED_STRADDLE | 12 | 100.0% | 100.0% | 0 | 0 |
| CENSORED_WITHIN | 12 | 100.0% | 100.0% | 0 | 0 |
| DECIMAL_COMMA | 12 | 100.0% | 100.0% | 0 | 0 |
| EMPTY_RESULT | 12 | 100.0% | 100.0% | 0 | 0 |
| MISSING_PARAMETER | 12 | 100.0% | 100.0% | 0 | 0 |
| MISSING_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |
| MULTI_SAMPLE_ONE_FAIL | 12 | 100.0% | 100.0% | 0 | 0 |
| OUT_OF_SPEC_HIGH | 12 | 100.0% | 100.0% | 0 | 0 |
| OUT_OF_SPEC_LOW | 12 | 100.0% | 100.0% | 0 | 0 |
| SUPPLIER_JUDGEMENT_WRONG | 12 | 100.0% | 100.0% | 0 | 0 |
| TYPICAL_REPORTED | 12 | 100.0% | 100.0% | 0 | 0 |
| UNKNOWN_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |
| WRONG_DIMENSION_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |

Verdict confusion (expected → got): FAIL→FAIL 60, NEEDS_REVIEW→NEEDS_REVIEW 96, PASS→PASS 204

## Mode `parsed_spec`

- Checks: outcome match 2064/2088 (98.9%), reason match 2064/2088 (98.9%), **false PASS 0**, no check produced 24
- Document verdicts: match 346/360 (96.1%), **false PASS 0** (PASS capped to NEEDS_REVIEW because the SPEC parse was incomplete: 14)

| Defect type | Checks | Outcome match | Reason match | False PASS | Mismatch from unmapped label |
|---|---|---|---|---|---|
| (clean) | 1896 | 98.7% | 98.7% | 0 | 0 |
| ALT_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |
| BOUNDARY_VALUE | 12 | 100.0% | 100.0% | 0 | 0 |
| CATEGORICAL_MISMATCH | 12 | 100.0% | 100.0% | 0 | 0 |
| CENSORED_STRADDLE | 12 | 100.0% | 100.0% | 0 | 0 |
| CENSORED_WITHIN | 12 | 100.0% | 100.0% | 0 | 0 |
| DECIMAL_COMMA | 12 | 100.0% | 100.0% | 0 | 0 |
| EMPTY_RESULT | 12 | 100.0% | 100.0% | 0 | 0 |
| MISSING_PARAMETER | 12 | 100.0% | 100.0% | 0 | 0 |
| MISSING_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |
| MULTI_SAMPLE_ONE_FAIL | 12 | 100.0% | 100.0% | 0 | 0 |
| OUT_OF_SPEC_HIGH | 12 | 100.0% | 100.0% | 0 | 0 |
| OUT_OF_SPEC_LOW | 12 | 100.0% | 100.0% | 0 | 0 |
| SUPPLIER_JUDGEMENT_WRONG | 12 | 100.0% | 100.0% | 0 | 0 |
| TYPICAL_REPORTED | 12 | 100.0% | 100.0% | 0 | 0 |
| UNKNOWN_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |
| WRONG_DIMENSION_UNIT | 12 | 100.0% | 100.0% | 0 | 0 |

Verdict confusion (expected → got): FAIL→FAIL 60, NEEDS_REVIEW→NEEDS_REVIEW 96, PASS→NEEDS_REVIEW 14, PASS→PASS 190

## Limitations

- Synthetic documents follow one layout family; real supplier documents vary more (scans, merged cells, non-English labels are out of scope per ADR-005).
- Label variants are generator assumptions; label coverage on real documents is unknown.
- Spec versions come from truth in both modes; exceptions (deviations) are not exercised.
- A8 numeric gates remain provisional; synthetic results do not calibrate them.
