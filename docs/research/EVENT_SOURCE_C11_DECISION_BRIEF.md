# C11 event-source and licensing decision brief

Status: **OPEN — Owner decision required before live P7 source ingestion.** Checked 2026-12-17 (UTC). This is a read-only review of official metadata and terms; no dataset was downloaded or collected for P7.

## Decision object

Choose which event information may enter the Event Intelligence workflow, and under what use, attribution, retention, and rate limits. A source licence permits a type of reuse; it does not prove that an event affected a specific shipment. P7-WP1's current synthetic scoring is source-neutral and confers no permission to ingest a feed.

## Candidate source matrix

| Candidate | Evidence and possible role | Licence/access status | Gaps before onboarding |
|---|---|---|---|
| MPB **Navigation Notices** (航船布告), [dataset 179037](https://data.gov.tw/dataset/179037) | Official dataset lists notice dates, content, location/shape and source links. Candidate for a maritime disruption **event**, not a cargo delay label. | Metadata says OGDL v1, free. Its listed update frequency is `每0900日`, which is ambiguous; actual cadence is VERIFY. | Inspect a small permitted sample, geometry/time semantics, notice corrections and the specific relevance to Taiwan ports. No event-to-shipment association. |
| CWA **Weather Warnings** [W-C0033-001](https://opendata.cwa.gov.tw/dataset/all/W-C0033-001), [product description](https://opendata.cwa.gov.tw/opendatadoc/Warning/W-C0033-001.pdf) | Official weather alerts include location and valid times. Candidate for a regional hazard event; warning does not establish a port closure or shipment delay. | Dataset page says free, irregular updates, and CWA platform usage rules; file/API access requires login/token. The [rules page](https://opendata.cwa.gov.tw/about/rules) did not expose full terms to the read-only browser. Exact reuse/retention/attribution and request limits: **VERIFY**. | Obtain and review the effective CWA terms and API limits before use. Validate port-area mapping, warning revisions and observed operational impact separately. |
| Internal shipment/port milestones | A document-backed user-entered notice can support shipment-specific impact once the backend validates identity and provenance. | Permission depends on the Owner's operational data rights and internal access policy: **OPEN**. | Define allowed documents, privacy controls, retention and the authoritative approval boundary; no confidential data in Git or external LLM calls. |
| TWPort vessel snapshots / MPB 99641 | Existing Stage 3A vessel data may corroborate port activity, subject to its own source and sampling rules. | Existing ADR-024/029 scope applies; no new collection authorized here. | Vessel ≠ Shipment. Source timezones and longitudinal behavior still VERIFY; cannot be treated as independent corroboration when derived from the same underlying observation. |

[OGDL v1](https://data.gov.tw/license) permits commercial use of data actually released under that licence, subject to attribution. This general licence does not automatically cover a different website or dataset. The exact dataset licence, access controls and any third-party material must be reviewed per source.

## Proposed decision for the Owner

1. **Recommended first live-source candidate:** permit a separately scoped small, read-only MPB Navigation Notices sample after checking its actual resource and notice semantics. It has explicit OGDL v1 metadata, a potentially relevant event shape and no token requirement shown in the metadata. Approval would specify sample size, dates, storage and attribution. This is a proposal, **not an authorization**.
2. Keep CWA warnings as a second candidate while the platform usage rules and API limits are verified. Weather warnings are hazard evidence; a separate operational record is needed to claim delay impact.
3. Treat internal milestones as a distinct Owner data-governance decision. They may provide shipment linkage but require rights, privacy and backend validation rules.

**Owner question (C11):** Which candidate source classes may be used for the first P7 source pilot, and with what sampling, retention, attribution and access conditions? No live source integration, repeated collection, paid API or shipment-level impact claim proceeds on this brief alone.
