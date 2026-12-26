# Fifth set of unseen public documents: ten new materials, two locked halves (CA-135 and CA-136, 2026-12-26)

**State:** half 1 scored once in [CA-137](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA137.md) and now development material; half 2 locked, not scored. A paid run needs separate Owner approval. Decision: ADR-057. Evidence class: `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/12-documents-v5`), because no issuer clearly allows copying. **Whoever changes the program must not open that folder, or any document, text or label in `13-label-v5`.**

37 documents of 35 issuers, 1 to 15 pages, all with a text layer. No file appears twice or in an earlier set (SHA-256). List of file hashes: `documents.sha256`, itself `81dff1109ec77dc1d63f88d1f5c0a4bc281911fc049791268864419ba1e78866`.

| Material | Documents | Material | Documents |
|---|---:|---|---:|
| Zinc oxide | 4 | Isopropanol | 4 |
| Calcium carbonate | 4 | ABS resin | 4 |
| Aluminium hydroxide | 4 | POM resin | 3 |
| Citric acid | 4 | Acrylic foam tape | 4 |
| PVC resin | 2 | Brass C36000 / CW614N | 4 |

Languages: English 21, Chinese or bilingual with Chinese 9, German 3, Spanish 2, German/English 1, Japanese 1. The keyword "typical" was seen in 19 of 37.

## How it was made

1. **Items and rules first.** 90 items of ten new materials and the split were fixed before the search: `items.json` `a217face…`, `RULES.md` `3a887abf…` (unchanged from CA-130), `split.py` `01a46b5a…`. The register `7803bf3e…` was derived from the locked items while the search was already running.
2. **Collection.** Two subagents, five materials each, 39 documents handed in. Their reports contain no values or quotations.
3. **Removed by the main agent for source reasons (kept in `removed/`):** PV-2, where a seller lists another producer's grades without shown authorisation; PO-2, whose site restricts giving copies to third parties, while a blind test sends the text to an API provider.

## Limitations

- Terms: 36 `UNCLEAR` (no ban found, which is not a permission); AB-1 restricts use in publications, so nothing of it may be published. For BR-4 the issuer's home page answers 404 and its terms could not be read.
- PVC (2 documents) and POM (3) allow no statement about one material. Chinese documents: the aim of two per material was missed for 9 of ten materials.
- Two issuers supplied two documents each (ABS and POM). Two sheets of one of them cover semi-finished plastic, not resin. Some sheets are by distributors or a trading company under their own name.
- Slips reported by the subagents: some files were downloaded before the terms were read (those with restrictive terms are deleted); a few redirect targets were opened before their robots.txt was read; some requests were closer together than 2 seconds, and a crawl delay of 20 seconds was not kept deliberately on one site; one page was read with a headless browser; one file address was inferred from a sister document.

## Labels and halves (CA-136)

| | Half 1 | Half 2 | Both |
|---|---:|---:|---:|
| Documents | 19 | 18 | 37 |
| Materials | 10 | 10 | 10 |
| Items | 172 | 163 | 335 |
| Stated | 127 | 89 | 216 |
| Unclear | 13 | 34 | 47 |
| Not stated | 32 | 40 | 72 |
| Share a program reaches that reads nothing | 26 % | 45 % | 36 % |
| Worth: `TYPICAL` / `GUARANTEE` / `NOT_DECLARED` | 43 / 59 / 25 | 37 / 37 / 15 | 80 / 96 / 40 |
| Documents with Chinese | 3 | 6 | 9 |
| Documents in German, Spanish or Japanese | 3 | 4 | 7 |

| Lock | SHA-256 of `files-lock.json` | SHA-256 of `scoring-lock.json` |
|---|---|---|
| Half 1 | `2e8a4e0b10c49408c3f318bad329b1db14bc91a1c5ecca32668ecf4ab773160c` | `f28a029587fa3c2bd538ed3614be64f1cb6ed47a8a2d2ca72d682d220c7c4a7c` |
| Half 2 | `61e2586b847d0672d14d4bb022942e06fe9fc1636e5d2051f630a0fd36072434` | `e059d684e4efbd5831f299b9cb7481a27bb0851c0285adea0e9cbdf4b313a2e2` |

1. **Annotators.** Two per document, without the buyer limits and told not to read each other's folder. 320 of 335 items agreed (95.5 %; 98.0 % in CA-130), and the worth of all 216 items both called stated. Two product names differed.
2. **Judge.** Wrote general decisions first, then labelled 165 agreed items blind: 163 the same at first. After a second look at the source, 1 of the 2 was an error of the annotators (worth), 1 an error of the judge. This is under the limit (more than 4) for a complete check.
3. **Differences.** 14 of 15 items went to annotator A and 1 to B; both product names went to B. Two agreed items were changed by general decisions (FT-1 thickness, FT-2 shear).
4. **Split.** `split.py`, fixed before the search. Rules, items and annotator files were unchanged at the end (hashes).

Limits of the labels:

- Annotators and judge are models, probably of one family. 95.5 % and 163 of 165 are agreement, not accuracy. **No person has checked a label.**
- After the comparison the judge corrected or narrowed three of its own general decisions, each time towards the annotators. The four items concerned (CC-1 and CC-4 D98, CC-2 moisture, FT-2 tensile) are not independent confirmation.
- One decision, which column of PV-3 is the specification, settles 7 labels at once.
- The halves are uneven: half 2 has more unclear items, so a program that reads nothing already reaches 45 % there and 26 % in half 1. Compare each result with its own baseline.
- A person should look at, in this order: PV-3 (all 7), FT-1 thickness, FT-2 shear and tensile, CC-2 moisture, D98 of CC-1 and CC-4, CA-1, BR-1, AB-2, AH-4.

## Free estimate for a blind run (`gpt-6-luna`, prompt 1.1.0, extractor 0.11.0)

| | Requests | Items sent | of these stated | Likely | High | Worst-case reserve |
|---|---:|---:|---:|---:|---:|---:|
| Half 1 | 19 | 146 | 102 | US$0.021 | US$0.040 | US$0.1057 |
| Half 2 | 18 | 153 | 83 | US$0.022 | US$0.040 | US$0.1026 |

The rule is ADR-050 (`EVALUATION_SYSTEM.md` §3a). `MSA_SCORE_REGISTER` must name `13-label-v5/ctq_register.json`. The program is unchanged since `8129345`, before any label existed.
