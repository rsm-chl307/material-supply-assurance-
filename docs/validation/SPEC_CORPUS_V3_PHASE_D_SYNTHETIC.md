# SPEC corpus v3 Phase D — CTQ extraction baseline (SYNTHETIC)

- **Evidence class:** SYNTHETIC; status `DRAFT_SYNTHETIC_NOT_APPROVED`. Synthetic documents written by our own generator, assumed limits, no expert review. These numbers show how a deterministic baseline behaves on our templates; they are **not** an estimate of accuracy on real supplier documents.
- **Task:** CA-060; Owner request "開始v3.2以及phase d" (2026-12-20); ADR-031 (holdout by unseen layout), ADR-032 (no OCR engine in the extractor; citations scored separately), ADR-033 (pinned splits).
- **Extractor:** `modules/spec_compliance/src/spec_compliance/v3/`, version `spec-v3-extract-0.1.0`, source SHA-256 (concatenated `v3/*.py`) `941bc0264fd80f34207f8fbfcffde6541a67cd121821b5502e4cf1310a2ac1fa`, frozen before the holdout run.
- **Splits:** `docs/data/spec_v3_2_benchmark_splits.json` v2.0.0 (corpus 3.2.0; same document selection as v1.0.0: regression 39, fixed holdout 158, holdout challenge 30, holdout OCR 110).

## 1. Method

Deterministic and rule-based; no LLM, no OCR engine, no network. The register (`ctq_register.json`) is passed by path: the extractor reads CTQ names and aliases, comparators and canonical units. It reads the register values only to break ties between CTQs that share a label, and to flag a value with no unit whose magnitude is more than 20 times off the register value. Inputs: digital PDF / XLSX text layers and OCR text layers. A PDF without a text layer yields `NEEDS_REVIEW` (`NO_TEXT_LAYER`) for every CTQ.

Statuses: STATED (value, context, citation), NOT_STATED, DELEGATED (target document / standard), PLACEHOLDER, CONFLICT (two different values), NEEDS_REVIEW (unreadable, ambiguous or refused).

Metrics (`spec_compliance.v3.score`):

| Metric | Definition |
|---|---|
| status accuracy | predicted status = expected status, over all facts. Expected = truth status, except NEEDS_REVIEW for image-only twins and for facts with `ocr_value_intact: false` |
| value accuracy | truth-STATED facts predicted STATED with the exact canonical value (Decimal equality of every limit, inclusivity, tolerance; categorical sets; attestation text) |
| value precision | correct values / all STATED predictions |
| wrong value | STATED predictions whose value is not the truth value, on facts that are STATED, CONFLICT or NEEDS_REVIEW in truth (the safety metric) |
| citation | only on correct values: page or cell row, deepest section heading, anchor (table caption / clause / note label), quote contains the value |
| chain recall | truth POINTER / SUPERSEDED locations present in the predicted chain (role and page or cell) |

Baseline for comparison: none existed for corpus v3 (the v2 parser reads a single fixed layout). This run is the baseline.

## 2. Development results (dev split and regression set; tuning allowed)

| Set | facts | status | value acc. | value prec. | wrong | page | section | anchor | chain recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| small dev 3.2.0 | 2,390 | 99.4 % | 99.2 % | 99.7 % | 3 | 100 % | 100 % | 96.2 % | 94.1 % (135) |
| standard dev 3.2.0 (not used for tuning) | 10,300 | 99.2 % | 98.6 % | 99.6 % | 19 | 100 % | 100 % | 96.2 % | 93.3 % (599) |
| challenge dev 3.2.0 | 339 | 99.4 % | 97.7 % | 98.3 % | 3 | 100 % | 100 % | 100 % | 100 % (14) |
| regression set, small dev part (29 docs) | 374 | 99.7 % | 100 % | 99.5 % | 1 | 100 % | 100 % | 94.4 % | 94.7 % (19) |
| regression set, challenge part (10 docs) | 114 | 98.2 % | 98.0 % | 100 % | 0 | 100 % | 100 % | 100 % | 100 % (5) |
| dev scan 3.1.0, image only | 912 | 100 % (all NEEDS_REVIEW) | – | – | 0 | – | – | – | – |
| dev scan 3.1.0, OCR text layer | 912 | 50.4 % | 27.8 % | 85.2 % | 24 | 100 % | n/a* | n/a* | – |

