# Seventh set of unseen public documents (CA-155, 2026-12-29)

**State:** locked before the run of the [blind test](SPEC_BLIND_TEST_PROTOCOL_CA155.md). Evidence class `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/16-documents-v7`, `17-label-v7`).

32 documents of 32 issuers, four for each of eight new materials (TC talc, AK activated carbon, GY glycerine, SA soda ash, PT PTFE sheet, TU TPU, PR bottle-grade PET, TI titanium grade 2). 256 items: 185 stated, 17 unclear, 54 not stated.

- **Sources.** PDFs with a text layer, 1 to 4 pages, hashes new against all earlier sets. 7 are Chinese or bilingual (16 were hoped for), one each German, French and Japanese, the others English. Terms of all 32 are `UNCLEAR`: no ban found, which is not a permission.
- **To know.** Two of the four PET documents are recycled resin. Four sheets (TC-4, GY-2, GY-3, GY-4) come from traders in their own name. AK-3: the parent company's own site forbids copying, the site used does not. SA-3 is from an issuer met before.
- **Removed before labelling:** PR-2 (a trader's sheet for another producer's grade, no authorisation shown), PT-3 (terms allow use only for evaluating the products), TI-4 (product form outside the brief). TI-1, TI-4 and the traders' sheets were judged by an agent that does not develop the program. Replacements: PR-5, PT-5, TI-5.
- **Slips of the collectors.** On about five sites that refused access, or whose robots.txt excludes ClaudeBot (at least two), one page was still requested; all these requests failed. Three files were downloaded before the terms were read or from a second site of an issuer that had refused access; they were deleted and not used. The pause of 2 seconds was not always kept. For the later replacements robots.txt and terms were read first.

## Labels

1. Two annotators per document: 244 of 256 items the same (95.3 %); the worth the same for 180 of the 181 values both called stated.
2. A judge labelled 142 agreed items blind: 137 the same at first; of the 5 deviations 4 were the judge's own errors and 1 follows from a general decision (PT-1 tensile strength, where both annotators are overruled). The judge also compared the other 102 agreed items with the sources and changed none.
3. The judge withdrew one general decision and corrected another after seeing answers, both towards the annotators and the fixed rules; none of the agreed answers changed by that.
4. All labels were made by AI models. **No person has checked them.** Look first at: PT-1 tensile; TI-2 composition (worth); TC-3 MgO; TI-3 yield; TU-3 elongation; TC-4; TC-1 whiteness and bulk density; SA-1 and SA-3 iron; SA-3 bulk density and insolubles; GY-1 and GY-3 density.

## Lock

| File | SHA-256 |
|---|---|
| `files-lock.json` | `78c3fa233aeca6526e11232e168d035357d744c87715a3ed52f6c14a78c2c86e` |
| `scoring-lock.json` | `19d1d465e8ed5139250c07dc784a962a311155f64f0691d56dab6161e855a7a7` |
| `truth.jsonl` | `a2b40796a04e854193e9096ad626dde423f605d93516b611ded9708347660ad0` |

Free estimate: 30 requests, 242 items; two documents are not sent by the program and count as they are.
