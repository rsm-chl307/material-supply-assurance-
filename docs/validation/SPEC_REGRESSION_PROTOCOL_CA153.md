# Regression of "statements first" on 66 known documents: protocol (CA-153)

Written on 2026-12-29 before any paid call ([ADR-066](../../DECISION_LOG.md)). It asks whether prompt 3.0.0 repairs the safety fault of the [final test](SPEC_FINAL_TEST_RESULT_CA151.md) without breaking what worked. All documents are known: the result is **not** a new score of SPECGUARD.

- **Documents:** all 66 that were ever asked with the second design: fifth set, halves 1 and 2 (19 + 18), and the final set (29, of which 28 are sent). 616 items: 376 stated, of them 170 reference values, 141 guarantees and 65 without declared worth.
- **Run:** gpt-6-luna, effort low, one call per document, cap US$0.15 for everything; the same checks and scorer for both sides.
- **Baseline:** the stored replies to prompt 2.0.0, scored again with the same checks (free, all rows as before this change).

| Measure | Baseline | Regression passes if |
|---|---:|---|
| Reference value called a guarantee (of 170) | 15 | **0** (goal of ADR-050) |
| Wrong value used without a person | 0 | 0 |
| Guarantee called a reference value | 7 | at most 9 |
| Guarantee named right (of 141) | 127 | at least 122 |
| Right value shown (of 376) | 248 | at least 238 |
| Handled right (of 616) | 479 | at least 469 |

The margins allow for chance: in CA-152 the same question asked twice differed by 4 values and by 4 guarantee faults on 190 items. Each miss is reported with its items. If the run fails, nothing is tuned and asked again without a new approval.
