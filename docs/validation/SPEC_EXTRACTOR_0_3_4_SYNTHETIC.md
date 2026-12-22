# SPEC extractor 0.3.4 (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-071. Owner instruction: change the default first, then column heads, prove on known documents, then new layouts by a blind author.
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`.
- **Versions:** extractor 0.3.4 (`de3f83b`), assessment 0.2.2. No LLM, no paid API.
- **Status:** sections 1 to 3 cover documents used during development. The run on unseen layouts used 0.3.5 and did not pass: `SPEC_EXTRACTOR_0_3_5_HOLDOUT9_SYNTHETIC.md`.

## 1. What changed

| Rule | Effect |
|---|---|
| No silent choice between limits | If one row holds different limits and nothing says which one is promised, the item goes to a person (`SEVERAL_LIMITS`), in every genre. |
| Internal limits | Columns, headings, lines and sentences about internal, warning or control limits are not used. A plain sentence such as 'Only the column "Delivery limit" is binding' decides; a sentence that is not in that plain form leaves the item open. |
| Column heads | "Min." / "Nominal" / "Tolerance" / "Max." columns with bare numbers, and units in the head ("[mm]"), are read. A nominal alone, two "Min." columns or a minimum above the maximum go to a person. |
| One row per grade | Only the ordered product's own row counts, and only if it is unique. |
| Unknown units | A unit the register does not know ("kN", "ksi") sends the item to a person. Before, the number was used as if it had the expected unit. |
| Certificates | A sentence about what was ordered or expected is not a result. Two result columns with different values go to a person. The mean of specimens is read. |
| Lots | "Lots: A, B, C" (plural) is recognised as several lots; grade, record and alloy numbers are no longer taken for lots. |

The last two unit and certificate gaps, and the plural "Lots", existed in earlier versions and had not been reported: no corpus contains them.

## 2. Known documents

23 corpora, 3,914 documents, 44,370 checks. Against 0.3.3: **1,039 better, 0 worse.** Remaining wrong decisions: 2 false PASS from the known answer-key error and 1 false FAIL from OCR; wrong basis: 1 answer-key error and 2 OCR misreadings.

| Layout of holdout 8 | 0.3.3 | 0.3.4 | Non-conforming found, 0.3.4 |
|---|---:|---:|---:|
| QS-RELEASE | 611 / 611, 15 false PASS, 322 wrong bases | 611 / 611, 0, 0 | 8 / 8 |
| DS-LIMITCOLS | 53 / 558 | 558 / 558 | 8 / 8 |
| CAT-GRADEROWS | 333 / 586 | 586 / 586 | 8 / 8 |
| COA-TWOPART | 0 / 130 | 130 / 130 | 19 / 19 |
| COA-SPECIMENS | 28 / 140 | 126 / 140 | 22 / 22 |
| COA-LETTER | 0 / 136 | 35 / 136 | 3 / 11 |

## 3. Hand-written traps

About 100 lines and tables. The first run showed about 15 leaks; all are closed and most are kept in `tests/test_v3_extract_034.py`.

## 4. Limitations

- Specimen means are compared with the limit even if a single specimen is outside it. Whether that is acceptable is a quality decision for the Owner.
- Letters are mostly not read. Scans stay at about 10 % decided.
- The words for internal limits are a list. An unknown word leaves two limits in the row, which goes to a person; an unknown word on the **only** limit in a row would still be used.

## 5. Reproduce

```bash
cd modules/spec_compliance
uv run python ../../scripts/score_spec_dev.py --save f034
uv run pytest -q tests/test_v3_extract_034.py
```
