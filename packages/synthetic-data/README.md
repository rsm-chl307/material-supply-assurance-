# synthetic-data (`msa-synthetic-data`)

Configurable synthetic supply-chain data generator with ground truth — PROJECT_SCOPE.md §3.4, P2 of `docs/planning/DEVELOPMENT_PLAN.md`, placed by ADR-019.

> **Everything this package produces is `SYNTHETIC`.** It validates pipelines, calculations and the detection of injected defects. It does **not** establish real-world predictive accuracy, and it does not represent any real company's records (AGENTS.md §4). Suppliers and plants are named "Synthetic …"; UN/LOCODE port codes are public reference data.

## What it generates

The end-to-end chain from PROJECT_SCOPE.md §4.1, as `packages/domain-contracts` records:

`Supplier / Material / Spec versions → Demand → PO / PO Line → Shipment / Shipment Line (splits) → six-stage timeline → Goods Receipt (partial) → IQC (nonconformance, fail + retest) → QA Release (delay) → Inventory`

| Output | Content |
|---|---|
| `observed/*.jsonl` (16 tables) | What an operator could see at `as_of`. Nothing after `as_of` leaks in. Open items are **kept** in their current state (right-censoring): open shipments, `PENDING` inspections, `ON_HOLD` quantities. |
| `truth/stage_timings.jsonl` | Start/end of all six ETA stages per shipment (ground truth, including the future). |
| `truth/shipment_bookings.jsonl` | Booking time per shipment, so consumers can re-censor at an earlier cutoff. |
| `truth/receipt_line_outcomes.jsonl` | Physical Arrival and Available-to-Use labels per receipt line, evaluated separately. |
| `truth/scenario_labels.jsonl` | One label per injected exception: entity, stage, magnitude. |
| `truth/shortage_labels.jsonl` | Shortage ground truth per plant × material, flagged `injected` or emergent. |
| `truth/disruption_windows.jsonl` | Port-disruption windows (a shared driver). |
| `manifest.json` | Generator and version, seed, full config and its SHA-256, every assumption with its basis, scenario counts, censoring counts, per-file record count and SHA-256, disclaimer. |

Ground-truth tables are evaluation outputs, not shared operational contracts. The logistics-event contract comes later in `packages/logistics-contracts` (P5).

## Exception scenarios (each with ground truth)

Supplier manufacturing delay · partial shipment · shipment delay · customs hold · port/route disruption · material nonconformance · partial receipt · IQC failure + retest · QA release delay · inventory shortage.

- Scenario volumes are **exact counts**: `round(rate × eligible)`, and at least 1 when the rate is above 0.
- Tests check both directions: every injected defect appears in the data with a correct label, and no defect appears without one.

## Design properties

- **Reproducible.** The same config and seed give byte-identical output. Every random draw is keyed by `(seed, purpose, entity id)`, so draws don't depend on generation order. Changing one scenario's rate never reshuffles unrelated records (there is a test for this).
- **Scale.** Volume comes from presets or config: plants, suppliers per family, SKUs per family, horizon, order interval, plant-SKU usage share.
- **Steady-state start.** POs placed before `start_date` are already in transit on day one, and opening stock is safety stock.
- **Heterogeneity and shared drivers.** Each supplier has a reliability factor. Lanes are tied to origin countries and ports, and mode varies by family (part of TOPCon cell volume goes by air).
  - Holiday closures at origin (Lunar New Year, Golden Week) pause manufacturing and origin work.
  - Port-disruption windows delay every ocean arrival that falls inside them.
  - **No correlation coefficients are invented** (TFR §4.3).
- **Fail-closed.** Before anything is written, the dataset passes `domain_contracts.reconciliation.reconcile_chain`, foreign-key checks and a future-leakage check. Invalid data is never written.
  - Output is written atomically, via a staging directory and a rename.
  - The writer refuses to replace a directory it did not create.

## Assumptions (P2-WP4)

All parameters live in `src/synthetic_data/assumptions.py` and are copied into every manifest.

- Each one is a triangular distribution with a rationale and a basis label.
- **In this version every parameter is `ASSUMPTION`.** Stage 1 found no public shipment-level duration data (TFR §4).
- Where an aggregate public proxy informed a range, it is listed in `informed_by`. That does not make the parameter observed.
- Holiday closure lengths are assumptions. Holiday dates are marked VERIFY.

## Presets and measured performance

Measured 2026-12-15 on the development machine (WSL2, Python 3.12, single process), seed 20261215:

