# 26 — SPEC corpus v3: CTQ register, public document benchmark, realistic corpus

## 1. Status and scope

- **Source:** Owner answers 1a–4a and 5 (2026-12-19) to `docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md` §7 (CA-052); plan P3 Spec Compliance.
- **Decisions applied:** 1a CTQ register defines "what the company cares most about" (target-list extraction); 2a nine genres, 1–60 pages, `small` (~135 documents) first, `standard` (~600) after validation; 3a scan/OCR realism approved in principle, exact packages and licences to be listed before installation (Phase C, not started); 4a keep public PDFs locally, git-ignored, with a committed ledger; 5 NY DPS document not needed, other relevant documents found instead.
- **Phase status:** A (CTQ register) done — CA-053. E (Public Document Benchmark, storage + ledger) done — CA-053. B (world model, nine genre builders, PDF/XLSX renderers, nuisances, truth, `small` preset; `standard` defined and smoke-built) done — CA-054. C (scanned variants: Augraphy degradation, Tesseract OCR, image-only and OCR-text-layer twins) done — CA-055, Owner approval 2026-12-20, ADR-030. **v3.1** (layout families, module BOM genre, CTQ dispersion, page mix, diversity metrics, holdout split) done — CA-056, Owner answers 1a and 2a 2026-12-20, ADR-031. Coverage audit, challenge batches and pinned splits done — CA-058, ADR-033. **v3.2** (section paths, anchors and reference chains in the truth) done — CA-059, ADR-032 items 2–3. D (CTQ-targeted extraction baseline) — CA-060; it develops on the dev split and the regression set only.
- Everything is `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED` except the public documents, which are `PUBLIC_PROXY`. Nothing is expert-reviewed.

## 2. What was built

| Item | Path | Notes |
|---|---|---|
| CTQ register data | `packages/synthetic-data/src/synthetic_data/spec_v3/ctq_register.json` | 5 families, 58 CTQs (12/12/12/10/12), version 3.0.0 |
| Loader / validator | `packages/synthetic-data/src/synthetic_data/spec_v3/ctq.py` | `load_register`, `validate_register` (fail closed) |
| Package marker | `packages/synthetic-data/src/synthetic_data/spec_v3/__init__.py` | `CORPUS_VERSION = "3.0.0"` |
| Public document ledger | `docs/data/public_spec_document_ledger.json` | 22 documents, sha256, URL, access date, genre, text layer, terms, observed nuisances |
| Local benchmark copy | `data/public/spec_documents/` (git-ignored) | `PDB-*.pdf` plus `ledger.json`; never committed. Three files removed and one added on 2026-12-23 (CA-097, `docs/data/PUBLIC_SPEC_REFERENCE_NOTES.md`) |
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
| Layout families (v3.1) | `spec_v3/layouts.py` | `LAYOUTS` (30 families in 10 genres), `HOLDOUT_LAYOUTS` (6), `pick_layout`, dispersion helpers |
| Module BOM genre (v3.1) | `spec_v3/bom.py` | `BUYER_MODULE_SPEC`: one document, five materials; `Doc.families`, `Doc.target_variants` |
| Section helpers (v3.1) | `spec_v3/sections.py`, `spec_v3/clauses.py` | page budgeting (`pages_for`, `fill`), cover block; distractor clause bank with numbered subsections. Kept apart from `layouts` so `bom` imports without a cycle |
| Clause bank (v3.1) | `spec_v3/clauses.py` | 12 topics, slot-specific ranges, numbered subsections |
| Scattered clauses (v3.1) | `spec_v3/genres.py` `plan_scatter` / `emit_scatter` / `scatter_statement` | CTQ stated in a general section, table cites the clause number |
| Diversity metrics (v3.1) | `spec_v3/diversity.py` | structure signatures, near-duplicate share, fact dispersion, page bands |
| Tests (v3.1) | `packages/synthetic-data/tests/test_spec_v3_layouts.py` | 13 tests; `test_spec_v3_corpus.py` updated to 150 documents and multi-material facts |
| Citation truth (v3.2) | `spec_v3/anchors.py` | `annotate(doc)` after rendering: `Fact.locations` (section path + anchor), `Fact.references` (POINTER / SUPERSEDED / CONTEXT / AMENDS) |
| Locator hooks (v3.2) | `spec_v3/render_pdf.py`, `spec_v3/render_xlsx.py`, `spec_v3/ir.py` | renderers record pages / cells per block and table row in `Doc.block_locs`; `Block.refs` / `row_refs` tag pointing text. Rendered output unchanged |
| Verifier (v3.2) | `scripts/verify_spec_corpus_v3_locators.py` | adds structure checks (sections, anchors, captions, reference text) and chain resolution |
| Tests (v3.2) | `packages/synthetic-data/tests/test_spec_v3_anchors.py` | 7 tests |
| Pinned splits v2.0.0 | `docs/data/spec_v3_2_benchmark_splits.json` | pins the 3.2.0 corpora and holdout scan; same document selection as v1.0.0 (kept unchanged) |
| Extraction baseline (D) | `modules/spec_compliance/src/spec_compliance/v3/` | `reader.py`, `values.py`, `register.py`, `extract.py`, `score.py`, `benchmark.py`; version `spec-v3-extract-0.1.0` (0.2.0 in stage 27, CA-062); module-local output (no contract change) |
| CLI (D) | `msa-spec v3-benchmark` | `--corpus [--register] [--splits --set --corpus-key] --report [--json] [--workers]` |
| Tests (D) | `modules/spec_compliance/tests/test_v3_extract.py` | 24 tests; generate a 4-genre corpus at test time |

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