\* 3.1.0 truth has no section or anchor; those scores are not computed for it. The 3.2.0 dev scan was not rebuilt (§5).

## 3. Holdout results (scored once; seen / unseen layout)

| Set | facts | status | value acc. | value prec. | wrong | page | section | anchor | chain recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed holdout, small holdout part (139 docs) | 2,263 | 91.3 % | 83.3 % | 96.2 % | 45 | 100 % | 99.9 % | 95.3 % | 94.2 % (69) |
| — seen layouts | 1,111 | 98.4 % | 97.7 % | 99.7 % | 1 | 100 % | 99.9 % | 91.8 % | 92.5 % (53) |
| — unseen layouts | 1,152 | 84.6 % | 69.5 % | 91.9 % | 44 | 100 % | 100 % | 100 % | 100 % (16) |
| fixed holdout, standard holdout part (19 docs, seen) | 211 | 98.6 % | 98.5 % | 97.1 % | 2 | 100 % | 100 % | 100 % | – |
| holdout challenge (30 docs) | 339 | 82.9 % | 80.9 % | 85.4 % | 4 | 100 % | 100 % | 100 % | – |
| — seen layouts | 55 | 98.2 % | 100 % | 100 % | 0 | | | | |
| — unseen layouts | 284 | 79.9 % | 76.1 % | 81.4 % | 4 | | | | |
| holdout OCR, image only (55 twins) | 1,036 | 100 % (all NEEDS_REVIEW) | – | – | 0 | – | – | – | – |
| holdout OCR, OCR text layer (55 twins) | 1,036 | 36.7 % | 25.2 % | 84.6 % | 24 | 99.2 % | 45.5 % | 76.5 % | 18.2 % (33) |
| — OCR set, seen layouts (both inputs) | 946 | 78.7 % | 33.6 % | 84.7 % | 15 | | | | |
| — OCR set, unseen layouts (both inputs) | 1,126 | 59.7 % | 17.7 % | 84.5 % | 9 | | | | |

Fixed holdout combined (158 documents, 2,474 facts): status 91.9 %, wrong values 47.

Where the unseen-layout loss comes from (fixed holdout, aggregate breakdown only; holdout documents were not opened for diagnosis):

| Unseen layout | facts | status | value acc. | wrong |
|---|---:|---:|---:|---:|
| COA-MULTILOT | 116 | 100 % | 30.0 % | 42 |
| BOM-ANNEX | 572 | 82.5 % | 63.8 % | 0 |
| CAT-CARDS | 116 | 60.3 % | 50.5 % | 0 |
| DS-PROSE | 116 | 75.9 % | 60.0 % | 2 |
| PS-GTP | 116 | 96.6 % | 100 % | 0 |
| QS-SPLIT | 116 | 100 % | 100 % | 0 |

Truth STATED facts in the small holdout part were predicted CONFLICT 57 times, DELEGATED 80 times and NOT_STATED 53 times. Four PLACEHOLDER facts came out NOT_STATED.

## 4. How to read these results

