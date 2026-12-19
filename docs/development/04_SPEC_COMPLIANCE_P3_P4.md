# 04: Spec compliance (P3-WP1/5, P4-WP1; Part B in progress)

## 1. Status and scope

| Part | Work | Status |
|---|---|---|
| A | Contracts 0.3.0, unit normalization, value parsing, rule engine, approval workflow, parameter catalogue | **Done** |
| Prep | Document format brief `docs/data/SYNTHETIC_SPEC_DOCUMENTS.md` | Done |
| B1 | Digital PDF / XLSX parsing and structure-aware chunking, P3-WP2 (CA-010, subagent) | **Done**; verified by the main agent |
| B2 | Synthetic SPEC / COA documents, ADR-006 / P4-WP2 (CA-009, subagent) | **Done**; verified by the main agent |
| B3 | End-to-end Synthetic Benchmark, P4-WP4 synthetic part (CA-012, main agent) | **Done**: `docs/validation/SPEC_COMPLIANCE_BENCHMARK_SYNTHETIC.md` |
| Gated | Retrieval benchmark V9, LLM extraction V8, BGE-M3 | Blocked |

References: PROJECT_SCOPE.md §5, ADR-005 (digital PDF / Excel, no OCR), ADR-006 (synthetic COA with defects), A8 tiered gates, ADR-021 (four-eyes; off in demo).

### Existing English synthetic SPEC coverage (CA-045 audit, 2026-12-18)

The generator already defines all five approved material families in `packages/synthetic-data/src/synthetic_data/documents/catalogue.py`: Solar Glass, Encapsulant Film (POE/EPE), Aluminum Frame, TOPCon Cell and Junction Box. Each family has two English grade templates (10 total). The locally generated `data/synthetic/docs_standard` manifest (seed 20261215, generator 0.1.0) reports 15 English SPEC documents (8 PDF, 7 XLSX), 87 specification requirements and 360 COAs. The SPEC distribution is three documents per family. Actual PDF and XLSX samples were opened and checked for English headings, labels, requirements and a synthetic disclaimer. `truth/spec_rows.jsonl` provides row-level evidence; the manifest records each assumption and file hash.

These limits are generator-defined **ASSUMPTION** values. No supplier document, customer purchasing standard or qualified domain review establishes their commercial suitability. The current documents support parser and rule-engine tests only; the synthetic benchmark below measures those tests, not real specification quality. The catalogue covers POE and EPE grades; EVA is retained as a comparison category, without a separate generated EVA grade. A future source-grounding pass should assess public technical data per B2, record each source and test method, then seek domain review before treating any limit as an acceptance criterion. The generated files remain git-ignored; regenerate them with the command in `packages/synthetic-data/README.md`.

**CA-046 research update (2026-12-19):** [`FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md`](../research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md) compares current fields with supplier and public-buyer documents for all five families. It identifies missing drawing/BOM applicability, test conditions, sampling, lot evidence and change control, and corrects the earlier no-public-EPE-document finding. It proposes a controlled English SPEC v2 package. No generator/parser code or requirement limit changed; future buyer limits still need QA review.

**CA-048 fixture update (2026-12-19):** the separate [enterprise-depth synthetic SPEC v2](24_ENTERPRISE_SYNTHETIC_SPECS_P3.md) implements seven English controlled draft profiles and 82 control rows. The original v1 SPEC/COA set is now historical benchmark input only. V2 has no parser/COA benchmark or formal buyer-rule integration; all example limits remain synthetic assumptions.

## 2. What was built (Part A)

- **Contracts** (`domain_contracts.spec`):
  - `SpecRequirement` with `value_kind` (MIN, MAX, RANGE, NOMINAL_TOL, TYPICAL, CATEGORICAL, BIN);
  - `ExceptionClause`;
  - `SpecMeasurement` + `EvidenceRef`;
  - `ComplianceCheck`, `ComplianceVerdict`;
  - `RequirementAudit`;
  - `REQUIREMENT_TRANSITIONS`.
