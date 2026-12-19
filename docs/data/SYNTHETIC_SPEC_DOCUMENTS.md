# Synthetic specification and COA documents: format brief (v1)

Status: **interface brief**, 2026-12-15. It is the contract between:
- the generator (`packages/synthetic-data`, `synthetic_data.documents`);
- the parser (`modules/spec_compliance`, `spec_compliance.parsing`).

Both sides implement against this file. Change it only through the main agent (AGENTS.md §8.1).

**Historical reference since 2026-12-19.** This v1 format is retained solely to reproduce the original synthetic SPEC/COA parser benchmark. Do not select its synthetic `APPROVED` rows as future formal buyer requirements. The current richer synthetic SPEC draft is [v2](ENTERPRISE_SYNTHETIC_SPEC_V2.md); it has no approved-rule or v1 parser integration.

## Context

| Item | Value |
|---|---|
| Evidence class | **SYNTHETIC**. Generated values are assumptions and are not any supplier's or customer's specification. |
| Decisions | ADR-005 (digital PDF and Excel only; no OCR); ADR-006 (synthetic COAs with injected known defects and ground truth); PROJECT_SCOPE.md §2.3 and §5 |
| Libraries | `reportlab` (BSD) and `openpyxl` (MIT) for writing; `pdfplumber` / `pdfminer.six` (MIT) and `openpyxl` for reading. **PyMuPDF (AGPL) is not used.** |

## 1. Document types

| Type | Meaning | Formats |
|---|---|---|
| `SPEC` | Buyer's material specification sheet: requirements per parameter | PDF, XLSX |
| `COA` | Certificate of Analysis: a supplier's declared results for one lot | PDF, XLSX |

## 2. Canonical parameters

Every result row and requirement row refers to one canonical parameter id. The id list is identical to `modules/spec_compliance/src/spec_compliance/catalogue.py`; the integration test checks that they match.

| Family | Parameter ids (canonical unit) |
|---|---|
| SOLAR_GLASS | `glass.thickness` (mm), `glass.transmittance` (%), `glass.iron_content` (ppm), `glass.surface_compressive_stress` (MPa), `glass.length` (mm), `glass.width` (mm) |
| ENCAPSULANT_FILM | `encapsulant.thickness` (mm), `encapsulant.density` (g/cm3), `encapsulant.transmittance` (%), `encapsulant.gel_content` (%), `encapsulant.volume_resistivity` (ohm*cm), `encapsulant.type` (categorical: POE / EPE / EVA) |
| ALUMINUM_FRAME | `frame.alloy_temper` (categorical), `frame.wall_thickness` (mm), `frame.length` (mm), `frame.anodizing_thickness` (um), `frame.tensile_strength` (MPa), `frame.yield_strength` (MPa) |
| TOPCON_CELL | `cell.efficiency` (%), `cell.efficiency_bin` (bin label, e.g. `25.0-25.2`), `cell.side_length` (mm), `cell.thickness` (um), `cell.voc` (mV), `cell.bifaciality` (%) |
| JUNCTION_BOX | `jbox.ip_rating` (categorical, e.g. `IP68`), `jbox.rated_current` (A), `jbox.rated_voltage` (V), `jbox.contact_resistance` (mohm), `jbox.operating_temp_max` (degC) |

**Labels.**
- Documents show human labels, never ids.
- The generator picks each label from a variant set it defines: at least three variants per parameter, e.g. `Thickness`, `Glass thickness`, `Thickness (mm)`.
- The parser maps labels to ids with its own synonym table. An unmapped label is **reported, never guessed**.
- The ground truth records which label was used.

## 3. Header block (both types, both formats)

Key-value lines (PDF) or cells (XLSX, column A = key, column B = value), before the table.

| Key (exact text) | SPEC | COA |
|---|---|---|
| `Document No.` | ✓ | ✓ |
| `Document Type` (`Specification` / `Certificate of Analysis`) | ✓ | ✓ |
| `Supplier` / `Supplier ID` | — | ✓ |
| `Material` / `Material Code` | ✓ | ✓ |
| `Material Family` | ✓ | — |
| `Specification` (`<spec_id> v<version>`) | ✓ | ✓ |
| `Effective Date` (ISO date) | ✓ | — |
| `Lot No.` | — | ✓ |
| `Production Date` / `Issue Date` (ISO date) | — | ✓ |

