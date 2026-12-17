# logistics-collector

> **Status (2026-12-17):** MPB/TWPort offline adapters and synthetic-only collector persistence are implemented. An Owner-authorized, bounded Kaohsiung type 5/6/7 observation is in progress; see `docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`. See [ADR-017](../../docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md) and P5-WP2/3.

## Purpose

An independently buildable, testable and deployable service that **acquires logistics data from external sources, normalizes it into shared logistics events, validates and de-duplicates it, and stores it with provenance**.

It is a data-acquisition service, not a business module. It does **not** compute ETA, shortage risk, compliance results or recommendations; those belong to `modules/`.

## What exists now

| Path | Content |
|---|---|
| `src/logistics_collector/providers/mpb/reader.py` | Reads one 99641 monthly file. Detects the format from the content (CSV vs ODS), decodes CSV as `cp950` (or UTF-8 with BOM), keeps raw cell values and parses stripped fields. Dates `YYYYMMDD`; times `HHMM`, `HHMMSS` or `HH:MM`. Its UTC+08 profile assumption is not exported as an authoritative event instant. |
| `src/logistics_collector/providers/mpb/ods.py` | Minimal streaming ODS reader (stdlib `zipfile` + `defusedxml`): repeated rows / cells, `text:s` spaces, first table only, cell value types kept. |
| `src/logistics_collector/providers/mpb/model.py` | `MpbPortCall`, the **internal** raw-record model (raw values + parsed fields + issues), and the issue codes. |
| `src/logistics_collector/providers/mpb/normalize.py` | Maps parsed MPB entry/exit times to vessel-scoped shared events, retaining raw source values and issues. |
| `src/logistics_collector/providers/twport/` | Offline Big5 XML snapshot parser and source-preserving event mapping for feed types 5, 6 and 7. |
| `src/logistics_collector/normalization.py` | Normalization result/issue types and in-memory overlapping-snapshot deduplication with revisions. |
| `src/logistics_collector/storage.py`, `freshness.py` | Synthetic-only local PostgreSQL writer with cross-batch revisions; evidence-backed source freshness classification. |
| `migrations/` | Collector-owned Alembic history for `logistics` tables and a `logistics_api` view. |
| `src/logistics_collector/pilot.py` | Hard-capped local KHH observation; public raw XML and manifest stay under git-ignored `data/public/`. |
| `src/logistics_collector/providers/mpb/classify.py` | Analytical ship-type groups and Taiwan-port classification used by the profile. |
| `src/logistics_collector/providers/mpb/profile.py`, `report.py` | Manifest verification (SHA-256 and size), deduplication, profile sections, Markdown rendering. |
| `src/logistics_collector/cli.py` | `msa-logistics profile-mpb`. |

**Problems are reported, never silently repaired.** Row issues: `DECODE_ERROR`, `COLUMN_COUNT`, `MISSING_ARRIVAL_*` / `MISSING_DEPARTURE_*`, `UNPARSEABLE_DATE` / `UNPARSEABLE_TIME` (e.g. `949` with a lost leading zero), `DEPARTURE_BEFORE_ARRIVAL`, `INVALID_IMO` (7 digits + check digit), `INVALID_MMSI` (9 digits), `SPREADSHEET_COERCED` (an ODS text cell typed as a date), `DUPLICATE_CALL` (set by deduplication). File issues: `EXTENSION_MISMATCH`, `UTF8_BOM`, `HEADER_MISMATCH`, `NO_MIMETYPE`, `UNREADABLE`.

**`MpbPortCall` and `TwportRow` are internal source records.** Downstream consumers use [`packages/logistics-contracts`](../../packages/logistics-contracts/README.md) 0.1.0; the adapters do not assert shipment links or a source timezone for exported instants.

## Commands

```bash
cd services/logistics-collector
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
uv run pytest

# Profile the downloaded history (offline; files are git-ignored under data/)
uv run msa-logistics profile-mpb \
  --raw ../../data/public/mpb_99641/raw \
  --manifest ../../data/public/mpb_99641/manifest.json \
  --report ../../docs/research/logistics/MPB_99641_PROFILE.md \
  --json ../../data/processed/mpb_99641_profile.json
```