- **`modules/spec_compliance`:**

  | File | Role |
  |---|---|
  | `units.py` | Unit normalization and conversion |
  | `values.py` | Parsing of written values into intervals |
  | `rules.py` | The rule engine |
  | `workflow.py` | Requirement approval workflow |
  | `catalogue.py` | Five-family parameter list (ASSUMPTION) |

### Part B1: document parsing (`spec_compliance.parsing`, CLI `msa-spec parse`)

| File | Role |
|---|---|
| `pdf.py` | pdfplumber reader. Per page, ruled tables are read first, with a word-position fallback for borderless tables. Table segments that repeat the same header on later pages are joined. |
| `xlsx.py` | openpyxl reader. Header block in columns A/B; the table runs to the first blank row. |
| `labels.py` | Label → canonical parameter id. Built from the catalogue plus variants. |
| `layout.py` | Header keys and column synonyms from the format brief. |
| `build.py` | Builds records, chunks and the `ParseReport`. |
| `model.py` | `ParseResult`, `ParseReport`, `DocumentChunk`, `Issue` / `IssueCode`. |

Outputs:
- **COA** → `SpecMeasurement`, with `DETERMINISTIC_PARSER` and evidence: page + row text for PDF, sheet + cell for XLSX.
- **SPEC** → `SpecRequirement` **drafts** (status DRAFT).
- **Chunks** for later retrieval (P3-WP3). No embeddings.

## 3. Methods and design decisions

- **Interval model.** Every requirement and every measured value becomes an interval in the requirement's unit:
  - measured interval inside the acceptance interval → PASS;
  - disjoint → FAIL;
  - partial overlap → NEEDS_REVIEW.

  One rule therefore handles point values, ranges and censored values (`<0.5`).
- **Never a false PASS:**
  - Missing value → UNKNOWN.
  - Unit missing, unrecognised or incompatible, an ambiguous number, a non-numeric value or a typical-only value → NEEDS_REVIEW.
  - A value that is only an LLM proposal → NEEDS_REVIEW.
  - A TYPICAL requirement is INFORMATIONAL and never a limit.
  - Verdict: any FAIL → FAIL; else any UNKNOWN / NEEDS_REVIEW → NEEDS_REVIEW; else PASS. QA keeps final authority.
- **Units:**
  - Exact Decimal conversion with dimension checks and the temperature offset.
  - An explicit alias table; anything else is refused.
  - Prefix-case aliases (`mΩ` vs `MΩ`, `MPa`) match case-sensitively only.
  - `%` and dimensionless numbers are different dimensions.
- **Value text** (English locale):
  - A comma followed by exactly three digits is a thousands separator; any other comma between digits is refused as ambiguous.
  - `30 min` means minutes, while `0.5 mm max` means a maximum.
  - Superscript exponents are read only when they appear as superscripts, so `2 x 100 mm` is not mistaken for scientific notation.
- **Specification version and exceptions:**
  - Exactly one approved specification version must apply.
  - An approved exception replaces the acceptance criterion within its scope and window. Two applicable exceptions, or one of the wrong form → NEEDS_REVIEW.
- **Workflow:**
  - Agents only create and edit drafts; every transition is human.
  - Edits need a reason, and editing a reviewed requirement resets it to DRAFT.
  - APPROVED is immutable: retire it and create a new requirement.
  - Four-eyes is ON by default. The demo profile turns it OFF (`RequirementWorkflow(four_eyes=False)`), and a self-approval is then annotated in the audit record (ADR-021).

- **Parsing reports, never guesses.**
  - Unmapped or ambiguous labels and unparseable rows are reported, and document-level errors set exit code 1.
  - An empty result cell yields no measurement.
  - A unit written only inside a label (`Thickness (mm)`) is deliberately **not** used as the unit. Otherwise a missing-unit defect would turn into a PASS.
  - The supplier's judgement column is ignored for compliance.
- **COA family.** Taken from the caller (`family=`). It is inferred only when exactly one family contains every mapped label, with a warning.
- **Ids are deterministic.** `MEAS-` / `REQ-` + sha256(document_id | row_index); `row_index` is the 0-based index over all data rows in reading order.
- **No AGPL dependencies.** pdfplumber, pdfminer.six, openpyxl and pypdfium2 are MIT / Apache-2.0 / BSD; PyMuPDF is not used.

