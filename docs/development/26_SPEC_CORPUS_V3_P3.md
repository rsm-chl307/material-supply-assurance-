# 26 — SPEC corpus v3: CTQ register, public document benchmark, realistic corpus

## 1. Status and scope

- **Source:** Owner answers 1a–4a and 5 (2026-12-19) to `docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md` §7 (CA-052); plan P3 Spec Compliance.
- **Decisions applied:** 1a CTQ register defines "what the company cares most about" (target-list extraction); 2a nine genres, 1–60 pages, `small` (~135 documents) first, `standard` (~600) after validation; 3a scan/OCR realism approved in principle, exact packages and licences to be listed before installation (Phase C, not started); 4a keep public PDFs locally, git-ignored, with a committed ledger; 5 NY DPS document not needed, other relevant documents found instead.
- **Phase status:** A (CTQ register) done — CA-053. E (Public Document Benchmark, storage + ledger) done — CA-053. B (world model, nine genre builders, PDF/XLSX renderers, nuisances, truth, `small` preset; `standard` defined and smoke-built) done — CA-054. C (scanned variants: Augraphy degradation, Tesseract OCR, image-only and OCR-text-layer twins) done — CA-055, Owner approval 2026-12-20, ADR-030. D (CTQ-targeted extraction baseline and per-nuisance report) next.
- Everything is `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED` except the public documents, which are `PUBLIC_PROXY`. Nothing is expert-reviewed.

## 2. What was built

| Item | Path | Notes |
|---|---|---|
| CTQ register data | `packages/synthetic-data/src/synthetic_data/spec_v3/ctq_register.json` | 5 families, 58 CTQs (12/12/12/10/12), version 3.0.0 |
| Loader / validator | `packages/synthetic-data/src/synthetic_data/spec_v3/ctq.py` | `load_register`, `validate_register` (fail closed) |
| Package marker | `packages/synthetic-data/src/synthetic_data/spec_v3/__init__.py` | `CORPUS_VERSION = "3.0.0"` |
| Public document ledger | `docs/data/public_spec_document_ledger.json` | 22 documents, sha256, URL, access date, genre, text layer, terms, observed nuisances |
| Local benchmark copy | `data/public/spec_documents/` (git-ignored) | `PDB-*.pdf` plus `ledger.json`; never committed |
| Tests | `packages/synthetic-data/tests/test_spec_v3_ctq.py` | 6 tests |
| World model (B) | `spec_v3/world.py` | suppliers, products, guaranteed / typical / lot values, weak guarantees (~12 %), amendments |
| Document IR (B) | `spec_v3/ir.py` | `Doc`, `Block`, `Fact`; truth statuses and authorities |
| Phrasing (B) | `spec_v3/phrasing.py` | comparator wording, alternative units, decimal comma, full width, notation |
| Genre builders (B) | `spec_v3/genres.py` | nine genres, tiers, nuisance switchboard |
| Renderers (B) | `spec_v3/render_pdf.py`, `spec_v3/render_xlsx.py` | flowing PDF layout with page locators; XLSX with cell locators |
| Corpus build (B) | `spec_v3/build.py`, CLI `msa-synthetic corpus-v3` | presets, validation, truth files, manifest |
| Locator check (B) | `scripts/verify_spec_corpus_v3_locators.py` | independent pdfplumber/openpyxl check of truth locators |
| Tests (B) | `packages/synthetic-data/tests/test_spec_v3_corpus.py` | 15 tests |
| Scan variants (C) | `spec_v3/scan.py`, CLI `msa-synthetic corpus-v3-scan` | rasterise, degrade, OCR, image-only and OCR-layer twins, `ocr_value_intact` |
| Optional extra (C) | `packages/synthetic-data/pyproject.toml` `[project.optional-dependencies] scan` | augraphy, pytesseract, pypdfium2; system `tesseract-ocr` |
| Tests (C) | `packages/synthetic-data/tests/test_spec_v3_scan.py` | 8 tests; skip without the extra or Tesseract |

Each CTQ carries: id (`GL.TRANSMITTANCE`), English and Chinese aliases (the names real documents use), criticality (CRITICAL / MAJOR / MINOR), kind and comparator (MIN, MAX, RANGE, NOMINAL_TOL, CATEGORICAL, ATTESTATION), canonical unit, the synthetic buyer requirement, per-variant overrides or `null` = not applicable (AR durability does not apply to rear glass), a plausible supplier range for generating values, required context (band, condition, state, method), expected evidence type (COA, IQC, TYPE_TEST, CERT, MILL_CERT, DRAWING) and a public anchor pointing to ledger ids.

