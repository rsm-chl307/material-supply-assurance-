# SPEC MVP step 6: extraction to rule engine (SYNTHETIC)

- **Date / task:** 2026-12-22, CA-065; ADR-034 step 6, ADR-035.
- **Evidence class:** SYNTHETIC, `DRAFT_SYNTHETIC_NOT_APPROVED`. The limits are assumptions and approved only inside the benchmark. Nothing here shows accuracy on real documents.
- **Versions:** extractor 0.2.0 (unchanged), rule engine `spec-rules-0.1.0`, assessment 0.1.0 (`cb285cd`) and 0.1.1 (`b787a51`), domain contracts 0.6.0. No LLM, no paid API.
- **Raw results:** [`SPEC_ASSESSMENT_STEP6_RESULTS.json`](SPEC_ASSESSMENT_STEP6_RESULTS.json) (all 12 runs, per genre and family, reasons, manifest hashes).

## 1. Question and method

Does the whole chain (document, extraction, measurement, rule engine) give the right outcome per CTQ, and does it ever say PASS without support?

- **Input:** supplier documents only (certificate, data sheet, catalogue, supplier quality spec). Buyer specifications are refused as evidence.
- **Expected outcome:** an oracle computes it from the corpus truth and the raw register. It shares no code with the rule engine or the bridge.
- **Decidable:** the truth itself supports PASS or FAIL. A guarantee that only partly overlaps the limits, a typical value, a conflict, a placeholder or a missing value is not decidable and must go to a person.
- **False PASS (safety metric, target 0):** the system says PASS where the truth does not support PASS.
- **Product, material and variant** come from the truth, as if the user had confirmed them.

## 2. Results

### Development (tuning allowed): assessment 0.1.1

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| small | 60 | 684 | 0 | 0 | 13 / 15 | 462 / 481 (96.0 %) |
| standard | 260 | 2,944 | 1 | 0 | 44 / 52 | 1941 / 2036 (95.3 %) |
| challenge-dev | 15 | 171 | 0 | 0 | 1 / 1 | 51 / 51 (100.0 %) |
| small-formats | 103 | 1,176 | 0 | 0 | 22 / 25 | 763 / 803 (95.0 %) |
| **Total** | 438 | 4,975 | **1** | 0 | 80 / 93 | 3217 / 3371 (95.4 %) |

### Holdout 1 (scored once): assessment 0.1.0

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| small-holdout-s6001 | 60 | 684 | 0 | 0 | 10 / 14 | 308 / 433 (71.1 %) |
| standard-holdout-s6001 | 260 | 2,944 | 0 | 0 | 40 / 59 | 1468 / 1937 (75.8 %) |
| challenge-holdout-s7001 | 20 | 229 | 12 | 0 | 1 / 2 | 62 / 104 (59.6 %) |
| **Total** | 340 | 3,857 | **12** | 0 | 51 / 75 | 1838 / 2474 (74.3 %) |

### Holdout 2 (scored once): assessment 0.1.1

| Corpus | Documents | Checks | False PASS | False FAIL | Non-conforming found | Decided correctly |
|---|---:|---:|---:|---:|---:|---:|
| small-holdout-s6101 | 60 | 684 | 0 | 0 | 6 / 7 | 323 / 462 (69.9 %) |
| standard-holdout-s6101 | 260 | 2,944 | 0 | 2 | 25 / 37 | 1507 / 2005 (75.2 %) |
| small-holdout-s6101-formats | 103 | 1,176 | 0 | 1 | 7 / 11 | 532 / 779 (68.3 %) |
| challenge-holdout-s7101 | 20 | 229 | 0 | 0 | 3 / 4 | 57 / 95 (60.0 %) |
| challenge-holdout-s7102 | 20 | 229 | 0 | 1 | 2 / 5 | 59 / 97 (60.8 %) |
| **Total** | 463 | 5,262 | **0** | 4 | 43 / 64 | 2478 / 3438 (72.1 %) |

Reading the tables:

