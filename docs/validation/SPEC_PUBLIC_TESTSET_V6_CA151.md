# Sixth and last set of unseen public documents, for the final blind test (CA-151, 2026-12-28)

**State:** locked before the run of [the final test](SPEC_FINAL_TEST_PROTOCOL_CA151.md); used once on 2026-12-28 ([result](SPEC_FINAL_TEST_RESULT_CA151.md)). Evidence class `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/14-documents-v6`, `15-label-v6`).

29 documents, not the 40 aimed for. A shortfall was not filled with weaker sources, as the protocol says.

| Group | Documents | Items | Stated | Unclear | Not stated |
|---|---|---:|---:|---:|---:|
| A, website materials | 11: film 3, cell 3, frame 2, junction box 2, glass 1 | 125 | 58 | 30 | 37 |
| B, new materials | 18: alumina 4, silicone rubber 4, caustic soda 4, copper strip 4, PMMA 2 | 156 | 110 | 17 | 29 |
| All | 29 | 281 | 168 | 47 | 66 |

- **Sources.** Issuers' own PDFs with a text layer; hashes new against all earlier sets. Group A has no issuer used in development, checked by name. One issuer supplied three documents of group A. Terms of all 29 are `UNCLEAR` (no ban found, which is not a permission).
- **Removed before labelling:** EN-3, whose site prohibits "unauthorized use".
- **Why so few in group A:** most unseen issuers offer web pages only, forbid copying or refuse automated access. Slips of the collectors: some files were downloaded before the terms were read; those with forbidding terms were deleted. On one site that excludes Claude agents the home page and one PDF were fetched before the rule was noticed (deleted, not used).

## Labels

1. Two annotators per document: 272 of 281 items the same (96.8 %), and the worth of all 170 values both called stated.
2. A judge wrote general decisions first and labelled 170 agreed items blind: 154 the same at first. Of the 16 deviations 4 were own errors, 1 a conversion constant and 11 one general decision (below). No careless error of the annotators was found. The judge then checked all remaining agreed items and changed 2 (SR-3 density, CE-2 EL).
3. **Decision changed by the main agent before the run.** The judge read temper code R240 as half hard and so moved 11 copper items (CU-1, CU-2, CU-4) from `UNCLEAR` to `STATED`. The documents do not print this meaning, the rules allow only what the document prints, and the same case (BR-3, set 5) had been labelled `UNCLEAR`. The annotators' answer was restored. The result with the judge's reading is reported besides.
4. All labels were made by AI models. **No person has checked them.** Look first at: the copper items above, SR-3 density, CE-2 EL, JB-1 connector, JB-2 diode current and certificate, CE-1 efficiency and power, GL-1 fragmentation, EN-2 UV transmittance.

## Lock

| File | SHA-256 |
|---|---|
| `files-lock.json` | `1efa6ea3db80498781bee054b791164ff32ddc635947563fa177cf3962e021c3` |
| `scoring-lock.json` | `6199007798008a5ef1c19ea02536546e0c9d397b8afb4a33761f0dc50b4948de` (first `1dc895ad…`; only the version name in the register changed, see protocol §6) |
| `truth.jsonl` | `8353573f8a6e7767a8fca649be06190531c431a63cc30af433c6e690e8059d67` |

Free estimate: 28 requests, 262 items; one document is not sent by the program and counts as it is.
