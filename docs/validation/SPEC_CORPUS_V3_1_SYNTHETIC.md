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

## 3a. Coverage audit, challenge batches and pinned splits (CA-058, ADR-033)

A read-only audit counted coverage from the generated truth and manifests. All six corpora passed integrity checks (manifest files present, SHA-256 equal, truth equal to manifest, no extra files, unique doc ids). Findings that drove the expansion:

- **Leakage:** 11 small-holdout documents (50 in standard) are byte-identical to dev documents: drawing sheets and one amendment notice, which do not depend on the world seed. Doc ids repeat across splits, so documents must be keyed by corpus, doc id and SHA-256.
- **Thin states:** PLACEHOLDER 1 fact (small dev); no value without a written unit; no reference to a missing attachment; DELEGATED is 440 of 451 a single BOM sentence; XLSX 5 documents with only STATED / NOT_STATED.
- **OCR:** no scanned holdout.

Expansion (no existing corpus regenerated): two challenge batches (`V3C-dev-2001`, `V3C-holdout-3001`, 30 documents each) and scan twins of the small holdout (scan seed 1001). Before and after:

| Set | docs | xlsx | STATED | NOT_STATED | DELEGATED | CONFLICT | PLACEHOLDER | MISSING_ATTACHMENT | UNIT_MISSING | xlsx DELEGATED | xlsx PLACEHOLDER | unseen-layout challenge facts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dev, before (small dev) | 150 | 5 | 1448 | 484 | 451 | 6 | 1 | 0 | 0 | 0 | 0 | 0 |
| dev, after (+ challenge dev) | 180 | 15 | 1621 | 567 | 504 | 6 | 31 | 41 | 32 | 15 | 10 | 0 |
| holdout, before (small holdout) | 150 | 5 | 1413 | 525 | 442 | 6 | 4 | 0 | 0 | 0 | 0 | 4 |
| holdout, after (fixed holdout + challenge) | 188 | 10 | 1638 | 615 | 492 | 13 | 55 | 50 | 30 | 10 | 10 | 105 |
| regression set | 39 | 9 | 264 | 154 | 50 | 6 | 14 | 15 | 12 | 5 | 3 | 0 |

Pinned splits (`docs/data/spec_v3_benchmark_splits.json`): regression set 39 documents (24 dev layout families, all five families and three tiers, 9 XLSX, all rare-state documents, 10 challenge documents); fixed synthetic holdout 158 (139 small-holdout documents after excluding 11 dev-identical ones, 11 standard-holdout genre top-ups, 8 standard-holdout CONFLICT documents), 60 of them on unseen layouts; holdout challenge 30 (25 on unseen layouts); holdout OCR 110 scan twins. No holdout document is byte-identical to any dev-side document, and the regression set and holdout are disjoint.

Locator verification (PLACEHOLDER tokens now included): small dev 1,988 / 0 missing; small holdout 1,945 / 0; standard dev 8,555 / 0; standard holdout 8,437 / 0; challenge dev 264 / 0; challenge holdout 284 / 0.

Holdout scan twins: 60 small-holdout sources (all hard, 20 % of realistic) → 120 twins, 854 pages per variant, scan seed 1001, 46 min; OCR page similarity heavy 0.862 / light 0.941; CTQ values intact heavy 83.6 % (635) / light 84.5 % (271). On the 110 twins whose source is in the fixed holdout (55 sources; 5 scanned sources were dev-identical and excluded): 84.0 % of 898 values intact, seen layouts 85.9 % (384), unseen layouts 82.5 % (514). Local size 637 MB (git-ignored).

A latent generator bug was found while verifying the challenge batch: the datasheet typical-value column could choose an alternative unit independently of its unit cell (`mΩ` shown next to a value in Ω). The fix keeps the RNG sequence; the persisted small corpora and the standard holdout are byte-identical after it, one standard-dev document (`V3-AF-DS-07-S01`) changed with identical truth, and the standard corpora are persisted from the corrected build.

Not covered (larger changes, deferred): Traditional-Chinese-only documents (the public benchmark has one), a full-revision supersession chain, a blur profile, and separate unit-corruption scoring for OCR.

## 3b. v3.2: section paths, anchors and reference chains (CA-059, ADR-032 items 2–3)

Corpus version 3.2.0 adds citation truth without changing any rendered text. An annotation pass runs after rendering, over the IR in document order:

