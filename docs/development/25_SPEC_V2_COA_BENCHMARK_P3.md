# Stage 25 — SPEC v2 parser and linked COA benchmark (P3/P4, CA-051)

## 1. Status and scope

**Done with limitations (SYNTHETIC only).** Source: `PROJECT_SCOPE.md` §5, stage 24 §6 and the `HANDOFF.md` next-candidate card. Owner decisions on 2026-12-19 (answers "1.a 2.a 3.a 4.a"):

| # | Decision | Effect |
|---|---|---|
| 1A | v2 control-plan shapes are module-local and versioned in `spec_compliance/v2`. They are promoted to a shared contract only after benchmark evaluation. The only shared change is additive: `MeasureUnit` gains `N/cm`, `deg`, `mm2` (domain contracts 0.4.0 → 0.5.0). Numeric rows reuse `SpecRequirement` / `SpecMeasurement` / `ComplianceCheck` and the existing rule engine. | No new shared schema |
| 2A | Attestation rule. A non-numeric row passes only when method ID and revision match, the drawing revision matches when needed, the profile applies, the evidence reference is present and the COA says `CONFORMS` explicitly. Any gap gives UNKNOWN / NEEDS_REVIEW. Rows needing an absent controlled reference are HOLD and always NEEDS_REVIEW. INFORMATIONAL is never PASS. QA keeps final authority. | Fail-safe evaluation |
| 3A | 24 COAs per profile (168), half clean, mixed v1-type and v2-type defects | Benchmark design |
| 4A | Parse SPEC and COA from PDF and XLSX end to end. Measure a truth-SPEC mode and parsed-SPEC modes separately. Keep v1 reproducible. | Three modes |

Not in scope: buyer approval, persistence of v2 requirements, backend or replay integration, LLM extraction, real or public documents.

## 2. What was built

| Path | Content |
|---|---|
| `packages/domain-contracts/src/domain_contracts/spec.py`, `base.py`, `schemas/` | `MeasureUnit.NEWTON_PER_CM`, `DEGREE`, `SQUARE_MILLIMETER`; `SCHEMA_VERSION` 0.5.0; 26 regenerated JSON Schemas |
| `modules/spec_compliance/src/spec_compliance/units.py` | Dimensions `LINEAR_FORCE`, `ANGLE`, `AREA` and aliases (`n/cm`, `deg`, `degrees`, `mm2`, `mm^2`, `sqmm`) |
| `packages/synthetic-data/src/synthetic_data/enterprise_spec_v2_structure.json` | Authored structured reading of all 82 control rows: 85 requirements (NUMERIC 50, ATTESTATION 17, INFORMATIONAL 14, HOLD 3, CATEGORICAL 1). It is the SPEC-side ground truth. |
| `packages/synthetic-data/src/synthetic_data/enterprise_coa_v2.py`, `cli.py` | `msa-synthetic coa-v2`: specs + 168 COAs (PDF/XLSX alternating) + `truth/` + manifest |
| `modules/spec_compliance/src/spec_compliance/v2/` | `model.py` (module-local shapes), `readers.py` (SPEC/COA PDF+XLSX), `interpret.py` (requirement text → structured requirements), `evaluate.py` (gates + rule engine), `benchmark.py` (three modes, metrics, report) |
| `modules/spec_compliance/src/spec_compliance/cli.py` | `msa-spec benchmark-v2 --dataset --report [--json]`; exit 1 on any false PASS or read error |
| Tests | `modules/spec_compliance/tests/test_v2.py` (27), `packages/synthetic-data/tests/test_enterprise_coa_v2.py` (5) |
| `apps/backend/src/msa_backend/replay_artifact.json`, `replay.py` | Rebuilt and re-pinned because regenerated sources now carry schema 0.5.0. No value changed (see `docs/validation/REPLAY_V2_COHERENCE_P9.md` §1a). |

## 3. Methods and design decisions

