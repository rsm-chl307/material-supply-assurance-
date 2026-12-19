# Realistic specification corpus — research and plan (CA-052)

Status: **research and proposal only**, 2026-12-19. No generator, parser, contract, dependency or decision was changed. Builds on [`FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md`](FIVE_MATERIAL_SPEC_DEPTH_REVIEW.md) (CA-046, field depth) and stage 25 (CA-051, v2 benchmark). This document studies **form**: how real specifications differ in genre, length, layout and phrasing, and what a synthetic corpus must reproduce so that a pipeline can still find the indicators a buyer cares about most.

Owner request (2026-12-19): the current synthetic data is too uniform ("too framework-like"). Real specifications range from two to more than ten pages in very different formats. The goal is to extract the company's key indicators regardless of format, at the depth of the Owner's NY DPS reference document. Use the five project materials first and other materials where those are thin.

## 1. Method and evidence handling

- 2026-12-19: web searches (standard/extended) plus direct download of public PDFs into a temporary, git-ignored scratch directory for **structural analysis only**. Text was extracted locally with `pdfplumber`. Image-only pages were rendered and inspected visually. No document, excerpt beyond short quotes, or limit was committed or copied into a generator.
- Evidence class of every external document: **PUBLIC_PROXY**. Supplier values are claims, not buyer limits. Several documents carry copyright/confidentiality notices (BHEL) or have unclear reuse terms; they are used as structural examples only.
- **The Owner's reference document could not be retrieved.** `documents.dps.ny.gov/public/Common/ViewDoc.aspx?DocRefId=e0c7f493-…` returned the server's application-exception page for three URL variants, and a direct TLS download was cut off. A search for the identifier found nothing. Its structure is therefore **not** reflected here. A local copy would close this gap (§7, Q5).

## 2. Documents analysed

