# data/

Local data workspace. **Data files are not committed to Git** (see root `.gitignore`); only this README and `.gitkeep` placeholders are tracked.

| Directory | Content | Evidence class |
|---|---|---|
| `data/public/` | Public datasets retrieved under a known licence (e.g. Open Government Data License v1), with source URL and retrieval date recorded | `PUBLIC_PROXY` (or `REAL_OBSERVED` for vessel-level actuals — never shipment-level unless linked by documents) |
| `data/synthetic/` | Output of the configurable synthetic data generator, with seed and generator version | `SYNTHETIC` |
| `data/processed/` | Derived datasets (cleaned, joined, feature tables) with lineage to their inputs | Inherits the class of its inputs; mixed classes must stay distinguishable |

Rules:

- No bulk downloads without Owner authorization; no confidential, personal or restricted third-party data; no secrets.
- Do not commit supplier PDFs or copyrighted standards; store URL + access date + extracted values instead.
- Every dataset needs a provenance record (source, retrieval date, licence, coverage, sample size, known bias) — location to be defined under `docs/data/`.
- Large or shareable datasets need a storage decision before use (not decided).
