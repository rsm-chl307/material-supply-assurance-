# Notes on public specification documents that are no longer kept

Written 2026-12-23 (CA-097) before three local PDFs were removed. Own words and facts only: no copied passages, tables or drawings. Evidence class: `PUBLIC_PROXY`. Values show what suppliers typically state; they are not requirements and not validated limits. Source records (URL, hash, access date) stay in `public_spec_document_ledger.json`.

## Why the files were removed

| Document | Source | Terms checked 2026-12-23 |
|---|---|---|
| PDB-GL-001 | AGC Glass Europe, solar float glass factsheet, 01/2022 | Copying needs prior written consent (https://www.agc-yourglass.com/en/legal-notice) |
| PDB-GL-002 | Unnamed glass maker, hosted by ENF | Copying needs prior written consent (https://www.enfsolar.com/terms) |
| PDB-CE-001 | HY Solar cell datasheet, hosted by ENF | Same ENF terms; replaced by the maker's own copy, PDB-CE-003 |

## PDB-GL-001: glass factsheet (2 pages, English)

- **Structure:** page 1 is marketing and a range overview by product name; page 2 has the technical data in blocks: mechanical, thermal, chemical, optical, then a list of standards.
- **How values are written:** the state or condition is in a third column (annealed, heat strengthened, toughened; illuminant; wavelength band). Transmittance is given per thickness, as a value with a plus/minus and a separate measuring accuracy.
- **What makes it hard to read:** one property has three values, one per state (strength about 45, 70 and 120 MPa). It is bending strength, not surface compressive stress. The solar band is 300 to 1200 nm, not 380 to 1100 nm. The coating benefit is a relative gain, not a transmittance. A general note says the data create no warranty, so the values are not guarantees.
- **Items of our register found:** thickness range, solar transmittance (about 91 to 92 % uncoated), antimony-free statement. Not found: iron content as a number, bow, diagonal, fragments, damp-heat loss.

## PDB-GL-002: glass quality specification (4 pages, Chinese and English)

- **Structure:** general data, composition, optical properties, then a long quality table (dimensions, appearance, strength, tempering, coating) with item, standard and test method; storage at the end.
- **How values are written:** Chinese and English in the same cell; full-width symbols; tolerances depend on the thickness class; allowed bubbles and scratches depend on the sheet area (a factor times S); "not detected" for some oxides.
- **What makes it hard to read:** the same transmittance limit appears in two sections; four coating tests share one wording for the allowed loss (below 1 %) and abrasion has another (below 4 %); 40 to 120 fragments is stated only for 3.2 to 4.0 mm; the tolerance table does not cover 2.0 mm, although 2.0 mm is offered.
- **Items found:** iron (at most 120 ppm), antimony (at most 0.2 %), transmittance (at least 91.6 % uncoated, 93.6 % coated), bow (at most 0.2 %), diagonal (3 mm), size tolerance (1 mm), fragments, damp-heat and abrasion loss, visual rules. Not found: surface stress.

## PDB-CE-001: TOPCon cell datasheet (1 page, English)

- **Structure:** drawings of front and back, appearance and dimensions, temperature coefficients, light-induced degradation, two curves, and a table of ten efficiency bins.
- **How values are written:** test conditions in brackets above the table; temperature coefficients as a negative sign before a bracket with plus/minus; degradation inside a sentence.
- **What makes it hard to read:** no single efficiency, only bins (24.8 to 25.7 %) with power, voltage and current for each; axis numbers of the curves sit in the text layer next to the table; the drawing repeats dimensions; the thickness tolerance is written with both a percent sign and a micrometre sign; spelling errors.
- **Items found:** efficiency and power by bin, length, width, thickness, degradation (at most 0.8 %), temperature coefficient of power, busbars. Not found: bifaciality, EL acceptance.

## Using these notes

- To look at a document again, open its URL in the ledger; do not store it without permission.
- The three documents and PDB-CE-003 were studied before the independent test set existed. They may serve as reference or practice, never as unseen test documents.
