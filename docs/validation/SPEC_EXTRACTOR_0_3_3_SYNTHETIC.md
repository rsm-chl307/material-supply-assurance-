# SPEC extractor 0.3.3: existing documents (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-069. Owner instruction: check the value that was read, fix certificate lines first, then the other two layouts.
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. All documents here were used during development. **This shows that known errors are fixed, not that the rules generalise.** The run on new layouts and seeds has not been done.
- **Versions:** extractor 0.3.3, assessment 0.2.2. No LLM, no paid API.

## 1. New metric: wrong basis

Until now the end-to-end score compared only the outcome. `wrong_basis` also counts a PASS / FAIL that was decided on a value the document does not state for the item, even when the outcome is right. It reuses the value comparison of `v3/score.py`.

Recheck of 0.3.2 on 21 corpora (3,394 documents, 38,482 checks): **598 decisions had a wrong basis.** 595 are in COA-LINES (the limit read as the result). The other three are one answer-key error and two OCR misreadings. No other digital layout was right by luck.

## 2. What changed

| Rule | Effect |
|---|---|
| A certificate must state a result | A limit or range never counts as a measured value, in tables, text lines and separate lines. A second check in the assessment refuses it as well (`LIMIT_IS_NOT_A_RESULT`). |
| Result and limit words | "found", "result", "实测" mark the result; "specified", "limit", "标准" mark the limit. Two values without such a word, or several results, go to a person. |
| Sub-items | "a) Acceptance value: ..." belongs to the numbered name above it. A restarted list ends the item. |
| Repeated columns | A header that repeats ("Property, Guaranteed, Property, Guaranteed") is read as separate items. |

## 3. Results on existing documents

| Layout | 0.3.2 decided correctly | 0.3.2 wrong basis | 0.3.3 decided correctly | 0.3.3 wrong basis | Non-conforming found, 0.3.2 / 0.3.3 |
|---|---:|---:|---:|---:|---:|
| COA-LINES | 623 / 812 | 595 | 811 / 812 | 0 | 0 / 31 of 31 |
| QS-SUBITEMS | 0 / 1221 | 0 | 1221 / 1221 | 0 | 0 / 28 of 28 |
| CAT-TWOUP | 627 / 1178 | 0 | 1178 / 1178 | 0 | 14 / 25 of 25 |

Against 0.3.2 no item on the 21 corpora became worse. Remaining: 2 false PASS and 1 wrong basis from answer-key errors, 1 false FAIL and 2 wrong bases from OCR. Scans stay at about 10 % decided.

## 4. Hand-written traps

About 55 hand-written lines and tables were tried after the corpora were already clean. They showed five more leaks, all fixed and kept as tests (`tests/test_v3_extract_033.py`):

- "found conforming to 200 MPa" and "tested at 23 °C, 100 MPa" gave 200 and 23;
- "found 210 MPa, 205 MPa and 100 MPa" gave the first value;
- "Limit: 200 MPa" on its own line under a name was taken as the result;
- a certificate table without a clear result column gave the first number;
- an empty cell took the value of an unknown item further right.

## 5. Limitations

- Not yet scored on unseen layouts or seeds; the 0.3.2 report's warning against use on text-line certificates stays until then.
- COA-LINES test documents have a generator flaw: some limits are printed with the unit of the result (for example 0.016 mm printed as 0.016 μm). The result is correct, so the scores here are not affected. Fix it with the next generator change; the scored files stay unchanged.
- The answer key of `V3-JB-DS-05-S05` (standard) says "more than 31 A" where the document says "not less than 31 A".

## 6. Reproduce

```bash
cd modules/spec_compliance
uv run python ../../scripts/score_spec_dev.py --save f033
uv run pytest -q tests/test_v3_extract_033.py
```
