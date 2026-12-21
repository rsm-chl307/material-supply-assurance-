# SPEC v3: Word / CSV reading and material detection (SYNTHETIC)

- **Task:** CA-061 (SPEC MVP steps 1–2, ADR-034). **Date:** 2026-12-21.
- **Evidence class:** SYNTHETIC. Limits are assumptions (`DRAFT_SYNTHETIC_NOT_APPROVED`). Nothing here establishes accuracy on real supplier documents.
- **Extractor:** `spec-v3-extract-0.1.0` with the new DOCX / CSV readers. **Detector:** `material-detect-0.1.0`.
- **Cost:** zero (no API, no LLM, no OCR engine).

## 1. Datasets

| Corpus | Source | Documents | Notes |
|---|---|---:|---|
| `spec-corpus-v3-small-formats-3.2.0` | twins of `small-3.2.0` (dev) | 190 (130 DOCX, 60 CSV) | CSV encodings: cp950 2, UTF-8 BOM 38, UTF-8 20 |
| `spec-corpus-v3-small-holdout-formats-3.2.0` | twins of `small-holdout-3.2.0` | 190 (130 DOCX, 60 CSV) | same split of encodings |

Built by `msa-synthetic corpus-v3-formats` (formats 1.0.0). Each source document is rebuilt from the manifest seed and must reproduce its source SHA-256 before a twin is written. Locator verification (`scripts/verify_spec_corpus_v3_locators.py`): dev 2,423 value checks / 5,769 structure checks / 131 chains, holdout 2,356 / 5,477 / 67, **0 missing, 0 unresolved**.

## 2. Extraction on the twins (dev; development set)

`msa-spec v3-benchmark --corpus <small-formats>`; 2,847 facts.

| Slice | Facts | Status accuracy | Value accuracy | Wrong values |
|---|---:|---:|---:|---:|
| DOCX | 2,163 | 99.5 % | 99.4 % | 3 |
| CSV | 684 | 97.7 % | 96.8 % | 2 |
| All | 2,847 | 99.1 % | 98.8 % (precision 99.6 %) | 5 |

The CSV reader was tuned on this dev set (heading heuristic for single-cell records, header detection that ignores product codes). Weakest CSV layouts: DS-KV 90.3 %, COA-TRANSPOSED 92.1 % value accuracy. Section-path accuracy on CSV is lower (overall 93.2 %) because CSV carries no styling. The PDF / XLSX results of CA-060 are unchanged (small dev 99.2 %, challenge dev 97.7 %).

The holdout twins were **not** scored for extraction: extractor 0.2.0 (next task) will be scored on a new splits version that includes them.

## 3. Material detection

`msa-spec v3-material --corpus <dir> [--register <file>]`. `exact`: proposed set equals the truth families; `none`: nothing proposed (the user chooses).

Tuned on dev only; the detector source was then frozen and every holdout set scored once.

| Set | Documents | Exact | Wrong | None |
|---|---:|---:|---:|---:|
| small dev (PDF/XLSX) | 150 | 150 | 0 | 0 |
| small dev formats (DOCX/CSV) | 190 | 190 | 0 | 0 |
| standard dev | 650 | 650 | 0 | 0 |
| challenge dev | 30 | 30 | 0 | 0 |
| dev scan 3.1.0, OCR text layer | 60 | 52 | 8 | 0 |
| dev scan 3.1.0, image only | 60 | 0 | 0 | 60 |
| **holdout** small | 150 | 150 | 0 | 0 |
| **holdout** small formats | 190 | 190 | 0 | 0 |
| **holdout** standard | 650 | 650 | 0 | 0 |
| **holdout** challenge | 30 | 30 | 0 | 0 |
| **holdout** scan 3.2.0, OCR text layer | 60 | 50 | 8 | 2 |
| **holdout** scan 3.2.0, image only | 60 | 0 | 0 | 60 |

Multi-material documents (module bills of materials, 15 per small corpus, 65 per standard) are all exact on digital input. On OCR text, 7 of 9 holdout BOMs miss at least one family (the top family is still right for 9 of 9), and 3 of 51 single-material documents are wrong or empty. An image-only document always yields "no text layer: the user must choose the material", which the confirmation flow requires.

## 4. Confirmation flow

`MaterialSelection` (module-level; no persistence or identity yet): PROPOSED → CONFIRMED (named user accepts) or OVERRIDDEN (named user picks registered families; can be repeated). Refused: confirming an empty proposal, the `system` or an empty actor, naive timestamps, out-of-order events, unregistered families. Extraction may read `families_for_extraction()` only in a final state. Covered by `tests/test_v3_formats_material.py`.

## 5. Limitations

- All documents are generated. The DOCX twins come from python-docx: no text boxes, tracked changes, floating tables or embedded objects; two-column prose and charts become plain paragraphs. CSV twins follow the generator's layout. Real Word and CSV exports will be harder.
- The detector relies on the CTQ register aliases and family names; a material outside the register can never be proposed (by design the user picks from registered materials).
- The CSV heading heuristic (short capitalised single-cell lines) was tuned on dev and can mislabel short sentences.
- Run configuration: register `truth/ctq_register.json` of each corpus (scan corpora use their source register); workers = CPU default.
