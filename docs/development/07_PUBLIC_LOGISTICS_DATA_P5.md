# 07: Public logistics data: MPB 99641 reader and profile (P5-WP2 part)

## 1. Status and scope

| Item | Value |
|---|---|
| Status | **Done** |
| Covers | Reader plus profile only |
| Authorization | ADR-024(d) evaluation; Owner approved the 99641 download and the new component `services/logistics-collector` (ADR-025) |
| Executed by | A subagent (CA-013); verified by the main agent |
| Not in scope (gated) | The shared `packages/logistics-contracts` schema (P5-WP1), TWPort XML collection, scheduling, storage |

## 2. What was built

**Component `services/logistics-collector`, provider `mpb`:**

| File | Role |
|---|---|
| `reader.py` | CSV / ODS reader. Detects the format from the content, because several file extensions are wrong. Handles Big5 / cp950 and UTF-8-BOM. |
| `ods.py` | Streaming ODS reader on stdlib `zipfile` plus `defusedxml` |
| `model.py` | Internal `MpbPortCall` model. **Not a shared contract.** |
| `classify.py` | Ship-type groups and Taiwan port prefixes |
| `profile.py`, `report.py` | Profiling and report generation |

**CLI:** `msa-logistics profile-mpb`. It checks every file's SHA-256 against the download manifest.

**Report:** `docs/research/logistics/MPB_99641_PROFILE.md`, labelled REAL_OBSERVED (vessel level), with attribution. It is generated entirely by the CLI and is byte-reproducible.

## 3. Methods and design decisions

- **Problems are reported, never guessed.** Examples:
  - times that lost their leading zero (2025-10, 2026-03);
  - call signs turned into dates by a spreadsheet;
  - departure before arrival.

  Raw values are kept next to parsed fields.
- **Dedup key:** call sign, otherwise a valid IMO (check digit verified), otherwise MMSI, plus the actual arrival time. Rows that cannot be keyed are kept and counted.
- **Each file lists the calls that departed in its month.** This was found from the data.
- **No causal claims.** Disruption and Lunar New Year patterns are described factually only.

## 4. How to run and verify

```bash
cd services/logistics-collector && uv run pytest
uv run msa-logistics profile-mpb --raw ../../data/public/mpb_99641/raw \
  --manifest ../../data/public/mpb_99641/manifest.json \
  --report ../../docs/research/logistics/MPB_99641_PROFILE.md --json ../../data/processed/mpb_99641_profile.json
```

## 5. Results (REAL_OBSERVED, vessel level)

- **Volume:** 81 files (2024-05 is absent from the dataset); 255,905 rows; 254,882 unique calls. Cargo groups are 73.7% of calls, containers 32.3%.
- **Port stay P50 / P90 (hours):**

  | Group | P50 | P90 |
  |---|---|---|
  | Container | 12.1 | 27.6 |
  | Dry bulk | 48.7 | 143.8 |
  | Tanker | 26.9 | 77.3 |

- **2021–2022:** the container P50 port stay peaked at 15.3 h (2021-Q4), against a 10.7 h average in 2020.
- **Lunar New Year:** container arrivals dropped in 7 of 7 years (ratio 0.51–0.89).
- **Low-volume months:** 26 files (2023-07..2025-07, mostly) are well below the median. This looks like a change in **publication coverage**, not in traffic, but it is unexplained.

## 6. Limitations and open items

- **No ocean transit time and no Taiwan arrival-port field.** There is no shipment association either (Vessel ≠ Shipment).
- **Low-volume months must be masked or explained.** Possible approaches: ask the Maritime and Port Bureau, or exclude those months. Owner decision.
- **Generator calibration is a separate planned task** (P2-WP4 extension). Candidates:
  - port-disruption length;
  - Lunar New Year seasonality;
  - vessel port stay.

## 7. Handover notes

- **Shared contract.** When `packages/logistics-contracts` is authorized, map `MpbPortCall` to it in this provider. Do not change the shared contract from here.
- **Time zone.** Times are Taiwan local time (UTC+8).

## 8. Commits

See `CODING_AGENT_LOG.md` CA-013.
