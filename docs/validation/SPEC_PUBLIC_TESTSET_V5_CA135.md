# Fifth set of unseen public documents: ten new materials (CA-135, 2026-12-26)

**State: documents collected, not labelled, not locked for scoring.** Decision: ADR-057. Evidence class: `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/12-documents-v5`), because no issuer clearly allows copying. **Whoever changes the program must not open that folder, or any document, text or label in `13-label-v5`.**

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

## Next

Labels by two annotators, a judge, the split into two halves and the lock, as in [CA-130](SPEC_PUBLIC_TESTSET_V4_CA130.md). A blind run needs separate Owner approval with an amount.
