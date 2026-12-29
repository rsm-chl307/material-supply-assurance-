# Unit choice, two units and open worth on 66 known documents: protocol (CA-154)

Written on 2026-12-29 before any paid call ([ADR-067](../../DECISION_LOG.md)). Known documents: the result is **not** a new score of SPECGUARD.

- **Documents and run:** the same 66 documents and 616 items as [CA-153](SPEC_REGRESSION_RESULT_CA153.md); gpt-6-luna, effort low, one call per document, cap US$0.15 for everything, same scorer.
- **Baseline:** CA-153 after the repair of its rule (stored replies to prompt 3.0.0).
- **Free replay:** changes 2 and 3 need no new answers. The same stored replies under the new code give the second column. Only change 1 needs the paid run.

| Measure | Baseline | Replay with 2 and 3 | Passes if |
|---|---:|---:|---|
| Reference value called a guarantee (of 170) | 4 | 0 | **0** |
| Wrong value used without a person | 0 | 0 | 0 |
| Guarantee called a reference value (of 141) | 8 | 8 | at most 10 |
| Guarantee named right (of 141) | 126 | 126 | at least 121 |
| Right value shown (of 376) | 242 | 253 | **at least 265** |
| Value shown that is wrong or has no clear basis | 22 | 23 | at most 28 |
| Handled right (of 616) | 478 | 488 | at least 488 |

A value whose worth the program leaves open counts as "not declared", as it does for a model that says so. Values read through a unit choice are also counted alone: how many are right. If the run fails, nothing is asked again without a new approval; a fault found in the program may be repaired and replayed, and both figures are reported.