| Preset | Plants | Suppliers/family | SKUs/family | Horizon | Records written | Time | Peak RSS |
|---|---|---|---|---|---|---|---|
| `small` | 2 | 2 | 2 | 150 d | 3,766 | 0.5 s | — |
| `standard` | 4 | 6 | 5 | 365 d | 22,301 observed + truth | < 2 s | — |
| `enterprise` | 8 | 12 | 10 | 730 d | 266,113 (115 MB) | 7.2 s | 481 MB |

Enterprise scenario volume: 13k labelled exceptions; 97 shortage pairs (22 injected, 75 emergent). At `as_of`: 194 open shipments, 70 pending inspections, 71 on-hold releases.

## Commands

```bash
cd packages/synthetic-data
uv sync
uv run msa-synthetic presets
uv run msa-synthetic generate --preset standard --out ../../data/synthetic/standard
uv run msa-synthetic generate --config my.toml --out ../../data/synthetic/mine --overwrite
uv run pytest            # offline; includes a `scale` test on the standard preset
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
```

A config TOML may name a base `preset` and override any field, for example `seed`, `n_plants` or `[rates]`. `data/synthetic/` is git-ignored: generated datasets are never committed.

## Current synthetic SPEC drafts (`specs-v2` subcommand)

The forward-looking English synthetic SPEC fixture is `specs-v2`: seven controlled profiles covering five material families and 82 control rows. It includes applicability, method/revision, conditions, sampling, evidence ownership, drawing/BOM references, lot and change control, and explicit `DRAFT_SYNTHETIC_NOT_APPROVED` status. JSON, digital PDF and XLSX are generated together with a versioned SHA-256 manifest. See [v2 format and authority boundary](../../docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md).

```bash
uv run msa-synthetic specs-v2 --seed 1 --out ../../data/synthetic/specs-v2-2.0.0
```

The values, methods and sample frequencies are invented assumptions; these documents do not approve any buyer limit.

`coa-v2` builds the linked benchmark set: the same SPEC drafts, 168 lot COAs with known injected defects, the structured SPEC truth and expected outcomes (consumed by `msa-spec benchmark-v2`):

```bash
uv run msa-synthetic coa-v2 --seed 1 --out ../../data/synthetic/spec-v2-coa-2.0.0
```

## Realistic multi-genre SPEC corpus v3 (`corpus-v3` subcommand)

A buyer CTQ register (`spec_v3/ctq_register.json`, 58 key indicators) defines what must be found. A seeded world model holds suppliers, products, guaranteed / typical / lot values, buyer requirements and amendments. Nine genre builders write that truth as supplier datasheets, catalogues, quality specifications, buyer purchase specifications, IQC standards, standard-like references, drawings, amendment notices and COA / mill certificates, with switchable nuisances (headers and footers, rotated text, bilingual rows, checkbox options, delegation, contradictions, decimal commas, ROC dates and more). Truth carries one fact per applicable CTQ with status, authority, value, context and a page or cell locator.

Version 3.1 (ADR-031) adds 30 layout families (`spec_v3/layouts.py`), a module bill-of-materials genre that covers all five materials in one document (`spec_v3/bom.py`), CTQs dispersed across long documents (scattered clauses, cross-referenced annexes, supersession), filler with distractor numbers (`spec_v3/clauses.py`), a page mix closer to real documents, diversity metrics in the manifest (`spec_v3/diversity.py`) and a **holdout split**: six layout families and seed 1001 that extractor development must not use.

```bash
uv run msa-synthetic corpus-v3 --out ../../data/synthetic/spec-corpus-v3-small-3.1.0                   # dev, 150 documents
uv run msa-synthetic corpus-v3 --split holdout --out ../../data/synthetic/spec-corpus-v3-small-holdout-3.1.0
uv run msa-synthetic corpus-v3 --preset standard --out <new dir>                                      # 650 documents
```

Scanned variants (Phase C, Owner approval 2026-12-20) need the optional `scan` extra (augraphy MIT, pytesseract Apache-2.0, pypdfium2 BSD-3/Apache-2.0) and the system package `tesseract-ocr` 5 with `eng`, `chi_sim` and `chi_tra` data (Apache-2.0):

```bash
uv sync --extra scan          # plain `uv sync --locked` (CI) leaves it out; scan tests then skip
uv run msa-synthetic corpus-v3-scan --source ../../data/synthetic/spec-corpus-v3-small-3.1.0 \
    --out ../../data/synthetic/spec-corpus-v3-small-scan-3.1.0
```