### v3.1 design (CA-056)

- **Layout families, not more instances.** Each genre has two to five families written as separate builders. They share the world model, the phrasing and the truth helpers, so truth semantics stay identical across layouts. Rotation uses `(i + k·family) mod n` with k = 2 for three-family genres; otherwise layout would follow tier one-to-one.
- **Dispersion is structural.** A long document now spreads its CTQs: a general section states the value and the table cites the clause; annex tables are reached by cross-reference; a later annex supersedes a value, and truth is the superseding value; notes under tables carry values; requirement and test-method tables are joined only by item number. Truth pages follow the value, not the pointer.
- **Module BOM genre.** Real module specifications cover several materials in one file. The primary material gets the full table; the others state their critical CTQs, and a single sentence delegates the rest to their purchase spec. That sentence is recorded as DELEGATED with its target. Module data (size, system voltage, fuse rating, loads) are distractors that share units with CTQs.
- **Filler that does not contradict itself.** Slot values are drawn once per subsection and each template is used at most once in it. Distractor numbers have plausible ranges, so no "1000 dB(A)".
- **Holdout split by layout family plus seed.** The six holdout families are DS-PROSE, CAT-CARDS, QS-SPLIT, PS-GTP, COA-MULTILOT and BOM-ANNEX. They never appear in the dev split. The holdout split uses an unseen family for every other document and keeps seen families for comparison; `layout_holdout` in each truth record allows a seen/unseen breakdown.
- **Metrics from the IR.** Diversity is computed from the document blocks after rendering (page locators known). Shingles are hashed with BLAKE2b, so manifests are identical across processes.

### Coverage audit, challenge batches and pinned splits (CA-058, ADR-033)