| # | Document (access 2026-12-19) | Genre | Pages | Observed form features |
|---|---|---|---|---|
| D1 | [AGC SunMax Premium factsheet](https://www.agc-yourglass.com/sites/default/files/2022-02/Factsheet_SunmaxPremium-solar-applications_0122_EN.pdf) | Supplier datasheet, glass | 2 | Values per thickness variant; "±0.5 %" tolerance plus separate measurement accuracy "(acc. ± 0.2 %)"; relative metric (TEPV gain); test conditions in a third column (illuminant, AM1.5, 300–1200 nm); asterisked *typical / no warranty* disclaimer; conformity to EN standards stated in prose |
| D2 | [Solar glass "Quality Specification" QS/ARTSG-2019/A0](https://cdn.enfsolar.com/z/pp/2025/12/q5418y6aa897hi/solar-glass-datasheet-1.pdf) | Supplier quality spec, glass | 4 | Chinese/English interleaved line by line inside cells; thickness-dependent tolerances; visual-defect tables by size class with area-scaled allowances ("4*S 个"); tempering tests (1040 g ball, 1000 mm; 40–120 fragments in 50×50 mm); AR coating durability as "transmittance loss < 1 %" after acid, salt-spray, damp-heat and UV tests; values delegated to GB/T 34328, GB 15763.2, JC/T 2170, ISO 9050; subscripts split across lines (`SiO 2`); typos ("Composltion", "Addhension", "Parking" for packing); full-width symbols (`＞`, `～`) |
| D3 | Jolywood encapsulant catalogue (bilingual, [PDF](https://www.jolywood.com/upload/8bfee1c6ecb3f5fd/0291acbfcc52ef0f.pdf)) | Supplier multi-product catalogue, film | 14 | **No text layer**: text converted to curves; OCR is required. One product per spread (EPE01, EPE09, …); product index table Item / Unit / Reference standard / Value citing **T/CPIA 0006-2017**, GB/T 6672, GB/T 29848; conditions inside labels ("UV 120 kWh/m²", "85 °C/85 %RH, 1000 h"); asymmetric tolerance "[+0.10, −0.10]" plus "2 m 内 (Tmax−Tmin) ≤ 0.1"; lamination window per laminator chamber; storage and shelf life only in Chinese footnotes |
| D4 | [Betterial B602M EPE](https://www.betterialgroup.com/products/pv-encapsulation-materials/epe-solar-film/b602m-epe-solar-film/) | Supplier web table, film | 1 (HTML) | Parent/child row labels (Peel strength → POE/Glass, POE/Backsheet); in-house method named where a standard is expected; **internal contradiction**: intro "above 80 N/cm" vs table "≥ 60 N/cm"; "1*10^15" notation |
| D5 | HY Solar TOPCon cell sheets ([10A8N](https://cdn.enfsolar.com/z/pp/2025/8/t1z351gx5kev/n-type-topcon-bifacial-solar-cell-10a8n-182-3x188-16bb.pdf), [G12R](https://www.hysolar.com/downpdf/N_Type_TOPCon_Bifacial_Solar_Cell_G12R_182.2x210_18BB_184F_186F_HY__EN_V.202512.html)) | Supplier datasheet, cell | 1 (A3 landscape) | Efficiency-bin table (24.8–25.7 %, 0.1 % steps) with Pmpp/Vmpp/Impp/Voc/Isc per bin; **extraction interleaves I-V/QE chart axis ticks into the table rows**; rotated drawing dimensions extract reversed (`52.0±00.881` = 188.00±0.25); tolerance "±10 %µm"; **inconsistent tolerance** for the same diagonal ("±0.25 mm" in text, "272±0,5" on the drawing, decimal comma); typos ("Tolerancet", "lrradiance", "Battery Appearance"); STC stated once in brackets; LID clause as prose |
| D6 | [Amphenol Saguaro junction box IDS-115-2](https://amphenol-industrial.com/wp-content/uploads/amphenol/saguaro-junction-box-ids-115.pdf) | Supplier datasheet, JB | 2 | Two-column prose extracts interleaved; part-number ordering code (position → diode, connector, cable length); condition in parentheses "IP68 (1m,1H Mated)"; two voltages for different components (box 1500 V; diode 1000/2000 V); certificate numbers; "Specifications are typical" disclaimer |
| D7 | BHEL purchase specification PS-439-396 Rev 01 + module quality plan and data sheet, in a 69-page RFQ ([PDF](https://www.eoibudapest.gov.in/content/1538568638_3472_Tender%20PV%20Module%20MDSSCPV038%20.pdf)) | Buyer purchase spec + quality plan | 69 (spec ~10 p, QP 17 p) | Technical requirements buried after commercial RFQ pages; per-page header block (Spec No / Rev / Page x of y) and confidentiality footer on every page; pre-qualification table with **bidder fill-in column** ("Yes / No", "____ MW"); BOM values deferred ("as per IEC certificate approved BoM", "as per manufacturer's IEC test report"); quality plan **template placeholders** ("??", "xx.xx.xxxx", "9999*999*99"); drawing pages with no text; EL acceptance annex with counts per module/per cell (≤ 5 micro-cracks per module, ≤ 2 per cell, ≤ 30 mm; dead cell not accepted); deviation sheet; subscripts on separate lines (`P max`) |
| D8 | [VDE SPEC 90038-3 V1.0 (SMQS Part 3)](https://vde.com/resource/blob/2356440/b6b3e3666c6875613ea4f7ab0f0764dd/vde-spec-90038-3-v1-0--en--data.pdf) | Buyer quality-framework spec | 22 | Buyer selects options from **checkbox matrices** (☐ AQL 0,4 / 1,0 / 2,5; ☐ S-4 per batch); ISO 2859-1 sample-size tables; decimal commas; IQC, raw-material sampling ("one PV module per 10 MWp") |
| D9 | [MIL-A-8625F](https://www.ibiblio.org/apollo/Documents/assist.dla.mil/MIL_A_8625F.pdf) + [Amendment 1 (2003)](https://ibiblio.org/apollo/Documents/assist.dla.mil/MIL_A_8625F-AMENDMENT-1.pdf) (public release) | Government material spec (anodic coatings; frame proxy) | 20 + 3 | **Scanned with an OCR text layer** and character errors ("speclfled", "coatlnqs", "111" for III, "116" for IIB); deep numbering (3.3.1.2); purchaser options ("unless otherwise specified in the contract"); type/class matrix; tables of coating weight; **amendment patches by page/line** ("3.7.1.2c: Delete and substitute", "TABLE II: Add … footnote") |
| D10 | [台灣高效能太陽光電模組技術規範 (115年9月)](https://www.rootlaw.com.tw/Attach/L-Doc/A040100081014200-1150909-1000-001.pdf) | Taiwan government technical spec (module) | 30 | Traditional Chinese; requirements tabled by module size and cell count; **effective-date conditions in ROC calendar** ("111年1月1日起"); yearly-reviewed baselines; CNS references |
| D11 | [Snohomish PUD 830887.1 Rev 8](https://esr.snopud.com/Content/Material/PDF/C%20-%20830887.1%20Bare%20Stranded%20Aluminum%20Conductors%20(AAC%20and%20ACSR).pdf), [Clark PUD cable spec 2024](https://www.clarkpublicutilities.com/wp-content/uploads/2025/02/2024-December-1-0-Cable-Spec.pdf) | Utility material standards (aluminium proxy) | 4, 11 | Revision blocks; ASTM delegation; rejection and returned-at-supplier-expense clauses; certified test reports on request |
| D12 | [EPRI Advanced Conductor Specification Guide (2024)](https://restservice.epri.com/publicdownload/000000003002030304/0/Product) | Procurement spec guide with sample certified report | 52 | Receiving-inspection test tables (characteristic → ASTM section); sample certified report with PASS/FAIL rows |

Supporting sources (not analysed page by page): GB/T 30984.1-2015 scope and transmittance band ([listing](https://www.chinesestandard.net/AMP/English.amp.aspx/GBT30984.1-2015)); GB/T 29848-2018 EVA film ([listing](https://codeofchina.com/standard/GBT29848-2018.html)); T/SHLX 005-2024 aluminium profiles for cell frames and its GB/T 5237 / 8013 references ([TTBZ](https://www.ttbz.org.cn/upload/file/20241018/6386486105761493932426305.pdf)); IEC 62790 junction-box editions and the bypass-diode thermal test ([IEC](https://webstore.iec.ch/en/publication/32347)); typical module tenders with BOM clauses ([SBI technical specs](https://sbi.bank.in/webfiles/uploads/files_2223/170120231737-Solar%20Plant%20Tech%20Specs%20Final.pdf), 46 p); special-characteristic designation in automotive quality systems ([DNV IATF comparison](https://www.dnv.com/siteassets/images/pdf-documents/iatf-2009-to-2016-comparison-matrix.pdf)); document degradation tooling [Augraphy](https://github.com/sparkfish/augraphy) (MIT, ICDAR 2023); long-document benchmark [MMLongBench-Doc](https://arxiv.org/abs/2407.01523) (avg. 47.5 pages; best model F1 ≈ 43 %).

Not found publicly: full texts of GB/T, T/CPIA, IEC, CNS standards (paywalled; only scopes); a published cell incoming-inspection threshold table (industry reports state EL acceptance is contractual, [Deheng](https://www.dehenglaw.com/CN/newscontent/0008/037828/2.aspx?MID=0902)); an aluminium EN 10204 3.1 certificate with real values.

## 3. What makes real specifications hard: a taxonomy

The CA-048 and CA-051 corpora have one genre, one layout, one table per document, and a clean text layer. Real documents vary on seven axes. Each axis below lists what was observed and where (D-numbers from §2).

| Axis | Observed variants | Effect on extracting the buyer's key indicators |
|---|---|---|
| A. Genre and authority | Supplier datasheet (D1, D5, D6), supplier catalogue (D3), supplier quality spec (D2), buyer purchase spec + quality plan (D7), buyer quality framework (D8), national/industry standard (D10, GB/T, T/CPIA), government material spec + amendment (D9), utility standard (D11), certified report (D12) | The same number has different force: *typical* (D1, D6), *guaranteed limit* (D2), *buyer requirement* (D7), *option to be selected* (D8, D9). Authority and status must be extracted along with the value. |
| B. Length and position | 1 to 69 pages; the key value is on page 1 (D5) or in an annex on page 27 (D7); commercial text precedes technical text | Requires page-level search and section recognition, not one-table parsing |
| C. Layout | Two-column prose (D6); bilingual line interleaving (D2, D3); per-page header/footer (D7); merged and two-level headers (D3, D4); rotated drawing text (D5); charts overlapping tables (D5); drawing-only pages (D7); checkboxes (D8) | Text order breaks; numbers from charts or headers contaminate rows |
| D. Text layer quality | Clean digital (D1, D8); outlines with no text (D3); scanned OCR with confusions (D9); subscripts split (D2, D7) | Needs an OCR route and confusion-tolerant normalisation; a missing text layer must be detected, not read as "no requirement" |
| E. Requirement expression | Per-variant tables (D1, D2); area- or count-scaled visual limits (D2, D7); tolerance vs measurement accuracy (D1); asymmetric tolerances (D3); relative metrics (D1); conditions embedded in labels (D3); post-test deltas (D2); effective dates and size bands (D10); purchaser options (D8, D9) | The value is meaningless without its variant, condition, state and applicability (already the CA-046 conclusion; now confirmed across genres) |
| F. Indirection and change | Values delegated to standards (D2, D9), to certificates or BOMs (D7), to drawings (D7, frame); amendments that delete and substitute clauses (D9); revision blocks (D11); template placeholders and bidder fill-ins (D7) | An extractor must say "delegated to X" or "not stated", never invent a value; the latest amendment wins |
| G. Defects in the document itself | Contradictions (D4 80 vs 60 N/cm; D5 ±0.25 vs ±0,5); typos (D2, D5); decimal comma (D5, D8); full-width characters (D2); ROC dates (D10); notation variants (`1*10^15`, `1.0*10⁻¹⁵` with lost superscript) | A conflict must surface as NEEDS_REVIEW; normalisation must handle locale and notation |

**Where buyers mark what matters.** Real buyer documents rarely flag criticality explicitly. Signals observed: quality-plan class columns and AQL classes (critical/major/minor, D7, D8); "not accepted" defects (D7); pre-qualification "mandatory" notes (D7). Automotive practice designates *special characteristics* with customer symbols (for example the diamond or shield of a legacy OEM) on drawings and control plans. The implication: **what the company cares most about cannot be learned from each document's formatting.** It has to come from a buyer-owned register that the extractor uses as its target list.

## 4. Key indicators per material (critical-to-quality candidates)

These are the indicators the public evidence repeatedly treats as acceptance-relevant. They are a proposal for the buyer's **CTQ register**: a per-material list of indicators the company cares most about, each with the context fields needed to judge it. Values below are illustrative public claims (PUBLIC_PROXY) for setting plausible synthetic ranges, never buyer limits.

| Material | CTQ candidates (with required context) | Public anchors for synthetic ranges |
|---|---|---|
| Solar glass (front/rear, AR or not) | PV transmittance (band, method ISO 9050 / GB/T 30983, thickness, coated or not); AR gain; thickness and tolerance by nominal; length/width/diagonal; bow and local warp; Fe₂O₃ and Sb₂O₃; tempering (fragment count, ball drop); visual defects by size and zone; coating durability (Δtransmittance after DH/UV/salt/acid; abrasion); coating thickness/adhesion | D1 (91.6–91.8 % ± 0.5 by thickness), D2 (≥ 91.6 % uncoated, ≥ 93.6 % AR; ±0.20 mm at 2.5–3.2 mm; bow ≤ 0.2 %; Fe₂O₃ ≤ 120 ppm; ≤ 1 % loss after DH/UV/salt/acid) |
| Encapsulant (POE / EPE; EVA comparison) | Type and layer structure; thickness and tolerance; width; transmittance 380–1100 nm and UV 280–380 nm (UV-cut vs UV-transmitting); crosslinking degree (laminated state); peel to glass and rear (angle, speed, substrate); MD/TD shrinkage; volume resistivity; ΔYI after UV and DH (dose/hours); tensile/elongation; lamination window; shelf life and storage | D3 (≥ 91 %, ≥ 80 % UV band, 80–95 % crosslink, > 60 N/cm, TD ≤ 1.5 / MD ≤ 3.0 %, ≥ 1.0×10¹⁵ Ω·cm, ΔYI ≤ 5 after 120 kWh/m² or 1000 h DH; 3-month shelf life), D4, GB/T 29848 |
| Aluminium frame | Alloy and temper (6063-T5/T6); anodic film class/thickness (AA10/15/20) and sealing; hardness (Webster); profile and wall thickness per drawing revision; cut length/angle; hole and drain positions; corner-key fit or pull; mechanical properties (Rm, Rp0.2, A); chemical composition on a mill certificate (EN 10204 3.1-like); visual classes | D9 (anodic coating types, classes, salt spray, coating weight), T/SHLX 005-2024 (GB/T 5237/8013 references), BHEL anodising ≥ 15 µm (tender search) |
| TOPCon cell | Dimensions, diagonal, thickness; efficiency bin with Pmpp, Vmpp, Impp, Voc, Isc (consistent per bin); temperature coefficients; LID; bifaciality; EL defects (micro-crack counts, dark area %, finger interruption); colour grade; busbar/finger configuration; STC calibration traceability | D5 (bins 24.8–25.7 %; thickness 130 µm ± 10 %; LID ≤ 0.8 % after 5 kWh/m²), D7 EL annex |
| Junction box | Rated voltage/current; diode model, IF(AV), VRRM, Tj; IP rating and test condition (mated, depth, duration); cable cross-section, length, standard; connector type and intermateability; contact resistance; insulation material and flammability; bypass-diode thermal test; certificate number, scope and validity | D6 (1500 V; 20–35 A; IP68 (1 m, 1 h mated); 4 mm²; IEC/UL certificate numbers), IEC 62790 (diode thermal test), D7 (≥ 3 diodes, 1.2 m cable) |

## 5. Assessment of the current corpus against this evidence

| Requirement from real documents | v1 (CA-009) | v2 + COA (CA-048/051) |
|---|---|---|
| Several genres and authorities | No | No (one buyer draft genre) |
| 1–60 pages, CTQs scattered | No (1 page) | No (2 pages) |
| Layout variety (columns, bilingual, header/footer, spanning tables) | No | No |
| Text-layer failure (outlines, scans, OCR noise) | No | No |
| Variant, condition and state embedded in prose or labels | Partly | Partly (separate columns) |
| Indirection, amendments, placeholders, bidder fill-ins | No | No |
| Contradictions and locale noise | No | No |
| Ground truth independent of the evaluator's rules | Yes | Partly (oracle shares precedence order) |

v1 and v2 prove the deterministic rule path. They cannot measure whether the system finds the key indicators in realistic documents. The Owner's assessment is correct.

## 6. Proposed plan: "SPEC corpus v3"

**Design principle.** Separate **what is true** from **how it is written**.

1. **CTQ register (buyer side).** A versioned, per-material list of the indicators the company cares most about, each with criticality and required context (variant, condition, state, method, applicability). This is the extraction target and the anchor for "key indicators regardless of format". It stays SYNTHETIC/draft until QA review.
2. **World model (latent truth).** Seeded suppliers, products and variants with internally consistent values: cell bins satisfy Pmpp ≈ Vmpp·Impp; tolerances depend on nominal thickness; AR glass exceeds uncoated. It also holds document families (datasheet, quality spec, purchase spec, amendment, COA, mill certificate, drawing) with revisions, effective dates and authority. Ground truth is emitted **from the world model**, never from re-applying the evaluator's rules (fixes the CA-051 limitation).
3. **Genre renderers (≥ 9).** Supplier datasheet (1–2 p); supplier multi-product catalogue (6–20 p, one product per spread); supplier quality specification (bilingual, defect tables); buyer purchase specification with quality plan and data sheets (10–40 p, commercial preamble, annexes); buyer IQC standard with AQL and checkbox options; standard-like reference document; drawing sheet (title block, revision, dimensions); amendment or deviation notice; COA, test report and EN 10204 3.1-like mill certificate. Each fact carries page, region and evidence class in the truth file.
4. **Nuisance library, tied to the §3 taxonomy and individually switchable.** Header/footer blocks, two-column flow, page-spanning and merged tables, bilingual interleaving, rotated drawing text, charts near tables, image-only pages, text-as-outlines, scan degradation (for example Augraphy), OCR-confusion injection, typos, decimal comma, full-width characters, ROC dates, notation variants, footnoted conditions, typical vs guaranteed disclaimers, deferred values, placeholders, bidder fill-ins, checkbox selections, amendments overriding clauses, contradictory values. Every document records which nuisances it carries, so results break down **per nuisance** (diagnostic, not new gates).
5. **Scale and difficulty tiers.** Presets such as `small` (5 materials × 9 genres × 3 suppliers ≈ 135 docs) and `standard` (≈ 600 docs, 1–60 pages, 3–4 revisions per family), each with clean, realistic and hard tiers. Seeded and byte-reproducible, with a hashed manifest as before.
6. **Scoring at CTQ level.** Per document and per CTQ: found / not stated / delegated (to which document) / conflicting; value, unit, variant, condition, state; evidence locator (page, region); authority (typical vs limit vs option). Metrics: CTQ recall and precision, value-and-context exact match, correct "not stated", conflict detection, and the existing zero false PASS on missing critical evidence, end to end through the rule engine.
7. **Realism check against real documents (Public Document Benchmark).** Keep a small, local, git-ignored set of the public documents in §2, with a source ledger (URL, access date, terms). Use it to compare the distributions of nuisances and the parser's behaviour on real vs synthetic documents. Reported separately; agent-annotated, **not expert-reviewed**.

**Pipeline consequence (later stage, not this plan).** v3 documents will need a layout-aware, CTQ-targeted extractor: page classification, section and table recovery, an OCR fallback, and context binding. The deterministic rule engine and the attestation and HOLD policy (decision 2A) stay as they are. LLM extraction remains a gated V8 option.

### Phasing and gates

| Phase | Content | Gate |
|---|---|---|
| A | CTQ register draft + source ledger (this document's §4 as data) | Offline; Owner approves framing (Q1) |
| B | World model + digital genre renderers + truth + manifest; v1/v2 remain reproducible | Offline; scope/scale approval (Q2) |
| C | Image realism: image-only pages, scan degradation, OCR text layers | New dependency (e.g. Augraphy, MIT) and an OCR engine (system package or model download) need approval (Q3) |
| D | CTQ-targeted extraction baseline + benchmark report per nuisance | Offline; may reuse C's OCR |
| E | Public Document Benchmark (local real PDFs, ledger, annotations) | Local storage of public documents needs approval (Q4) |

None requires a paid API, cloud resource, new database schema or role.

## 7. Questions for the Owner

1. CTQ register as the definition of "what the company cares most about" (recommended), versus extracting every parameter in every document.
2. Scope and scale for Phase B: number of genres, page range and the `small`/`standard` presets above.
3. Approval to add a degradation library and a local OCR engine for Phase C, with the exact package or model named before installation.
4. Approval to keep downloaded public documents locally (git-ignored) as a Public Document Benchmark with a source ledger.
5. A local copy of the NY DPS reference PDF, since the public link returns a server error.

## 8. Limitations

- Twelve documents analysed; Chinese standards, IEC/CNS texts and real buyer CTQ lists are not public. The taxonomy is evidence-based but not exhaustive.
- Supplier values are marketing or typical claims. No limit here is a buyer approval.
- Analysis files and downloads were temporary and were not committed. Reuse rights for most supplier documents are unverified.