Each selected document (all hard PDFs, 20 % of realistic PDFs) gets an image-only twin and an OCR-text-layer twin with the same truth facts. See `docs/development/26_SPEC_CORPUS_V3_P3.md`.

Challenge batches and pinned benchmark splits (coverage audit, ADR-033) fill thin scenarios without regenerating the corpora: placeholders, references to a missing attachment, values without a written unit and more XLSX (`spec_v3/challenge.py`), and a deterministic regression set and fixed holdout that exclude dev-identical documents (`spec_v3/splits.py`; pinned list in `docs/data/spec_v3_benchmark_splits.json`):

```bash
uv run msa-synthetic corpus-v3-challenge --split dev --out ../../data/synthetic/spec-corpus-v3-challenge-dev-3.1.0          # seed 2001
uv run msa-synthetic corpus-v3-challenge --split holdout --out ../../data/synthetic/spec-corpus-v3-challenge-holdout-3.1.0  # seed 3001
```

Splits v3.0.0 (CA-062) pin a new holdout built with new seeds (4001, challenge 5001), because the v2.0.0 holdout had already been used once. They add `--holdout-formats <format twins of the small holdout>` (set `holdout_formats`); see `docs/validation/SPEC_EXTRACTOR_0_2_0_SYNTHETIC.md` §5 for the commands.

`--split holdout2` (CA-067) builds the four supplier genres with four further families (`spec_v3/layouts_holdout2.py`); `dev` and `holdout` output is unchanged. Seeds 8001 and 8002 are used. `--split holdout3` (CA-068, `spec_v3/layouts_holdout3.py`) adds four more; seeds 8101 to 8104 are used. `--split holdout4` (`spec_v3/layouts_holdout4.py`) adds six more, three of them certificates with some results outside the limit; seeds 8201 and 8202 were used once (CA-070). `--split holdout5` (`spec_v3/layouts_holdout5.py`) adds eight more, two per genre; in seven of them each numeric item also shows a number that does not count (withdrawn edition, sister type, enquiry, lot history, void test or other lot), recorded in the truth as a `COMPETING` or `SUPERSEDED` reference; seeds 8301 and 8302 were used once (CA-074). `--split holdout6` (`spec_v3/layouts_holdout6.py`, ADR-039) adds eight more, two per genre, again written without reading the extractor; six of them show numbers that do not count (numbered notes, delivery regions, announced values, commentary, other test places, corrected results and a sister lot), and two are plain; seeds 8401 and 8402 were used once (CA-076). `--split holdout7` (`spec_v3/layouts_holdout7.py`, ADR-034 step 5) adds eight more, two per genre, written without reading the reader under test; six of them show numbers that do not count (other executions of the ordered type, calculation aid, options, second choice, concessions, uncorrected readings), and two are plain; seeds 8501 and 8502 were used once (CA-083).

### Word / CSV format twins (`corpus-v3-formats`, CA-061)

`uv run msa-synthetic corpus-v3-formats --source <corpus-v3 dir> --out <new dir>` rebuilds every document from the source seed, checks it against the source SHA-256, and writes DOCX twins (every PDF except drawings) and CSV twins (COA, datasheet, catalogue, IQC and every XLSX; cp950 / UTF-8 BOM / UTF-8 by tier) with recomputed truth (`twin_of`, `source_sha256`, `encoding`). The package sets `OPENPYXL_LXML=False` so that lxml (pulled in by python-docx) does not change XLSX bytes.

## Internal specification library (`spec-library`, ADR-044)

`uv run msa-synthetic spec-library --seed 1 --out DIR` writes 100 parts with 200 specification revisions, 40 shared standards, 120 supplier reports (PDF), search questions in three splits and the answer key. The finished files are read again and every answer is recomputed before the directory gets its name. Details: `docs/development/32_RAG_SPEC_REVIEW_P3.md`.

## Historical synthetic SPEC / COA benchmark (`documents` subcommand)

ADR-006 / DEVELOPMENT_PLAN P4-WP2: digital PDF and XLSX specification sheets and Certificates of Analysis with **injected, known defects** and ground truth, for parser and rule-engine tests (P3-WP2). The interface is `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md` (v1); code is in `src/synthetic_data/documents/`.

This v1 set is retained for historical benchmark reproduction. Its `APPROVED` synthetic truth rows must not be promoted to formal buyer authority or used as the source of new purchasing specifications.

```bash
uv run msa-synthetic documents --preset standard --seed 20261215 --out ../../data/synthetic/documents
uv run msa-synthetic documents --config my.toml --out ../../data/synthetic/docs-mine --overwrite
```