1. **Separate structure file as ground truth.** The SPEC drafts state requirements in prose ("See controlled drawing; +/- 0.5 mm"). The authored structure records the intended reading per row, so parser accuracy can be scored field by field. The generator refuses to build when the structure does not cover every catalogue clause or when method or criticality drifts.
2. **Interpreter precedence** (`interpret.py` docstring). INFORMATIONAL by criticality, then HOLD keywords, then `;` segments: dual `x` tolerance, numeric (location qualifiers and `Synthetic bin` stripped), drawing-relative deviation, `Synthetic <grade>` categorical, `<n> <unit> nominal` attestation. A qualitative segment is kept as an attestation only when it states a requirement. An unknown unit becomes HOLD (fail safe), never a guess.
3. **Evaluator precedence** (`evaluate.py` docstring). Document gate: wrong SPEC or variant → FAIL (`APPLICABILITY_MISMATCH`); other revision → NEEDS_REVIEW. Per row: INFORMATIONAL → HOLD → missing row (UNKNOWN) → drawing revision → method missing or mismatch → evidence missing → value. Process checks come before value checks, so a perfect number with a wrong method still needs review. Numeric and categorical rows use `rules.check_requirement` with a benchmark-scoped APPROVED requirement (ADR-021 demo profile). Unit conversion and inclusive bounds therefore come from the tested shared engine. A document with nothing judged is never PASS.
4. **Defect plan.** For each profile, index *i*: even → clean; odd → `DEFECTS[i // 2]`. `PROFILE_CONFUSION` applies only to GL-FRONT↔GL-REAR and POE↔EPE (otherwise `OUT_OF_SPEC`). `INFORMATIONAL_AS_PASS` needs an INFORMATIONAL row (otherwise `MISSING_CRITICAL_EVIDENCE`). Format alternates every two COAs, so clean and defective lots exist in both formats. Targets are drawn with `rng_for(seed, "coa-v2", coa_id)`.
5. **Three modes.** `truth_spec` builds requirements from the authored structure, which isolates the COA path. `parsed_spec_xlsx` and `parsed_spec_pdf` read the published files, giving the end-to-end result. All modes share the parsed COAs.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run msa-synthetic coa-v2 --seed 1 --out ../../data/synthetic/spec-v2-coa-2.0.0   # new dir only
uv run pytest -q tests/test_enterprise_coa_v2.py
cd ../../modules/spec_compliance
uv run msa-spec benchmark-v2 --dataset ../../data/synthetic/spec-v2-coa-2.0.0 \
  --report /tmp/v2.md --json /tmp/v2.json
uv run pytest -q tests/test_v2.py tests/test_benchmark.py   # v2 + historical v1
cd ../.. && scripts/check_all.sh
```

## 5. Results and evidence

SYNTHETIC. See [`docs/validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md`](../validation/SPEC_V2_COA_BENCHMARK_SYNTHETIC.md).

- SPEC parse: 85/85 requirements exact from both PDF and XLSX; 49/49 metadata fields.
- Evaluation: row and verdict accuracy 1.0 in all three modes.
- False PASS: 0 in all three modes, including 9/9 missing-critical-evidence COAs.
- Every defect type is detected.
- `check_all.sh`: 952 passed, 18 optional local-DB skips, 0 failed.

## 6. Limitations and open items

- The interpreter was developed against this fixture, so the 100% parse score is a regression check, not generalisation.
- The generator oracle encodes the same precedence order as the evaluator (decision 2A). The independent checks are the shared rule engine and the file readers.
- One layout, clean digital files; no scans, supplier wording or split rows.
- HOLD rows need controlled references (atlas, model table, master sample) that do not exist. Drawing nominals are not modelled.
- Not yet done: a shared v2 contract (after review), persistence and formal approval of v2 requirements through the backend authority service, and replay `document_check` integration. Each needs Owner scope review.

## 7. Handover notes

- Changing `enterprise_spec_profiles.json` requires updating `enterprise_spec_v2_structure.json` in the same change; `validate_structure` enforces coverage.
- Keep evaluator and oracle precedence in step; `test_expected_outcomes_follow_injected_defects` and the benchmark catch drift.
- Any `domain_contracts` schema bump changes the replay artifact bytes. Rebuild it per stage 21 §4 and re-pin `ARTIFACT_SHA256`.
- Do not call the set expert-reviewed or treat its limits as buyer-approved.

## 8. Commits

CA-051 commit on `dev/foundation` (see `git log`; parent `9860994`).