## 3. Methods and design decisions

- **Register as authored data, not code.** The CTQ list is what QA would own and review; JSON keeps it diffable and reviewable without reading Python.
- **Strings for numbers.** Limits keep their authored precision ("91.5", "1.0E15"); `Decimal` is used only for checks.
- **Fail-closed validation.** Status must stay draft, evidence class SYNTHETIC, ids unique and prefixed, every family has a CRITICAL CTQ, every applicable variant requirement fits its comparator. A broken register cannot produce a corpus.
- **Public anchors, not public values.** Anchors record which public document motivated a plausible range; the buyer limits themselves are assumptions. Tests check every anchor resolves to a ledger id.
- **Ledger in `docs/data/`, files in `data/public/`.** The ledger (URLs, hashes, terms) is metadata and safe to commit; the PDFs have unverified reuse rights (BHEL carries a confidentiality notice) and stay local.
- **Aluminium proxies.** No public frame specification with real limits was found; MIL-A-8625F (anodic coating, public release), the Hydro EN AW-6063 datasheet and utility aluminium standards serve as structural and range proxies and are labelled `ALUMINUM_FRAME_PROXY` / `ALUMINUM_PROXY`.

### Phase B design (CA-054)

- **Truth from the world, not from rules.** Builders copy values from the world model and record the authority (typical, guaranteed, requirement, reference class, option ticked, amended requirement, measured). Nothing computes pass / fail; conformance truth (`products.jsonl`, `guarantee_meets_base_requirement`) is a world-model flag. This removes the CA-051 limitation where the oracle shared the evaluator's precedence.
- **Truth describes the rendered file.** Blocks carry fact ids; the renderer records the page (PDF) or cell range (XLSX) where each fact landed. An independent pdfplumber check confirms the value tokens are on those pages.
- **One fact per applicable CTQ per document**, including `NOT_STATED`, so "the document does not say" is scored, not ignored. Statuses: STATED, NOT_STATED, DELEGATED (to a drawing number or a standard), CONFLICT (two values in one document), PLACEHOLDER ("??", "Bidder to specify").
- **Tiers rotate across families and genres** so that tier, supplier writing style and language are not confounded; every family × genre has a clean, a realistic and a hard document.
- **Fonts.** Vera for Latin text, Adobe CID STSong-Light (shipped with reportlab) for Chinese and checkbox squares, chosen per character run; both extract as Unicode. No new dependency.
- **Cross-document links are real.** Purchase specifications delegate dimensions to drawing numbers that exist in the corpus; amendment notices patch the purchase-spec clause and carry an effective date; `requirements.jsonl` holds the resolved buyer requirement per CTQ and variant.
- **Realistic length comes from realistic padding**: commercial terms, documentation annexes, company profiles, sampling tables. It buries the technical content as in real tenders (D7).
- **Order-independent seeds** (`rng_for(seed, purpose, entity)`) keep every document stable when other documents are added.

### Phase C design (CA-055)

- **Optional extra, not a base dependency.** The scan tools are heavy (OpenCV, scikit-image, numba) and need a system package. They sit in the `scan` extra; CI's `uv sync --locked` leaves them out and the scan tests skip. The base corpus never depends on Tesseract.
- **Separate command and directory.** `corpus-v3-scan` reads a finished corpus, verifies every source hash, and writes a new directory. The digital originals remain the paired twins.
- **OCR errors are produced, not injected.** Tesseract reads the degraded image; whatever it gets wrong is the error. Truth values stay those of the world model; `ocr_value_intact` records whether the value survived, so Phase D can separate OCR loss from extraction mistakes.
- **Line-based text layer.** Words are placed with the median height and baseline of their OCR line; per-word boxes inflated by noise otherwise made pdfplumber interleave neighbouring lines.
- **JPEG images.** Pages are embedded as JPEG (quality 70) like real scans; a lossless first build was 700 MB.
- **Determinism.** Per-page seeds from `rng_for`, single-threaded Tesseract; the manifest records every tool version.
- **Augraphy cache.** Augraphy writes its last 30 input images to `./augraphy_cache`. `degrade` runs it inside a temporary working directory so no page image lands in the repository; none of the augmentations used (unlike bleed-through, page border, book binding) reads that cache, so pages stay independent.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run pytest -q tests/test_spec_v3_ctq.py
uv run python -c "from synthetic_data.spec_v3.ctq import load_register; print(load_register().count)"
scripts/check_all.sh   # from the repository root
```

Phase B:

```bash
cd packages/synthetic-data
uv run pytest -q tests/test_spec_v3_corpus.py
uv run msa-synthetic corpus-v3 --seed 1 --out ../../data/synthetic/spec-corpus-v3-small-3.0.0
cd ../../modules/spec_compliance
.venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py ../../data/synthetic/spec-corpus-v3-small-3.0.0
```

Phase C (needs `uv sync --extra scan` and `apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim tesseract-ocr-chi-tra`; about 18 minutes for `small`):

```bash
cd packages/synthetic-data
uv run pytest -q tests/test_spec_v3_scan.py
uv run msa-synthetic corpus-v3-scan --source ../../data/synthetic/spec-corpus-v3-small-3.0.0 \
    --out ../../data/synthetic/spec-corpus-v3-small-scan-3.0.0
