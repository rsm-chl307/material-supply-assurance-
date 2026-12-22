# SPEC extractor 0.3.3 on unseen layouts: holdout 8 (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-070. **Result: NOT PASSED** (15 false PASS, 323 wrong bases; the target was 0 and 0).
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`.
- **Versions:** extractor 0.3.3 and assessment 0.2.2 (`079da91`), unchanged since before the layouts existed; layouts `dc191c9`. No LLM, no paid API.
- **Documents:** `--split holdout4`, seeds 8201 and 8202, standard preset, 520 supplier documents, scored once without the read cache. Half use one of six new layouts, half use earlier layouts with new values.
- **Blindness:** a separate agent wrote the layouts in a checkout without the extractor and its reports. Project instructions in its context named some known weaknesses, so it was not fully blind.

## 1. Result

| Group | 0.3.2 decided correctly | 0.3.3 decided correctly | 0.3.3 false PASS / false FAIL | 0.3.3 wrong basis |
|---|---:|---:|---:|---:|
| All | 2679 / 3942 (68.0 %) | 2805 / 3942 (71.2 %) | 15 / 1 | 323 |
| Earlier layouts, new values | 1610 / 1781 | 1780 / 1781 | 0 / 0 | 0 |
| New layouts | 1069 / 2161 | 1025 / 2161 | 15 / 1 | 323 |

0.3.2 on the same documents: 17 false PASS, 3 false FAIL, 411 wrong bases.

"Decided correctly" compares outcomes only. In QS-RELEASE 307 of the correct outcomes used the wrong column, so 718 / 2161 on the new layouts were right for the right reason.

| New layout | Correct outcome | False PASS / FAIL | Wrong basis | Non-conforming found | What happened |
|---|---:|---:|---:|---:|---|
| QS-RELEASE | 611 / 611 | 15 / 0 | 322 | 8 / 8 | Two limit columns, internal and binding. **0.3.3 always takes the first one.** All 41 documents with the internal limit first are wrong, all 29 with the binding limit first are right. |
| CAT-GRADEROWS | 333 / 586 | 0 / 1 | 1 | 8 / 8 | Units and min. / max. stand in the column head: bare numbers go to a person. One width was read as the cell length. |
| DS-LIMITCOLS | 53 / 558 | 0 / 0 | 0 | 6 / 8 | Min. / nominal / max. columns with bare numbers: go to a person. |
| COA-SPECIMENS | 28 / 140 | 0 / 0 | 0 | 3 / 22 | Three single values and a mean: go to a person. |
| COA-LETTER | 0 / 136 | 0 / 0 | 0 | 0 / 11 | Sentences not read. |
| COA-TWOPART | 0 / 130 | 0 / 0 | 0 | 0 / 19 | The reference column is taken for lot numbers (`MULTI_LOT`). |

## 2. What this means

1. **The rule from 0.3.3 held:** on the three new certificate layouts no limit was read as a result, although most of these items went to a person and only 28 were decided. 0.3.2 made 45 such errors on COA-SPECIMENS and 43 on COA-LINES here.
2. **The same mistake exists for supplier limits.** When a row holds two different limits and the extractor does not know the column names, it takes the first without saying so. 0.3.3 fixed this only for certificates.
3. **Earlier scores did not show it,** because no earlier layout had a second limit column.
4. Until this is fixed, a supplier specification with more than one limit column must not be decided automatically.

## 3. Next (not started)

- First: if a row holds different values in several columns and none is known to be the binding one, send the item to a person, in every genre. Then read the sentence that names the binding column.
- Then: units and limit types from column heads (DS-LIMITCOLS and CAT-GRADEROWS hold 758 of the 1,136 open items on new layouts), reference columns that are not lots, means of specimens.
- Holdout 8 is now used. It may serve development; the next proof needs new layouts and seeds.
- The LLM pilot condition (0 false PASS, 0 wrong basis on unseen layouts) is **not met**.

## 4. Reproduce

```bash
cd packages/synthetic-data
uv run msa-synthetic corpus-v3 --seed 8201 --preset standard --split holdout4 --out ../../data/synthetic/spec-corpus-v3-standard-holdout4-s8201-3.2.0
cd ../../modules/spec_compliance   # repeat the build for seed 8202 first
MSA_SPEC_READ_CACHE= uv run python ../../scripts/score_spec_dev.py standard-holdout4-s8201 standard-holdout4-s8202
```

Manifest SHA-256: s8201 `1c99c8d37b54e1a477e3acb8bd8d7b5e0936da1c8b8c33613af3b4fb8c233b87`, s8202 `82506f2c56f609feb920d083aa608b3bb1f8b0ec9c9ae6b015c02d4fe6cd9522`.