- **Everything is SYNTHETIC.** Specification limits are generator-defined assumptions (`documents/catalogue.py`, two grades per family, each with a rationale). They are not any supplier's or customer's specification. The manifest lists every limit with basis `ASSUMPTION`, and every PDF page carries a "SYNTHETIC TEST DOCUMENT" footer.
- **Exact volumes.** Each of the 16 defect types in brief §6 appears exactly `defect_counts[type]` times, with at most `max_defects_per_coa` (default 2) per COA, each on a different parameter. `min_clean_coas` COAs are reserved defect-free. If a count cannot be placed (for example, censored values need a MAX requirement, which only glass and junction-box specs have), generation stops with an error instead of placing fewer.
- **Independent oracle.** `expected_outcomes.jsonl` comes from how each row was built, not from `modules/spec_compliance`. Before writing, `documents/validation.py` checks it against a separate copy of the brief §6 table and checks every built value against its limits with `Decimal` arithmetic.
  - Clean categorical / bin rows expect `PASS / ALLOWED`; the brief's `WITHIN_LIMITS` is for numeric limits.
  - TYPICAL requirements expect `INFORMATIONAL / TYPICAL_ONLY`.
- **Variety.** Column order and header synonyms change per document. Labels come from at least three variants per parameter. Units are written in the unit column or inline in the value cell. Some COAs report several samples per parameter. Judgement words vary (`PASS/FAIL`, `OK/NG`, `Accept/Reject`).
  - `multipage_pdf_count` PDFs are spread over 2-3 pages, with the table header repeated on each page.
  - Header keys `Supplier` / `Supplier ID` and `Material` / `Material Code` are written as one key or both, always with the identifier as value.
- **Byte-identical.** The same seed and config give the same bytes:
  - PDFs use reportlab `invariant=1` and the Bitstream Vera font bundled with reportlab, embedded with a ToUnicode map.
  - XLSX files have fixed document properties and are re-zipped with fixed entry timestamps.
  - Draws are keyed by `(seed, purpose, document id)`, so a document's header does not depend on how many documents are generated.
- **Fail-closed, atomic write.** Validation runs first. Rendering goes to a staging directory, which is then renamed into place. The writer never replaces a directory it did not create, and refuses an existing output unless `--overwrite` is given.

| Output | Content |
|---|---|
| `documents/{spec,coa}/<id>.pdf\|.xlsx` | Rendered documents |
| `truth/documents.jsonl` | Per document: type, format, path, supplier, material, family, lot, spec, pages / sheet, column headers |
| `truth/spec_versions.jsonl`, `truth/spec_requirements.jsonl` | `SpecificationVersion` and `SpecRequirement` records, APPROVED, SYNTHETIC provenance |
| `truth/spec_rows.jsonl` | *(addition to the brief)* where each requirement row was written in the SPEC document |
| `truth/coa_rows.jsonl` | Per COA data row, in reading order (`row_index` 0-based over all data rows, including empty results): label used, result and unit text exactly as written, page or sheet + cell, `is_sample`, row text |
| `truth/defects.jsonl`, `truth/expected_outcomes.jsonl`, `truth/expected_verdicts.jsonl` | Injected defects, expected outcome per COA × requirement, expected verdict per COA |

**Presets.** `small` (tests): 80 COAs, 5 of each defect. `standard` (the default): 360 COAs + 15 SPECs, 12 of each defect, 12 forced multi-page PDFs. `enterprise`: 5,000 COAs, 150 of each defect.

Measured 2026-12-15 (WSL2, Python 3.12, single process), seed 20261215:

- `standard`: 375 documents, 12 MB, 9.2 s wall clock.
- `enterprise`: 5,050 documents, 149 MB, 110 s wall clock.

**Limits of the documents.**
- PDF exponents are written `x10^15` / `E+15`. The bundled font has no superscript digits 0 and 4-9; XLSX may use superscript digits.
- All synthetic limits are inclusive.
- Documents are clean digital layouts. There are no scans, merged cells or rotated text (ADR-005: no OCR).

## Limitations

- Every duration is an assumption; results say nothing about real lead times.
- The demand plan is a flat daily rate per plant × SKU; there is no demand forecasting (out of scope).
- Order policy is fixed-interval replenishment, not a planner model or MRP (out of scope).
- Stages are independent apart from the explicit shared drivers, which likely understates P90 width (TFR §4.3).
- Air shipments use city-level UN/LOCODEs for airports. Spec versions carry metadata only; clause content arrives with P3.
- Single-process generation; the order-independent RNG allows parallel generation later.
