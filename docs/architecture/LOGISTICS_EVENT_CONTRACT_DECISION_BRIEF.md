# Stage 2 logistics-event contract: decision brief (P5-WP1)

- **Date:** 2026-12-16
- **Status:** PROPOSAL / BLOCKED at the final-schema authorization gate
- **Scope:** review the prerequisites in `packages/logistics-contracts/README.md`; no final schema, code, database table, provider call or collection is authorized by this brief.
- **Source of work:** `CODING_AGENT_LOG.md` Stage 2; `docs/planning/DEVELOPMENT_PLAN.md` P5-WP1; Owner request to proceed until a decision is required.

## 1. Decision needed

Authorize the main agent to implement and test **P5-WP1, the versioned shared logistics-event contract**, within the boundaries in §4. This is authorization for local contract code and synthetic/documented fixtures only. It does **not** authorize continuous TWPort collection, a new schema/role/database, a paid provider, or a shipment-to-vessel inference.

Recommended answer: **approve P5-WP1 as bounded below**. Alternatives are in §5. The accepted contract will be proposed in code, tested against documented fixture shapes, and reviewed before producer/consumer implementation.

## 2. Prerequisite review

| README prerequisite | Evidence and authority | Status / implication |
|---|---|---|
| Phase-1 sources | ADR-017 CONFIRMED: MPB 99641 and TWPort XML are planned phase-1 public providers; owner/forwarder milestones are the documented shipment-link input (scope §4, plan P5-WP4). AIS is optional. | **Direction CONFIRMED.** Source coverage, uptime and shipment-level predictive value remain VERIFY; do not make either public provider the sole business source. |
| Meaning of arrival | `PROJECT_SCOPE.md` §6.1 and `domain_contracts.receiving.GoodsReceipt`: Physical Arrival is receipt at the destination facility. `QaRelease` is Available-to-Use. TWPort metadata labels `SIGNAL_DT` as passing the signal station and `ACT_PORT_DT` as actual berthing; MPB publishes actual port entry/exit without a more precise berth definition. | **Business target CONFIRMED.** Treat port timestamps as distinct vessel events. They are neither factory receipt nor shipment arrival ground truth. Do not collapse them into one generic arrival label. |
| Business entity fit | `Shipment`/`ShipmentLine` and `ReceiptLine` support split and partial quantities; a vessel IMO on a `Shipment` requires `vessel_link_reference`. | **Reviewed.** A vessel event can exist without a shipment. A shipment/line association needs a document-backed link and backend validation; the collector cannot assert it. |
| Phase-1 sample profiling | `PUBLIC_DATA_SOURCE_EVALUATION.md` profiled one MPB month and three Kaohsiung TWPort snapshots. `MPB_99641_PROFILE.md` profiled 81 monthly files / 254,882 deduplicated vessel calls. The source files remain git-ignored. | **Enough to propose an extensible event envelope**, not enough to claim cross-port field consistency, live-feed reliability or shipment linkage. The 26 low-volume MPB months stay excluded from calibration (ADR-026). |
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
- DCSA Track & Trace has a current multi-event model covering shipment, transport, equipment, IoT and reefer events: <https://dcsa.org/standards/track-and-trace>. Use it as an interoperability reference, not a claim that MPB/TWPort records are DCSA shipment events. Exact code mapping remains VERIFY.

## 3. Boundary and data-flow sketch

```mermaid
flowchart LR
  MPB[MPB vessel calls] --> C[Logistics collector]
  TW[TWPort vessel snapshots] --> C
  C --> V[Vessel-scoped events]
  DOC[Owner/forwarder document] --> B[Backend validation]
  V --> B
  B --> S[Document-backed shipment link]
  S --> E[Shipment/line ETA]
  R[Goods receipt] --> PA[Physical Arrival label]
  Q[QA release] --> AU[Available-to-Use label]
```

The proposed shared contract must preserve **subject scope** (vessel call versus shipment/line), **source event meaning**, **PLN/EST/ACT**, **event time and raw time**, **source/fetch/record times**, **provenance and field lineage**, **location**, **provider/native record reference**, and **revision/idempotency identity**. Exact field names, validators and enum members are implementation work after authorization. Source records that cannot establish a timezone or shipment association remain usable as raw or vessel-scoped evidence, not authoritative shipment milestones.

## 4. Bounded implementation after approval

1. Define immutable Pydantic v2 event/value models under `packages/logistics-contracts` and export versioned JSON Schemas (ADR-018). Use existing `domain-contracts` identifiers and provenance types where appropriate; avoid duplicating business entities.
2. Distinguish port signal, berth, port exit, MPB-reported entry/exit and facility receipt/QA release semantics. Keep a raw source event code plus a documented normalized code. Do not silently substitute one for another.
3. Preserve a raw timestamp when source timezone is unverified. An authoritative normalized instant requires a documented timezone basis and field lineage. Planned/estimated revisions remain traceable; duplicates are idempotent and corrections are versioned rather than erased.
4. Write synthetic fixtures and small documented fixture shapes derived from the existing public samples. Contract tests cover missing IMO, missing source ID, duplicate/revised events, naive time, invalid entity links, split shipment lines and partial receipts. Do not commit the raw public samples or confidential records.
5. Update the package README, producer/consumer interface notes, `CODING_AGENT_LOG.md`, `docs/development/` and `HANDOFF.md`; run affected component tests and `scripts/check_all.sh`. Review the diff before commit/push on `dev/foundation`.

**Excluded from this authorization:** new database DDL, continuously polling TWPort, new/bulk downloads, carrier/forwarder contact, paid APIs, live shipment linkage, and using public vessel arrival as a shipment ETA label. These remain separate work packages or gates.

## 5. Options and trade-offs

| Option | Benefit | Cost / risk |
|---|---|---|
| **A — Approve the bounded shared contract now (recommended)** | Unblocks P5-WP1 while preserving source semantics and future provider replaceability. Existing samples and confirmed decisions suffice for the initial shape. | Later source adapters may require additive fields; versioning and contract tests must catch breaking changes. Time-zone and cross-port semantics remain VERIFY. |
| B — Wait for more public history or live TWPort collection before any contract | More observations might refine provider mappings. | Continuous collection is separately gated and cannot supply shipment linkage; delaying the core contract also delays P5-WP2..4. |
| C — Keep provider-private event shapes | Fastest for one reader. | Producer/consumer drift, inconsistent provenance and greater later migration cost; conflicts with AGENTS.md §12.2's shared-contract boundary. |

**Decision request:** approve A, choose B, or state a constraint to change A. Approval of A authorizes only §4; it does not approve the excluded actions.

## 6. Reproduction and limitations

- `scripts/check_all.sh` runs the repository's offline lint/type/tests.
- `scripts/secrets_status.sh` reports state only; the kill switch was on in this review.
- The local sample counts were produced by decoding the three existing Big5 XML files, stripping the XML encoding declaration after decoding, then counting `SHIPS/SHIP` tags and populated child fields. No new sample was downloaded.
- The samples cover Kaohsiung at one retrieval time. Field fill and timestamp interpretation for other ports, later revisions and seasonal conditions remain unverified. No public sample demonstrates shipment association or Available-to-Use timing.
