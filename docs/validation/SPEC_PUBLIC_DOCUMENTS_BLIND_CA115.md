# SPEC rules version: blind test on public documents (CA-115, 2026-12-25)

**Result: nothing wrong was accepted, but the rules hardly read real documents.** 2 of 102 decidable items were decided, both right. 6 of 131 stated values were read right.

## 1. Set-up

- **Evidence class:** PUBLIC_PROXY. 24 public supplier documents (all PDF) of the five materials, outside Git, not redistributed. 14 of them are web pages converted to PDF. The buyer's limits are assumptions.
- **Versions:** extractor 0.5.0, assessment 0.3.0 (`cf99b68`), unchanged for this test. No LLM, no cost.
- **Blind:** the author of the extractor (main agent) did not read documents or labels before the run. Codex labelled the documents; it worked only in the label folder.
- **Given by the labels:** material, variant and product, which a person confirms in the product.
- Scored once with `scripts/score_labelled_documents.py`; on 163 known synthetic documents it gives the same outcomes as the project's benchmark.

## 2. Check of the labels

Separate subagents labelled every document again before they opened the labels, then compared.

| Batch | Items | Wrong labels |
|---|---:|---:|
| 8 documents (3 chosen as doubtful, 5 random) | 95 | 11 |
| other 16 documents | 178 | 11 |
| **All** | **273** | **22 (8.1 %)** |

The first batch was above the limit of 5 % set before, so scoring stopped until all documents were checked (Owner, 2026-12-25). All 22 corrections and 3 minor ones were applied without the main agent seeing them. Two or four of them depend on judgement. Truth SHA-256 `fcace488…d731`.

## 3. Result

| Material | Documents | Decidable items | Decided (all right) | False PASS | False FAIL | Stated values | Read right |
|---|---:|---:|---:|---:|---:|---:|---:|
| Solar glass | 3 | 13 | 1 | 0 | 0 | 15 | 2 |
| Encapsulant film | 6 | 26 | 0 | 0 | 0 | 44 | 2 |
| Aluminum frame | 3 | 5 | 0 | 0 | 0 | 7 | 0 |
| TOPCon cell | 6 | 29 | 0 | 0 | 0 | 31 | 0 |
| Junction box | 6 | 29 | 1 | 0 | 0 | 34 | 2 |
| **All** | **24** | **102** | **2 (2.0 %)** | **0** | **0** | **131** | **6 (4.6 %)** |

- Wrong basis: 0. Of 43 items that miss the buyer's limit, none was found; all went to a person.
- Material proposed: right in 20 of 24, two materials proposed in 1, wrong in 1, none in 2 (files that could not be read).
- With Codex's labels before the corrections the picture is the same (2 decided, both right).

| Why the 131 stated values were not decided | Values |
|---|---:|
| the program did not find the item (`NOT_STATED`) | 77 |
| item found, value not readable by the rules | 25 |
| words or numbers next to the value not explained | 14 |
| file could not be read (2 PDFs) | 5 |
| other (contradiction, partial overlap, category, implausible) | 8 |
| decided | 2 |

Seen after scoring, in a few documents:

- **Defect:** in 2 PDFs a table reaches beyond the page; the PDF library raises an error and the whole file counts as unreadable. The person is told that there is no text, which is not the reason.
- Item names of real suppliers differ from the known names ("Iron Content", "Front-side efficiency").
- Several facts in one cell ("MD ≤3.0% / TD ≤1.5%"), and lost superscripts ("1.0 × 1015"); the latter was stopped by the plausibility range.

## 4. What this does and does not say

- The checks did their job: what is not understood goes to a person. **With 2 decisions, "0 false PASS" is no evidence of a low error rate.**
- Results on synthetic documents (up to 0 false decisions and far higher coverage) do **not** carry over to real supplier documents. This gap is the main finding.
- 24 documents, found on the web, are no random sample. Labels were made and checked by AI, not by a qualified person.
- Not tested: the AI version, scans, Word, Excel and CSV files.
- The set is now used for the rules version. After a change of the rules another unseen set is needed.