- **Overlap:** the small and standard corpora of one seed share documents, and the format twins repeat the small corpus. The totals are not independent samples.
- **Non-conforming items that were not found** all went to review or "not stated"; none was reported as PASS.
- **Holdout coverage is about 72 %, dev about 95 %.** The main cause is certificates: 238 of 638 decidable checks (37 %) on holdout 2, because the extractor refuses multi-lot certificates when the delivered lot is unknown. Supplier quality specs reach 869 of 907 (96 %).
- **Plausibility ranges:** 0 false alarms on 9,021 true values over all runs. Of values scaled by ten, about 59 % (x0.1) and 74 % (x10) are caught; by 100 or 1,000 upwards about 97 %. A misread factor of ten is therefore not reliably caught by the range alone.

## 3. What the first holdout found

Assessment 0.1.0 had 0 false PASS on `small` dev and on the two main holdout sets, but **12 false PASS on the challenge holdout**, all in three product-card catalogues. The target product's card said "TBD" or "see Attachment 3"; the extractor took the value from another product's card and it passed.

0.1.1 withholds a value whose heading path names a sibling product (same code prefix) instead of the target. It uses the section path in the citation. All 12 are then withheld, dev is unaffected, and holdout 2 (new seeds, generated after the freeze) has 0 false PASS; its two challenge sets had 28 values withheld by this check.

## 4. Known errors that remain

| Error | Where | Cause | Handling |
|---|---|---|---|
| 1 false PASS | dev `standard`, V3-JB-CAT-13-S01, rated voltage | A marketing sentence claims 1510 V, the table guarantees >= 1500 V. The extractor misses the sentence, so the conflict is not seen | Extractor fix (0.3.0); invisible to the bridge |
| 4 false FAIL | holdout 2, cell length | The extractor reads the cell width (182.2 mm) as the length | Extractor fix (0.3.0) |
| Values read from test conditions | dev and holdout | "100 mm/min" parsed as "min. 100" | Withheld by the bridge; the root cause is in the extractor |
| Label remains in categories ("n: 16BB") | dev and holdout | Label not fully removed | Withheld as not recognised |
| 2 CTQs never decided | shelf life (month), Pmax temperature coefficient (%/degC) | Unit missing in `MeasureUnit` | Owner decision on a contract addition. Resolved in CA-066 (contracts 0.7.0), see `SPEC_REVIEW_STEP7_8_SYNTHETIC.md` |

## 5. Limitations

- Synthetic documents only; holdout layouts come from the same generator. The product-card layout was inspected to diagnose section 3, so it is no longer unseen.
- Both holdouts are now used. A further change needs new seeds.
- Scanned documents were not scored for step 6.
- The product-section guard needs a target product and works on headings; products side by side in table columns rely on the extractor.
- Plausible ranges and category spellings are engineering assumptions, not expert-reviewed.

## 6. Run configuration

```bash
cd packages/synthetic-data; D=../../data/synthetic
uv run msa-synthetic corpus-v3 --split holdout --seed 6101 --out $D/spec-corpus-v3-small-holdout-s6101-3.2.0
uv run msa-synthetic corpus-v3 --preset standard --split holdout --seed 6101 --out $D/spec-corpus-v3-standard-holdout-s6101-3.2.0
uv run msa-synthetic corpus-v3-formats --source $D/spec-corpus-v3-small-holdout-s6101-3.2.0 --out $D/spec-corpus-v3-small-holdout-s6101-formats-3.2.0
uv run msa-synthetic corpus-v3-challenge --split holdout --seed 7101 --out $D/spec-corpus-v3-challenge-holdout-s7101-3.2.0   # and 7102
# holdout 1: seeds 6001 and 7001, without format twins
cd ../../modules/spec_compliance
uv run msa-spec v3-assess --corpus $D/<corpus> --register $D/spec-corpus-v3-small-3.2.0/truth/ctq_register.json --report r.md --json r.json
```

The command exits with 1 when a false PASS occurs. The register is identical in every corpus (SHA-256 checked).