PDF title line: `SPECIFICATION` or `CERTIFICATE OF ANALYSIS`. XLSX: sheet `SPEC` or `COA`.

## 4. Tables

**Header detection.** The parser finds the header row by these names. The generator may use any synonym shown and may change the column order between documents.

| Column | SPEC synonyms | COA synonyms |
|---|---|---|
| clause | `Clause`, `Section` | — |
| parameter | `Parameter`, `Item`, `Test Item` | `Item`, `Parameter`, `Test Item` |
| requirement | `Requirement`, `Specification`, `Limit` | `Specification`, `Standard` (supplier's copy, informational) |
| result | — | `Result`, `Test Result`, `Measured Value` |
| unit | `Unit`, `Units` | `Unit`, `Units` |
| critical | `Critical` (`Y` / `N`) | — |
| method | `Test Method`, `Method` | `Test Method`, `Method` |
| judgement | — | `Judgement`, `Conclusion` (supplier's claim, **never used for compliance**) |

**Content rules.**
- Cells hold text exactly as the ground truth records it. Requirement and result texts use the written forms listed in `spec_compliance.values`, e.g. `3.2 ± 0.2`, `≥ 91.5`, `<0.1`, `typ. 93.5`, `-40 ~ 85`, `1.2×10¹⁵`.
- The unit is in the unit column. It may be empty, or written inline in the value cell (`3.21 mm`).
- PDF tables may span pages; the header row is repeated on each page.
- Several COA rows may share a parameter: these are samples.

## 5. Generator output layout

```
<out>/manifest.json                      seed, generator version, counts, defect rates, SYNTHETIC
<out>/documents/spec/<document_id>.pdf|.xlsx
<out>/documents/coa/<document_id>.pdf|.xlsx
<out>/truth/documents.jsonl              document_id, doc_type, format, path, supplier_id,
                                         material_id, family, lot_id, spec_id, spec_version
<out>/truth/spec_versions.jsonl          domain_contracts.master.SpecificationVersion
<out>/truth/spec_requirements.jsonl      domain_contracts.spec.SpecRequirement (APPROVED)
<out>/truth/coa_rows.jsonl               document_id, row_index, parameter, label_used,
                                         result_text, unit_text, page | sheet+cell, is_sample
<out>/truth/defects.jsonl                document_id, parameter | null, defect_type, note
<out>/truth/expected_outcomes.jsonl      document_id, requirement_id, parameter,
                                         expected_outcome, expected_reason
<out>/truth/expected_verdicts.jsonl      document_id, expected_outcome
```

**Determinism.**
- The same seed and config must give **byte-identical** files: reportlab with `invariant=1`, and fixed openpyxl document properties.
- Generation must be independent of iteration order, as in the existing generator.

**Expected outcomes are an independent oracle.** The generator derives them from how it built each document. It must **not** import `modules/spec_compliance`.

**Requirements.**
- Requirement values in `spec_requirements.jsonl` are synthetic assumptions defined in the generator, for example plausible glass thickness 3.2 +0.2/−0.1 mm.
- Every family has at least one TYPICAL requirement and at least one categorical requirement where the catalogue has one.

## 6. Defect catalogue (COA) and expected result

| defect_type | Construction | Expected outcome / reason |
|---|---|---|
| *(clean row)* | value inside limits | PASS / WITHIN_LIMITS |
| `BOUNDARY_VALUE` | exactly on an inclusive bound | PASS / WITHIN_LIMITS |
| `OUT_OF_SPEC_LOW` | below the lower bound | FAIL / BELOW_LOWER |
| `OUT_OF_SPEC_HIGH` | above the upper bound | FAIL / ABOVE_UPPER |
| `MISSING_PARAMETER` | row for a required parameter absent | UNKNOWN / MISSING_VALUE |
| `EMPTY_RESULT` | row present, result cell empty | UNKNOWN / MISSING_VALUE |
| `ALT_UNIT` | correct value in another unit of the same dimension (µm for mm) | PASS / WITHIN_LIMITS |
| `WRONG_DIMENSION_UNIT` | unit of another dimension (`%` for a thickness) | NEEDS_REVIEW / UNIT_INCOMPATIBLE |
| `UNKNOWN_UNIT` | unit not in the alias table (`mils`) | NEEDS_REVIEW / UNIT_UNRECOGNISED |
| `MISSING_UNIT` | unit empty, not inline, parameter not dimensionless | NEEDS_REVIEW / UNIT_MISSING |
| `TYPICAL_REPORTED` | result written as `typ. x` | NEEDS_REVIEW / TYPICAL_ONLY |
| `DECIMAL_COMMA` | `3,21` | NEEDS_REVIEW / AMBIGUOUS_NUMBER |
| `CENSORED_WITHIN` | `<x` with x ≤ a MAX limit | PASS / WITHIN_LIMITS |
| `CENSORED_STRADDLE` | `<x` with x above a MAX limit | NEEDS_REVIEW / PARTIAL_OVERLAP |
| `CATEGORICAL_MISMATCH` | value not allowed (`IP67` vs `IP68`) | FAIL / NOT_ALLOWED |
| `SUPPLIER_JUDGEMENT_WRONG` | value fails, supplier's judgement says `PASS` | FAIL / (BELOW_LOWER or ABOVE_UPPER) |
| `MULTI_SAMPLE_ONE_FAIL` | several sample rows, exactly one out of spec | FAIL / (BELOW_LOWER or ABOVE_UPPER) |

**Expected verdict per COA:**
- any FAIL → FAIL;
- else any UNKNOWN / NEEDS_REVIEW → NEEDS_REVIEW;
- else PASS.

TYPICAL requirements are INFORMATIONAL and do not affect the verdict.

**Defect counts.** Each defect type appears an exact configured number of times. A default preset must produce at least 5 of each, plus clean documents. Each COA carries at most a configurable number of defects (default 2) so that outcomes stay attributable.

## 7. Parser output (consumed by the rule engine)

**COA → `SpecMeasurement`:**
- `extraction_method = DETERMINISTIC_PARSER`;
- `text_value` = result cell text exactly; `unit_text` = unit cell text, or `None` when the cell is empty;
- evidence:
  - PDF: `page` and `text_span` (the row text);
  - XLSX: `sheet` and `cell` (the result cell);
- `lot_id` and `supplier_id` from the header block.

An empty result cell yields **no** measurement. It is reported in the parse report.

**SPEC → draft requirements:** `SpecRequirement` drafts with `status = DRAFT`, never APPROVED. Approval is the human workflow.

**Parse report:** document metadata, unmapped labels, unparseable rows, ignored columns (such as judgement), and table count.

A parse problem is **reported, never guessed around**.

## 8. Clarifications after implementation (v1.1, 2026-12-15)

Recorded by the main agent after the generator (CA-009) and the parser (CA-010) were integrated. Nothing in v1 is removed; additive truth fields are allowed.

| Topic | Rule |
|---|---|
| `coa_rows.row_index` | 0-based over **all** data rows of the document in reading order (across pages, excluding repeated header rows). It includes empty-result rows and rows with unmapped labels. |
| `documents.family` | Filled for COAs too. The parser takes a COA's family from the caller. |
| Unit inside a label | A unit written only in a label (`Thickness (mm)`) is **not** a unit. A MISSING_UNIT defect leaves the unit cell empty and the value without an inline unit. |
| Header keys | `Supplier` / `Supplier ID` and `Material` / `Material Code` are alternative keys carrying the **id**. If both appear, they must agree. |
| Clean categorical / BIN row | Expected `PASS / ALLOWED`; WITHIN_LIMITS applies to numeric requirements only. |
| TYPICAL requirement | Expected `INFORMATIONAL / TYPICAL_ONLY`. |
| PDF exponents | The bundled reportlab font lacks superscripts ⁰ and ⁴–⁹, so PDFs write `×10^15`, `x10^15` or `E+15`. Superscripts appear only in XLSX. |
| Allowed categorical values | Joined with ` / ` in the requirement cell. |
| Unresolved SPEC rows | A SPEC document with unmapped, ambiguous or unparseable rows yields an **incomplete** requirement set, which can never support a PASS verdict (`spec_compliance.benchmark.verdict_outcome`). |

