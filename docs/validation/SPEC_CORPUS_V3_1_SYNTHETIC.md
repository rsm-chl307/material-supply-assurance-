# SPEC corpus v3.1 — layout diversity, dispersion and holdout split (SYNTHETIC)

- **Task:** CA-056, stage 26 (`docs/development/26_SPEC_CORPUS_V3_P3.md`).
- **Decision:** Owner answers 1a and 2a, 2026-12-20 (ADR-031), after reviewing samples of v3.0.
- **Evidence class:** SYNTHETIC. All limits are assumptions (`DRAFT_SYNTHETIC_NOT_APPROVED`). Nothing here is expert-reviewed.

## 1. Why v3.1

The Owner's review of v3.0 and the agent's follow-up check found four problems:

1. **Long documents were long, but not complex.** In a 21-page v3.0 purchase spec, every CTQ was on page 21. The other pages were recombinations of twelve fixed sentences. No long v3.0 PDF had facts on 3 or more pages.
2. **The page mix was far from real documents.** 44 % of PDFs had one page and none had 40 pages or more. The 22-document public sample had 9 % and 23 %; that sample was picked for complexity, so it overstates long documents.
3. **Each genre had a single layout.** Documents of one genre shared the same skeleton, so an extractor tuned on them would overfit their format.
4. **No unseen-format test existed.** Nothing could show that an extractor generalises.

## 2. What changed

| Change | Implementation |
|---|---|
| Two to five layout families per genre (30 in total) | `spec_v3/layouts.py` `LAYOUTS`; each v3.0 builder is its genre's first family |
| Module bill-of-materials genre: one document covers all five materials | `spec_v3/bom.py`. The primary material gets the full table; the other four state their critical CTQs and delegate the rest to their purchase spec. Module-level data act as distractors |
| CTQs dispersed in long documents | Scattered clauses (the CTQ is stated in a general section; the table says "see clause 1.4.2"), annex tables reached by cross-reference, annex supersession, notes under tables, and requirement tables split from test-method tables |
| Varied filler with distractor numbers | `spec_v3/clauses.py`: 12 topics; each slot has its own plausible range; numbered subsections; values drawn once per subsection so a subsection does not contradict itself |
| Page mix | Tier- and instance-dependent section lengths; `small` now allows 60 pages |
| Holdout split | `--split holdout`: 6 of 30 layout families (20 %) appear only there. It uses its own default seed (1001), and every other holdout document uses an unseen family |
| Diversity metrics | `spec_v3/diversity.py`, written to `manifest.json` → `diversity` |

## 3. Results (`small`; dev seed 1, holdout seed 1001)

| Metric | v3.0 | v3.1 dev | v3.1 holdout |
|---|---|---|---|
| Documents (PDF / XLSX) | 135 (125 / 10) | 150 (145 / 5) | 150 (145 / 5) |
| PDF pages total / max | 609 / 30 | 1,478 / 47 | 1,444 / 47 |
| 1 page | 55 (44 %) | 42 (29 %) | 46 (32 %) |
| 2–9 pages | 50 (40 %) | 47 (32 %) | 46 (32 %) |
| 10–39 pages | 20 (16 %) | 49 (34 %) | 47 (32 %) |
| 40+ pages | 0 | 7 (5 %) | 6 (4 %) |
| Long PDFs (≥ 10 pages) with facts on ≥ 3 pages | 0 % | 43 % | 36 % |
| Median position of the first fact in long PDFs (0 = start, 1 = end) | 0.72 | 0.33 | 0.42 |
| Layout families used | 9 | 24 | 30 |
| Distinct structural signatures | n/a | 102 | 97 |
| Documents with a near-duplicate in their genre (Jaccard ≥ 0.9) | n/a | 2.7 % (all drawings) | 2.7 % (all drawings) |
| CTQ facts | 1,539 | 2,390 | 2,390 |
| STATED / NOT_STATED / DELEGATED / CONFLICT / PLACEHOLDER | 946 / 557 / 26 / 7 / 3 | 1,448 / 484 / 451 / 6 / 1 | 1,413 / 525 / 442 / 6 / 4 |
| Nuisance tags used | 41 | 55 | 57 |
| Locator check (`scripts/verify_spec_corpus_v3_locators.py`) | 1,034 / 0 missing | 1,987 / 0 missing | 1,941 / 0 missing |

Mean highest similarity to another document of the same genre (dev), lower = more varied:

