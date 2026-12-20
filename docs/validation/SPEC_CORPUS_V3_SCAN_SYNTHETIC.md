# SPEC corpus v3 — scanned variants (Phase C) validation (SYNTHETIC)

- **Task:** CA-055. Owner approval 2026-12-20 (ADR-030 item 3a): Augraphy + Tesseract; scan all hard-tier and ~20 % of realistic-tier PDFs.
- **Dataset type:** SYNTHETIC. The degradation and the OCR errors are simulated on generated documents; they are not measured on real scans and say nothing about real-world OCR accuracy.
- **Run configuration:** `msa-synthetic corpus-v3-scan --seed 1 --source data/synthetic/spec-corpus-v3-small-3.0.0` → `data/synthetic/spec-corpus-v3-small-scan-3.0.0/` (git-ignored). Tools: Tesseract 5.5.0 (Debian `tesseract-ocr` 5.5.0-1+b1, `eng`/`chi_sim`/`chi_tra`), augraphy 8.2.6, opencv-python 5.1.0.95, pypdfium2 5.15.2, pytesseract 0.3.13, Pillow 13.0.0, numpy 2.5.5. `OMP_THREAD_LIMIT=1`.

## 1. Method

1. Select source PDFs: every hard-tier PDF (`heavy` profile: 150 dpi, rotation up to ±1.5°, ink bleed, photocopy noise, random low-ink lines, JPEG quality 35–50) and 20 % of realistic-tier PDFs chosen order-independently (`light`: 200 dpi, ±0.6°, paper texture, subtle noise, JPEG 60–80).
2. Rasterise each page with pypdfium2, rotate with Pillow, degrade with a seeded Augraphy pipeline.
3. OCR the degraded image with Tesseract (`--psm 3`; English, or English plus Simplified / Traditional Chinese by document language).
4. Write two PDFs per source: `-IMG` (images only, no text layer) and `-OCR` (images plus an invisible text layer placed per OCR line). Images are embedded as JPEG (quality 70); the `small` scan set is 221 MB.
5. Copy the source truth facts unchanged and add, per stated fact of the `-OCR` twin, `ocr_value_intact`: whether every value token of the fact survives in the OCR text of its pages (same token rules as the locator check). Per page, `ocr_page_similarity` is the difflib ratio between the normalised OCR text and the digital text layer.

OCR errors are never injected by hand; they are what Tesseract produces.

## 2. Results, corpus 3.1.0 (CA-056, seed 1, current)

Source: `data/synthetic/spec-corpus-v3-small-3.1.0` (dev split only; the holdout split is never scanned for development). Same profiles and tool versions as 3.0.0 (Tesseract 5.5.0, Augraphy 8.2.6). Build time 33 min on the local CPU.

| Measure | Value |
|---|---|
| Source PDFs scanned | 60 (heavy: hard tier; light: 20 % of realistic) |
| Scanned documents | 120 (60 image-only, 60 OCR text layer) |
| Pages | 764 per variant (3.0.0: 290); v3.1 sends more long documents to the hard tier |
| OCR page similarity, mean | heavy 0.874, light 0.912 |
| CTQ values intact after OCR | heavy 89.3 % of 646 facts; light 80.0 % of 80 facts |
| Locally stored size | 522 MB (git-ignored) |

Value survival by genre, heavy profile: quality spec 98.3 % (58), IQC standard 97.7 % (43), standard-like reference 93.8 % (48), drawing 92.3 % (13), datasheet 90.5 % (42), module BOM 90.1 % (282), catalogue 90.0 % (50), COA 86.7 % (30), purchase spec 85.7 % (56), amendment 41.7 % (24). Light profile: COA 46.2 % (13) and amendment 54.5 % (11) are the weak cells; the other light genres are 86–100 %.

Lowest layouts (both profiles): `AMD-REVTABLE` 44 % (34), `COA-TABLE` 62 % (21), `PS-ANNEX` 78 % (32), `CAT-MATRIX` 79 % (19). Dense revision and certificate tables with small cells are where Tesseract drops or merges values, as in 3.0.0.

