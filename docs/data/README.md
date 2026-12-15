# docs/data/

Data documentation: dataset provenance records, data dictionaries, licence/attribution notes, and synthetic-generator assumption manifests.

Each dataset added under `data/` must get a record here covering: source URL, retrieval date, licence/terms, geographic and temporal coverage, sample size, label definition, missingness, known bias, and evidence class (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`).

## Interface briefs

- [`SYNTHETIC_SPEC_DOCUMENTS.md`](SYNTHETIC_SPEC_DOCUMENTS.md): format of the synthetic SPEC / COA documents and their ground truth (generator ↔ parser).

## Local models and samples (git-ignored, provenance records)

| Item | Location | Source / revision | Licence | Retrieved | Size | Evidence class / use |
|---|---|---|---|---|---|---|
| BGE-M3 embedding model | `data/models/bge-m3/` | `huggingface.co/BAAI/bge-m3`, revision `5617a9f61b028005a4858fdac845db406aefb181`; inference files only (no `onnx/`, no images). SHA-256 `pytorch_model.bin` = `b5e0ce34…6aad38` | MIT | 2026-12-15 | 2.2G | Model, not data. V9 local-embedding candidate and B6 Q2 local capability (ADR-024) |
| MPB 99641 sample (October 2026 monthly CSV, Big5) | `data/public/logistics_samples/` | `data.gov.tw/dataset/99641` → motcmpb.gov.tw | Open Government Data License v1 (attribution) | 2026-12-15 | 1.5 MB, 3,551 rows | REAL_OBSERVED, vessel level; evaluation only |
| TWPort XML Kaohsiung types 5 / 6 / 7 (one snapshot each) | `data/public/logistics_samples/` | `tpnet.twport.com.tw/IFAWeb/Reports/OpenData/GetOpenData` | Open Government Data License v1 (attribution) | 2026-12-15 | 65 / 74 / 31 records | REAL_OBSERVED, vessel level; evaluation only |

Evaluation: `docs/research/logistics/PUBLIC_DATA_SOURCE_EVALUATION.md`.