| Genre | Layout families | Signatures | Mean max similarity |
|---|---|---|---|
| Supplier datasheet | 4 | 12 | 0.16 |
| Supplier catalogue | 2 | 13 | 0.26 |
| Supplier quality spec | 2 | 11 | 0.30 |
| Standard reference | 3 | 11 | 0.33 |
| Purchase spec | 2 | 15 | 0.35 |
| COA / certificate | 2 | 9 | 0.35 |
| Amendment notice | 3 | 3 | 0.36 |
| IQC standard | 3 | 11 | 0.36 |
| Module BOM spec | 1 | 15 | 0.42 |
| Drawing sheet | 2 | 2 | 0.67 |

The `standard` preset (650 documents per split, built with the final code) stays within the
60-page limit (max 47). Dev: 6,989 pages; bands 1 page 30.4 %, 2–9 28.8 %, 10–39 35.0 %, 40+
5.8 %; 342 structure signatures; 42.5 % of long PDFs carry facts on three or more pages.
Holdout: 6,767 pages; 32.6 / 29.3 / 33.0 / 5.1 %; 315 signatures. Locator check: dev 8,548 /
0 missing, holdout 8,422 / 0 missing. Its near-duplicate share is 9.9 % (dev) and 10.2 %
(holdout), almost all drawings (83 % of drawings) plus amendment notices without an amendment
(15–18 %). These are repeated issues of the same drawing or editorial notice, which is
realistic, but they add no new patterns.

The first standard-preset locator run found two values hard-broken across lines inside table
cells (`93` / `.5%` in CJK text of a narrow BOM column; `3.0×10^1` / `5` in a column exactly
one word wide). The renderer now keeps Latin and digit runs whole when wrapping CJK text and
floors each column at its longest word plus 1 pt; all four builds were regenerated and
re-checked after the fix.

Reproducibility: two builds in separate processes (different `PYTHONHASHSEED`) give
identical file hashes and manifests.

## 4. How to read these results

- **Page bands** compare the length mix with the target the Owner set after the v3.0 review: 10 pages or more about 35–40 %, 1 page about 25–30 %, some documents of 40 pages or more. Dev reaches 39 % / 29 % / 7 documents.
- **"Facts on ≥ 3 pages"** measures whether a reader must search the whole document. It rose from 0 % to 43 %: the value, the table pointing to it and any superseding annex now sit on different pages.
- **First-fact position** at 0.33 means the first CTQ appears about a third of the way in. In v3.0 it came after 72 % of the document, always in one technical section at the end.
- **Near-duplicate share and mean max similarity** use word 5-grams with digits masked, so changing values does not count as variety. Low numbers mean the wording and structure differ. Drawings stay similar because a drawing has a few dimensions and a title block.
- **The holdout split** is the generalisation test. Phase D development uses only the dev split. The holdout result must be reported separately, with seen and unseen layout families broken out (`layout_holdout` per document in the truth file).

## 5. Limitations

- Layout families are hand-written templates. 30 families are more varied than 9, but real suppliers use far more formats; the holdout tests unseen *templates*, not unseen *real* documents. Real-document generalisation is still measured only by the Public Document Benchmark.
- DELEGATED facts rose from 26 to 451. Most come from the BOM's blanket delegation ("all other requirements: as per SYN-PS-…"). Per-status scores must therefore be broken down by genre, or BOM delegations will dominate them.
- XLSX documents fell from 10 to 5, because the layout rotation selects the XLSX-capable families less often.
- Filler text comes from about 45 templates; long documents repeat sentence shapes. The distractor numbers are plausible but not drawn from real tenders.
- Nuisance and layout frequencies are design choices, not measured real-world rates.
- Scanned twins of v3.1 are reported in `SPEC_CORPUS_V3_SCAN_SYNTHETIC.md`.

## 6. Run configuration

```bash
cd packages/synthetic-data
uv run msa-synthetic corpus-v3 --out ../../data/synthetic/spec-corpus-v3-small-3.1.0
uv run msa-synthetic corpus-v3 --split holdout --out ../../data/synthetic/spec-corpus-v3-small-holdout-3.1.0
cd ../../modules/spec_compliance
.venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py ../../data/synthetic/spec-corpus-v3-small-3.1.0
```

Generator `msa-synthetic-data`, corpus version 3.1.0, register 3.0.0, seeds 1 (dev) and 1001 (holdout), `small` preset (3 suppliers per family, 3 instances per family and genre, 60 pages).
