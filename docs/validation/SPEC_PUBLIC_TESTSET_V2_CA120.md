# Second set of unseen public documents, labelled and locked (CA-120, 2026-12-25)

**State:** locked, not scored yet. Checks and prompt are frozen at commit `802bd86` (prompt 1.1.0). Evidence class: `PUBLIC_PROXY`. Files stay outside Git (`/workspace/spec-independent-testset/7-label-v2/label-final`), because the terms of 25 of 26 issuers are unclear.

| | |
|---|---|
| Documents | 26 PDFs of 26 issuers: glass 5, film 6, aluminium 5, TOPCon cell 5, junction box 5; 91 pages |
| Seen before | none; no hash or address in earlier lists |
| Items | 300: 109 stated, 72 unclear, 119 not stated |
| Worth of the stated values | `GUARANTEE` 71 (22 documents), `NOT_DECLARED` 23 (15), `TYPICAL` 15 (4) |
| `truth.jsonl` SHA-256 | `ad8b8a756231a7d84cad2c2fc3121831205bcd62054c4b1babf00a5b15f79373` |

## How it was labelled

1. A subagent collected the documents. Four others labelled them, so that two annotators worked on each document without seeing each other. None was told how the tested program works.
2. Agreement before any correction: 276 of 302 items (91.4 %). Worth was the same for 112 of the 114 items that both called stated.
3. The rules for a third judge were written before the comparison. The judge decided 26 items (A 9, B 16, neither 1) and 9 differences about the document, without seeing the resulting PASS or FAIL.
4. The judge checked 70 agreed items at random: no misread value. Three changed because of the added rules, which were applied to all items (12 changes in total).

Added rules: a single value measured under another condition than the usual one is `UNCLEAR`; two contradicting values are `UNCLEAR`; a process recommendation is `NOT_DECLARED`; a type or class stays `GUARANTEE` when the document calls its numbers typical.

## What the blind run will cover

| | Documents | Stated items |
|---|---:|---:|
| Sent to the AI | 21 | 68 (`GUARANTEE` 37, `NOT_DECLARED` 18, `TYPICAL` 13 in 4 documents) |
| Not sent: the program takes the document for a scan | 5 | 19 |
| Not sent: read by the rules, a conflict or a rule that needs a person | | 22 |

The pass rule (ADR-050) counts the 68 items sent; at least 34 must be shown right. **The report must also give the share of all 109 stated items,** because a user sees the whole document. The five documents are not repaired now: that would adapt the program to the test set.

Estimated cost of one run: US$0.027 likely, US$0.048 high, US$0.1214 reserved in the worst case.

## Limitations

- Annotators and judge are models of the same family, not specification experts. They can share mistakes.
- One annotator of glass and film opened the file with the buyer limits before labelling. The second annotator and the judge did not.
- `TYPICAL` rests on 4 documents; that class can move a lot with one document.
- The aluminium documents are alloy or extrusion datasheets, not finished PV frames.
- While counting what is sent, the main agent saw a few words of single rows (reasons why the rules stopped). Nothing was changed afterwards.
