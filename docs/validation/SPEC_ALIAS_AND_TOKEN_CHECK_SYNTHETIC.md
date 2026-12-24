# How much the names decide, and what the AI reads (SYNTHETIC)

- **Date / task:** 2026-12-24, CA-102. Owner questions: what a new material needs, and whether sending the whole document costs too much.
- **Evidence class:** SYNTHETIC, development corpus `spec-corpus-v3-small-3.2.0` (2,390 facts, 1,448 with a stated value). Nothing was tuned; the extractor stays 0.4.0.

## 1. Fewer names in the register

Same documents and code; only the names per item in the register were cut.

| Names per item | Status right | Value right | Wrong values |
|---|---:|---:|---:|
| All (about 2.7 English, 1.6 Chinese, plus the main name) | 99.5 % | 99.2 % | 1 |
| Main name, one more English, one Chinese | 78.7 % | 64.5 % | 7 |
| Main name only | 57.6 % | 30.2 % | 0 |

- A missing name mostly gives "not found", which goes to a person. A half-complete list can also give wrong values (7 of 942 values read), so the list of a new material must be tested before use.
- The corpus takes its wording from the same register, so both ends are exaggerated. The table shows the direction, not the accuracy on real documents.

## 2. What is bound to a material

No material code or item id was found in the code of `v3/`, `assessment/` or `llm_fallback/`. Material knowledge sits in data: `ctq_register.json` (items, names, units, limits, variants) and `assessment/plausible_ranges.json` (plausible ranges, spellings of categories). `v3/vocabulary.py` is shared by all materials. A unit the value parser does not know needs code (18 are known). **Correction, same day:** the shared contract does bind materials: `MaterialFamily` in `domain_contracts` lists the five families, and `assessment/requirements.py` uses it. A sixth material therefore needs a contract change.

## 3. Size and cost of a request

- The rules run first; only a document with open items is sent, once for all its items.
- Five standard samples (8 or 9 pages): 14,300 to 16,500 characters as JSON rows, 7,900 to 9,200 as plain numbered rows. **About 45 % of the document part is wrapping, not content.**
- Blind test CA-083: 90 documents, US$0.097, about **US$0.0011 per document**. 10,000 documents a month would be about US$11 at that size and price.
- Searching inside the document (CA-063): the right section is within 1,024 tokens for about 99 % of the stated facts, per item. With several open items the excerpts overlap and add up, and a missed exception cannot be seen. For short documents this saves little.
- Order of savings if volume grows: names learned from accepted answers (fewer calls), compact rows, skipping pages without a relevant section only for long documents, batch processing for work that can wait. A change of the request needs a new blind set (ADR-034, ADR-039).

## 4. Command

```bash
cd modules/spec_compliance
uv run --no-sync msa-spec v3-benchmark --corpus ../../data/synthetic/spec-corpus-v3-small-3.2.0 \
  --register <register with fewer aliases>.json --report out.md --json out.json --workers 5
```
