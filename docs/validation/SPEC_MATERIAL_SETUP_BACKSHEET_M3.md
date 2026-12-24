# M3: setting up backsheet from real public data sheets (CA-107, 2026-12-24)

- **Evidence class:** PUBLIC_PROXY documents (supplier data sheets downloaded by the Owner, git-ignored in `data/public/backsheet/`, not redistributed). The buyer's limits are assumptions.
- **Configuration:** extractor 0.4.0, assessment 0.3.0, setup prompt `setup-1.2.0`, fallback prompt and checks frozen, `gpt-6-luna`.
- **Cost:** 4 calls, about US$0.0033 (cap US$0.05; ledger of M2 and M3 together: 14 calls, US$0.0106).
- **Result: setup works; reading real backsheet sheets does not yet. Nothing wrong was accepted.**

## 1. Documents

Six PDFs, three suppliers. The sample is far too small for an accuracy figure that holds elsewhere.

| File | Content | SHA-256 (start) |
|---|---|---|
| `qw-8-3-028-ffc-jw3010-plus.pdf` | FFC-JW3010 (plus), edition D; used for the setup | `0b8caedd` |
| `specification-of-ffc-jw3010-plus-backsheet.pdf` | the same product, edition E | `f6234e6e` |
| `specification-sheet-of-pet-backsheet-v2023.pdf` | PET backsheet, another layout | `73f7714c` |
| `fpc.pdf`, `kpc.pdf`, `tpc.pdf` | one supplier, pictures without text | `6d2c72e7`, `4df02f33`, `50383f6b` |

## 2. Setup from one document

- 15 items proposed, all of them rows of the document. The rows with only a visual result (damp heat, UV, boiling water) were left out.
- 18 name questions. Two names under "thickness" were wrong (the tolerance row and the product name); the person has to answer No.
- Six items came with a unit "not supported", although the program converts `N/mm2` and `kV`. **Fixed** (`_same_unit`). Still unsupported: `N/10mm`, `VDC`, `g/m2·d`.
- Without any document: 11 general items proposed, no limits, as intended.
- Not measured: the time a person needs (acceptance: 30 minutes).

## 3. Reading, 10 items per document

| Document | Rules: correct value | Rules: to a person or not found | Wrong value accepted | AI: right text quoted | AI: passed the checks |
|---|---|---|---|---|---|
| edition D (used for the setup) | 0 | 10 | 0 | 10 of 10 | 0 |
| edition E | 0 | 10 | 0 | not run | not run |
| PET | 0 | 10 | 0 | 8 of 8 sent | 2, with a warning |
| three scans | not read (no text) | - | - | not sent | - |

The material itself was recognised in all three text documents.

Why the values were withheld:

1. The table has the columns item, unit, **quoted standard**, value. The rules take the standard ("GB/T 13542.2-2009") for the value.
2. For the same table the AI quotes the right row, but the check requires the unit next to the value, and here it is in its own column (`UNIT_NOT_WRITTEN`).
3. One cell holds two directions: "MD ≥100, TD≥ 80".
4. `KV` in capitals is read as V, giving 20 V. The plausibility range caught it. The PET sheet also writes the thickness as "320 ± 20 mm" (surely µm); that was caught too.
5. Edition E writes the item name without a space before "Tensile", so most names were not found.

**Update (CA-108):** extractor 0.5.0 reads 21 of the 30 values, with no wrong value accepted (`SPEC_EXTRACTOR_0_5_0.md`). Cause 1 was more exact: the rules looked for a column with the name of the variant, `STANDARD`.

## 4. Meaning

- The safety rule held: no value was judged without a person.
- For such documents a person has to type every value, so the function saves no reading work yet.
- These are errors found in real documents, so ADR-039 allows a change of the extractor. It needs a new version, a regression on all development sets and a new unseen set. That is a decision of the Owner.
- "Again after 10 reviewed documents" (proposal §6) was not tested: only three documents can be read, from two products.