`profile-mpb` refuses (exit code 2, nothing written) if any file listed in the manifest is missing or its SHA-256 / size differs. Output contains no wall-clock time or randomness, so re-running gives identical files. A full run over the 81 files takes about 40 s on the development machine.

Tests use small hand-made fixtures written at test time; they need neither `data/` nor the network.

## Scope boundary

Implemented offline: existing MPB reader/profile, MPB event normalization, TWPort XML snapshot parsing and event normalization, in-memory snapshot deduplication, and synthetic-only local persistence/freshness.

Not implemented in this batch (apply the stated gates before gated actions):
- unrestricted fetching or scheduling, retry / backoff, production freshness tracking;
- TWPort XML polling beyond the authorized 48-hour / 24-request KHH observation (P5-WP3);
- real/public data database storage; the local `msa_dev` collector writer accepts SYNTHETIC data only;
- any link between a vessel call and a shipment (**Vessel ≠ Shipment**).

## Data and licences

| Item | Licence |
|---|---|
| MPB dataset 99641 (data.gov.tw/dataset/99641) | Open Government Data License v1; **attribution required**: "Source: MOTC Maritime and Port Bureau, data.gov.tw dataset 99641". Evidence class REAL_OBSERVED (vessel level). |
| `defusedxml` 0.7.1 (runtime) | Python Software Foundation License |
| `types-defusedxml` (dev) | Apache-2.0 |
| `pytest`, `ruff`, `mypy` (dev) | MIT |

`pandas` + `odfpy` were not used: the 17-column tables need only a streaming reader, and `defusedxml` protects against hostile XML (no DTD / entity expansion).

## Planned layout (unchanged)

```
src/logistics_collector/
├── providers/
│   ├── mpb/        # exists: reader + profiler (no fetching)
│   ├── twport/     # exists: offline XML snapshot reader/normalizer; polling gated
│   ├── carrier/    # optional future
│   └── ais/        # optional future, only if a spike proves value
├── ingestion/      # planned: fetch scheduling, retry/backoff, raw payload capture
├── normalization.py # exists: offline result/issue and snapshot revision handling
└── validation/     # planned: schema/business checks, idempotency/dedup keys, freshness
```

## Provider scope

| Provider | Phase | Data | Shipment-level? | Notes |
|---|---|---|---|---|
| `twport` | 1 (offline parser exists) | Vessel arrival forecast / berthing / actual in-out (XML, rolling window) | No, vessel-level | No stored history; continuous collection is a long-running activity and needs explicit Owner authorization |
| `mpb` | 1 (reader and adapter exist) | Monthly vessel arrival/departure actuals since 2020-01 (CSV / ODS) | No, vessel-level | Open Government Data License v1; attribution mandatory. Profile: [MPB_99641_PROFILE.md](../../docs/research/logistics/MPB_99641_PROFILE.md) |
| `carrier` | Optional | Carrier or container-tracking milestones | Yes (booking / B/L / container) | Usually customer-gated or paid; not authorized |
| `ais` | Optional | Vessel positions | No | AIS is **not** a required source; AISstream.io shuts down 2026-12-31 |

Evidence and licensing details: [docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md](../../docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md) and [docs/validation/TECHNICAL_FEASIBILITY_REPORT.md §2](../../docs/validation/TECHNICAL_FEASIBILITY_REPORT.md).

## Boundary rules

1. **Vessel ≠ Shipment.** The collector stores vessel- or port-level events as such. It must not assert that a shipment was aboard a vessel; that link comes only from documents (B/L, booking, carrier events) and is handled downstream.
2. **Contracts.** Output events conform to [`packages/logistics-contracts`](../../packages/logistics-contracts/README.md). The collector does not define its own private event format for downstream use.
3. **Independence.** Own dependency set, own tests, own container image and deployment unit. It does not run inside the backend process and does not import business modules.
4. **Database.** May share the PostgreSQL instance, but writes only to its own schema/tables with its own role; business modules read through views or the contract-defined tables. No collector table or writer is implemented yet.
5. **Provenance.** Every stored record carries provider, provider record id, fetch time, licence tag and evidence class (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`).
6. **Cost and authorization.** No paid provider, sign-up, bulk download, or continuous collection without explicit Owner authorization.
