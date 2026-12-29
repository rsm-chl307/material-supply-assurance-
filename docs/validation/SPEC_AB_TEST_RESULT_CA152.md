# Small A/B test of ways to improve the AI reading: result (CA-152, 2026-12-29)

**Asking for the document's own statements first (arm B) removed the safety fault on these documents: reference values called a guarantee fell from 12 and 16 (today's question, asked twice) to 0 of 60.** Higher effort did not help. No method showed clearly more right values.

By the rule fixed before the run, arm B does **not** pass, because it counts 6 fewer guarantees than the lower baseline; arm E passes. Section 2 shows why the lost guarantees of B are mostly not a loss. That reading was made after the result was seen and must be tested again.

Known documents, chosen to hold many failures: these figures compare methods and are **not** a score of SPECGUARD ([final test](SPEC_FINAL_TEST_RESULT_CA151.md)). [Protocol](SPEC_AB_TEST_PROTOCOL_CA152.md); script `scripts/spec_ab_test.py` at `541f015`; gpt-6-luna; 20 documents, 190 items, `PUBLIC_PROXY`; 119 calls, no technical problem, **US$0.136763**, cap US$0.25. Before the run the old replies went through the same script: no difference to the scorer on 190 items.

## 1. Results

| | A1 | A2 | B statements first | C medium | D both | E second look |
|---|---:|---:|---:|---:|---:|---:|
| Reference value called a guarantee (of 60) | 12 | 16 | **0** | 16 | **0** | 5 |
| Reference value named right (of 60) | 37 | 33 | **56** | 33 | **56** | 48 |
| Guarantee named right (of 49) | 46 | 47 | 40 | 42 | 42 | 45 |
| Right value shown (of 116 stated) | 62 | 66 | 65 | 69 | 63 | 62 |
| Value shown that is not right | 10 | 11 | **5** | 10 | 7 | 10 |
| Handled right (of 190) | 133 | 136 | 137 | 137 | 134 | 133 |
| Missed | 47 | 43 | 48 | 43 | 49 | 47 |
| Wrong value used without a person | 0 | 0 | 0 | 0 | 0 | 0 |
| US$ per 1,000 documents, no cache discount | 1.12 | 1.11 | 1.31 | 1.65 | 1.81 | 1.80 (1.12 + 0.68) |

`B+rule` and `D+rule`, where the program carries the statement over to the values, equal B and D except that B loses one value "without declared worth" (6 instead of 7). In this test the model applied its own statements, so the rule was not needed.

| Fixed rule | B | C | D | E |
|---|---|---|---|---|
| Helps against the safety fault: at most 7; guarantees at least 45; handled right at least 133 | no (guarantees 40) | no (16) | no (guarantees 42) | **yes** (5, 45, 133) |
| Helps to show values: at least 71 right | no (65) | no (69) | no (63) | no (62) |

## 2. The guarantees "lost" by B

Nine of 49, against 2 or 3 in A. **None was turned into a reference value.**

| Items | What happened |
|---|---|
| CU-3: 3 | B answers "unclear" and leaves them to a person. A showed the values of the wrong temper: all 3 were wrong. This is safer, not worse |
| EN-1, EN-4, JB-2: 4 | names of a type or class ("POE", "V-0"), now "not declared". The checks hold them back in every arm. The prompt should say that a type stays a guarantee |
| GL-1: 2 | "unclear" in every arm |

The documents that disclaim warranty but keep their limits (CA-2, IP-2) were told apart correctly: "liability only", all 9 of 9 and 6 of 6 guarantees kept. A word list cannot do this: on the 9 known sets the present patterns find 8 of 38 such reference values and touch 12 of 271 guarantees; wide patterns find 25 and touch 43.

## 3. The other methods

- **Effort `medium` (C):** the same four documents fail in the same way (CE-2, CU-1, CU-2, CU-4). It uses twice the output tokens. 69 right values against 62 and 66 is no clear difference.
- **Second look (E):** finds the statement in 4 of 5 documents, not in CE-2, where it overlooked it for the four faulty values. As a check of values it is useless: of 58 answers held back it confirmed 37 right and 17 not right, was unsure about 4 and never said no.
- **Asking twice:** does not find this fault. All 20 wrong statements of worth were the same twice. Of 33 values that do not fit the label 9 changed (27 %), of 100 that fit 7.
- **Standard unit parser (Pint, small normaliser, no call):** reads 6 of the 34 refused units of stated values with the right dimension. Refused are supplier spellings such as `Gew. %`, `Shora A`, `Kg/cm2`. Not worth a new dependency.
- **Chance:** the same question gave 12 and then 16 faults; CC-3 alone moved between 0 and 4. One run per arm cannot show small differences.

## 4. What follows

1. Proposal: build arm B into the program locally, with one sentence that a type or class stays a guarantee, and keep the program's rule as a second safeguard. Then ask all 66 known documents of the second design again as a regression test.
2. A claim that the fault is repaired needs unseen documents, some with statements far from the values.
3. The low share of values shown is not solved by asking differently. It comes from the checks of the program, and releasing everything also releases values that should go to a person.

## 5. Limits

20 known documents, 5 of them chosen because they failed; one run per method, two for the baseline; labels by AI. The wording of B was written after the failures were seen, though it does not quote the documents. `modules/` did not change, so no component tests were run. Replies and rows: `data/processed/spec-ab-ca152/` (outside Git).
