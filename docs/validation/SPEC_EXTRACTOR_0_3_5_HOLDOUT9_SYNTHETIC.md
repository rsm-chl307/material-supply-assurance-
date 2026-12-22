# SPEC extractor 0.3.5 on holdout 9: not passed (SYNTHETIC)

- **Date / tasks:** 2026-12-22, CA-072 (extractor), CA-074 (layouts and scoring).
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`.
- **Versions:** extractor 0.3.5 frozen at `78f8155`, assessment 0.2.2, layouts `5d1eccb`. No LLM, no paid API.
- **Verdict:** target 0 false PASS and 0 wrong basis. Result **9 false PASS and 66 wrong bases, all in new layouts**. Not passed.

## 1. What 0.3.5 changed before the run

The subagent that built the LLM fallback reported two gaps in 0.3.4. Both were reproduced, found to be wider, and fixed before the new layouts were seen.

- **Direction of negated comparisons:** "never above 200" was read as a minimum and "shall not be less than 200" as a maximum. Known negations now keep their meaning; hedged or rejected comparisons ("may fall below", "below 200 is not accepted") go to a person.
- **Tables with the item as a column:** a certificate row named "Specification" or "Limit" is never the result, and several rows with different values go to a person instead of the first one being used.

Known documents (3,914 documents, 44,370 checks): 0 better and 0 worse than 0.3.4. No corpus contained these wordings; the evidence is `tests/test_v3_extract_035.py`.

## 2. Setup

- `--split holdout5`, seeds 8301 and 8302, standard preset: 520 supplier documents, 5,888 checks, 3,950 decidable. Read cache off, scored once.
- Eight new layout families by a subagent that did not open the extractor. Seven show a second plausible number that does not count.
- **Not fully blind:** the project instructions and recent commit subjects showed the author some known weaknesses, and the brief asked for competing numbers. The set is deliberately harder than average supplier documents, so the percentage is not an estimate of real performance.

## 3. Results

| Group | Decided correctly | False PASS | False FAIL | Wrong basis | Non-conforming found |
|---|---:|---:|---:|---:|---:|
| Earlier layouts, new values | 1768 / 1821 (97.1 %) | 0 | 0 | 0 | 49 / 51 |
| New layouts | 474 / 2129 (22.3 %) | 9 | 0 | 66 | 13 / 73 |
| All | 2242 / 3950 (56.8 %) | 9 | 0 | 66 | 62 / 124 |

57 of the 66 wrong bases gave the right outcome by luck.

| New layout | Correct | False PASS | Wrong basis | Competing number |
|---|---:|---:|---:|---|
| DS-EDITIONROWS | 145 / 267 | 7 | 55 | withdrawn edition |
| DS-TILES | 38 / 267 | 0 | 0 | none |
| CAT-BASEPLUS | 59 / 301 | 1 | 8 | series value or another type's exception |
| CAT-BYPROPERTY | 0 / 289 | 0 | 0 | sister types, usual market product |
| QS-REPLY | 13 / 310 | 1 | 3 | customer's request |
| QS-PROCESSDATA | 219 / 289 | 0 | 0 | lot history |
| COA-JOURNAL | 0 / 204 | 0 | 0 | other samples |
| COA-STANZA | 0 / 202 | 0 | 0 | void test, other lots |

## 4. Causes

- **DS-EDITIONROWS (checked):** the withdrawn value stands in the row with the item's name; the valid value stands in the next row with an empty name cell. The extractor does not connect that row to the item and does not know "Old value, replaced" or "no longer valid", so only the withdrawn value is left.
- **CAT-BASEPLUS (checked on one document):** the series value was used although a sentence under "Deviating types" lists exceptions.
- **QS-REPLY:** cause not examined.
- **Certificates:** both new forms are treated as several lots and go to a person. That is safe but finds none of the 49 non-conforming results.

No rule was changed after this run. Both corpora are now known documents.

## 5. Meaning for the LLM fallback (offline dry run, no call)

| Measure, new layouts only | Value |
|---|---:|
| Documents / requests needed | 280 / 214 |
| Open items sent | 1,529, of which 1,111 have a stated answer |
| Worst-case reserve, `gpt-6-luna` | US$1.27 for all, about US$0.36 for 60 documents |

- Unlike scans, these are digital documents where the text is present, so a model could help here. Whether it does is not measured.
- It would not repair the 66 wrong bases: the rules had already decided them.
- The worst case for 60 documents is above the proposed cap of US$0.25, because the reserve assumes the full output limit. Cap or output limit needs adjusting before a pilot.

## 6. Reproduce

```bash
cd packages/synthetic-data   # repeat the build for seed 8302
uv run msa-synthetic corpus-v3 --seed 8301 --preset standard --split holdout5 --out ../../data/synthetic/spec-corpus-v3-standard-holdout5-s8301-3.2.0
cd ../../modules/spec_compliance
MSA_SPEC_READ_CACHE= uv run python ../../scripts/score_spec_dev.py standard-holdout5-s8301 standard-holdout5-s8302
```

Manifest SHA-256: s8301 `539f48113625d4a3e36ac6c410edbef3f385421f44bb7695f5fd41fe5072be84`, s8302 `c931e4b6f61f41dc4294e303c4885621a7a31c8843b3ff25ac9276f602b5c580`.
