# Public data for the arrival-time prediction: verified sources (CA-150)

**Date of access:** 2026-12-28. **Authorization:** Owner request to search public data in detail and to list only sources that can really be used.
**Method:** every source in section 1 was opened, its licence or legal basis read, and real records profiled. Samples were read in a temporary folder; nothing entered the repository or a database. Profiling numbers are descriptive, not model results.

This extends `PUBLIC_DATA_SOURCE_EVALUATION.md` (2026-12-15), which looked at Taiwan port data only and found no shipment-level source. Two shipment-level sources exist outside Taiwan.

## 1. Usable (records checked)

### S1. USAID GHSC-PSM Health Commodity Delivery Dataset

- **Where:** the USAID portal no longer resolves. [Internet Archive copy of 2025-01-29](https://web.archive.org/web/20250129194228id_/https://data.usaid.gov/api/views/tikn-bfy4/rows.csv?accessType=DOWNLOAD): 46,333,899 bytes, 43,396 lines, 104 columns, SHA-256 starting `df9d65337ef30ebf62f3`, equal to the checksum published by an independent [project](https://github.com/Mubydeji/health-commodity-delivery-model).
- **Licence:** CC BY-ND 4.0, read from the [archived dataset page](https://web.archive.org/web/20241215184138/https://data.usaid.gov/Health/USAID-GHSC-PSM-Health-Commodity-Delivery-Dataset/tikn-bfy4). Local analysis and reporting of statistics with attribution; do not publish the file in modified form. Whether a published trained model counts as adapted material is not settled here: VERIFY before publishing one.
- **Content:** order lines delivered 2016 to 2024, sea 9,625, air 22,008, land 11,674.
- **Date fill, deliveries 2019 to 2024:** order entry, PO release and actual delivery about 100 %; actual goods available 78 to 88 %; pick-up, departure and arrival 36 to 67 %. `QA Complete Date` is empty.

| Step (days; negative values excluded) | n | Negative | P50 | P80 | P90 |
|---|---|---|---|---|---|
| PO release to goods available | 27,615 | 7.9 % | 69 | 137 | 191 |
| Goods available to pick-up | 18,282 | 5.8 % | 34 | 66 | 90 |
| Pick-up to departure | 24,754 | 1.2 % | 4 | 7 | 13 |
| Departure to arrival, sea (0 to 250 d) | 8,049 | - | 66 | 98 | 121 |
| Departure to arrival, air (0 to 250 d) | 15,233 | - | 9 | 18 | 27 |
| PO release to delivery | 43,034 | 7.7 % | 111 | 194 | 253 |

- **Limits:** health goods, mostly to Africa, not solar materials and not Taiwan. `Max Arrival Date` equals the delivery date at P10 to P90, so import customs and last-mile cannot be separated. Only delivered orders are in the file, so open orders are missing (survivor bias, strongest in 2024). 13,728 of the 15,885 lines with all six milestones have them in the right order. Lines of one order are not independent.

### S2. Peru SUNAT, definitive import declarations (weekly files)

- **Where:** [official download page](http://www.aduanet.gob.pe/aduanas/informae/presentacion_bases_web.htm); weekly DBF files, about 21 MB zipped. Files stay online for about two months; ten weeks (2026-10-12 to 2026-12-20) were listed.
- **Legal basis:** published under Supreme Decree 226-2009-EF, which names port and date of shipment among the publishable fields ([SUNAT report 149-2025](https://www.sunat.gob.pe/legislacion/oficiosAd/2025/2025-INF-149-340000.pdf)). No explicit open licence was found. The same report keeps trade secrets and personal data protected. **Rule: drop importer and tax number on reading, keep files local, publish aggregates only.**
- **Content of one week (2026-12-14 to 20):** 337,368 lines, 23,561 declarations (sea 16,976, air 4,981, road 1,595). Loading port, shipment date, declaration date, origin and tariff code are filled 100 %; arrival date 53 % of declarations.
- **Plausibility:** 20 of 12,406 durations are negative or above 150 days. Shipment to arrival by sea (0 to 150 d): P50 35, P80 53 days. Shanghai P50 33, P80 42 (n = 1,266); Ningbo 38 / 48 (447); Shekou 42 / 54 (476).
- **The missing arrivals are right-censored, not lost.** In the week of 2026-10-12, 44 % of sea declarations had an arrival. Joining the next weekly file by manifest number filled 72 % of the missing ones that carry a manifest number (4,174 of 5,810); 98 % of these arrivals are after the declaration date. The filled ones are slower (P50 43 against 36 days), so using only complete records would understate the duration. This is a real test case for the censoring logic of `modules/eta_prediction`.
- **Own materials in one week (declarations):** tempered glass 7007: 122; plastic film and sheet 3920/3921 (prefix 392, wider than encapsulant): 1,893; aluminium 7610 and 7616: 158; solar cells and modules 8541.42/.43: 23; connectors 8536: 838. Tariff codes are wider than the project's materials.
- **Limits:** destination Peru. No carrier plan, so delay against a schedule cannot be measured. No release date, so customs time cannot be measured.

### S3. World Bank Logistics Performance Indicators 2.0

- **Where:** [Data360 API](https://data360api.worldbank.org/data360/data?DATABASE_ID=WB_LPI_20&REF_AREA=TWN), [metadata](https://data360files.worldbank.org/data360-data/datasetmetadata/WB_LPI_20.pdf). **Licence:** CC BY 4.0.
- **The only source here with Taiwan itself.** Country aggregates from container tracking, 2023 and 2024.

| 2024, days | Mean | Median | Q1 | Q3 |
|---|---|---|---|---|
| Taiwan, import container dwell (discharge to leaving the port) | 5.3 | 3.9 | 1.7 | 7.6 |
| China, export container dwell | 4.7 | 3.7 | 2.3 | 5.8 |
| Viet Nam, export container dwell | 4.0 | 3.1 | 1.3 | 5.6 |
| Taiwan, sea transport time to import, all origins, without transshipment time | 28.2 | 21.2 | - | - |

- **Use:** replace assumed port-side parameters by PUBLIC_PROXY values. **Limits:** no single shipments; dwell mixes customs, waiting and pick-up; not usable to train or test a model.

### S4. Cargo 2000 air freight (UCI)

- **Where:** [UCI 382](https://archive.ics.uci.edu/dataset/382/cargo+2000+freight+tracking+and+tracing). **Licence:** CC BY 4.0. 3,943 processes; 11,874 first-segment transport legs with planned and actual minutes for check-in, departure, arrival and delivery.
- **Use:** planned against actual for air freight, the weak spot of the present model. **Limits:** one forwarder, five months, airports masked, durations only (no calendar dates), so no chronological split.

### S5. Already in the project

Taiwan MPB 99641 (vessel arrivals since 2020) stays usable for port congestion only.

## 2. Usable only with a condition

| Source | Verified | Condition |
|---|---|---|
| Chile customs, import declarations ([datos.gob.cl](https://datos.gob.cl/dataset/registro-de-importacion-2026)) | Monthly files to October 2026, licence ODC-BY | File download is protected against automated access; not bypassed. The Owner would have to download by browser. Transit-date fields not confirmed. |
| BPI Challenge 2019, purchase orders of a real company ([DOI](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1)) | CC BY 4.0; describes goods receipt messages per order line | Repository under maintenance on the access date; records not checked. No transport data. |
| Taiwan single window, broad release time (GFM01) | Search result names the reports | Browser only; content not seen. Aggregate at best. |

## 3. Rejected

| Source | Reason |
|---|---|
| Chile customs site, yearly CSV | Opened: month only, no dates |
| USAID SCMS 2006 to 2015 | Older, fewer steps than S1; portal gone |
| DataCo, Olist and similar | Consumer orders; no supplier, port or import steps |
| Zenodo "Dataset Container Tracking" | Site refused access; origin of records not verifiable |
| Colombia DIAN | Fields exist in the method document, but no downloadable file was confirmed |
| Carrier or AIS services | Paid, or no link between vessel and shipment |

## 4. Coverage of the six stages

| Stage | Best real source | Class for this project |
|---|---|---|
| 1 Supplier manufacturing | S1 PO release to goods available | PUBLIC_PROXY, other goods |
| 2 Origin inland, 3 export customs | S1 pick-up to departure; S3 export dwell | PUBLIC_PROXY |
| 4 Ocean / air | S2 by loading port; S1; S4 | PUBLIC_PROXY, other destination |
| 5 Import customs, 6 destination inland | S3 Taiwan import dwell (part of both) | PUBLIC_PROXY, aggregate |
| IQC / QA release (Available-to-Use) | none | ASSUMPTION |

**Still missing:** any shipment-level record with Taiwan as destination, and any inspection data. A claim of accuracy for Taiwan solar materials is therefore not possible with public data. What becomes possible: test the method on real shipments (S1, S2) and report this as PUBLIC_PROXY.

## 5. Proposed use (not approved)

1. Bounded download: S1 (46 MB), the available S2 weeks (about 210 MB), S3 and S4 (about 2 MB). S2 weeks expire.
2. Adapter to the `Snapshot` input of `modules/eta_prediction`; keep S1 and S2 as separate benchmarks, never merged with synthetic results.
3. Split by order (S1) or manifest (S2) and by time.
4. Calibrate port-side synthetic parameters with S3.