Reading: the heavy rate is higher than in 3.0.0 mainly because module BOM documents (282 facts, mostly prose and wide tables) now dominate the heavy sample; it is a corpus-mix effect, not better OCR. Light-profile numbers rest on 80 facts and are noisy.

### Holdout scan twins (CA-058, ADR-033)

60 small-holdout sources (all hard, 20 % of realistic) → 120 twins, 854 pages per variant, scan seed 1001, 46 min; OCR page similarity heavy 0.862 / light 0.941; CTQ values intact heavy 83.6 % (635) / light 84.5 % (271). On the 110 twins whose source is in the fixed holdout (55 sources; 5 scanned sources were dev-identical and excluded): 84.0 % of 898 values intact, seen layouts 85.9 % (384), unseen layouts 82.5 % (514). Local size 637 MB (git-ignored). Score these once, with the fixed holdout; never use them for development.

## 2a. Results, corpus 3.0.0 (CA-055, superseded, kept as history)



| Measure | Value |
|---|---|
| Source PDFs scanned | 50 (heavy: hard tier; light: 20 % of realistic) |
| Scanned documents | 100 (50 image-only, 50 OCR text layer) |
| Pages | 290 per variant |
| OCR page similarity, mean | heavy 0.838, light 0.915 |
| CTQ values intact after OCR | heavy 86.6 % of 306 facts; light 86.8 % of 53 facts |
| By criticality (all profiles) | CRITICAL 86.7 % (128), MAJOR 86.5 % (208), MINOR 87.0 % (23) |
| By language (page similarity) | English 0.844, Simplified Chinese + English 0.791, Traditional Chinese + English 0.871 |

Value survival by genre, heavy profile: IQC standard 100 % (10), drawing 100 % (13), quality spec 98.3 % (58), standard-like reference 95.8 % (48), purchase spec 85.5 % (55), COA 81.8 % (22), datasheet 77.8 % (45), catalogue 73.1 % (52), amendment 1 of 3.

Value survival by nuisance carried by the fact (diagnostic): decimal comma 69 % (26), condition inside the label 70 % (43), distractor products 73 % (62), alternative unit 82 % (22), delegated value 80 % (20), prose value 86 % (22), class matrix 96 % (48), bilingual 95 % (75), full-width 94 % (102), strict bound 100 % (13).

Typical failures seen: dense numeric table cells dropped or merged with neighbouring columns; `±` read as `+`; digits misread (`2382 ±1.5` → `2302c01.5`); words joined (`Encapsulantfilm`).

## 3. Checks

| Check | Result |
|---|---|
| Image-only twins have no extractable text; OCR twins have text | pass (tests) |
| Truth facts identical to the digital source (ids, order, values) | pass (tests) |
| File hashes match the manifest | pass (tests) |
| Degradation deterministic for a seed, different for another seed | pass (tests) |
| Re-run of a subset gives byte-identical files that also match the full build | pass |
| Source corpus integrity verified against its manifest before scanning | built in (refuses on mismatch) |

## 4. How to read these results

- `ocr_value_intact` tells Phase D whether a CTQ value was still recoverable after OCR. A fact with `false` is one a correct extractor cannot read; the right behaviour is to report it as unreadable (NEEDS_REVIEW), never to guess.
- The light and heavy rates are close because the light sample is small (53 facts) and contains catalogues and COAs with dense tables. Page similarity separates the profiles more clearly.
- Per ADR-032 (option 1) the Phase D extractor runs no OCR: image-only twins must be reported as "no text layer; needs review", and the OCR twins test an extractor that trusts an existing, imperfect text layer.

## 5. Limitations

- Simulated degradation; real scans add stamps, signatures, handwriting, folds and photographed pages, which are not modelled.
- One OCR engine (Tesseract) and one configuration; the numbers describe this pipeline, not OCR in general.
- Byte-identical output requires the recorded tool versions.
- The amendment and IQC samples in the heavy profile are small.
- Locator pages are the source pages; the text layer's word positions are not word-level truth.
