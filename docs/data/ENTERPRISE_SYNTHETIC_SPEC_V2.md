# Enterprise-depth synthetic material specifications v2

Status: **current synthetic draft fixture**, 2026-12-19. Evidence class: **SYNTHETIC / assumption-based**. This document defines the data package, not an approved purchasing specification. Source-field research is in [Five-material specification depth review](../research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md), accessed 2026-12-19. Public manufacturer and government examples informed the *kinds of fields*; their numeric values and copyrighted text were not copied. No qualified buyer QA review has occurred.

## Intended use and authority

`msa-synthetic specs-v2` is the forward-looking **synthetic SPEC reference fixture** for document design and offline testing. Each generated document is `DRAFT_SYNTHETIC_NOT_APPROVED`; its `approval` field is `NONE`. Every requirement, method identifier, drawing/BOM identifier, sample count and numeric limit is invented and is recorded as an assumption. This data must not be inserted as a formal approved rule or used to release a real lot. A real buyer specification needs an applicable module design, controlled drawings/BOM, supplier qualification, validated methods, sampling plan, QA review and the existing backend approval workflow.

The former `msa-synthetic documents` v1 SPEC/COA set remains a **historical parser benchmark** only. It has 29 canonical parameters and one-table SPECs. Its `APPROVED` rows mean approved *inside the old synthetic test oracle*, not buyer authority. It is excluded from future formal purchasing-spec selection. Its files and generator remain available for reproducing prior reports; see [v1 format brief](SYNTHETIC_SPEC_DOCUMENTS.md). V2 is deliberately separate: the current v1 parser and benchmark do not yet consume v2's richer sections or claim accuracy on them.

## Controlled document package

Each of seven profiles produces an English JSON source record, a searchable PDF and an XLSX control plan. The seven profiles cover the five approved material families: front and rear solar glass; front POE and rear EPE film; aluminum frame; TOPCon cell; and junction box. EVA remains a comparison material and is not a primary BOM variant. This division prevents front/rear, POE/EPE and configuration requirements from silently mixing.

| Family / profile | Control rows | Distinct design focus |
|---|---:|---|
| Solar Glass / `GL-FRONT` | 12 | Coating orientation, optical conditions, geometry, stress and visual zones |
| Solar Glass / `GL-REAR` | 10 | Uncoated rear optics, geometry, stress and edges |
| Encapsulant Film / `FILM-POE` | 12 | Front POE identity, roll dimensions, MD/TD shrinkage, adhesion, resistivity |
| Encapsulant Film / `FILM-EPE` | 12 | EVA/POE/EVA layer order, rear role, cross-section, cure, adhesion |
| Aluminum Frame / `FRAME` | 12 | Drawing-controlled profile, corner-key fit, coating, mill evidence |
| TOPCon Solar Cell / `CELL` | 12 | I-V/STC conditions, bin linkage, bifaciality, EL and visual review |
| Junction Box / `JBOX` | 12 | Exact assembly configuration, connector mating, electrical and certificate evidence |

Every row has a clause, area, characteristic, stated synthetic requirement, applicability, method ID/revision, measurement condition, sampling unit/frequency, expected evidence and criticality. `INFORMATIONAL` rows explicitly request a report or review and do not create an automatic PASS threshold. Document-level fields include construction and role, controlled drawing and module BOM references, storage/packaging, supplier and lot definition, incoming inspection policy, deviation handling, change control and approval status. The PDF is a two-page landscape digital document with a repeated table header; XLSX contains the same control plan and metadata with frozen header and filter.

## Generation and reproducibility

From `packages/synthetic-data`:

```bash
uv run --no-sync msa-synthetic specs-v2 --seed 1 --out ../../data/synthetic/specs-v2-2.0.0
uv run --no-sync pytest -q tests/test_enterprise_specs.py
```

The output directory must be new. Generation stages all files and renames the directory at completion; it refuses an existing directory, including the historical v1 dataset. `manifest.json` lists generator/profile versions, seed, SHA-256 of the authored profile catalogue, all file SHA-256 values and byte counts, five families, seven profiles and 82 controls. Each row additionally records its synthetic assumption basis, draft status and authored catalogue reference. Identical inputs yield byte-identical JSON, PDF, XLSX and manifest. The seed is recorded for compatibility and provenance; v2 currently has no random field draws. PDF/XLSX files are generated under git-ignored `data/synthetic/` and are not committed.

## Limits and next validation

The profile catalogue is `packages/synthetic-data/src/synthetic_data/enterprise_spec_profiles.json`. Its invented numeric examples are intentionally plausible-looking but unvalidated. Synthetic method IDs such as `SYN-TM-... Rev A` are placeholders, not claims of compliance with any IEC/ISO method. The sample frequencies are demonstrations, not an AQL plan. Some criteria deliberately require a controlled drawing, visual atlas, bin table or certificate, so these rows cannot be resolved from the fixture alone. V2 still has no formal approval record. Public Document Benchmark and Synthetic Benchmark remain separate.

## Linked lot COAs and structured truth (CA-051)

`msa-synthetic coa-v2 --seed 1 --out DIR` writes the v2 SPEC drafts (`DIR/specs/`, identical to `specs-v2`), 168 lot COAs (`DIR/coa/`, 24 per profile, PDF and XLSX alternating), `DIR/truth/spec_structure.json` (the authored structured reading of every control row, copied from `enterprise_spec_v2_structure.json`) and `DIR/truth/coa_expected.jsonl` (per COA: declared and evaluated profile, injected defect and target row, expected outcome and reason per structured requirement, expected verdict). `manifest.json` records catalogue, structure and spec-manifest SHA-256 values, defect and verdict counts, the expected-outcome rules and the SHA-256 of every file. Output is byte-reproducible and refuses an existing directory.

A COA carries a metadata block (COA id, specification document and revision, variant, drawing revision, BOM, supplier, lot, issue date, status) and one table: Key | Characteristic | Method / Rev | Result | Unit | Evidence ref. Half the COAs are clean. The other half carry one defect each: out of spec, boundary value, alternative unit, missing unit, missing critical row, missing method, method revision mismatch, drawing revision mismatch, profile confusion (GL-FRONT↔GL-REAR, POE↔EPE), missing critical evidence, informational row written as PASS, nonconforming attestation. Evaluation and results: [stage 25](../development/25_SPEC_V2_COA_BENCHMARK_P3.md), [validation report](../validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md). Everything remains SYNTHETIC and `DRAFT_SYNTHETIC_NOT_APPROVED`.
