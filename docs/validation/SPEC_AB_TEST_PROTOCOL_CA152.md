# Small A/B test of ways to improve the AI reading: protocol (CA-152, 2026-12-29)

**State: done, [result](SPEC_AB_TEST_RESULT_CA152.md).**

Decision: ADR-065. Written and committed before any paid call. Script: `scripts/spec_ab_test.py`. Nothing in `modules/` changes; the frozen program and the public site stay as they are.

**What it can show:** which method is worth building, on documents that are already known. **It gives no new score of SPECGUARD**; the figure to quote stays the [final test](SPEC_FINAL_TEST_RESULT_CA151.md).

## Arms

All use gpt-6-luna, the same documents, and the unchanged checks and scorer.

| Arm | Method | Change against the program |
|---|---|---|
| A1, A2 | today's question, asked twice again | none; the difference between them is the random part |
| B | statements first | the model first lists sentences that say what the values are worth, then answers |
| B+rule | same replies as B | the program carries an "information only" statement over to the values it covers, only if the quotation stands in the document |
| C | effort `medium` | instead of `low` |
| D, D+rule | B and C together | |
| E | second look | a second question about the A1 answers that were held back or called a guarantee |
| Agreement | A1 against A2, free | does a changed answer point at a wrong one? |
| Units | free, on stored replies | can a standard unit parser (Pint) read the units that were refused? |

## Documents (20 of 66 known ones, 190 items)

| Reason | Documents |
|---|---|
| Reference values were called a guarantee (all such documents of the second design) | CE-2, CU-1, CU-2, CU-4, CC-3 |
| Real guarantees; CA-2 and IP-2 also disclaim warranty without making the values typical | CU-3, CS-4, EN-1, EN-4, CA-2, IP-2, CA-3, BR-4 |
| Reference values that were read right | CS-3, AC-2, SR-4, PM-2 |
| Many unclear or missing items | GL-1, JB-2, PV-3 |

The set holds more failures than a normal one, so its shares are not typical. Failures were chosen from an earlier run; they may partly vanish by chance, which is why today's question is asked again and the old replies are not used as the baseline.

## Reading the result (fixed now)

Compared with A1 and A2:

- **Helps against the safety fault** if reference values called a guarantee fall to half of the A mean or less, and at most one real guarantee is lost against the lower A, and items handled right are not below the lower A.
- **Helps to show values** if at least 5 more right values are shown than in the better A, and at most 2 more values that are not right than in the worse A.
- Anything smaller counts as "no clear difference". With 20 documents no significance is claimed.

## Cost

Cap US$0.25 for the whole test, enforced by the gateway; each arm takes off what earlier arms spent. Order: A1, A2, B, E, C, D. If the cap stops an arm, it is compared only on the documents that all have, and this is stated.
