# logistics-collector

> **Status (2026-12-15): first provider reader only.** The MPB dataset 99641 reader and an offline profiling CLI exist (plan P5-WP2, ADR-024(d)). There is **no** scheduling, fetching, continuous collection, storage, TWPort XML provider or shared logistics contract. Those need separate Owner authorization (see [ADR-017](../../docs/decisions/ADR-017-monorepo-and-logistics-collector-boundary.md), plan P5-WP1 / P5-WP3).

## Purpose

An independently buildable, testable and deployable service that **acquires logistics data from external sources, normalizes it into shared logistics events, validates and de-duplicates it, and stores it with provenance**.

It is a data-acquisition service, not a business module. It does **not** compute ETA, shortage risk, compliance results or recommendations; those belong to `modules/`.

## What exists now

| Path | Content |
|---|---|
| `src/logistics_collector/providers/mpb/reader.py` | Reads one 99641 monthly file. Detects the format from the content (CSV vs ODS), decodes CSV as `cp950` (or UTF-8 with BOM), keeps raw cell values and parses stripped fields. Dates `YYYYMMDD`; times `HHMM`, `HHMMSS` or `HH:MM`; Taiwan local time (UTC+8). |
| `src/logistics_collector/providers/mpb/ods.py` | Minimal streaming ODS reader (stdlib `zipfile` + `defusedxml`): repeated rows / cells, `text:s` spaces, first table only, cell value types kept. |
| `src/logistics_collector/providers/mpb/model.py` | `MpbPortCall`, the **internal** raw-record model (raw values + parsed fields + issues), and the issue codes. |
| `src/logistics_collector/providers/mpb/classify.py` | Analytical ship-type groups and Taiwan-port classification used by the profile. |
| `src/logistics_collector/providers/mpb/profile.py`, `report.py` | Manifest verification (SHA-256 and size), deduplication, profile sections, Markdown rendering. |
| `src/logistics_collector/cli.py` | `msa-logistics profile-mpb`. |

**Problems are reported, never silently repaired.** Row issues: `DECODE_ERROR`, `COLUMN_COUNT`, `MISSING_ARRIVAL_*` / `MISSING_DEPARTURE_*`, `UNPARSEABLE_DATE` / `UNPARSEABLE_TIME` (e.g. `949` with a lost leading zero), `DEPARTURE_BEFORE_ARRIVAL`, `INVALID_IMO` (7 digits + check digit), `INVALID_MMSI` (9 digits), `SPREADSHEET_COERCED` (an ODS text cell typed as a date), `DUPLICATE_CALL` (set by deduplication). File issues: `EXTENSION_MISMATCH`, `UTF8_BOM`, `HEADER_MISMATCH`, `NO_MIMETYPE`, `UNREADABLE`.

**`MpbPortCall` is not a shared contract.** Nothing outside this component may consume it. The shared logistics event schema belongs to [`packages/logistics-contracts`](../../packages/logistics-contracts/README.md) and is gated (P5-WP1).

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

In scope now: reading and profiling already-downloaded 99641 files.

Not in scope (each needs Owner authorization):
- fetching or scheduling downloads, retry / backoff, freshness tracking;
- TWPort XML polling or any continuous collection (P5-WP3);
- database storage, roles or migrations;
- normalized logistics events or any `packages/logistics-contracts` schema (P5-WP1);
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
│   ├── twport/     # planned, gated: Taiwan International Ports Corp. open-data XML
│   ├── carrier/    # optional future
│   └── ais/        # optional future, only if a spike proves value
├── ingestion/      # planned: fetch scheduling, retry/backoff, raw payload capture
├── normalization/  # planned: provider payload -> normalized logistics event (contract-defined)
└── validation/     # planned: schema/business checks, idempotency/dedup keys, freshness
```

## Provider scope

| Provider | Phase | Data | Shipment-level? | Notes |
|---|---|---|---|---|
| `twport` | 1 (planned) | Vessel arrival forecast / berthing / actual in-out (XML, rolling window) | No, vessel-level | No history; continuous collection is a long-running activity and needs explicit Owner authorization |
| `mpb` | 1 (reader exists) | Monthly vessel arrival/departure actuals since 2020-01 (CSV / ODS) | No, vessel-level | Open Government Data License v1; attribution mandatory. Profile: [MPB_99641_PROFILE.md](../../docs/research/logistics/MPB_99641_PROFILE.md) |
| `carrier` | Optional | Carrier or container-tracking milestones | Yes (booking / B/L / container) | Usually customer-gated or paid; not authorized |
| `ais` | Optional | Vessel positions | No | AIS is **not** a required source; AISstream.io shuts down 2026-12-31 |

Evidence and licensing details: [docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md](../../docs/research/logistics/LOGISTICS_DATA_FEASIBILITY.md) and [docs/validation/TECHNICAL_FEASIBILITY_REPORT.md §2](../../docs/validation/TECHNICAL_FEASIBILITY_REPORT.md).

## Boundary rules

1. **Vessel ≠ Shipment.** The collector stores vessel- or port-level events as such. It must not assert that a shipment was aboard a vessel; that link comes only from documents (B/L, booking, carrier events) and is handled downstream.
2. **Contracts.** Output events conform to [`packages/logistics-contracts`](../../packages/logistics-contracts/README.md). The collector does not define its own private event format for downstream use.
3. **Independence.** Own dependency set, own tests, own container image and deployment unit. It does not run inside the backend process and does not import business modules.
4. **Database.** May share the PostgreSQL instance, but writes only to its own schema/tables with its own role; business modules read through views or the contract-defined tables. Exact schema is **not** defined yet.
5. **Provenance.** Every stored record carries provider, provider record id, fetch time, licence tag and evidence class (`REAL_OBSERVED` / `PUBLIC_PROXY` / `SYNTHETIC`).
6. **Cost and authorization.** No paid provider, sign-up, bulk download, or continuous collection without explicit Owner authorization.
