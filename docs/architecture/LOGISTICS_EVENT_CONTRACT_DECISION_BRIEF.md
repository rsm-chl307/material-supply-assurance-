# Stage 2 logistics-event contract: evidence review (P5-WP1)

- **Date:** 2026-12-16
- **Status:** evidence review complete; final schema BLOCKED at its authorization gate
- **Scope:** record the prerequisite review and source observations. No final schema, code, database table, provider call or collection was performed.
- **Source of work:** `CODING_AGENT_LOG.md` Stage 2; `docs/planning/DEVELOPMENT_PLAN.md` P5-WP1; Owner request to proceed until a decision is required.

## 1. Prerequisite review

| README prerequisite | Evidence and authority | Status / implication |
|---|---|---|
| Phase-1 sources | ADR-017 CONFIRMED: MPB 99641 and TWPort XML are planned phase-1 public providers; owner/forwarder milestones are the documented shipment-link input (scope §4, plan P5-WP4). AIS is optional. | **Direction CONFIRMED.** Source coverage, uptime and shipment-level predictive value remain VERIFY; do not make either public provider the sole business source. |
| Meaning of arrival | `PROJECT_SCOPE.md` §6.1 and `domain_contracts.receiving.GoodsReceipt`: Physical Arrival is receipt at the destination facility. `QaRelease` is Available-to-Use. TWPort metadata labels `SIGNAL_DT` as passing the signal station and `ACT_PORT_DT` as actual berthing; MPB publishes actual port entry/exit without a more precise berth definition. | **Business target CONFIRMED.** Treat port timestamps as distinct vessel events. They are neither factory receipt nor shipment arrival ground truth. Do not collapse them into one generic arrival label. |
| Business entity fit | `Shipment`/`ShipmentLine` and `ReceiptLine` support split and partial quantities; a vessel IMO on a `Shipment` requires `vessel_link_reference`. | **Reviewed.** A vessel event can exist without a shipment. A shipment/line association needs a document-backed link and backend validation; the collector cannot assert it. |
| Phase-1 sample profiling | `PUBLIC_DATA_SOURCE_EVALUATION.md` profiled one MPB month and three Kaohsiung TWPort snapshots. `MPB_99641_PROFILE.md` profiled 81 monthly files / 254,882 deduplicated vessel calls. The source files remain git-ignored. | **Reviewed.** Cross-port field consistency, live-feed reliability and shipment linkage remain unverified. The 26 low-volume MPB months stay excluded from calibration (ADR-026). |
| Contract technology | ADR-018 D2 CONFIRMED: Pydantic v2 is the source of truth and JSON Schema is exported. Existing `domain-contracts` is versioned and uses strict immutable records. | **Already decided.** The README's technology-choice wording is stale; no repeat Owner decision is needed. A separate `logistics-contracts` version will be established with its first implementation. |

### Local sample observations (PUBLIC / REAL_OBSERVED, vessel level)

The already-authorized samples were retrieved on 2026-12-15T14:33:11Z. Read-only profiling on 2026-12-16 found:

| Existing file | Rows | `VISA_NO` | `IMO` | `SIGNAL_DT` | `ACT_PORT_DT` | `LEAVE_DT` |
|---|---:|---:|---:|---:|---:|---:|
| `twport_KHH_type5.xml` (forecast) | 65 | 65 | 46 | 0 | 3 | 3 |
| `twport_KHH_type6.xml` (actual inbound) | 74 | 74 | 46 | 35 | 74 | 38 |
| `twport_KHH_type7.xml` (actual outbound) | 31 | 31 | 29 | 29 | 0 | 31 |

All three have 22 XML fields. Their populated time strings carry no UTC offset; the sample uses Chinese AM/PM markers. The official dataset metadata does not state a timezone. Preserve raw values and mark normalized time-zone basis as **VERIFY** until supported by source documentation or a documented provider confirmation. Do not turn a naive source time into an asserted UTC instant silently.

Sample SHA-256 (type 5 / 6 / 7): `af735ba1d93c343d9a0a5a910cdb804ca766dc55f8715f638d7322c6ff596823`, `32666331f5c6d789d68c04713e86792edd7f70ebc74c44d1d66f5c0b30e82073`, `9c3ef1edab9c44a0eb4b2af5870a2371d15f17f60a6fd42218c2d9aae97574bf`.

The MPB history is **REAL_OBSERVED for vessel calls** and only **PUBLIC_PROXY** for port-side scenario parameters. It has no Taiwan port-of-call field or shipment/container/B/L identifier; 2024-05 is absent. TWPort metadata lists a 10-minute refresh; its actual entry/exit feed covers the last 24 hours. One-time snapshots are not a historical ETA forecast series. The published fields and sample files contain no B/L, booking or container reference.

### Official-source check (accessed 2026-12-16)

- MPB dataset 99641: monthly, free, 17 listed fields including IMO/MMSI and actual entry/exit dates and times, OGDL v1: <https://data.gov.tw/dataset/99641>.
- Kaohsiung inbound forecast dataset 8157: 10-minute refresh; lists signal, estimated berth and actual berth fields: <https://data.gov.tw/dataset/8157>.
- Kaohsiung actual entry/exit dataset 16826: last 24 hours, 10-minute refresh, same vessel-oriented field family: <https://data.gov.tw/dataset/16826>.
- Government Open Data License v1 allows broad reuse, including products/services, but requires source attribution: <https://data.gov.tw/license/>. The implementation must retain provider, dataset, license and source references.
- DCSA Track & Trace has a current multi-event model covering shipment, transport, equipment, IoT and reefer events: <https://dcsa.org/standards/track-and-trace>. The package README names it as an interoperability reference; MPB/TWPort records are not established as DCSA shipment events. Exact code mapping remains VERIFY.

## 2. Reproduction and limitations

- `scripts/check_all.sh` runs the repository's offline lint/type/tests.
- `scripts/secrets_status.sh` reports state only; the kill switch was on in this review.
- The local sample counts were produced by decoding the three existing Big5 XML files, stripping the XML encoding declaration after decoding, then counting `SHIPS/SHIP` tags and populated child fields. No new sample was downloaded.
- The samples cover Kaohsiung at one retrieval time. Field fill and timestamp interpretation for other ports, later revisions and seasonal conditions remain unverified. No public sample demonstrates shipment association or Available-to-Use timing.
