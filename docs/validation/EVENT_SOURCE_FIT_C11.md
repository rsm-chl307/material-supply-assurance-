# C11 navigation-notice source fit: read-only inspection

## Status and method

**PUBLIC_PROXY for shipment disruption; official public notice records.** Checked 2026-12-17 UTC. Source: [MPB Navigation Notices, dataset 179037](https://data.gov.tw/dataset/179037), resource `https://aton.motcmpb.gov.tw/navmark/get_notice_opendata/`. This was a bounded, read-only examination; no response body or derived dataset was saved or committed. The endpoint returned JSON/GeoJSON. Four GET requests were made while establishing and inspecting the response: the first read was capped at 4,000,001 bytes; three further reads received 9,535,580 bytes each. HEAD requests established that the endpoint redirects to a trailing-slash URL and does not support HEAD there. No polling or collector was started.

The following counts are from the final in-memory full response, close to 2026-12-17 11:10 UTC. This is a mutable source, so later requests can differ. The inspection counted `features` and distinct `properties.code`, sampled titles and inspected available fields. It did not download linked PDFs, verify geometries against port boundaries, or build manually labelled relevance data.

## Observed content

| Measure | Result |
|---|---:|
| Response size | 9,535,580 bytes |
| GeoJSON features | 7,612 |
| Distinct notice codes | 1,916 |
| Distinct codes: navigation-obstruction / firing / navigation-aid / offshore-wind construction | 1,174 / 467 / 205 / 70 |
| Features with missing geometry | 632 |
| Features without `enddate` | 2,058 |
| Distinct notices with `startdate` on/after 2026-09-17 (naive local text comparison) | 128 |

Repeated notice codes have multiple geometry features (for example several buoys under one navigation-aid notice). The dataset must be grouped by notice code before event extraction; `feature` count is not event count. Geometry types observed: Point 5,171; Polygon 1,740; LineString 69; no geometry 632. In the distinct-notice titles, `高雄港` appeared 239 times, `臺中港` 61, `台中港` 10, `基隆港` 18 and `臺北港` 14; these are only title-string counts, not confirmed geographic matches.

Sampled recent Kaohsiung notices described construction, dredging or work vessels and instructed traffic to avoid an area. They did not state that a specific cargo shipment was delayed. Across distinct titles, no occurrence of `封港` or `停航` was found; this keyword check is diagnostic, not proof those situations never occur in the data. The official metadata lists notice dates, content, URLs and geometry, and labels the source free under [OGDL v1](https://data.gov.tw/license), which requires attribution. The metadata's update-frequency string `每0900日` is ambiguous. `startdate`, `enddate` and `ldate` in the response have no UTC offset; timezone semantics, revision history and actual publication latency remain **VERIFY**.

## Fit against PROJECT_SCOPE.md §8

| Requirement | Fit | Reason |
|---|---|---|
| Identify potential maritime-area events | **Partial** | Official notice text, dates and spatial shapes can propose navigation-safety candidates, including port-area works. Many notices concern firing, aids to navigation or offshore construction; relevance filtering is essential. |
| Score event evidence | **Partial** | Official provenance and references support the authority dimension. A single MPB feed is one publisher, not cross-source corroboration. Time ambiguity limits recency precision. |
| Determine port operational interruption | **Insufficient alone** | A notice to avoid work vessels does not establish that inbound/outbound port operations were suspended. The [official Kaohsiung port-control page](https://kh-vtc1.twport.com.tw/DelphiWWW/VDMSWWW_MET_v2.0.html) directly lists inbound/outbound status, position, control time and reason, making it a more relevant candidate for this question; its reuse terms and history are still VERIFY. |
| Match an affected shipment and calculate impact | **Insufficient alone** | No trusted shipment/document identity or realized delay label is present. Spatial and temporal overlap can only nominate a shipment for review after document-backed shipment/route association is available. |
| Calibrate real-world accuracy or ETA improvement | **Not established** | No manually labelled event-to-operation or event-to-shipment outcomes, longitudinal snapshots, or baseline comparison were collected. |

## Recommendation and remaining decision

**Do not select Navigation Notices as the sole primary P7 event source.** Keep them as a supplementary, `POTENTIAL` maritime-hazard feed after source terms and parsing are confirmed. Prioritize a licence/access/history review of the official port-control status source for operational interruption, and keep document-backed shipment milestones as the separate linkage layer. A later bounded pilot should deduplicate by notice code, preserve revisions and source references, filter to relevant port areas and notice kinds, and measure precision/recall against manually labelled operational events before any ETA recalculation. C11 remains an Owner decision; this inspection did not authorize live integration or recurring collection.
