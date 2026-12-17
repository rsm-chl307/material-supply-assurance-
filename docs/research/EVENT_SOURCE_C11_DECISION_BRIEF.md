# C11 event-source and licensing decision brief

Status: **OPEN — Owner decision required before live P7 source ingestion.** Checked 2026-12-17 (UTC). Official metadata was reviewed, and the Navigation Notices endpoint was inspected in memory without saving a dataset; see [`docs/validation/EVENT_SOURCE_FIT_C11.md`](../validation/EVENT_SOURCE_FIT_C11.md).

## Decision object

Choose which event information may enter the Event Intelligence workflow, and under what use, attribution, retention, and rate limits. A source licence permits a type of reuse; it does not prove that an event affected a specific shipment. P7-WP1's current synthetic scoring is source-neutral and confers no permission to ingest a feed.

## Candidate source matrix

| Candidate | Evidence and possible role | Licence/access status | Gaps before onboarding |
|---|---|---|---|
| MPB **Navigation Notices** (航船布告), [dataset 179037](https://data.gov.tw/dataset/179037) | Observed 1,916 distinct notices across 7,612 GeoJSON features; many are firing, navigation-aid or construction notices. **Supplementary** maritime hazard candidates only. | Metadata says OGDL v1, free. Its listed update frequency is `每0900日`, which is ambiguous; actual cadence is VERIFY. | Group repeated geometry features by notice code; verify timezone, geometry, corrections and actual cadence. No port-suspension or shipment-impact inference from a notice alone. |
| [Kaohsiung port-control status](https://kh-vtc1.twport.com.tw/DelphiWWW/VDMSWWW_MET_v2.0.html) | Official page directly displays inbound/outbound operation status by entrance/area, control time and reason. More directly relevant to port interruption than Navigation Notices. | Reuse/automated-access terms, historical coverage and retention: **VERIFY**. This page is not covered merely because another dataset carries OGDL v1. | Review effective terms and access method, snapshot/revision semantics, timezones and whether equivalent status exists for other target ports. No shipment identity. |
| CWA **Weather Warnings** [W-C0033-001](https://opendata.cwa.gov.tw/dataset/all/W-C0033-001), [product description](https://opendata.cwa.gov.tw/opendatadoc/Warning/W-C0033-001.pdf) | Official weather alerts include location and valid times. Candidate for a regional hazard event; warning does not establish a port closure or shipment delay. | Dataset page says free, irregular updates, and CWA platform usage rules; file/API access requires login/token. The [rules page](https://opendata.cwa.gov.tw/about/rules) did not expose full terms to the read-only browser. Exact reuse/retention/attribution and request limits: **VERIFY**. | Obtain and review the effective CWA terms and API limits before use. Validate port-area mapping, warning revisions and observed operational impact separately. |
| Internal shipment/port milestones | A document-backed user-entered notice can support shipment-specific impact once the backend validates identity and provenance. | Permission depends on the Owner's operational data rights and internal access policy: **OPEN**. | Define allowed documents, privacy controls, retention and the authoritative approval boundary; no confidential data in Git or external LLM calls. |
| TWPort vessel snapshots / MPB 99641 | Existing Stage 3A vessel data may corroborate port activity, subject to its own source and sampling rules. | Existing ADR-024/029 scope applies; no new collection authorized here. | Vessel ≠ Shipment. Source timezones and longitudinal behavior still VERIFY; cannot be treated as independent corroboration when derived from the same underlying observation. |

[OGDL v1](https://data.gov.tw/license) permits commercial use of data actually released under that licence, subject to attribution. This general licence does not automatically cover a different website or dataset. The exact dataset licence, access controls and any third-party material must be reviewed per source.

## Proposed decision for the Owner

1. **Revised recommendation after direct inspection:** use Navigation Notices only as a supplementary source for `POTENTIAL` maritime-area events. Its official OGDL metadata is useful, but the content is too broad to serve as a sole port-disruption signal. See the [fit report](../validation/EVENT_SOURCE_FIT_C11.md). This is a recommendation, **not live-ingestion authorization**.
2. Review the official Kaohsiung port-control page's effective reuse terms, access and history as the leading operational-interruption candidate. A specific, bounded read-only pilot would require a separate scope and Owner approval. Keep CWA warnings as hazard context while its platform rules and API limits are verified.
3. Treat internal milestones as a distinct Owner data-governance decision. They may provide shipment linkage but require rights, privacy and backend validation rules.

**Owner question (C11):** Which candidate source classes may be used for the first P7 source pilot, and with what sampling, retention, attribution and access conditions? No live source integration, repeated collection, paid API or shipment-level impact claim proceeds on this brief alone.