- **Audit before generating.** A read-only script counted coverage from the generated truth and manifests (not from generator capabilities). Gaps: PLACEHOLDER 1 fact; no missing unit; no reference to a missing attachment; XLSX 5 documents with two states; no scanned holdout; and dev/holdout share byte-identical drawings and an amendment notice (seed-independent buyer documents) plus every doc id.
- **Challenge batches, not a new corpus.** `spec_v3/challenge.py` builds documents with the existing layout builders for seeds 2001 (dev) and 3001 (holdout), renames them (`V3CD-` / `V3CH-`), then rewrites chosen value slots (table cells or dot-leader lines that hold exactly one fact's canonical value) before rendering. Transforms: placeholder token, "see Annex F" with no Annex F, unit removed when the row and its header have it nowhere else. State meanings are unchanged; the renderer still records the locators.
- **Pinned splits.** `spec_v3/splits.py` selects the regression set and fixed holdout as a pure function of truth records, excludes holdout documents byte-identical to any dev-side document, and pins source manifest hashes. Documents are keyed by corpus, doc id and SHA-256. The output `docs/data/spec_v3_benchmark_splits.json` is immutable; a change is a new splits version.
- **Verifier.** PLACEHOLDER facts are now checked: their token must appear at the locator.
- **Latent bug fixed.** The datasheet typical-value column could pick an alternative unit independently of its unit cell (`mΩ` next to a value in Ω). The fix rewrites the value only when the two units differ and keeps the RNG sequence, so the persisted small corpora and the standard holdout are byte-identical; one standard-dev document changed (truth unchanged).

### v3.2 design (CA-059, ADR-032 items 2–3)

- **Annotate after rendering.** Locations need page numbers, which exist only after layout. `anchors.annotate` walks the IR in document order with a heading stack and the current table caption, so the section path is what a reader sees, not a generator label.
- **Tags, not text changes.** Builders mark the blocks or table rows that point to a value (`refs`, `row_refs`); the renderers record where each block and row landed. No rendered string changed, so v3.1 evaluation inputs stay valid; byte identity with 3.1.0 was checked before the CAT-MATRIX / DS-COLUMNS unit fix.
- **Roles.** POINTER (with `points_to`, so chains can be followed hop by hop), SUPERSEDED (annex override), CONTEXT (split method table), AMENDS (cross-document; no page). Truth pages still follow the value, not the pointer.
- **Fail visible.** A fact without a location gets anchor kind `drawing` or `unplaced`; the verifier and tests count `unplaced` (zero in every 3.2.0 corpus).
- **Generator fix.** CAT-MATRIX and DS-COLUMNS wrote alternative-unit values under the canonical unit cell; the value cell now carries its own unit when they differ (RNG unchanged; 2 small-dev documents changed).

### Phase D design (CA-060)

- **Deterministic first (AGENTS.md §5).** A rule-based baseline sets the floor that any RAG / LLM extractor (gated, V8) must beat on the same pinned splits, and it can never be the source of an unexplained number.
- **Register by path.** The extractor reads the CTQ register file, never generator code. Register values are used only to break ties between CTQs sharing a label and to flag a unit-less value whose scale is off.
- **Refuse rather than guess.** NEEDS_REVIEW for no text layer, bare numbers where a limit is expected, unit missing with an off-scale magnitude, ambiguous OCR columns, garbled OCR categories, and unresolved internal pointers. Wrong values are the safety metric.
- **Citations as evidence, scored apart from values.** Each STATED value carries page / cells, section path, anchor and quote; chains carry POINTER / SUPERSEDED locations so a reviewer can follow "see clause".
- **OCR text layer detected by layout** (text over a page-sized image). Bilingual OCR table records are merged into one row so the English label can be matched.
- **Discipline.** Tuned on small dev, challenge dev and the regression set only. The extractor source hash was recorded, and the holdout sets were scored once (`docs/validation/SPEC_CORPUS_V3_PHASE_D_SYNTHETIC.md`).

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

v3.1 (dev and holdout; seeds default to 1 and 1001):

```bash
cd packages/synthetic-data
uv run pytest -q tests/test_spec_v3_layouts.py tests/test_spec_v3_corpus.py
uv run msa-synthetic corpus-v3 --out ../../data/synthetic/spec-corpus-v3-small-3.1.0
uv run msa-synthetic corpus-v3 --split holdout --out ../../data/synthetic/spec-corpus-v3-small-holdout-3.1.0
cd ../../modules/spec_compliance
.venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py ../../data/synthetic/spec-corpus-v3-small-3.1.0
```

Phase C (needs `uv sync --extra scan` and `apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim tesseract-ocr-chi-tra`; about 18 minutes for `small` 3.0.0, 33 minutes for 3.1.0):

```bash
cd packages/synthetic-data
uv run pytest -q tests/test_spec_v3_scan.py
uv run msa-synthetic corpus-v3-scan --source ../../data/synthetic/spec-corpus-v3-small-3.1.0 \
    --out ../../data/synthetic/spec-corpus-v3-small-scan-3.1.0
```

Coverage expansion (CA-058; standard corpora, challenge batches, holdout scan, pinned splits). Every output directory must be new; compare each `manifest.json` SHA-256 with `docs/data/spec_v3_benchmark_splits.json` `sources`:

```bash
cd packages/synthetic-data
D=../../data/synthetic
uv run msa-synthetic corpus-v3 --preset standard --out $D/spec-corpus-v3-standard-3.1.0
uv run msa-synthetic corpus-v3 --preset standard --split holdout --out $D/spec-corpus-v3-standard-holdout-3.1.0
uv run msa-synthetic corpus-v3-challenge --split dev --out $D/spec-corpus-v3-challenge-dev-3.1.0
uv run msa-synthetic corpus-v3-challenge --split holdout --out $D/spec-corpus-v3-challenge-holdout-3.1.0
uv run msa-synthetic corpus-v3-scan --source $D/spec-corpus-v3-small-holdout-3.1.0 --seed 1001 \
    --out $D/spec-corpus-v3-small-holdout-scan-3.1.0          # about 46 minutes
uv run pytest -q tests/test_spec_v3_challenge.py
```

v3.2 (CA-059): rebuild with `-3.2.0` directory names (same commands and seeds as above, plus the challenge batches), then run the verifier on each; it must print `missing=0` for locators and structure and `unresolved=0` for chains:

```bash
cd modules/spec_compliance
for x in small small-holdout standard standard-holdout challenge-dev challenge-holdout; do
  .venv/bin/python -I ../../scripts/verify_spec_corpus_v3_locators.py ../../data/synthetic/spec-corpus-v3-$x-3.2.0
done
```

Phase D (CA-060), from `modules/spec_compliance`: the full command list is in `docs/validation/SPEC_CORPUS_V3_PHASE_D_SYNTHETIC.md` §6. Scan corpora have no register copy; pass `--register <source corpus>/truth/ctq_register.json`.

```bash
uv run pytest -q tests/test_v3_extract.py
uv run --no-sync msa-spec v3-benchmark --corpus ../../data/synthetic/spec-corpus-v3-small-3.2.0 --report /tmp/dev.md
```

Rebuilding the local benchmark copy: download each ledger URL into an isolated directory, verify the sha256 against the ledger, and copy it to `data/public/spec_documents/<document_id>.pdf`.

## 5. Results and evidence

- Register: 58 CTQs, all validated (SYNTHETIC).
- Public Document Benchmark: 22 PDFs, 1–69 pages; text layer FULL 18, PARTIAL 3, NONE 1 (Jolywood catalogue needs OCR). Languages: English 19, Chinese+English 2, Traditional Chinese 1. Evidence: `PUBLIC_PROXY`, agent-annotated.

- Corpus `small` (CA-054): 135 documents, 609 PDF pages (1–30 per document), 10 XLSX, 1,539 CTQ facts, 41 nuisance tags; locator check 1,034 / 0 missing. Full results and the real-vs-synthetic coverage map: `docs/validation/SPEC_CORPUS_V3_SMALL_SYNTHETIC.md` (SYNTHETIC).

- Corpus v3.1 (CA-056): dev 150 documents, 1,478 PDF pages (1–47), 2,390 facts; page mix 1 page 29 %, 2–9 32 %, 10–39 34 %, 40+ 5 %; long PDFs with facts on 3 or more pages 43 % (v3.0: 0 %); 102 structural signatures; near-duplicate share 2.7 % (drawings only); locator check 1,987 / 0 missing. Holdout (seed 1001) 150 documents, 60 in unseen families, locator check 1,941 / 0 missing. Report: `docs/validation/SPEC_CORPUS_V3_1_SYNTHETIC.md` (SYNTHETIC).

- Scan variants (CA-055, 3.0.0, superseded): 50 sources → 100 scanned documents, 290 pages per variant; mean OCR page similarity heavy 0.838 / light 0.915; CTQ values intact after OCR 86.6 % (heavy) / 86.8 % (light). Report: `docs/validation/SPEC_CORPUS_V3_SCAN_SYNTHETIC.md` (SYNTHETIC).
- Scan variants of 3.1.0 (CA-056, current): 60 sources → 120 scanned documents, 764 pages per variant; mean OCR page similarity heavy 0.874 / light 0.912; CTQ values intact 89.3 % heavy (646) / 80.0 % light (80). Weakest: amendment revised tables and COA tables. Same report, §2.
- v3.2 (CA-059): six 3.2.0 corpora, 0 missing locators and structure checks (small dev 1,988 / 5,003; standard dev 8,555 / 21,536), all POINTER chains resolved (small dev 131, standard dev 578, small holdout 67, standard holdout 354, challenge dev 14). Report: `docs/validation/SPEC_CORPUS_V3_1_SYNTHETIC.md` §3b.
- Phase D baseline (CA-060): dev small 3.2.0 status 99.4 %, value 99.2 %, 3 wrong values, chain recall 94.1 %; fixed holdout (seen) value 97.7 %, (unseen) 69.5 % with 44 wrong values, 42 of them from COA-MULTILOT (delivered lot not identified); holdout challenge 80.9 %; holdout OCR text layer value 25.2 % (precision 84.6 %), image-only 100 % NEEDS_REVIEW. Report: `docs/validation/SPEC_CORPUS_V3_PHASE_D_SYNTHETIC.md`.
- Coverage audit and expansion (CA-058): challenge dev 30 / holdout 30 documents (placeholders 30 / 49, missing attachments 41 / 50, missing units 32 / 30); holdout scan twins 120 (OCR values intact 83.6 % heavy, 84.5 % light); pinned splits: regression 39, fixed holdout 158, holdout challenge 30, holdout OCR 110, 11 dev-identical documents excluded. All six corpora 0 missing locators. Report: `docs/validation/SPEC_CORPUS_V3_1_SYNTHETIC.md` §3a.

## 6. Limitations and open items

- Buyer limits are assumptions, not QA-approved; anchors come from supplier claims and tender texts, not standards (standard full texts are paywalled).
- The ledger's terms field mostly reads "unverified"; the documents are for local structural analysis only.
- Observed-nuisance tags are one agent's reading, not a second-annotator or expert review.
- Phase B: digital text layer only; some nuisances are rare in `small` (chart beside table, two-column prose, ordering code); `standard` reaches 46 pages, below the approved 60-page ceiling; padding text is generic.
- Phase C: simulated degradation only (no stamps, handwriting, photographs); one OCR engine; byte identity needs the recorded tool versions; `check_all.sh` (like CI) does not run the scan tests, which must be run after `uv sync --extra scan`.
- v3.1: layout families are hand-written templates; the holdout tests unseen templates, not unseen real documents. DELEGATED facts are dominated by BOM blanket delegation, so per-status scores need a per-genre breakdown. XLSX documents fell to 5. Filler comes from about 45 templates. Drawings repeat by nature (83 % near-duplicates in `standard`).
- Phase D: rule-based baseline only; it generalises poorly to unseen layouts (69.5 % against 97.7 %), misreads multi-lot certificates, and recovers a quarter of OCR-layer values. The 3.2.0 dev scan was not rebuilt (OCR development used the 3.1.0 dev scan).

- Coverage gaps left open (ADR-033): Traditional-Chinese-only documents, full-revision supersession chains, blur in scans, OCR unit-corruption scoring. Challenge batches are deliberately dense and transform only table cells and dot-leader lines.

## 7. Handover notes

- Change the register only through `ctq_register.json`, then run the tests and regenerate the corpus.
- Add a nuisance by tagging it in the builder (`ctx.on(...)` or the fact's `nuisances`) so it reaches truth and the manifest; add a ledger mapping in the validation report.
- Any new glyph must render through `render_pdf.runs`; a character neither font can show fails closed.
- Table cells never break inside a value: `render_pdf.wrap` keeps Latin/digit runs whole in CJK text, and column widths are floored at the longest word. A value split across lines (`93` / `.5%`) breaks text-layer locators; the standard-preset locator check found two such cases before this rule.
- Phase D should score against `truth/documents.jsonl` and treat ROTATED_TEXT facts as reversed text, as real drawings do. For scanned twins, a fact with `ocr_value_intact: false` must come out as unreadable / NEEDS_REVIEW, never as a guessed value.
- `scripts/check_all.sh` runs `uv sync --locked`, which removes the `scan` extra; re-run `uv sync --extra scan` before the scan tests.
- Keep `data/public/spec_documents/` out of Git; public documents must never enter `msa_dev` (synthetic-only).
- Phase C needs the Owner to approve an exact package and licence list before anything is installed.
- **v3.2 is done; Phase D next (ADR-032).** Citation truth is in `locations` / `references`; a new pointing nuisance must tag its block or row (`refs` / `row_refs`) or the verifier cannot see it. Phase D reads digital and OCR-text-layer inputs only (no OCR engine in the extractor; image-only twins report "no text layer") and scores citations separately from values. An `EvidenceRef` section field needs Owner contract review first.
- **Pinned splits (ADR-033).** Use `docs/data/spec_v3_benchmark_splits.json`: develop on dev and the regression set; score the fixed holdout, holdout challenge and holdout OCR once. Check each source `manifest_sha256` before use. A corpus change (for example v3.2) needs new challenge batches and a new splits version; never edit v1.0.0. Key documents by corpus, doc id and SHA-256: doc ids repeat across splits.
- **Phase D next steps.** Multi-lot COA guard (NEEDS_REVIEW unless a delivered-lot marker selects one lot), unseen-layout robustness, OCR inclusivity. Any change is a new extractor version, and its holdout score needs a new splits version: the v2.0.0 holdout has been used once.
- **Holdout rule (ADR-031).** Develop and tune only on the dev split (now `spec-corpus-v3-small-3.2.0`). Do not open the holdout files or tune against them. Score the holdout once, report it separately, and break the result down into seen and unseen layout families.
- Add a layout family by writing a builder with the `Builder` signature, registering it in `LAYOUTS` (and in `HOLDOUT_LAYOUTS` only when it is meant to be unseen), then checking page bands, the locator script and `test_registry_covers_every_genre_with_several_families`.
- Long sections are budgeted per section (`pages_for` caps). A new section must fit the 60-page limit with every other section at its maximum, or `validate_doc` refuses the corpus.

## 8. Commits

- CA-053 (Phase A + E): `ec4477b`.
- CA-054 (Phase B): `e03c933`.
- CA-055 (Phase C): `6268f03`.
- CA-056 (v3.1): `cbfd009`.
- CA-058 (coverage audit, challenge batches, pinned splits): `11f45c7`.
- CA-059 (v3.2 citation truth): `bb22334`.
- CA-060 (Phase D baseline, splits v2.0.0): this commit.
