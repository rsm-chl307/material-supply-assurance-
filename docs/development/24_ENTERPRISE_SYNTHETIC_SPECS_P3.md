# Enterprise-depth synthetic material specifications

## 1. Status and scope

**PASS WITH LIMITATIONS**, 2026-12-19. Owner-requested follow-up to CA-046 research; `PROJECT_SCOPE.md` §§2.2–2.3, 3.4 and 5, `DECISION_LOG.md` B2 and `OPEN_QUESTIONS.md` B2 apply. This is an offline document-fixture extension for P3/P4. It changes no real purchasing requirement or approved compliance rule. The previous v1 SPEC/COA benchmark is marked historical, retained for reproducibility.

## 2. What was built

- `packages/synthetic-data/src/synthetic_data/enterprise_spec_profiles.json`: seven authored English profiles, five material families, 82 characteristic controls.
- `enterprise_specs.py`: validation, controlled metadata, versioned manifest, deterministic digital PDF/XLSX rendering and atomic new-directory output.
- `cli.py`: `msa-synthetic specs-v2` entry point; `documents` is explicitly the historical v1 benchmark.
- `docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md`: field, evidence and authority boundary; v1 format brief now carries a historical notice.

The generated fixture contains 7 JSON, 7 PDF and 7 XLSX files plus a manifest. The final fixture is emitted under git-ignored `data/synthetic/specs-v2-2.0.0/`, not committed.

## 3. Methods and design decisions

Public supplier and official buyer documents in `docs/research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md` informed field selection, not limits. Every limit, method ID, drawing/BOM ID and sample frequency remains an explicit synthetic assumption. Front/rear glass and POE/EPE film are separate profiles so that applicability is visible. Each control specifies method/revision, condition, sampling and evidence; missing fields fail validation. `INFORMATIONAL` rows cannot silently become pass criteria. Status is `DRAFT_SYNTHETIC_NOT_APPROVED`; real approval must use the existing backend authority workflow and buyer QA review.

V2 is a separate fixture because the v1 parser and benchmark recognize only their historical canonical schema and layouts. Replacing those inputs silently would invalidate prior evaluation. V1 remains runnable for reproducibility but is excluded from future formal purchasing-spec selection. The versioned catalogue hash and output hashes allow exact replays; fixed PDF/XLSX metadata makes generated files byte-identical. The seed is metadata and does not drive random values in this v2 release.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run --no-sync msa-synthetic specs-v2 --seed 1 --out ../../data/synthetic/specs-v2-2.0.0
uv run --no-sync pytest -q tests/test_enterprise_specs.py
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src tests
cd ../..
scripts/check_all.sh
```

Use a new output directory; existing output is never overwritten. Historical v1 reproduction remains `msa-synthetic documents --preset standard ...`.

## 5. Results and evidence

Evidence class: **SYNTHETIC**. Seven profiles, 82 controls, 21 generated document files. Two independent runs with the same seed were byte-identical (`diff -rq` returned no differences); PDF text extraction showed two pages and all control method IDs plus the final change-control section in each document. The package wheel includes the authored JSON catalogue. Focused tests: 2 passed, 0 failed/skipped. The final full regression and exact counts are recorded in `CODING_AGENT_LOG.md` CA-048. Source-field evidence: [CA-046 depth review](../research/FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md). Generated limits are not a Public Document Benchmark.

## 6. Limitations and open items

No qualified domain expert has reviewed numeric limits, methods, sample plans, drawings or certificates. Synthetic method names do not implement published standard procedures. V2 does not yet generate linked lot COAs or evaluate itself through the existing parser. Further integration must test drawing/revision mismatch, POE/EPE confusion, missing critical evidence and informational-only rows before any synthetic benchmark promotion. Public supplier revision/reuse rights and actual Taiwan buyer applicability remain unresolved B2 items.

## 7. Handover notes

Edit the authored profile catalogue with an explicit version bump and retain all previous output manifests when changing assumptions. Keep `SYNTHETIC` and `DRAFT_SYNTHETIC_NOT_APPROVED` in every output. Do not import v1 `APPROVED` truth as formal buyer approval. Verify PDF text extraction and XLSX control rows whenever layout changes. `docs/data/ENTERPRISE_SYNTHETIC_SPEC_V2.md` is the field and authority brief.

## 8. Commits

CA-048: v2 implementation, fixture brief and historical v1 designation on `dev/foundation`; see `CODING_AGENT_LOG.md` for commit and exact verification.