```

Rebuilding the local benchmark copy: download each ledger URL into an isolated directory, verify the sha256 against the ledger, and copy it to `data/public/spec_documents/<document_id>.pdf`.

## 5. Results and evidence

- Register: 58 CTQs, all validated (SYNTHETIC).
- Public Document Benchmark: 22 PDFs, 1–69 pages; text layer FULL 18, PARTIAL 3, NONE 1 (Jolywood catalogue needs OCR). Languages: English 19, Chinese+English 2, Traditional Chinese 1. Evidence: `PUBLIC_PROXY`, agent-annotated.

- Corpus `small` (CA-054): 135 documents, 609 PDF pages (1–30 per document), 10 XLSX, 1,539 CTQ facts, 41 nuisance tags; locator check 1,034 / 0 missing. Full results and the real-vs-synthetic coverage map: `docs/validation/SPEC_CORPUS_V3_SMALL_SYNTHETIC.md` (SYNTHETIC).

- Scan variants (CA-055): 50 sources → 100 scanned documents, 290 pages per variant; mean OCR page similarity heavy 0.838 / light 0.915; CTQ values intact after OCR 86.6 % (heavy) / 86.8 % (light). Report: `docs/validation/SPEC_CORPUS_V3_SCAN_SYNTHETIC.md` (SYNTHETIC).

## 6. Limitations and open items

- Buyer limits are assumptions, not QA-approved; anchors come from supplier claims and tender texts, not standards (standard full texts are paywalled).
- The ledger's terms field mostly reads "unverified"; the documents are for local structural analysis only.
- Observed-nuisance tags are one agent's reading, not a second-annotator or expert review.
- Phase B: digital text layer only; some nuisances are rare in `small` (chart beside table, two-column prose, ordering code); `standard` reaches 46 pages, below the approved 60-page ceiling; padding text is generic.
- Phase C: simulated degradation only (no stamps, handwriting, photographs); one OCR engine; byte identity needs the recorded tool versions; `check_all.sh` (like CI) does not run the scan tests, which must be run after `uv sync --extra scan`.
- Phase D (extraction baseline) not yet built.

## 7. Handover notes

- Change the register only through `ctq_register.json`, then run the tests and regenerate the corpus.
- Add a nuisance by tagging it in the builder (`ctx.on(...)` or the fact's `nuisances`) so it reaches truth and the manifest; add a ledger mapping in the validation report.
- Any new glyph must render through `render_pdf.runs`; a character neither font can show fails closed.
- Phase D should score against `truth/documents.jsonl` and treat ROTATED_TEXT facts as reversed text, as real drawings do. For scanned twins, a fact with `ocr_value_intact: false` must come out as unreadable / NEEDS_REVIEW, never as a guessed value.
- `scripts/check_all.sh` runs `uv sync --locked`, which removes the `scan` extra; re-run `uv sync --extra scan` before the scan tests.
- Keep `data/public/spec_documents/` out of Git; public documents must never enter `msa_dev` (synthetic-only).
- Phase C needs the Owner to approve an exact package and licence list before anything is installed.

## 8. Commits

- CA-053 (Phase A + E): `ec4477b`.
- CA-054 (Phase B): `e03c933`.
- CA-055 (Phase C): this commit.