### Part B3: end-to-end benchmark (`spec_compliance.benchmark`, `msa-spec benchmark`)

**Two modes, scored separately so errors can be attributed:**
- `truth_spec`: approved requirements come from the truth file. This isolates COA parsing plus the rule engine.
- `parsed_spec`: the full pipeline. SPEC documents are parsed into drafts and approved through the demo-profile workflow (ADR-021).

**Incomplete-SPEC cap.** The benchmark found that an unparsed SPEC row silently drops a requirement. In the first run this produced 14 false-PASS verdicts. Policy since then:
- A requirement set parsed from a SPEC document with unresolved rows (`ParseReport.unresolved_rows`) is incomplete.
- An incomplete set can never support a PASS verdict; the result is capped at NEEDS_REVIEW.
- A mutation test checks the cap.
- **The backend approval workflow must enforce the same rule** (P8-WP2).

**Label coverage.** 18 realistic supplier wordings were added as explicit variants in `parsing/labels.py`. Label coverage rose from 2,069 to 2,587 of 2,587 rows. The generator was not changed to fit the parser.

## 4. How to run and verify

```bash
cd modules/spec_compliance && uv run pytest && uv run ruff check . && uv run mypy src tests
uv run msa-spec parse path/to/doc.pdf --origin SYNTHETIC [--family SOLAR_GLASS] [--records]
uv run msa-spec benchmark --dataset data/synthetic/docs_standard --report REPORT.md [--json M.json]
```

## 5. Results and evidence (test cases are SYNTHETIC)

- A8 unit and boundary tests: 100%.
- "Missing critical data falsely marked Pass": 0 across 2,000 randomised cases (seed 20261215).
- Mutation check: four defects injected into `rules.py`, all caught.
- **End-to-end benchmark** (`standard` documents, seed 20261215; 375 documents):

  | Mode | Check reason match | Document verdict match | False PASS |
  |---|---|---|---|
  | `truth_spec` | 2,088 / 2,088 | 360 / 360 | **0** |
  | `parsed_spec` | 2,064 / 2,088 | 346 / 360 | **0** |

  The 14 `parsed_spec` verdict differences are PASS → NEEDS_REVIEW, caused by one unparsed SPEC value (`150 typ. MPa`: the marker sits between the number and the unit). That value is reported, not guessed, and the cap prevents a false PASS.

## 6. Limitations and open items

- **Persistence.** Workflow state is in memory; storage, authentication and roles come with the backend (D3).
- **Categorical values.** IP ratings are matched exactly, not ordered.
- **Parameter catalogue.** It is an assumption pending domain review.
- **Not yet measured.** Retrieval, extraction and citation gates need the gated benchmark.
- **Parser gaps** (also in the README):
  - no OCR or scanned PDFs;
  - borderless PDF tables assume left-aligned, unwrapped cells;
  - no merged XLSX cells, `.xls` or `.csv`;
  - a continuation page must repeat the header row;
  - labels are English only.
- **Categorical splitting.** Requirements are split on `/`, `;`, `,` and `or`, so a value like `6063-T5/T6` would split wrongly.
- **Label variants.** The variant table is an assumption. The end-to-end run against the generator will show any unmapped labels.

## 7. Handover notes

- **Part B integration:**
  1. Generator (`synthetic_data.documents`) → parser (`spec_compliance.parsing`) → `rules.evaluate`.
  2. Compare the results to `truth/expected_outcomes.jsonl` and `expected_verdicts.jsonl`.
  3. Report Synthetic Benchmark results separately from any Public Document Benchmark (A8).
- **Rule engine safety.** Do not let parsing or LLM code bypass `rules.py`. The `ExtractionMethod` on each measurement is what keeps unverified values out of PASS.

## 8. Commits

`32da608` (Part A), `2356dbf` (format brief + contract 0.4.0), `c580699` (four-eyes demo annotation), Part B1 parsing (see `CODING_AGENT_LOG.md` CA-010). CA-046 is a research-only extension; CA-048 implements a separate synthetic v2 fixture. Their commits are recorded in `CODING_AGENT_LOG.md`.
