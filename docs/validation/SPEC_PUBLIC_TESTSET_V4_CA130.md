# Fourth set of unseen public documents: nine new materials, two locked halves (CA-130, 2026-12-25)

**State:** half 1 scored once in [CA-131](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA131.md) and now development material; half 2 locked, not scored. A paid run needs separate Owner approval. Decision: ADR-052. Evidence class: `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/11-label-v4/final-1` and `final-2`), because no issuer's terms clearly allow copying.

| | Half 1 | Half 2 | Both |
|---|---:|---:|---:|
| Documents | 19 | 19 | 38 |
| Materials | 9 | 9 | 9 |
| Items | 176 | 176 | 352 |
| Stated | 120 | 110 | 230 |
| Unclear | 11 | 22 | 33 |
| Not stated | 45 | 44 | 89 |
| Share a program reaches that reads nothing | 32 % | 38 % | 35 % |
| Worth: `TYPICAL` / `GUARANTEE` / `NOT_DECLARED` | 66 / 32 / 22 | 70 / 19 / 21 | 136 / 51 / 43 |
| Chinese or bilingual documents | 2 | 5 | 7 |

| Lock | SHA-256 of `files-lock.json` | SHA-256 of `scoring-lock.json` |
|---|---|---|
| Half 1 | `01f2630130c81483768e38d31fbbd974ea23378ca5a5d52196c486cc367b63be` | `5ffcfbedff116a94c8ccb74e484474277d0e8b4912909453d6ae6f599695a4ba` |
| Half 2 | `3cbf54dda8469f30538f94bcf37e8acbe1cb0a1214cb1c8aeb5da8398b249f04` | `9ee04c036ab0ce008615113a947a80266662665de42a458034d3ac4fedecd7b8` |

Documents: polypropylene, fumed silica, carbon black, solder paste, aluminium 5052: 5 each; HDPE, thermal pad: 4 each; polyimide film 3; PA66-GF30 2; glass roving none (no suitable document found). 35 issuers.

## How it was made

1. **Items and rules first.** 92 items of ten new materials, the label rules, the judge rules and the programs were fixed before the search. `items.json` `40ac90b4…`, `RULES.md` `3a887abf…`, register `5166ce95…`. The materials are new because the repairs of CA-128 and CA-129 were made on the earlier ones.
2. **Documents.** Two subagents, two rounds. No hash appears twice or in an earlier set. Removed by the main agent for source reasons: four copies on distributor sites whose authorisation could not be shown, and one file taken from a second host although the issuer's own site excludes the folder in robots.txt. For all 38 the terms are `UNCLEAR`: no ban was found, often because no terms page is linked; that is not a permission.
3. **Labels.** Two annotators per document, without seeing each other's answers. 345 of 352 items agreed (98.0 %), and the worth of all 229 items both called stated. The buyer limits were hidden from the annotators this time.
4. **Independence check.** The two annotators of batch 1 had the same totals, so it was checked: neither opened the other's folder, and quotes (59 of 134) and notes (48 of 134) differ. They are two runs of one model with detailed rules.
5. **Judge.** Labelled 160 agreed items blind, before opening any answer: 159 the same. The one other row came from a general decision of the judge that `RULES.md` had already settled the other way; the fixed rule was restored. The judge also labelled all other items blind. 7 differences and 10 product names were decided against the source; 5 agreed items were changed by general decisions.
6. **Halves.** `split.py`, fixed before the search: random order within a material, fixed seed, dealt out in turn.

## Free estimate for a blind run (`gpt-6-luna`, prompt 1.1.0, extractor 0.9.0)

| | Requests | Items sent | of these stated | Likely | High | Worst-case reserve |
|---|---:|---:|---:|---:|---:|---:|
| Half 1 | 18 | 161 | 109 | US$0.021 | US$0.039 | US$0.1013 |
| Half 2 | 19 | 168 | 102 | US$0.023 | US$0.042 | US$0.1075 |

The rule is ADR-050 (`EVALUATION_SYSTEM.md` §3a). `MSA_SCORE_REGISTER` must name `11-label-v4/ctq_register.json`. The code is frozen since `f8fcd3e`.

## Limitations

- Annotators and judge are models of one family, not experts. They can share mistakes: 98.0 % and 159 of 160 are agreement, not accuracy. A person has not checked any label.
- 31 of 38 documents are English only. The aim of two Chinese documents per material was missed, because most suitable ones forbid copying. The halves are uneven in this: 2 and 5.
- 59 % of the stated values are reference values. Plastics and silica documents hold almost no guaranteed values, so the guarantee class rests mostly on aluminium, carbon black, solder paste and thermal pads.
- One item is badly defined: oil absorption of carbon black asks for g/100 g, while suppliers give a volume per 100 g. The conversion needs a density, so these items are `UNCLEAR`. The items were locked and stay as they are.
- PA66-GF30 (2 documents) and polyimide film (3) allow no statement about one material.
- One polyimide document is by a converter, not the film maker. One aluminium document may repeat a general materials database.
- Judgement calls of the judge: a melting range where the item is its end (2 items), "pass" without a number (2), whether "the data" covers shelf life (1).
- While collecting, one agent opened two pages of a site before it saw that robots.txt excludes crawlers; no document was taken there. Web pages opened to find links were not always checked against robots.txt; the PDF downloads were.
- One annotator opened a temporary picture of another annotator by mistake; it showed documents that were not its own.
- The main agent develops the program. It has seen counts and the general remarks in the subagents' reports, no values and no documents.
