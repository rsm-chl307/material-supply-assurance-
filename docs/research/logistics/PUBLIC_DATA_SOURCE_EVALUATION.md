# Public Taiwan logistics data as a direct project data source: evaluation

Date: 2026-12-15. Authorization: ADR-024(d), small samples only, no collector.

Samples are stored in `data/public/logistics_samples/`, which is git-ignored; the retrieval time is in `RETRIEVED_AT.txt`.

**Licence.** Open Government Data License v1 (`data.gov.tw/license`): commercial use and public display are allowed; **attribution is required**.

## 1. Question

Can public port data replace synthetic data as a source for this project, rather than only informing synthetic assumptions? The aim is to avoid discovering late that real data is too incomplete to support development.

## 2. Samples profiled

| Source | Sample | Records | Key fields and fill rate |
|---|---|---|---|
| MPB dataset 99641, monthly CSV (Big5 / cp950) | October 2026 (ROC 115/10) | 3,551 calls, 1,105 distinct IMO | Call sign 97.8%; IMO 82.0%; MMSI 98.6%; ship type 99.1%; origin port (`出發港`) 98.6%; destination 82.5%; route 29.1%; actual in 99.7% / out 100% (date + HHMM) |
| TWPort XML type 5: Kaohsiung arrival forecast sequence | one snapshot | 65 | Forecast ETA 100%; previous port (UN/LOCODE) 100%; IMO 70.8% |
| TWPort XML type 6: Kaohsiung actual arrivals, last 24 h | one snapshot | 74 | Latest declared ETA 100%; actual arrival 100%; previous port 91.9%; ship type 100%; visit key `VISA_NO` 100%; IMO 62.2% |
| TWPort XML type 7: Kaohsiung actual departures, last 24 h | one snapshot | 31 | ETD 100%; actual departure 100%; next port 100%; IMO 93.5% |

**Verified limitations:**
- 99641 has **no Taiwan arrival-port field**. It covers all international commercial ports mixed together.
- 99641 has **no departure time at the foreign origin**, so ocean transit time cannot be computed from it.
- 99641 contains many non-cargo calls: supply vessels, tugs, work boats and domestic legs (Taichung, Budai, Kinmen).
- TWPort XML is a **rolling 24-hour window with no history**. A history exists only from the day a collector starts.
- The ETA in the actual-arrival file is the latest declared value. Measuring forecast error at a useful horizon needs repeated snapshots of the forecast feed, i.e. a collector.
- Neither source contains B/L, booking, container or cargo data. **No public source links a vessel call to a shipment** (Vessel ≠ Shipment).

## 3. Coverage by product need

| Need | Public data can provide | Classification |
|---|---|---|
| Stage 1 supplier manufacturing | Nothing | Stays ASSUMPTION / SYNTHETIC |
| Stage 2 origin inland, stage 3 export customs | Nothing at shipment level | Stays ASSUMPTION / SYNTHETIC |
| Stage 4 ocean, Taiwan-arrival side | Real vessel arrival times, port stay (in → out), call volume per month (2020+) by ship type and origin port | **REAL_OBSERVED at vessel level.** Usable as a PUBLIC_PROXY for port-side timing and congestion, never as a shipment label. |
| Stage 4 ocean transit duration | Not derivable: no origin departure time | Not available |
| Vessel arrival reliability (declared ETA vs actual) | Only with a collector polling the forecast feed for weeks | Needs a gated collector |
| Stage 5 import customs, stage 6 inland | Nothing at shipment level in these sources | Stays ASSUMPTION |
| Receiving / IQC / QA (Available-to-Use) | Nothing; this data is internal only | Stays SYNTHETIC |
| Event Intelligence (port congestion, disruptions) | Monthly and daily call counts and dwell by ship type, 2020+ | **REAL_OBSERVED.** A good real signal. |
| Demo realism (live arrivals) | Real vessel arrivals at Kaohsiung / Keelung / Taichung | REAL_OBSERVED, with attribution |

## 4. Conclusion

1. **Not feasible as the primary shipment-level data source.**
   - No public data covers five of the six stages or the receiving / IQC / QA chain.
   - Nothing links vessels to shipments.
   - Building the ETA and shortage pipelines on real data would stall exactly as feared.
   - **The synthetic world stays the backbone for shipment-level labels.**
2. **Feasible and worth using directly in three places:**
   - **A. Port-side real data layer** (99641 history plus TWPort):
     - real vessel-call events, port-stay distributions and monthly congestion indices per ship type (container, bulk, general cargo);
     - labelled REAL_OBSERVED (vessel level);
     - feeds Event Intelligence (P7) and an "observed port conditions" panel.
   - **B. Empirical calibration of synthetic stage 4/5 port-side parameters:**
     - replace ASSUMPTION ranges with PUBLIC_PROXY ranges where the data supports it (port stay, seasonality, Lunar New Year dips, congestion periods);
     - the synthetic generator stays the producer; only its parameters gain an evidence basis.
   - **C. Live demo feed:**
     - real arrival events shown next to synthetic shipments;
     - never joined to them unless a document-backed vessel link exists.
3. **Effort and risk:**
   - **A and B:**
     - a bounded download of 99641 monthly CSVs, about 1.5 MB per month, about 100 MB for 2020-01..2026-10;
     - parsing Big5 data, filtering non-cargo ship types, deduplicating calls.
     - Low risk.
   - **C, and any measurement of ETA reliability:**
     - needs the TWPort collector, a long-running process;
     - separately gated (the logistics-contracts schema step).
     - Medium effort.
   - **Customs clearance time:**
     - no shipment-level public data was found in these sources;
     - an aggregate national statistic, if one exists, is to be researched (VERIFY).
     - The data.gov.tw search API did not answer (non-JSON response) during this session.

## 5. Proposed next steps (each needs Owner approval)

1. **Bulk download of MPB 99641, 2020-01..2026-10.** About 82 files, about 100 MB; free; one-off. Then profile coverage, ship types, origin ports and calls per month.
2. **Real-data parameter calibration of the generator.** A planned extension of P2-WP4: assumption basis ASSUMPTION → PUBLIC_PROXY.
3. **`logistics-contracts` schema and TWPort collector** (P5-WP1..3). Start only when live demo or ETA-reliability data is wanted, since history accumulates only after the start.
