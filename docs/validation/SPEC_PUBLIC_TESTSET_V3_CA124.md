# Third set of unseen public documents: ten other materials, two locked halves (CA-124, 2026-12-25)

**State:** both halves locked, neither scored. Decision: ADR-052. Evidence class: `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/9-label-v3/final-1` and `final-2`), because no issuer's terms clearly allow copying.

| | Half 1 | Half 2 | Both |
|---|---:|---:|---:|
| Documents | 18 | 17 | 35 |
| Materials | 10 | 9 | 10 |
| Items | 163 | 155 | 318 |
| Stated | 98 | 93 | 191 |
| Unclear | 39 | 34 | 73 |
| Not stated | 26 | 28 | 54 |
| Share a program reaches that reads nothing | 40 % | 40 % | 40 % |

Worth of the 191 stated values: `TYPICAL` 104, `GUARANTEE` 67, `NOT_DECLARED` 16, `TEST_RESULT` 4.

| Lock | SHA-256 of `scoring-lock.json` (it lists the hash of every file) |
|---|---|
| Half 1 | `d27defb7b1ef936af87a4f6402dd2889b9ea8d74168bd83c7d99d4aa6c6e6b4d` |
| Half 2 | `51cb068f2c4921f511d60a694a00af760016b2ae3427c0cbe8e343fe99ef95d9` |

Four documents each: copper foil, PET film, FR-4 laminate, carbon fibre, silicone sealant, epoxy resin, stainless steel 304. Three each: polycarbonate, titanium dioxide. One: battery separator.

## How it was made

1. **Items first.** The 91 items were locked before the search (`items.json` SHA-256 `975bf610…`).
2. **Documents.** Two subagents collected them. No hash appears in an earlier set or twice. Six documents whose terms allow only personal, internal or non-commercial use were replaced (Owner decision, 2026-12-25). For all 35 no statement about such use was found; that is not a permission.
3. **Labels.** Two annotators per document, without seeing each other; the rules were fixed before. 304 of 318 items agreed (95.6 %), and the worth of 188 of the 189 items both called stated.
4. **Judge.** Decided the 14 different items (7 for each side) and 7 product names against the source. Of 70 agreed items drawn at random, none was wrong. General decisions for open cases changed 5 further agreed items.
5. **Halves.** `split.py` was fixed before the comparison: random order within a material, fixed seed, dealt out in turn.

## Use

- Freeze the code and commit it before a run. Half 1 is for the next blind run. After it, half 1 is development material. **Half 2 is then the only unused set;** use it once, after the repairs that follow from half 1.
- A paid run needs separate Owner approval. The scorer needs a register for these materials first, built from `items.json` only.
- Whoever changes the program does not read the documents, labels, ledgers, `judge-rules.md` or `not-used-*.md`. The main agent has seen counts and the general remarks in the subagents' reports, no values.

## Limitations

- 35 documents instead of the planned 40. Battery separator is only in half 1, so there is no result for one material alone.
- Annotators and judge are models of the same family, not experts. They can share mistakes, so 95.6 % is agreement, not accuracy.
- 30 of 35 documents are English only. Four are bilingual with Chinese and one is in Simplified Chinese; no Traditional Chinese document was found.
- One annotator of the first batch (15 documents) opened the file with the buyer limits before writing the answers, and the other did not say. The judge checked the 8 category items of that annotator again: 2 wrong, both already among the differences.
- The judge changed one general decision (the form of "maximum" items) after seeing the annotators' answers, and wrote that down.
- "General guide" or "information only" counts as a reference statement. That is a judgement and decides the worth in several documents.
- Some documents come from distributors, or from a supplier that is not the maker; for one the authorisation is not shown.