- **Seen against unseen is the key comparison.** On layouts the extractor was developed against, it is near the dev level (holdout seen 97.7 % value accuracy against 99.2 % on dev). On unseen layouts it drops to 69.5 %. A rule-based extractor generalises to new wording of known structures, not to new structures. This is the gap any RAG / LLM extraction (gated, V8) must be measured against on the same splits.
- **Most unseen-layout errors are refusals, not wrong values.** BOM-ANNEX, CAT-CARDS and DS-PROSE lose value accuracy through CONFLICT, NOT_STATED or DELEGATED, which a reviewer sees.
- **One dangerous failure: COA-MULTILOT.** The certificate lists several lots, and truth is the delivered lot's result. The extractor has no rule for the delivered lot: it reports another lot's result as STATED in 42 cases. For conformance this is the worst outcome, so the next extractor version should detect multi-lot certificates and return NEEDS_REVIEW unless a delivered-lot marker selects one lot.
- **OCR:** image-only input is always refused, as required. On the OCR text layer the extractor recovers a quarter of the values, with value precision 85 %. Most unreadable values become NOT_STATED or NEEDS_REVIEW rather than guesses, but 24 wrong values remain. Typical causes on dev: `≤` read as `<` (inclusivity lost), and digits misread by OCR inside a still-intact pattern. Section citations are weak on OCR (45.5 %) because headings carry no font information there; the extractor finds them by numbering patterns only.
- **Citations:** whenever the value is right, the page is right (100 % digital). Section and anchor scores show that the citation can be shown to a reviewer as "Section › clause / table row".

## 5. Limitations

- SYNTHETIC only; templates are ours. No real supplier document was scored; the Public Document Benchmark (PUBLIC_PROXY) has no CTQ truth yet.
- The dev scan of corpus 3.2.0 was not rebuilt. The first build stopped part-way (most likely out of memory while benchmarks ran), and the rerun was stopped to finish the holdout scan. OCR development used the 3.1.0 dev scan (rendered documents identical except two catalogue documents; no section truth).
- One OCR engine (Tesseract 5.5.0) and simulated degradation only.
- `wrong value` counts inclusivity errors (`<` against `≤`) as wrong; for a MAX limit this is conservative.
- The extractor reads register values only to break ties and to flag a unit-less value far from the register scale; a real register's values would play the same role.
- Holdout errors were not diagnosed at document level, and nothing was tuned after the holdout run. Fixes go into a new extractor version, which must be scored on a new splits version.

## 6. Run configuration

```bash
cd modules/spec_compliance
D=../../data/synthetic; S=../../docs/data/spec_v3_2_benchmark_splits.json
# development
uv run --no-sync msa-spec v3-benchmark --corpus $D/spec-corpus-v3-small-3.2.0 --report dev.md --json dev.json
uv run --no-sync msa-spec v3-benchmark --corpus $D/spec-corpus-v3-small-3.2.0 --splits $S --set regression \
    --corpus-key small_dev --report reg.md
# holdout (once)
uv run --no-sync msa-spec v3-benchmark --corpus $D/spec-corpus-v3-small-holdout-3.2.0 --splits $S \
    --set fixed_holdout --corpus-key small_holdout --report fh.md --json fh.json
uv run --no-sync msa-spec v3-benchmark --corpus $D/spec-corpus-v3-standard-holdout-3.2.0 --splits $S \
    --set fixed_holdout --corpus-key std_holdout --report fh-std.md
uv run --no-sync msa-spec v3-benchmark --corpus $D/spec-corpus-v3-challenge-holdout-3.2.0 --splits $S \
    --set holdout_challenge --corpus-key challenge_holdout --report hc.md
uv run --no-sync msa-spec v3-benchmark --corpus $D/spec-corpus-v3-small-holdout-scan-3.2.0 \
    --register $D/spec-corpus-v3-small-holdout-3.2.0/truth/ctq_register.json --splits $S \
    --set holdout_ocr --corpus-key small_holdout_scan --report ho.md
```

Corpora: generator `msa-synthetic-data` 0.2.0, corpus 3.2.0, register 3.0.0, seeds 1 (dev), 1001 (holdout), 2001 / 3001 (challenge), scan seed 1001 (holdout scan; Tesseract 5.5.0, Augraphy 8.2.6). `--workers 3`. Output is deterministic for these inputs. The holdout OCR run first failed before scoring because the scan corpus has no register copy, and was rerun once with `--register`; the CLI now reports this case with exit code 2.
