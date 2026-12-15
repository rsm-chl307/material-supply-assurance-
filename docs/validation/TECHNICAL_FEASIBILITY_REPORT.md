# Technical Feasibility Report — Stage 1 (Official Documentation & Data Feasibility)

- **Project:** Material Supply Assurance Platform / 原物料供應保障平台
- **Report date / source access date:** 2026-12-15
- **Stage:** Stage 1 — official-documentation and public-data feasibility research (OPEN_QUESTIONS.md §8 Phase 1)
- **Scope basis:** `PROJECT_SCOPE.md`, `DECISION_LOG.md` (A1–A9, B1–B6, ADR-001…016), `OPEN_QUESTIONS.md` (V1–V10, B1–B4)
- **Method:** five parallel research passes (B1, B2, B3, V1–V6, V7–V10) by Claude Code using web search and page fetch of public official pages only.
- **Controls observed:** no paid API calls; no OpenAI, GCP, Cloudflare, Neon, Resend or Brevo accounts accessed or created; no billing enabled; no deployment; no dataset downloads; no data collection started; no supplier contacted. Some pages were read through a summarising fetch tool — exact wording and numbers must be re-checked against the linked page before being copied into `DECISION_LOG.md`.
- **Status vocabulary (OPEN_QUESTIONS.md §1):** `VERIFIED` (stated on an official page that was opened), `PARTIALLY_VERIFIED` (documented but not confirmed for this project's workload/account, or confirmed only in part / via search excerpt of an official page), `UNVERIFIED`, `BLOCKED`, `NOT_APPLICABLE`. **A documented free tier or feature is at most PARTIALLY_VERIFIED for this project until a bounded integration test is authorised and run.**
- **Evidence classes:** `REAL_OBSERVED`, `PUBLIC_PROXY`, `SYNTHETIC` (PROJECT_SCOPE.md §3.1). No benchmark or predictive result is reported here; nothing in this report is a measured model performance.

---

## 1. Executive Summary

**Overall status: PASS WITH LIMITATIONS.** All B1, B2, B3 and V1–V10 items have documented findings or an explicit reason they remain unverified. No item is fully verified for this project, because every remaining step requires an Owner-authorised account check, download, or bounded integration test.

**No CONFIRMED Owner decision is contradicted by the evidence.** Several findings constrain *how* confirmed decisions are implemented (listed in §9) and some require Owner choices (§10).

Key findings:

1. **B1 — AISstream.io will shut down on 2026-12-31 (UTC)** and has already disabled new sign-ups and key creation (VERIFIED). AIS cannot be a dependency. The strongest free Taiwan source is the MPB vessel arrival/departure dataset (actual times, Jan 2020 – Oct 2026, OGDL v1) — vessel-level only. **Vessel ≠ Shipment**: no AIS or port dataset contains shipment identifiers; the link must come from B/L / booking / carrier events. Recommendation (not a decision): data-driven modular approach with a non-AIS core; evidence leans toward archiving `ais-collector`.
2. **B2 — No material reaches class A or D.** Solar Glass, Encapsulant, TOPCon Cell and Junction Box are **class B** (public + synthetic supplementation); **Aluminum Frame is class C** (synthetic-first). No public EPE TDS was found. Many multinational TDSs give *typical* values with "not for specification" disclaimers → the extraction schema needs a `value_kind` field.
3. **B3 — Only Stage 4 (Taiwan-side vessel actuals) has free real observed data.** Stage 5 (Taiwan import clearance time), Stage 6 dwell, and all Available-to-Use (IQC/QA) durations have no public data and will be SYNTHETIC / assumption-based until Owner, broker or forwarder records exist.
4. **V7 — `gpt-6-luna` is documented by OpenAI** (model page; $0.10 / $0.50 per 1M input/output tokens; Responses, Chat Completions and Batch). Access for the Owner's project and any organisation-verification requirement remain unverified. In Chat Completions, Luna function calling requires `reasoning_effort: "none"` → use the Responses API.
5. **V8 / V9 — Documented support for Structured Outputs, strict function calling and streaming.** Proposed bounded tests cost < US$0.02 (V8) and ≈ US$0.04 (V9, `text-embedding-3-small`, 2M tokens) — not run.
6. **V10 — OpenAI hard spend limits exist (org / project / key) but enforcement is not instantaneous** and prepaid auto-recharge is ON by default during setup. An application-level guard (designed in §5.2) is required; proposed global app cap US$4.50.
7. **V1–V6 — Expected infrastructure cost ≈ US$0.10/month, high ≈ US$0.60/month** under documented free tiers. Risks: GCP needs a billing account and payment method; budget alerts do not stop spend; max instances can briefly be exceeded; an abuse scenario costs ≈ US$22 before any cap acts; Neon Free hard-suspends on quota exhaustion and keeps only 6 h restore history; Resend Free allows 100 emails/day.


---

## 2. B1 — Logistics / AIS Findings

Access date 2026-12-15. Research only; no sign-ups, no paid calls, no dataset downloads (one public TIPC XML endpoint was opened once to read its field structure; nothing retained). Third-party directories/blogs are not treated as evidence.

### 2.1 Headline findings

1. **AISstream.io is shutting down.** Official documentation: "aisstream.io will be deprecated and shut down on December 31, 2026 (UTC)… The API will be inaccessible." Homepage: "New account sign-ups and API key creation are currently disabled." No history/replay, no SLA. — https://aisstream.io/documentation ; https://aisstream.io/ — **VERIFIED**. It cannot be a dependency.
2. **Strongest free Taiwan source is government vessel-movement data, not AIS.** MPB 國際商港船舶進出港動態資料 (Jan 2020 – Oct 2026, monthly) has actual arrival/departure date-times plus IMO/MMSI under the Open Government Data License v1 (commercial use and redistribution allowed with attribution). Vessel-level only — no container / B/L / booking fields.
3. **Only carrier or aggregator track-and-trace, or the Owner's own documents, link an event to a specific shipment** (container no., B/L, booking no., AWB). Carrier APIs are generally customer-gated with restrictive terms; aggregator free tiers are tiny.
4. **Vessel ≠ Shipment is confirmed by the data itself.** No AIS or port dataset reviewed contains a shipment identifier. The shipment↔vessel/voyage link must come from a B/L, booking confirmation, or carrier event feed.

### 2.2 Source matrix

| # | Source (official URL) | History | Taiwan evidence | Fields / cadence | Shipment link | Pricing / limits | Licence / terms | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | AISstream.io — https://aisstream.io/documentation | None (live WebSocket) | None stated | 25 AIS message types; MMSI filter | Vessel only | Free; 3 connections | Terms page 404 | **VERIFIED: shutdown 2026-12-31; new keys disabled** |
| 2 | VesselFinder Port Calls API — https://www.vesselfinder.com/port-calls-api ; https://api.vesselfinder.com/docs/faq.html | Depth not stated | "Any port" (marketing); UN/LOCODE e.g. TWKHH | Arrival/departure UTC, anchorage, reported ETA | Vessel only | Credits: 5k = €175 … 50k = €1,470 (excl. VAT); 2 credits/port-call record | Terms not read | PARTIALLY_VERIFIED |
| 3 | Datalastic — https://datalastic.com/pricing | Historical endpoints; depth not stated | Global claim only | Position / Pro (ETA, ATD) / historical credits | Vessel only | Starter/Growth/Pro credit plans; $ prices not shown; 14-day trial | Terms 404 | PARTIALLY_VERIFIED |
| 4 | MyShipTracking — https://api.myshiptracking.com/docs/faq | Port-call/history endpoints; depth not stated | Global claim only | Port calls by port and date range | Vessel only | Trial 10 days; prices not on official page | Not read | PARTIALLY_VERIFIED |
| 5 | Kpler / MarineTraffic / Spire — https://www.kpler.com/ (Spire historical AIS redirects to Kpler) | "Over 11 years" historical AIS (vendor) | Global claim only | Full AIS | Vessel only | Quote only | Not read | PARTIALLY_VERIFIED (pricing UNVERIFIED) |
| 6 | Maersk APIs — https://developer.maersk.com ; terms https://terms.maersk.com/node/266 | Per shipment | Not checked | Schedules; Track & Trace (DCSA-aligned) | **Yes, customer only** | Integration terms (v1, 2025-09-24) mention per-request consumption fees, even when no data is returned | Non-transferable, no redistribution, end-customer use only | PARTIALLY_VERIFIED (portal JS-only) |
| 7 | Hapag-Lloyd, CMA CGM API portals | Per shipment | Not checked | DCSA T&T (secondary sources) | Yes | 403 / JS-only | Not read | UNVERIFIED |
| 8 | Evergreen, Yang Ming, Wan Hai, ONE | Per shipment | Taiwan-heavy carriers | Public web trackers | Yes, via web | **No public developer API docs found** | Scraping likely breaches ToS (not assessed) | UNVERIFIED |
| 9 | DCSA Track & Trace — https://www.dcsa.org/ (reference.dcsa.org) | n/a (standard) | n/a | Shipment / Transport (ARRI, DEPA) / Equipment (LOAD, DISC, GTIN, GTOT…) events; PLN/EST/ACT classifiers; query by booking, B/L, equipment | Yes (by design) | Free to read | Reference Apache-2.0; T&T v3.0.0 members-only for now | PARTIALLY_VERIFIED |
| 10 | DCSA Commercial Schedules 1.0 — https://dcsa.org/standards/commercial-schedules | Forward-looking | n/a | Point-to-point, port, vessel schedules (estimated) | Route-level pre-booking | Free standard; partial carrier adoption | — | PARTIALLY_VERIFIED |
| 11 | Terminal49 — https://www.terminal49.com/pricing ; /docs/coverage/terminals | Not stated | **Kao Ming Terminal, Kaohsiung (TWKHH) listed as direct integration**; other Taiwan ports via carrier events | Container milestones, LFD, holds | **Yes** | Free: 10 active containers, **API not on Free**; paid by quote | Not read | PARTIALLY_VERIFIED |
| 12 | Vizion — https://www.vizionapi.com/ | Not stated | Global claim | DCSA-coded milestones | Yes | Pricing page 404 | Not read | UNVERIFIED |
| 13 | ShipsGo, Searates | Not stated | Marketing pages only | Ocean + air (AWB) | Yes | Pricing 403 | Not read | UNVERIFIED |
| 14 | **MPB 國際商港船舶進出港動態資料** — https://data.gov.tw/dataset/99641 | **Monthly, Jan 2020 – Oct 2026** | Taiwan international commercial ports (exact list not stated) | Call sign, IMO, MMSI, ship type, route, previous/next port, **actual arrival/departure date-time** | Vessel only | Free | **OGDL v1** (commercial use + redistribution, attribution mandatory) | **VERIFIED** |
| 15 | TIPC open data: Kaohsiung arrival sequence (https://data.gov.tw/dataset/8157), Keelung last-24 h (/17017), Taichung last-24 h (/20682) | **Rolling window only; no archive** | Kaohsiung, Keelung, Taichung confirmed; Taipei not confirmed | XML: ETA_DT, ETD_DT, ACT_PORT_DT, LEAVE_DT, IMO, berth; Kaohsiung updated every 10 min | Vessel only | Free | OGDL v1 | VERIFIED |
| 16 | Taiwan Customs — https://web.customs.gov.tw/ | Aggregates | Taiwan-wide | Declaration counts; query services exist (access unclear) | Declarant only (likely) | Free | Not read | PARTIALLY_VERIFIED |
| 17 | Taoyuan Airport real-time flights — https://data.gov.tw/dataset/26194 | Real-time only | TPE | Flight, scheduled/estimated time, status; freighters inclusion not stated | Flight only (not MAWB) | Free | OGDL v1 | PARTIALLY_VERIFIED |
| 18 | Air cargo by AWB (airline trackers; IATA ONE Record — https://www.iata.org/en/programs/cargo/e/one-record/) | n/a | No Taoyuan cargo-terminal API found | Data model; adoption not described | Yes (AWB) | — | — | UNVERIFIED for Taiwan |
| 19 | **Owner / forwarder milestones** (booking confirmation, B/L, arrival notice, EDI X12 315 / EDIFACT IFTSTA) | Exists once records are kept; backfillable | Directly covers target lanes | Booking, B/L, container, vessel/voyage, ETD/ETA/ATD/ATA, customs release, delivery, QA release | **Yes — authoritative shipment↔vessel link** | No external cost (manual effort or EDI partner) | Owner/partner data; confidentiality rules (AGENTS.md §4, §7) | Source class |

### 2.3 Approach comparison

| Approach | Pros | Cons | Data cost | Shipment association | Risk |
|---|---|---|---|---|---|
| AIS-centric | Fine-grained vessel positions | Free source ends 2026-12-31; paid history quote/credit-based with unknown depth; no shipment IDs; covers 1 of 6 stages | Medium–high | None by itself | High |
| Non-AIS-centric | Shipment-keyed events (DCSA ACT/EST); free official Taiwan actuals since 2020; user milestones cover customs/inland/QA | Carrier APIs customer-gated; Taiwan carriers lack public APIs; small aggregator free tiers | Low–zero | Strong | Medium (access friction, manual entry) |
| Hybrid | Adds mid-ocean delay signal once vessel is linked via B/L | Two pipelines; AIS value unproven | Low + optional paid | Strong (from core) | Medium |
| Data-driven modular | Matches deterministic-first / baseline-first / replaceable-provider rules; AIS can be added later behind evidence gate | Requires evidence discipline | Pay only when proven | Strong | Low |

### 2.4 Recommendation (recommendation only — final decision is the Owner's; B1 remains OPEN)

- **Data-driven modular with a non-AIS core:** Owner/forwarder milestones as the authoritative shipment↔vessel link; DCSA-shaped event model (PLN/EST/ACT; ARRI/DEPA/LOAD/DISC/GTIN/GTOT); carrier schedule as baseline; MPB monthly dataset as PUBLIC_PROXY evidence for Taiwan arrival actuals. AIS = optional future adapter gated on a spike showing predictive value. A vessel ATA is used for a shipment **only** when a document-backed vessel/voyage link exists.
- **Collector repository:** evidence does not justify a separate repository now. `ais-collector` has lost its free upstream and AIS is not required; the only source needing continuous collection is TIPC's rolling feeds, while MPB already provides history back to 2020. Evidence leans toward **archive/remove `ais-collector`**; if collection is later needed, create a `logistics-data-collector` module after a spike proves value. Any collection still requires explicit Owner authorization.

### 2.5 Future Spike plan (each step Owner-gated; zero spend by default)

1. **Availability / backfill:** profile 1–3 MPB monthly CSVs (completeness of actual times, IMO coverage, port IDs, duplicates, timezone, origin coding in 航線).
2. **Taiwan route coverage:** ~10 China/SEA → Kaohsiung/Taichung/Keelung/Taipei port pairs in MPB and aggregator coverage.
3. **Shipment association test:** sanitised Owner shipments (B/L vessel/voyage) matched to MPB by IMO + date window; measure match rate, false matches, ambiguity. Never infer from AIS alone.
4. **Predictive value:** carrier/forwarder ETA baseline vs MPB empirical transit/dwell distributions; MAE, P80 coverage, interval width; grouped chronological split; Physical Arrival and Available-to-Use separately.
5. **Cost/licensing review:** full terms of shortlisted vendors (redistribution, retention); OGDL attribution text.

### 2.6 Unverified items
Maersk portal access rules; Hapag-Lloyd/CMA CGM portals; Taiwan carriers' APIs; DCSA full code lists (secondary sources) and v3 release timing; history depth/terms for VesselFinder, Datalastic, MyShipTracking; Kpler pricing; Vizion/ShipsGo/Searates pricing; MPB exact port list; Taipei Port TIPC feed; Taiwan Customs shipment-level query access; Taoyuan freighter coverage; ONE Record adoption; AISstream licence (moot after shutdown).

---

## 3. B2 — Material Specification Findings

Access date for every URL: 2026-12-15. Individual pages/PDFs were opened only to read fields; nothing bulk-downloaded or committed; no registration. Verification: **V** = opened and read; **S** = search-snippet only (UNVERIFIED); **X** = not found. All documents below are public supplier TDS / datasheets / web pages → **PUBLIC_PROXY**. None is an enterprise internal purchasing or acceptance specification.

### 3.1 Solar Glass — Classification **B**

| # | Document | Type / version | Access | Key fields | Limits vs typical | Ver. |
|---|---|---|---|---|---|---|
| G1 | "Quality Specification of Solar Glass" QS/ARTSG-2019/A0 — https://cdn.enfsolar.com/z/pp/2025/12/q5418y6aa897hi/solar-glass-datasheet-1.pdf | Quality spec, rev A0 | Free; third-party host (ENF); **manufacturer not identified** | Thickness 1.6–4.0 mm ±0.20/0.30; dimension ±1 mm; diagonal; bow; Fe2O3; transmittance 380–1100 nm; AR film 115±15 nm; ball drop; fragmentation; damp heat / UV / abrasion transmittance loss; defect table. Methods: ISO 9050, GB/T 34328, GB 15763.2, JC/T 2170 | **Min/max + tolerances** | V |
| G2 | AGC Factsheet Sunmax — https://www.agc-yourglass.com/sites/default/files/agc_docs/Factsheet_Sunmax_0820_EN.pdf | Factsheet "0820" | Free | LT 91.7 % | Typical (?) | S |
| G3 | Pilkington Optiwhite for solar — https://www.pilkington.com/fi-fi/fi/tuotteet/tuotteen-hyodyt/solar-energy/pilkington-optiwhite-for-solar-applications/product-range | Web table | Free | 3.2 mm, LT 91.1 % | Typical | S |
| G4 | Saint-Gobain Albarino UV table (Italian EIA filing) — https://va.mite.gov.it/File/Documento/390401 | Product sheet | Free | UV transmittance | Typical | S |
| — | Xinyi, Flat Glass Group, Interfloat, Borosil | — | — | No official public datasheet found | — | X |

Rationale: one rich limit-type document (G1) but unattributed and third-party hosted; tier-1 PV glass makers publish none. Standards by name: EN 12150, EN 1863, IEC 62805-1/-2, ISO 9050, IEC 61215/61730, SEMI PV63.

### 3.2 Encapsulant Film (POE / EPE primary; EVA comparison) — Classification **B**

| # | Document | Type / version | Access | Key fields | Limits vs typical | Ver. |
|---|---|---|---|---|---|---|
| E1 | Terasol POE T1500 series — https://cdn.enfsolar.com/z/pp/2025/6/0vq6l2h15lh0/poe-t1500-series.pdf | TDS, no revision | Free (ENF) | Thickness 400–800 µm; shrinkage; tensile; elongation; peel; Shore A; transmittance ≥91 %; UV cut-off; YI; gel >70 %; volume resistivity ≥1e16 Ω·cm; water absorption. Methods: ASTM D882/D903/D2765/D257, IEC 62788-1-4 | **Min/max** | V (intro calls it "EVA" — internal inconsistency) |
| E2 | Dow ENGAGE PV brochure 777-173-01 — https://www.dow.com/en-us/brand/engage-pv.html | Resin brochure (not finished film) | Brochure free; datasheets behind account | PID comparison; vol. resistivity >1e15 | Typical / marketing | V/S |
| E3 | 3M PO8510 TDS Rev. B (multimedia.3m.com) | TDS | HTTP 403 | Vol. resistivity typical 1e14; "not for specification" | **Typical only** | S |
| E4 | Borealis Quentys OE2622SI PDS Ed.2 2024-06-25 — https://borealisgroup.com/storage/Datasheets/OE2622SI-PDS-REG_WORLD-EN-V2-PDS-WORLD-53176-PDS_OE2622SI_2_25062024.pdf | Resin PDS | Free | MFR; "not for specification work" | Typical | S |
| E5 | Dr. HWC POE PU307/PT306 — https://cdn.enf.com.cn/z/pp/2023/11/yfhz6e8q252j99h7b/EN-PU307-PT306-GRADES-1.pdf | TDS | Free (ENF) | Gel, peel, resistivity | ? | S |
| — | Hangzhou First (EPE EP304), Cybrid, Mitsui, STR, Sveck | — | — | Trade press only (e.g. https://taiyangnews.info/technology/hangzhou-first-adds-coextruded-films-to-non-eva-encapsulant-range) | — | X/S |

Rationale: E1 covers all requested fields with limits, but leading Chinese film makers publish no public TDS, multinationals publish typical-only resin data, and **no public EPE TDS was found**. Standards by name: IEC 62788-1-x, IEC 62788-7-2, ASTM D2765/D903/D257.

### 3.3 Aluminum Frame — Classification **C**

| # | Document | Type | Access | Key fields | Limits | Ver. |
|---|---|---|---|---|---|---|
| F1 | Targray Solar Frames — https://www.targray.com/solar/solar-frames | Distributor page | Free | 6063-T5; sizes (no units); sections 35×35/40×35 | No tolerances, no anodizing thickness | V |
| F2 | Chalco Aluminum for Solar Energy — https://chalcoaluminum.com/application/solar-energy-aluminum | Supplier page | Free | Alloy/temper table; **minimum** Rm/Rp0.2/elongation (e.g. 6063-T5 ≥160/≥110 MPa, ≥8 %); anodizing classes AA10–AA25 | Mechanical minimums only | V |
| F3 | Shanghai Metal solar profile spec (static.shanghaimetal.com, 2020) | Spec sheet zh-CN/EN | Free | 6063/6082 T5/T6 | ? | S (CJK not extractable) |
| — | Xinbo and other frame makers | — | — | No product spec found | — | X |

Rationale: frames are customer-drawing-driven; governing values live in paid standards (GB/T 5237, EN 755-2, EN 12020, ASTM B221, ISO 7599 — names only). Unofficial copies of GB/T 5237 seen online must not be used.

### 3.4 TOPCon Solar Cell — Classification **B**

| # | Document | Type / version | Access | Key fields | Limits | Ver. |
|---|---|---|---|---|---|---|
| C1 | HY Solar Wafers & Cells Handbook EN-V.2508 — https://cdn.enfsolar.com/z/pp/2025/8/5trld0mm5d5ci8/n-type-topcon-bifacial-solar-cell-m10l-182-2x183-75-16bb.pdf | Handbook V.2508 (2025-08) | Free (ENF) | Dimensions 182.20±0.25 × 183.75±0.25 mm; efficiency bins 24.8–25.7 % with Pmpp/Vmpp/Impp/Voc/Isc; temperature coefficients with ± tolerance | **Bins + tolerances** | V (partial) |
| C2 | Tongwei TNC 3.0 news — https://en.tongwei.com/news/detail/170136.html | News page 2026-02-02 | Free | Efficiency 26.3 %+; bifaciality 85±5 % | Marketing | V |
| C3 | Tongwei TNC-G12R (ENF listing) — https://www.enfsolar.com/pv/cell-datasheet/3361 | Listing | HTTP 403 | 182×210; eff. 24.5–25.7 %; thickness 130±20 µm | Ranges | S |
| C4 | JTPV N210BM16D1 (ENF) — https://www.enfsolar.com/pv/cell-datasheet/3434 | Listing | HTTP 403 | eff. 24.3–26.3 %; TCs | Ranges | S |
| C5 | URE (Taiwan) NSEZC; Motech | Listing / module sheets | Free | URE thickness 130±30 µm; no Motech TOPCon cell sheet | ? | S |

Note: Aiko ABC is all-back-contact, **not TOPCon** — exclude. Bins are sales classifications, not acceptance limits; incoming-inspection criteria (EL/visual grades, breakage, colour) are absent publicly. Standards by name: IEC 60904-1/-3/-9, IEC TS 60904-1-2, IEC 61215/61730, SEMI PV.

### 3.5 Junction Box — Classification **B**

| # | Document | Type / version | Access | Key fields | Limits | Ver. |
|---|---|---|---|---|---|---|
| J1 | Amphenol Saguaro — https://amphenol-industrial.com/products/saguaro-junction-box/ ; datasheet https://amphenol-industrial.com/wp-content/uploads/amphenol/saguaro-junction-box-ids-115.pdf | Datasheet IDS-115 (mod. 2026-08-31) | Free; "All Rights Reserved" | 1500 V DC; 20/25/30/35 A options (page says 25 A); split 3-box; diode 40 A/45 V; IP68; −40…+85 °C; UL 3730 / IEC 62790 "in process" | Rated values | V |
| J2 | Targray PV Junction Box — https://www.targray.com/solar/pv-junction-box | Distributor table | Free | 8 models; 1000/1500 V; 12–15 A; IP68; **contact resistance ≤0.5 mΩ**; certifications | Rated/max | V (manufacturer not named) |
| J3 | QC Solar 3Qxy F2 — https://cdn.enfsolar.com/z/pp/2025/8/wjt22d07844aw/3qxy-f2.pdf | Datasheet zh-CN/EN | Free (ENF) | IP68; temp range; cable | ? | S (CJK) |
| J4 | Stäubli TwinBox 11014104 | Datasheet | Free | 1000 V; 0 diodes | Rated | S |
| J5 | TE SOLARLOK PV Edge / Z-Rail (distributor) — https://www.mouser.co.uk/te-solarlok-pv-edge-junction-boxes | Catalogue | Free | 15–17 A; 1500 V; IP68 | Rated | S |
| — | Jiangsu Tonglin, Zhejiang Renhe | — | — | No official datasheet found | — | X |

Standards by name: IEC 62790, IEC 62852, UL 3730, IEC 61215/61730, IEC 60529.

### 3.6 Cross-material observations

1. **Typical vs limit values.** Limit-type values appear mainly in smaller Asian supplier documents (G1, E1, C1); multinationals publish typical values with explicit "not for specification" disclaimers. The extraction schema needs a `value_kind` field (min / max / range / nominal±tol / typical / bin); rules must never treat "typical" as a limit.
2. **Weak version metadata.** Few documents carry revisions; file-metadata and third-party upload dates are not issue dates.
3. **Third-party hosting.** Much of the richest content sits on ENF Solar's CDN; attribution sometimes missing; listing pages refuse automated fetch.
4. **Chinese-language PDFs** with CID fonts were not text-extractable with available tools → a local CJK-capable extractor would be needed (OCR remains deferred per ADR-005; this is a text-layer issue to investigate, not a scope change).
5. **Copyright.** No document grants an open reuse licence. Recommended default: store URL + access date + extracted field values + minimal excerpts; never commit or redistribute PDFs. Paid standards referenced by name only.
6. **Realistic inconsistencies** (Terasol POE/EVA wording; Amphenol 25 A vs 20–35 A) are useful patterns for disclosed synthetic defect injection.

### 3.7 Recommended evidence strategy (recommendation, not decision)

| Material | Class | Strategy |
|---|---|---|
| Solar Glass | B | G1-type limit fields as Public/Proxy seed; synthetic supplier documents for 2.0/2.5/3.2 mm AR-tempered and heat-strengthened variants |
| Encapsulant | B | E1 as primary limit-type seed; E2–E4 as typical-only negative examples; **EPE synthetic-first** (no public EPE TDS) |
| Aluminum Frame | C | Synthetic-first, disclosed; buyer drawing/spec modelled from standard names; F2 public mechanical minimums |
| TOPCon Cell | B | C1-type bin tables as seed; synthetic incoming-inspection specs; exclude Aiko ABC |
| Junction Box | B | J1/J2 as seeds; synthesized split-box specs; certificate-presence checks by standard name |

No material is class A or D. Five materials remain in scope (B2 CONFIRMED).

### 3.8 Unverified items
Snippet-only content (G2–G4, E2 body, E3–E5, C3–C5, J3–J5, F3); G1 manufacturer identity; reuse/terms pages not opened for any site; absence of public datasheets from the listed tier-1 Chinese suppliers is not proven (may exist behind request forms).

---

## 4. B3 — ETA Data Feasibility Findings

Access date for all sources: 2026-12-15. Research only; no downloads, no sign-ups.

### 4.1 Source matrix

| Stage | Source (official URL) | Fields / timestamps | Shipment/PO association | History | License / cost | Evidence class | Status |
|---|---|---|---|---|---|---|---|
| 1 Mfg | China NBS manufacturing PMI, supplier delivery time sub-index — https://www.stats.gov.cn/sj/sjjd/202611/t20261130_1965954.html | Monthly diffusion index; no durations | None (macro) | Monthly, multi-year | Free | Public/Proxy (indirect) | PARTIALLY_VERIFIED |
| 1 Mfg | Taiwan PMI supplier-deliveries index (CIER, via ISM) — https://www.ismworld.org/globalassets/pub/research-and-surveys/rob/taiwan/november-2026-taiwan-manufacturing-pmi.pdf | Monthly diffusion index | None | Monthly | Free | Public/Proxy (indirect) | PARTIALLY_VERIFIED |
| 1 Mfg | Enterprise PO / production records | Per-PO timestamps | Yes, if real | None available | n/a | Synthetic/Assumption | n/a (no real data) |
| 2 Origin inland | No official China/SEA trucking transit-time dataset found | n/a | n/a | n/a | n/a | Synthetic (distance ÷ speed + buffer) | UNVERIFIED (nothing found) |
| 3 Export customs | GACC national "overall clearance time" (整体通关时间), Jun 2021: import 36.68 h, export 1.83 h (People's Daily citing GACC) — https://paper.people.com.cn/hwbwap/html/2021-07/30/content_3060786.htm | National aggregate means; definition not on page | None | Sporadic; no 2024–2025 figure found | Free | Public/Proxy | PARTIALLY_VERIFIED |
| 3 Export customs | World Bank LPI 2023 tracking indicators (container dwell mean/median/p25/p75, May–Oct 2022) — https://lpi.worldbank.org/sites/default/files/2023-04/LPI_2023_report_with_layout.pdf | Country-level dwell distribution | None | 1 snapshot | Terms UNVERIFIED | Public/Proxy | PARTIALLY_VERIFIED |
| 3/5/6 | World Bank LPI 2.0 (import/export dwell, ship turnaround) — https://lpi.worldbank.org ; metadata https://data360files.worldbank.org/data360-data/datasetmetadata/WB_LPI_20.pdf | Country-level time indicators | None | 2023–2024 | CC-BY 4.0 per search excerpt (UNVERIFIED) | Public/Proxy | PARTIALLY_VERIFIED (Taiwan coverage UNVERIFIED) |
| 3/5 | World Bank Doing Business — discontinued 2021-09-16, replaced by B-READY — https://www.worldbank.org/en/news/statement/2021/09/16/world-bank-group-to-discontinue-doing-business-report ; https://www.worldbank.org/en/businessready | Archive compliance hours (survey) | None | Up to DB2020 | Free archive | Public/Proxy (stale) | PARTIALLY_VERIFIED |
| 3/5 | OECD Trade Facilitation Indicators — https://www.oecd.org/en/topics/trade-facilitation.html | Policy scores, not times | None | 2017–2024 | Raw-data terms UNVERIFIED | Public/Proxy (covariate only) | PARTIALLY_VERIFIED |
| 4 Ocean | MPB 國際商港船舶進出港動態資料 — https://data.gov.tw/dataset/99641 | Vessel name, IMO, MMSI, route, departure/destination port, **actual arrival/departure date-time** | Vessel-level only; shipment link needs B/L vessel/voyage from documents | Monthly files 2020-01 → 2026-10 | Open Government Data License v1, free | Real Observed (vessel); proxy for shipment | **VERIFIED** |
| 4/6 | TIPC Keelung last-24h vessel in/out — https://data.gov.tw/dataset/17017 (Taichung: /20682, /20685) | ETA_DT (scheduled berthing), ACT_PORT_DT (actual berthing), LEAVE_DT, BEFORE/NEXT_PORT, IMO | Vessel-level | **Rolling 24 h only; no history unless collected forward** | OGDL v1, free | Real Observed (vessel) | **VERIFIED** |
| 4 Ocean | Sea-Intelligence GLP — https://www.sea-intelligence.com/services | Monthly schedule reliability by carrier/lane | None | ~2011+ | **Paid** | Public/Proxy (paid) | VERIFIED as paid; intra-Asia coverage UNVERIFIED |
| 4 Ocean | UNCTAD maritime indicators (median time in port) — https://hbs.unctad.org/maritime-transport-indicators/ | Median port time by economy | None | 2018+ | Terms UNVERIFIED | Public/Proxy | PARTIALLY_VERIFIED |
| 4 Ocean | Carrier public schedule pages (Evergreen, Yang Ming, Wan Hai, COSCO…) | Planned ETD/ETA | Voyage level once booked | Forward-looking only | Website ToS; scraping not assessed | Public (plan, not label) | UNVERIFIED |
| 4 Air | IATA Air Cargo Market Analysis — https://www.iata.org/en/iata-repository/publications/economic-reports/air-cargo-monthly-analysis-october-2026/ | Volume / load factor; no transit times | None | Monthly | Free | Public/Proxy (context) | PARTIALLY_VERIFIED |
| 5 Import customs | Taiwan Customs Administration statistics — https://web.customs.gov.tw/statistics/0dbd0cb8348e4e2b8e1155c665269026 | Declaration/container counts | None | 2016–2025 | Free | n/a for timing | **VERIFIED: no clearance-time or C1/C2/C3 share published on this page** |
| 5 Import customs | C1/C2/C3 channel definitions — https://web.customs.gov.tw/keelung/singlehtml/248 | Definitions only | Per declaration, importer/broker only | n/a | Free | Rule input | PARTIALLY_VERIFIED |
| 5 Import customs | APEC Customs Time Release Comparison Study (2020, Chinese Taipei AEO case) — https://www.apec.org/-/media/APEC/Publications/2020/12/APEC-Customs-Time-Release-Comparison-Study/220_CTI_SCCP_Time-Release-Comparison-Study-3.pdf | Release times (AEO imports) | None | One study | Free | Public/Proxy | PARTIALLY_VERIFIED (figures not read) |
| 6 Dest. inland | MOTC Motor Freight Survey 2023 (avg haul 65.8 km) — https://www.stat.gov.tw/News_NoticeCalendar_Content.aspx?Ln=1&MetaI_D=725 | Distance, tonnage; no transit time | None | Semiannual | Free | Public/Proxy | PARTIALLY_VERIFIED |
| 6 Dest. | TIPC container throughput — https://data.gov.tw/dataset/8368 ; annual report https://data.gov.tw/dataset/10197 | TEU volume only; no dwell/gate-out | None | Monthly, multi-year | OGDL v1 | Public/Proxy (congestion covariate) | PARTIALLY_VERIFIED |
| 6 Dest. | Carrier free-time rule (e.g. Maersk Taiwan import, 8 calendar days dry) — https://www.maersk.com/zh-tw/local-information/asia-pacific/taiwan-china/import | Rule, not observation | n/a | Current | Free | Assumption bound | PARTIALLY_VERIFIED |
| Available-to-Use | IQC/QA inspection lead time | None public | n/a | n/a | n/a | **Synthetic / expert assumption only** | n/a |

### 4.2 Per-stage notes and baseline candidates (recommendations, not decisions)

- **Stage 1 Supplier Manufacturing.** No public shipment-level labels. PMI delivery indices are diffusion indices (direction, not days) — usable at most as regime covariates. Baseline: supplier quoted lead time + family-level empirical quantile buffer (synthetic parameters until real POs). Open POs are right-censored and must be retained.
- **Stage 2 Origin Inland.** No official dataset found. Baseline: rule-based road distance (e.g. OSM routing; ODbL licence to VERIFY) ÷ assumed speed + handling/cut-off buffer + calendar effects (CNY, Golden Week). Labelled SYNTHETIC.
- **Stage 3 Export Customs.** GACC aggregates are sporadic and pre-date 2025 procedural reforms; LPI dwell measures port dwell, not customs release alone. Export clearance is often off the critical path relative to the CY cut-off. Baseline: rule "clearance before cut-off with probability p, else roll to next sailing" (p assumed).
- **Stage 4 Ocean / Air.** Most observable stage. MPB dataset gives real actual arrival/departure at Taiwan ports back to 2020 (vessel level). Keelung/Taichung 24 h feeds give scheduled-vs-actual berthing but only if collected forward (long-running collection → owner gate). Vessel ≠ Shipment: the link must come from the B/L vessel/voyage. Baseline: carrier schedule transit + empirical delay distribution (actual − scheduled) per port/carrier/service; fallback historical transit quantiles by port pair. Air: schedule + assumed buffer (synthetic).
- **Stage 5 Import Customs (Taiwan).** No published clearance-time statistic or C1/C2/C3 share found (absence not proven). Real labels live in the customs broker's records. Baseline: channel-mixture model — assumed P(C1/C2/C3) × per-channel duration distribution + weekend/holiday rules.
- **Stage 6 Destination Inland.** Port/airport → science-park distances are deterministic. No public container dwell/gate-out data found. Baseline: assumed port-dwell distribution truncated by carrier free time + distance ÷ speed + receiving-hour rules → Physical Arrival.
- **Available-to-Use.** No public data; synthetic/expert-assumption distributions per material family and inspection plan. Evaluated separately from Physical Arrival. QA-hold lots are right-censored.

### 4.3 Cross-stage assessment

- **Observable now (real, vessel-level):** Stage 4 Taiwan-side arrival/departure (MPB).
- **Public proxy (aggregate):** Stages 1, 3, 5, 6.
- **Synthetic-only until enterprise/broker data exists:** Stage 1 durations, Stage 2, Stage 5 channel mix/durations, air transit, Stage 6 dwell decision, all of Available-to-Use.
- **Hierarchical borrowing:** supplier+route+mode → route+mode → similar routes → country-level proxy → synthetic prior; record which level produced each estimate; proxy never labelled observed.
- **Splits:** grouped by shipment (and PO pre-shipment), chronological; vessel calls grouped by voyage. Unseen supplier/route tests only meaningful on real data.
- **Dependence (no coefficients invented):** evidence of dependence between Stage 4 delay and Stage 6 dwell, Stages 2–4 via cut-off roll-over, and Stage 1 with seasons/holidays. Initial independence will likely understate P90 width; model calendar and roll-over as deterministic shared drivers first.

### 4.4 Future Spike plan (each collection step owner-gated)

- S4a: profile 1–2 MPB monthly CSVs (download needs approval).
- S4b: bounded pilot collection of Keelung/Taichung 24 h ETA-vs-actual feed.
- S3/5: confirm LPI 2.0 Taiwan coverage and licence; read APEC TRS figures.
- S5: ask a customs broker whether channel/release timestamps can be exported.
- S1/ATU: structured assumption elicitation (min/mode/max per material family) — labelled assumption unless a qualified expert reviews.
- S2/6: route-distance table via OSM routing (licence check).

### 4.5 Unverified items

GACC 2022–2025 figures and definition; LPI 2.0 Taiwan coverage/licence; LPI 2023 tracking-data terms; GLP intra-Asia coverage and price; existence of any Taiwan TRS / C1–C3 share / dwell statistic; UNCTAD values and terms; carrier schedule ToS; China/SEA trucking data; NBS/CIER PMI values (read from excerpts).

---

## 5. V1–V10 — Infrastructure / AI Findings

### 5.1 V1–V6 — Infrastructure findings

Access date 2026-12-15. Official pages only; no sign-up, no resources created, no billing enabled. A documented free tier is at most PARTIALLY_VERIFIED for this project (workload untested).

#### V1 — Cloud Run services (asia-east1)

| Claim | Value | URL | Status |
|---|---|---|---|
| Region tier | asia-east1 is listed under Tier 1 pricing | https://cloud.google.com/run/pricing | VERIFIED |
| Free tier (request-based) | 180,000 vCPU-s, 360,000 GiB-s, 2M requests / month, per billing account; applied as a spending-based discount at Tier 1 prices | same | VERIFIED (doc); PARTIALLY_VERIFIED (applies to asia-east1 — inference) |
| Request-based prices | CPU $0.000024/vCPU-s; memory $0.0000025/GiB-s; $0.40 / 1M requests; 100 ms rounding; idle non-min instances not charged | same | PARTIALLY_VERIFIED ("Default" column not explicitly labelled Tier 1) |
| Max instances | Default 100/revision; "can be exceeded for a brief period"; quota 100/project/region | https://docs.cloud.google.com/run/docs/configuring/max-instances ; https://docs.cloud.google.com/run/quotas | VERIFIED |
| Concurrency | Default 80 (console) / 80×vCPU (gcloud); max 1,000 | https://docs.cloud.google.com/run/docs/about-concurrency | VERIFIED |
| Request timeout / size | Max 60 min; max 8 vCPU / 32 GiB | quotas page | VERIFIED |
| Internet egress | Free 1 GiB/month **within North America only**; asia-east1 egress rate behind JS selector ($0.12/GiB used as placeholder) | https://cloud.google.com/run/pricing ; https://cloud.google.com/vpc/network-pricing | UNVERIFIED (asia-east1 rate) |
| Cloud Logging | 50 GiB/project/month free, then $0.50/GiB | https://cloud.google.com/stackdriver/pricing | VERIFIED |
| Cloud Build | 2,500 free build-minutes/month per billing account ("promotional, subject to change") | https://cloud.google.com/build/pricing | VERIFIED |
| Artifact Registry | 0.5 GiB-month free, then ≈ $0.10/GiB-month | https://cloud.google.com/artifact-registry/pricing | VERIFIED |
| Billing account / card | Billing account required for Free Tier; trial requires a payment method | https://docs.cloud.google.com/free/docs/free-cloud-features | VERIFIED |
| Budgets | Alerts "don't automatically cap usage or spending"; Pub/Sub notifications several times a day | https://docs.cloud.google.com/billing/docs/how-to/budgets | VERIFIED |
| Disable-billing automation | May irretrievably delete resources; no spend guarantee | https://docs.cloud.google.com/billing/docs/how-to/disable-billing-with-notifications | VERIFIED |
| Spend-cap budgets | Pause Cloud Run usage per project once estimate passes 100 %; not instant, overages billed; no data deleted | https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps | VERIFIED (Preview/GA status and Jobs coverage UNVERIFIED) |

Cost model (request-based, 1 vCPU, 0.5 GiB, 300 ms/request, concurrency 1 worst case):
`cost = max(0, 0.3N − 180,000)×0.000024 + max(0, 0.15N − 360,000)×0.0000025 + max(0, N − 2M)×0.40/1M`

| Scenario | Requests/month | After free tier | Without free tier | Egress @ $0.12 placeholder |
|---|---|---|---|---|
| Low | 1k | $0.00 | $0.008 | ~$0.00 |
| Expected | 20k | $0.00 | $0.16 | ~$0.05 |
| High | 200k | $0.00 | $1.60 | ~$0.46 |
| Abuse (1M @ 1 s) | 1M | **≈ $20.03** | $24.65 | ~$2.30 |

Supporting services: Build $0 (≈150 min/month), Logging $0, Artifact Registry ≤ $0.03 (cleanup policy to stay < 0.5 GiB). **V1: PARTIALLY_VERIFIED.**

#### V2 — Cloud Run Jobs

| Claim | Value | URL | Status |
|---|---|---|---|
| Pricing | Instance-based, whole lifetime, **1-minute minimum**; $0.000018/vCPU-s, $0.000002/GiB-s | https://cloud.google.com/run/pricing | VERIFIED |
| Free tier | Own row: 240,000 vCPU-s, 450,000 GiB-s / month | same | VERIFIED; pooled vs separate from services UNVERIFIED |
| Limits | Task timeout max 168 h; 10,000 tasks/job; ≤10 retries/task; ≤8 vCPU / 32 GiB; parallelism region-dependent (number not stated) | https://docs.cloud.google.com/run/quotas | VERIFIED (parallelism UNVERIFIED) |

Estimate: daily 10-min Monte Carlo (1 vCPU, 2 GiB) = 18,000 vCPU-s + 36,000 GiB-s → $0.40/month without free tier, $0 with. Adding 20 event recalcs/day × 2 min ≈ $1.44 without free tier; combined still inside free tier. Risk: 1-minute minimum per execution → debounce/coalesce events. **V2: PARTIALLY_VERIFIED.**

#### V3 — Cloudflare Pages

| Claim | Value | URL | Status |
|---|---|---|---|
| Free builds | 500/month; 1 concurrent; 20-min timeout | https://developers.cloudflare.com/pages/platform/limits/ | VERIFIED |
| Files | 20,000 files/site; 25 MiB/asset; 100 custom domains/project | same | VERIFIED |
| Env vars | Build time and Pages Functions runtime | https://developers.cloudflare.com/pages/configuration/build-configuration/ | VERIFIED |
| Functions | Counted as Workers requests (Free 100,000/day, 10 ms CPU); static asset requests free and unlimited | https://developers.cloudflare.com/pages/functions/pricing/ ; https://developers.cloudflare.com/workers/platform/limits/ | VERIFIED |
| Platform direction | "For new static sites and full-stack applications, start with Cloudflare Workers"; Pages not stated as deprecated | https://developers.cloudflare.com/pages/framework-guides/ | VERIFIED |

Expected cost $0 (static SPA). Frontend framework not yet selected (see C5). **V3: PARTIALLY_VERIFIED.**

#### V4 — Neon Free + pgvector

| Claim | Value | URL | Status |
|---|---|---|---|
| Card | No credit card; permanent free plan | https://neon.com/pricing | VERIFIED |
| Quotas | 100 projects; 10 branches/project; **100 CU-hours/project/month**; autoscale ≤ 2 CU; **1 GB storage/project**; **5 GB egress/project/month** | https://neon.com/docs/introduction/plans | VERIFIED |
| Scale to zero | After 5 min idle, cannot be disabled; reactivation "a few hundred milliseconds" | same; https://neon.com/docs/introduction/scale-to-zero | VERIFIED (latency from asia-east1 UNVERIFIED) |
| Restore | ≤ 6 h history, ≤ 1 GB change history; 1 manual snapshot | plans/pricing | VERIFIED |
| Limit exhaustion | CU-hours → compute suspended until next period; egress → suspended, HTTP 402; storage → growing writes fail, no deletion | plans | VERIFIED |
| Pooling | PgBouncer up to 10,000 clients; transaction mode forbids session SET, LISTEN/NOTIFY, SQL PREPARE, session advisory locks | https://neon.com/docs/connect/connection-pooling | VERIFIED |
| pgvector | HNSW and IVFFlat supported (example version 0.8.7) | https://neon.com/docs/extensions/pgvector | PARTIALLY_VERIFIED |
| Region near Taiwan | Not checked | — | UNVERIFIED |

Storage estimate (engineering approximation): 5,000 chunks → ~73–82 MB at 1536-d, ~52–58 MB at 1024-d incl. HNSW and text. Prediction history ≈ open lines × snapshots/day × 365 × ~300 B (2,000 lines × 1/day ≈ 219 MB/year). **Do not persist raw Monte Carlo samples** — persist quantiles + seed + config (reproducible). First-year total ≈ 0.3–0.5 GB → retention/aggregation policy needed. Compute: each activity keeps compute up ≥ 5 min; uptime pingers would burn CU-hours. **V4: PARTIALLY_VERIFIED.**

#### V5 — Scheduler / events

| Claim | Value | URL | Status |
|---|---|---|---|
| Cloud Scheduler | 3 free jobs per billing account, then $0.10/job/31 days (paused jobs count) | https://cloud.google.com/scheduler/pricing | VERIFIED |
| Scheduler → Job | HTTP POST to `jobs/JOB:run` with OAuth service account; `roles/run.invoker` | https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule | VERIFIED |
| Pub/Sub | 10 GiB/month free per billing account | https://cloud.google.com/pubsub/pricing | VERIFIED |
| Eventarc Standard | 50,000 chargeable events/month free; Google/Pub/Sub source events $0 | https://cloud.google.com/eventarc/pricing | VERIFIED |
| Eventarc → Jobs directly | Not checked | — | UNVERIFIED |

Recommended minimal topology: (1) one Scheduler job → Cloud Run Job `:run` for periodic refresh; (2) FastAPI writes an idempotent `recalc_request` row in the same transaction as the state change, then either calls `jobs:run` (debounced per scope) or a second Scheduler job drains the queue every 15 min; (3) no Pub/Sub/Eventarc until external event sources need them. Monthly ≈ $0. **V5: PARTIALLY_VERIFIED.**

#### V6 — Resend / Brevo

| Claim | Value | URL | Status |
|---|---|---|---|
| Resend Free | 3,000/month, **100/day**, 3 domains, 1 webhook endpoint, 30-day retention | https://resend.com/pricing | VERIFIED |
| Resend API | 10 req/s per team; `Idempotency-Key` supported (24 h) | https://resend.com/docs/api-reference/introduction ; https://resend.com/docs/dashboard/emails/idempotency-keys | VERIFIED |
| Resend regions | us-east-1, eu-west-1, sa-east-1, ap-northeast-1 (Tokyo) | https://resend.com/docs/dashboard/domains/regions | VERIFIED |
| Resend DNS | SPF + DKIM on verified (sub)domain; DMARC `_dmarc` TXT, start `p=none` | https://resend.com/docs/dashboard/domains/introduction | PARTIALLY_VERIFIED |
| Resend suppression / AUP | Auto-suppress hard bounces and complaints; complaints < 0.08 %, bounces < 4 %, else may be shut down without warning | https://resend.com/docs/dashboard/emails/email-suppressions ; https://resend.com/legal/acceptable-use | VERIFIED |
| Brevo Free | Up to 300 emails/day; no card; API 1,000 RPS; Free likely carries Brevo branding | https://www.brevo.com/pricing/ ; https://developers.brevo.com/docs/api-limits | VERIFIED (branding on transactional PARTIALLY_VERIFIED) |
| Brevo webhooks | Delivered / bounce / spam etc.; Free availability not stated | https://developers.brevo.com/docs/transactional-webhooks | PARTIALLY_VERIFIED |
| Gmail / Yahoo sender rules | All senders: SPF or DKIM, spam < 0.3 %; bulk: SPF+DKIM+DMARC, alignment, one-click unsubscribe | https://support.google.com/a/answer/81126 ; https://senders.yahooinc.com/best-practices/ | VERIFIED |
| Taiwan deliverability (HiNet, Yahoo TW, Outlook) | No official evidence | — | UNVERIFIED |

**V6: PARTIALLY_VERIFIED; requires an Owner-controlled domain (C13).**

#### V1–V6 monthly totals

| Item | Low | Expected | High |
|---|---|---|---|
| Cloud Run service | $0 | ~$0.05 (egress) | ~$0.50 |
| Cloud Run Jobs | $0 | $0 | $0 (≤ ~$1.84 if free tier does not apply) |
| Scheduler / Logging / Build | $0 | $0 | $0 |
| Artifact Registry | $0 | ≤ $0.03 | ~$0.10 |
| Cloudflare / Neon / Resend / Brevo | $0 | $0 | $0 |
| **Total** | **$0** | **≈ $0.10** | **≈ $0.60** (abuse ≈ $22 before any cap acts) |

#### Bounded test plans (NOT run; each needs Owner authorization, ≤ $1 cap)
T1 Cloud Run hello-FastAPI asia-east1 (min 0, max 2) + $1 alert + spend cap; 1k requests; confirm SKUs and cold start. T2 Jobs 10-min ×3; confirm 1-min minimum and free-tier pooling. T3 Vite build on Pages and Workers static assets; CORS and env vars. T4 Neon: 5k synthetic vectors (1024/1536-d), sizes, HNSW build time, cold-start latency from asia-east1, CU-h/day. T5 Scheduler → Job + direct trigger with dedup. T6 ≤ 50 emails via Resend/Brevo on verified subdomain to Gmail/Outlook/Yahoo TW/HiNet test inboxes (opt-in only).

#### V1–V6 unverified items
asia-east1 egress rate; "Default" column = Tier 1; Jobs/services free-tier pooling; Jobs parallelism; spend-cap GA status and Jobs coverage; Eventarc → Jobs; Neon region near Taiwan; pgvector/Postgres version mapping; Resend DNS record names; Brevo branding/webhooks on Free; Taiwan ISP deliverability.

### 5.2 V7–V10 — AI / API findings

Access date 2026-12-15. Official pages only; no API calls, no log-ins. Some pages were read via a summarising fetch tool — re-check exact wording before any value enters `DECISION_LOG.md`. Documentation presence ≠ proven access for the Owner's org/project.

#### V7 — `gpt-6-luna` access

| Claim | Value | URL | Status |
|---|---|---|---|
| Model exists | `gpt-6-luna` (no dated snapshots listed); announced with `gpt-6-sol`. Described as "most efficient model for focused, high-volume tasks". Not the docs' recommended flagship (`gpt-6.3-astra`) | https://developers.openai.com/api/docs/models/gpt-6-luna ; https://openai.com/index/introducing-gpt-6-sol-and-luna/ | VERIFIED (release date not shown on OpenAI page) |
| Context / output | 1,050,000 context; max input 922,000; max output 128,000; knowledge cutoff 2026-05-18; text+image in, text out | model page | VERIFIED |
| Endpoints | Responses, Chat Completions, Batch supported; Embeddings/Assistants/Fine-tuning/Realtime not | model page | VERIFIED |
| Price (Standard, ≤272K input, per 1M) | input $0.10, cached input $0.01, output $0.50 | https://developers.openai.com/api/docs/pricing | VERIFIED |
| Other tiers | Batch/Flex $0.05/$0.005/$0.25; long context (>272K) $0.20/$0.02/$0.75; Priority ("Fast") 2×; cache write $0.125 | pricing page; model page | VERIFIED |
| Regional processing | +10% for models released on/after 2026-03-05 | pricing page | PARTIALLY_VERIFIED (applicability to Luna depends on release date) |
| Reasoning effort | none / low / medium (default) / high / xhigh / max | model page; https://developers.openai.com/api/docs/guides/deployment-checklist | VERIFIED |
| Rate limits (doc defaults) | Build 5,000 RPM / 2M TPM; Launch 10,000 / 10M; Grow 30,000 / 180M; no Free-tier row | model page | VERIFIED (account values unchecked) |
| Usage tiers | Free ($100/mo limit); Build ($5 purchased, $500/mo); Launch; Grow | https://developers.openai.com/api/docs/guides/rate-limits | VERIFIED |
| Taiwan eligibility | Taiwan on supported countries list | https://developers.openai.com/api/docs/supported-countries | VERIFIED |
| Organization verification | Help article says may be required for "certain models"; Luna not named | https://help.openai.com/en/articles/10910291-api-organization-verification | UNVERIFIED (account check) |
| Deprecation | Not deprecated | https://developers.openai.com/api/docs/deprecations | VERIFIED |
| 429 handling | `rate_limit_exceeded`, `slow_down` → retry with backoff/`Retry-After`; `credit_balance_exhausted`, `*_spend_limit_exceeded`, `organization_usage_limit_exceeded` → do not retry; branch on `error.code` | https://developers.openai.com/api/docs/guides/error-codes | VERIFIED |

**V7 overall: PARTIALLY_VERIFIED** — model, price, limits documented; Owner-project access and org-verification requirement unverified (needs an account check, ideally without a paid call; then one approved minimal request).

#### V8 — Structured Outputs / tool calling

| Claim | Value | URL | Status |
|---|---|---|---|
| Structured Outputs | Supported for `gpt-6-luna` | model page | VERIFIED |
| Function calling | Supported; **in Chat Completions only with `reasoning_effort: "none"`** → use Responses API | model page; deployment checklist | VERIFIED |
| Streaming | Supported | model page | VERIFIED |
| Strict schemas | `additionalProperties:false`, all properties `required`, optional via `["type","null"]`; Responses API normalises to strict and silently falls back to non-strict if it cannot | https://developers.openai.com/api/docs/guides/function-calling | VERIFIED |
| Parallel tool calls | Default on; `parallel_tool_calls:false` → ≤1 call/turn | function-calling guide | VERIFIED |
| Round trip | Return `function_call_output` with same `call_id`; pass reasoning items back | function-calling guide | VERIFIED |
| Sampling params | With effort ≠ none, remove temperature/top_p/logprobs | deployment checklist | VERIFIED |
| `max_output_tokens` | Caps reasoning+visible output; reasoning billed as output; cap hit → `status:"incomplete"` | https://developers.openai.com/api/docs/guides/reasoning | VERIFIED |
| JSON Schema subset | Supported: string/number/boolean/integer/object/array/enum/anyOf, pattern, formats, min/max, `$defs`/`$ref`; **not** allOf/not/if-then-else/dependent*; root must be object | https://developers.openai.com/api/docs/guides/structured-outputs | VERIFIED |
| Schema limits | ≤5,000 properties; ≤10 nesting; ≤120,000 chars of names/enums; ≤1,000 enum values | structured-outputs guide | VERIFIED |
| Refusal / incomplete | Must be checked before parsing | structured-outputs guide | VERIFIED |

**V8 overall: PARTIALLY_VERIFIED** (documented; live test pending authorization).

Proposed bounded tests (NOT run; Responses API, `store:false`, synthetic input only):
- **T8-1 COA extraction**: synthetic Solar Glass COA → strict schema (`supplier_name`, `lot_no`, `issue_date`, `test_results[]{parameter, value|null, unit, spec_min|null, spec_max|null, method|null}`). Assert local schema validation, ground-truth match, raw units (deterministic normalisation downstream), no model pass/fail, `status=="completed"`. Negatives: missing field → null; malformed unit. `max_output_tokens=4000`.
- **T8-2 single tool round trip**: strict `get_spec_limit(material_family, parameter)` with local mock; `parallel_tool_calls:false`. `max_output_tokens=2000`.
- **Cost (worst case at caps):** `cost = in×$0.10/1M + cached×$0.01/1M + out×$0.50/1M`. T8-1 ≈ $0.00215/run × 5 ≈ $0.011; T8-2 ≈ $0.00212/trip × 3 ≈ $0.0064. **Suite < $0.02.**

#### V9 — Embedding retrieval

| Claim | Value | URL | Status |
|---|---|---|---|
| `text-embedding-3-small` | $0.02 / 1M tokens; 1536 dims (default); `dimensions` param supported | https://developers.openai.com/api/docs/models/text-embedding-3-small ; https://developers.openai.com/api/docs/guides/embeddings | VERIFIED |
| `text-embedding-3-large` | $0.13 / 1M tokens; 3072 dims | https://developers.openai.com/api/docs/models/text-embedding-3-large | VERIFIED |
| Input limits | 8,192 tokens/input; ≤2,048 inputs/array; ≤300,000 tokens/request | https://developers.openai.com/api/reference/resources/embeddings/methods/create | VERIFIED |
| Multilingual (vendor) | MIRACL avg 44.0% small / 54.9% large; no Traditional-Chinese-specific claim | https://openai.com/index/new-embedding-models-and-api-updates/ | VERIFIED (vendor, not our task) |
| Batch API | 50% discount; `/v1/embeddings` supported | https://developers.openai.com/api/docs/guides/batch | PARTIALLY_VERIFIED |
| BGE-M3 | MIT licence; 1024 dims; 8,192 max length; dense + sparse + multi-vector; 100+ languages | https://huggingface.co/BAAI/bge-m3 ; https://arxiv.org/abs/2402.03216 | VERIFIED (Traditional Chinese quality PARTIALLY_VERIFIED) |
| BGE-M3 size | fp32 weights 2.27 GB (repo 4.59 GB); RAM to be measured | https://huggingface.co/BAAI/bge-m3/tree/main | PARTIALLY_VERIFIED |

**V9 overall: UNVERIFIED** for retrieval quality (requires benchmark); prices/specs VERIFIED.

Proposed protocol (NOT run): separate Synthetic and Public Document corpora; ~500 zh-TW queries with gold passages (terminology, numeric/spec-limit, paraphrase; optional English control); identical chunking (e.g. 512/64); systems: BM25, `3-small` (1536 & 512), BGE-M3 dense/sparse/hybrid; `3-large` only if small fails threshold. Metrics: **Recall@5 / Recall@10 proposed** (A8 k value is an Owner decision), MRR@10/nDCG@10 optional, bootstrap 95% CI, per-family diagnostics. Dev 100 / test 400 split; seed, corpus hash, model IDs, dims, date recorded.
Cost for 2M-token corpus + 500 queries (≈2.02M tokens): small **$0.040** (Batch ≈ $0.020); large **$0.263** (Batch ≈ $0.131); BGE-M3 $0 API (local hardware).

#### V10 — US$5 spend protection

| Claim | Value | URL | Status |
|---|---|---|---|
| Spend limits | Org, project, and API-key level; hard enforcement is an opt-in toggle | https://developers.openai.com/api/docs/guides/spend-limits ; https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform | VERIFIED |
| Enforcement delay | "Enforcement is not instantaneous… recorded spend can slightly exceed the configured amount" | spend-limits guide | VERIFIED (overshoot size UNVERIFIED) |
| Alerts | "Spend alerts do not enforce a cap" | spend-limits guide | VERIFIED |
| Prepaid | Min $5; **auto-recharge ON by default during setup**; credits expire after 1 year; zero balance → `credit_balance_exhausted` (short delay may go negative) | https://help.openai.com/en/articles/8264644-how-can-i-set-up-prepaid-billing | VERIFIED |
| Project scoping | Project keys, per-project model allowlist and per-model rate limits | help 9186755 | VERIFIED |
| Usage / Costs API | `/v1/organization/costs` (daily), `/v1/organization/usage/completions`; needs Admin key | https://developers.openai.com/api/docs/guides/admin-apis | PARTIALLY_VERIFIED (latency not stated) |
| ChatGPT ≠ API credit | "API usage is billed separately from your ChatGPT subscription" | https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform | VERIFIED |

**V10 overall: PARTIALLY_VERIFIED** (provider controls documented; app-level guard designed, not implemented/tested).

Recommended provider setup (Owner action): dedicated project; allowlist `gpt-6-luna` + `text-embedding-3-small`; hard limits org $5 / project $4 / key $4; $5 prepaid with auto-recharge OFF.

App-level guard design (no code yet): single `LLMGateway` choke point (lint/test forbids direct SDK import elsewhere); versioned price table, unknown model → reject; preflight `reserve = in_est×1.15×p_in + max_output_tokens×p_out` (max_output_tokens mandatory); caps — global lifetime $4.50, global daily, per-user daily, per-agent daily, per-request; atomic DB reservation before call; reconcile from response `usage` (timeouts settle at full reservation); billing error codes auto-trip kill switch with no retry; fail-closed on unknown price / ledger DB down / flag unreadable; deterministic features independent of gateway; append-only ledger. Eleven mocked tests proposed (cap breach blocks call, concurrent race, reconciliation, timeout, billing 429 trips switch, retry reservation, kill switch keeps deterministic endpoints 200, unknown model, DB down, missing max_output_tokens, long-context pricing).

#### C17 — Claude Code instruction files (OQ §7 #13)

| Claim | Value | URL | Status |
|---|---|---|---|
| AGENTS.md support | Read natively (v2.1.277+) **only when no CLAUDE.md / .claude/CLAUDE.md / CLAUDE.local.md exists** (default `claude-md-or-agents-md`) | https://code.claude.com/docs/en/memory | VERIFIED |
| Import syntax | `@path`; relative to importing file; up to 4 hops; not inside code spans | same | VERIFIED |
| Load order | managed → user → project → local; concatenated, not overridden | same | VERIFIED |

Recommendation: add a minimal `CLAUDE.md` whose first line is `@AGENTS.md`, so that adding any CLAUDE file later does not silently stop AGENTS.md loading. Requires Owner approval.

#### V7–V10 unverified items
Org verification / project access for `gpt-6-luna`; regional +10% applicability; spend-limit overshoot size and Costs API latency; `input_tokens` endpoint billing; explicit embeddings batch price; BGE-M3 RAM and zh-TW quality; project vs org rate limits; actual zh-TW→English retrieval quality.

---

## 6. Verification Status Summary

### 6.1 V1–V10

| ID | Area | Evidence status | Why not higher | Next evidence step (Owner-gated) |
|---|---|---|---|---|
| V1 | Cloud Run regional cost | PARTIALLY_VERIFIED | asia-east1 egress rate and Tier-1 column labelling unconfirmed; workload untested | T1 bounded deploy with $1 cap |
| V2 | Cloud Run Jobs | PARTIALLY_VERIFIED | Jobs vs services free-tier pooling, parallelism number unconfirmed | T2 |
| V3 | Cloudflare Pages | PARTIALLY_VERIFIED | Frontend framework not selected (C5); Workers vs Pages direction | T3 |
| V4 | Neon Free + pgvector | PARTIALLY_VERIFIED | Region near Taiwan, cold-start latency, real storage footprint untested | T4 |
| V5 | Scheduler / events | PARTIALLY_VERIFIED | Eventarc → Jobs unchecked; topology untested | T5 |
| V6 | Resend / Brevo | PARTIALLY_VERIFIED; hands-on **BLOCKED** pending an Owner-controlled domain | Taiwan deliverability has no official evidence | T6 |
| V7 | `gpt-6-luna` access | PARTIALLY_VERIFIED | Documented; Owner project access / org verification unverified | Dashboard access check, then one approved minimal request |
| V8 | Structured Output / tools | PARTIALLY_VERIFIED | Documentation only | T8-1, T8-2 (< $0.02) |
| V9 | Embedding retrieval quality | UNVERIFIED (quality); prices/specs VERIFIED | Requires benchmark; Recall@k `k` undefined (C7) | V9 protocol (≈ $0.04 small) |
| V10 | US$5 spend protection | PARTIALLY_VERIFIED | Provider controls documented; app guard designed, not implemented/tested | Implement guard + mocked tests offline (Stage 2), then provider setup |

### 6.2 B1–B3

| Item | Evidence status | Summary |
|---|---|---|
| B1 Logistics / AIS | PARTIALLY_VERIFIED | AISstream shutdown VERIFIED; MPB / TIPC datasets VERIFIED; carrier APIs and vendor terms largely UNVERIFIED. Final source / architecture / repository decision remains **OPEN** (Owner). |
| B2 Material documents | PARTIALLY_VERIFIED | Classes: Glass B, Encapsulant B, Frame C, TOPCon Cell B, Junction Box B. Reuse terms not confirmed for any source. |
| B3 Six-stage ETA data | PARTIALLY_VERIFIED | Stage 4 Taiwan-side actuals VERIFIED; other stages proxy or synthetic-only. |

## 7. Cost Analysis

| Category | This stage (actual) | Proposed next bounded tests (estimate, not authorised) | Steady-state monthly (documented free tiers) |
|---|---|---|---|
| OpenAI API | **US$0** — no calls made | V8 < $0.02; V9 ≈ $0.04 (small) / ≈ $0.26 (large, only if triggered); V7 minimal request < $0.01 | Usage-dependent; capped by app guard ($4.50 proposed) + provider hard limits |
| GCP (Cloud Run, Jobs, Scheduler, Build, Logging, Artifact Registry) | **US$0** — no account or resource | T1–T5 each ≤ $1 cap | Low $0 / expected ≈ $0.10 / high ≈ $0.60; abuse ≈ $22 before caps act |
| Cloudflare / Neon / Resend / Brevo | **US$0** | $0 on free plans | $0 within free limits; Neon Launch fallback ≈ $0.106/CU-hour |
| Logistics data | **US$0** | MPB download $0 (OGDL v1); paid AIS not recommended now (VesselFinder credits from €175) | $0 with non-AIS core |
| Research tooling | Claude Code web search / subagent usage only (not an OpenAI or cloud charge) | — | — |

"US$0" for OpenAI and cloud is verified by the absence of any account access or API call in this stage; no billing console was inspected.

## 8. Technical Risks

| # | Risk | Source | Impact | Mitigation (proposal) |
|---|---|---|---|---|
| R1 | AISstream shutdown 2026-12-31 | B1 | Any AIS-based design loses its free source | Non-AIS core; AIS optional adapter only after a spike |
| R2 | Vessel ≠ Shipment mis-association | B1 | Fabricated ETA evidence | Use vessel ATA only with a document-backed vessel/voyage link; association test in spike |
| R3 | Most ETA stages synthetic-only | B3 | Cannot claim real predictive accuracy | Label outputs by evidence class; `UNKNOWN` where no defensible basis; seek broker/forwarder data |
| R4 | Stage independence understates P90 width | B3 | Overconfident intervals | Model calendar and cut-off roll-over as deterministic shared drivers first; no invented coefficients |
| R5 | "Typical" TDS values mistaken for limits | B2 | False compliance results | `value_kind` field; rule engine refuses typical-only values as limits; tests |
| R6 | Copyright of supplier documents and standards | B2 | Redistribution violation | Store URL + access date + extracted fields + minimal excerpts; never commit PDFs; standards by name only |
| R7 | CJK PDFs not text-extractable | B2 | Some Chinese datasheets unusable | Evaluate a local CJK-capable text extractor (OCR remains deferred per ADR-005) |
| R8 | OpenAI enforcement lag; auto-recharge default ON | V10 | Spend could exceed US$5 | App-level reservation ledger + kill switch below $5; auto-recharge OFF; hard limits |
| R9 | Luna tool calling restricted in Chat Completions | V8 | Silent tool-calling failures | Responses API only |
| R10 | GCP budgets don't stop spend; max instances soft; billing account required | V1 | Unexpected charges | Spend-cap budget (status to verify), max instances, app quotas, rate limiting |
| R11 | Jobs 1-minute minimum billing | V2 | Many small event runs inflate cost | Debounce / coalesce recalculation requests |
| R12 | Neon Free hard stops and 6 h restore window | V4 | Demo outage; limited recovery | Store quantiles not raw samples; retention policy; avoid uptime pingers; backup plan to be defined |
| R13 | Resend Free 100/day; AUP shutdown at > 0.08 % complaints | V6 | Alert storms dropped; account loss | Digest emails, idempotency keys, opt-in recipients only |
| R14 | Cloudflare steering new projects to Workers | V3 | Platform direction uncertainty | Keep frontend a portable static build; Owner decides Pages vs Workers static assets |

## 9. Architecture Implications

These are implementation constraints derived from evidence. **None changes a CONFIRMED decision**; items that would require a decision are listed in §10.

1. **ETA ingestion (B1/B3, ADR-016):** model logistics events on a DCSA-shaped schema (PLN/EST/ACT classifiers; ARRI/DEPA/LOAD/DISC/GTIN/GTOT) keyed by booking / B/L / container / AWB. Vessel-level data is PUBLIC_PROXY context unless a documented shipment↔vessel/voyage link exists.
2. **Stage methods (B3 Q2):** initial baselines are rule-based or assumption-based for Stages 1, 2, 3, 5, 6 and Available-to-Use; Stage 4 can use schedule + empirical delay. Each estimate records its hierarchical borrowing level.
3. **Prediction persistence (V4):** persist P50/P80/P90 plus required-date probability, seed and configuration; do not persist raw Monte Carlo samples in Neon Free.
4. **Spec extraction schema (B2, A8):** add `value_kind`, source URL, access date and evidence class per extracted requirement; typical-only values are never authoritative limits.
5. **LLM gateway (V7, V8, V10, B6):** single gateway; Responses API only; mandatory `max_output_tokens`; per-request reservation ledger; fail-closed; deterministic features independent of LLM availability (B6 Q3 graceful degradation).
6. **Background processing (V2, V5, B5 Q3):** one Scheduler → Cloud Run Job for periodic refresh; idempotent `recalc_request` rows with debouncing for event-triggered recalculation; no Pub/Sub/Eventarc until needed.
7. **Database connections (V4):** Neon transaction-mode pooling forbids session `SET`, `LISTEN/NOTIFY`, SQL `PREPARE`, session advisory locks — avoid these in backend and LangGraph checkpointer configuration, or use a direct connection where required.
8. **Collector repository (A1, B1, ADR-015):** evidence does not justify a separate repository now; decision is the Owner's.

## 10. Owner Decisions Required

Grouped by topic; none is assumed approved.

**Logistics (B1)**
1. Drop AISstream/AIS as an active dependency and keep AIS only as an optional future adapter?
2. `ais-collector`: retain, rename to `logistics-data-collector`, or archive/remove? Is it currently running any collection? (Stage 0 C9)
3. Authorise a one-time download of 1–3 MPB monthly CSVs (free, OGDL v1, attribution) for profiling?
4. Authorise a bounded forward collection pilot of TIPC 24 h feeds (long-running collection is gated)?
5. Can you provide sanitised past shipment documents / milestones (B/L, vessel/voyage, ETD/ATA, customs release, QA release) or a broker/forwarder feed? Do you have a carrier customer relationship?

**Materials (B2)**
6. Accept third-party-hosted (e.g. ENF) supplier documents as PUBLIC_PROXY benchmark sources, labelled, or require manufacturer-domain provenance only?
7. Confirm Aluminum Frame as class C (synthetic-first, disclosed).
8. Approve storage policy: URL + access date + extracted values + minimal excerpts; never commit PDFs.
9. Authorise evaluating a local, zero-cost CJK-capable PDF text extractor? May public "request datasheet" forms be used?

**ETA (B3)**
10. Who provides Stage 1 and IQC/QA assumptions? (Must be labelled "assumption" unless a qualified expert reviews.) Are country-level proxies acceptable as the lowest borrowing level?

**AI / API (V7–V10)**
11. US$5 ceiling: does it include embedding API spend? (Stage 0 C8)
12. Approve provider setup: dedicated project, model allowlist (`gpt-6-luna`, `text-embedding-3-small`), hard limits (org $5 / project $4 / key $4), $5 prepaid with auto-recharge OFF.
13. Approve app-guard caps (global lifetime $4.50; daily / per-user / per-agent values).
14. Confirm Responses API as the only endpoint and a default reasoning effort (proposal: `low`, with `none` A/B tested in V8).
15. Confirm Recall@5 / Recall@10 as the A8 retrieval metrics and the threshold that triggers `text-embedding-3-large`. (Stage 0 C7)
16. Authorise V7 access check and V8 tests (< $0.02), then V9 benchmark (≈ $0.04), in that order, after the V10 guard is implemented and tested offline.

**Infrastructure (V1–V6)**
17. Approve creating a GCP billing account (payment method required) and choose a guardrail: alerts only, Cloud Run spend cap, or disable-billing automation (risk of resource deletion).
18. Cloudflare Pages vs Workers static assets for the frontend; select the frontend framework. (Stage 0 C5)
19. Accept Neon Free hard-stop behaviour and 6 h restore window for the demo?
20. Is Resend Free (100/day) acceptable; is a branded Brevo Free backup acceptable? Do you own a domain for DNS / email? (Stage 0 C13)
21. Authorise infrastructure tests T1–T6 (each ≤ $1 cap)?

**Documentation (Stage 0)**
22. Approve document-sync edits C1, C2, C3 and adding the Event Intelligence source question C11 (Appendix A).
23. Approve adding a minimal `CLAUDE.md` containing `@AGENTS.md` (C17; Claude Code only reads AGENTS.md natively when no CLAUDE.md exists).
24. Confirm FastAPI (C6); define "Supply Chain Control Tower" (C10); repository name with trailing `-` (C15); decision approval dates (C14).

## 11. Recommended Next Actions

1. **Owner review** of §10, especially items 1–2 (B1 direction), 11–13 (spend), 17 (GCP billing).
2. **Stage 2 (offline, no spend) — request approval:** design review of data model / entity relationships, synthetic generator, provenance / versioning, schema and business rules, ETA + Monte Carlo design, graceful degradation, CI gates; and offline implementation + mocked tests of the V10 LLM gateway guard so it exists before any paid call.
3. **Stage 4 (after explicit authorisation only), in the documented order:** V7 → V8 → V10 (provider + app guard verification) → V9 → V1–V6.
4. **Spikes (each Owner-gated):** MPB profiling, shipment association test, LPI 2.0 Taiwan-coverage check, structured assumption elicitation.
5. Re-check exact wording of all numeric values against the linked pages before recording them in `DECISION_LOG.md`.

---

## Appendix A — Stage 0 Document Consistency Findings (2026-12-15)

Repository state at audit: branch `main` tracking `origin/main`, clean, single commit `5111bb7 PROJECT START`; files `AGENTS.md`, `PROJECT_SCOPE.md`, `DECISION_LOG.md`, `OPEN_QUESTIONS.md`; no code, tests, CI, README or CLAUDE.md. A1–A9, B1–B6, ADR-001…016 and V1–V10 are all present. No CONFIRMED decision was found to be contradicted.

| # | Type | Finding | Proposed handling |
|---|---|---|---|
| C1 | Sync gap | `PROJECT_SCOPE.md` does not name the LLM `gpt-6-luna` (B6 Q1, ADR-002) or B6 Q2 "preserve local embedding capability" | Add to Scope (sync only) — Owner approval |
| C2 | Sync gap | B1 collector-repo direction and B2 A–D classification not in Scope | Add references — Owner approval |
| C3 | Label inconsistency | AGENTS.md defines PROVISIONAL and VERIFY separately; DECISION_LOG header merges them | Align header text with AGENTS.md (no decision change) |
| C4 | Label inconsistency | V1–V10 Status column uses decision label `OPEN`; findings use VERIFIED/… vocabulary | Added "Evidence status / Checked on / Report ref" columns; original Status preserved |
| C5 | Missing decision | V3 refers to a "selected frontend framework"; none selected | Owner decision |
| C6 | Unlogged decision | FastAPI (Scope §10.4) has no Decision ID | Owner confirmation |
| C7 | Incomplete definition | A8 Recall@k has no `k` | Proposed k = 5/10 for Owner approval |
| C8 | Ambiguity | US$5 ceiling scope vs embeddings | Owner decision |
| C9 | Unknown external state | Whether `ais-collector` exists / is collecting | Owner input |
| C10 | Undefined system | "Supply Chain Control Tower" (OQ §7 #12) | Owner input |
| C11 | Missing research item | Event Intelligence external sources and licensing have no B/V item | Propose new OQ item (addition only) |
| C12 | Sequencing risk | Paid V7/V8 calls before V10 app guard | Implement and test V10 guard offline in Stage 2 first; order unchanged |
| C13 | Prerequisite | Custom domain / DNS for V3, V6 | Owner input |
| C14 | Missing dates | Decisions lack approval dates (D.4) | Owner to supply; not fabricated |
| C15 | Naming | AGENTS.md states repo name as fixed vs A1 PROVISIONAL; remote ends with `-` | Owner input |
| C16 | Fact to verify | `gpt-6-luna` existence | Resolved by V7: documented (access still unverified) |
| C17 | Instruction files | AGENTS.md vs CLAUDE.md precedence (OQ §7 #13) | Resolved by research: AGENTS.md read only if no CLAUDE.md exists; propose `CLAUDE.md` with `@AGENTS.md` |