- `locations` per fact: the heading path (`section`) and an anchor: `table_row` (table caption and row label), `clause` (`3.4`, `A.2.1`), `note` (`Note 2`), `checklist`, `paragraph`, or `drawing` (drawings have no headings);
- `references` per fact: `POINTER` (text that sends the reader to the value, with `points_to`), `SUPERSEDED` (an annex row replaced by a later override), `CONTEXT` (the method row of a split requirement/method table) and `AMENDS` (document-level link from an amendment notice). Each reference carries its own pages or cells, recorded by the renderers.

| Corpus (3.2.0) | docs | locator checks | structure checks | POINTER chains resolved | reference roles |
|---|---:|---:|---:|---:|---|
| small dev | 150 | 1,988 / 0 missing | 5,003 / 0 missing | 131 / 131 | POINTER 131, SUPERSEDED 4, AMENDS 8 |
| small holdout | 150 | 1,945 / 0 | 4,795 / 0 | 67 / 67 | POINTER 67, SUPERSEDED 2, CONTEXT 99, AMENDS 8 |
| standard dev | 650 | 8,555 / 0 | 21,536 / 0 | 578 / 578 | POINTER 578, SUPERSEDED 21, AMENDS 8 |
| standard holdout | 650 | 8,437 / 0 | 20,883 / 0 | 354 / 354 | POINTER 354, SUPERSEDED 12, CONTEXT 346, AMENDS 8 |
| challenge dev | 30 | 264 / 0 | 576 / 0 | 14 / 14 | POINTER 14 |
| challenge holdout | 30 | 284 / 0 | 522 / 0 | 0 | CONTEXT 50 |

Structure checks (independent, `scripts/verify_spec_corpus_v3_locators.py`): every section heading appears on or before the fact's last page (XLSX: in the workbook); the anchor label is on the value pages; the table caption on or before them; each reference's text (first six words) is on its own pages or cells; each `POINTER` chain resolves hop by hop (`points_to`) to a location label, including two-hop chains (clause → Table A.n → scattered clause or annex override). No fact is left `unplaced`.

A generator defect was found while building the Phase D baseline: the CAT-MATRIX and DS-COLUMNS layouts could write an alternative-unit value (for example `max. 2000`, in µm) under a canonical unit cell (`mm`). The value cell now carries its own unit when it differs from the unit cell; the RNG sequence is unchanged. Changed documents: small dev 2 (`V3-EN-CAT-01-S01`, `V3-GL-CAT-02-S02`), small holdout 1, standard dev 10, standard holdout 8, challenge none; truth values are unchanged. Apart from these, the rendered PDF and XLSX bytes of 3.2.0 are identical to 3.1.0 (150/150 small dev, 150/150 small holdout, 30/30 and 30/30 challenge before the fix).

Manifest SHA-256 prefixes (full values in the splits file v2.0.0): small dev `01371736398f7122`, small holdout `20d5bc193046381e`, standard dev `ec1b27fc0e6f7685`, standard holdout `af166c4d2fe28570`, challenge dev `a646a27d46a22287`, challenge holdout `170ca04b8bffe831`.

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
uv run msa-synthetic corpus-v3-challenge --split dev --out ../../data/synthetic/spec-corpus-v3-challenge-dev-3.1.0
uv run msa-synthetic corpus-v3-challenge --split holdout --out ../../data/synthetic/spec-corpus-v3-challenge-holdout-3.1.0
uv run msa-synthetic corpus-v3-scan --source ../../data/synthetic/spec-corpus-v3-small-holdout-3.1.0 --seed 1001 \
    --out ../../data/synthetic/spec-corpus-v3-small-holdout-scan-3.1.0
uv run msa-synthetic corpus-v3-splits --dev <small dev> --std-dev <standard dev> --holdout <small holdout> \
    --std-holdout <standard holdout> --challenge-dev <..> --challenge-holdout <..> --holdout-scan <..> --out <new file>
```

v3.2 (CA-059): the same commands with `-3.2.0` directory names (standard: `--preset standard`); then `verify_spec_corpus_v3_locators.py` on each directory (prints `checks=… missing=0` and `structure_checks=… missing=0 chains=… unresolved=0`).

Generator `msa-synthetic-data`, corpus version 3.1.0 (3.2.0 for §3b), register 3.0.0, seeds 1 (dev) and 1001 (holdout), `small` preset (3 suppliers per family, 3 instances per family and genre, 60 pages).
