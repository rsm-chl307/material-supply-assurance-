# Extractor 0.14.0: tolerances with two sides and in per cent (CA-164, 2026-12-31)

**"300 -10/+30 mm" is now read as 290 to 330 mm, by the rules, in answers of the AI, in corrections by a person and in the requirement of the buyer. On 98 known documents nothing changed.** US$0. Public since 2026-12-31. Decision: ADR-070.

## 1. A defect found on the way

**The rules read "300 mm ±5%" as ± 5 mm instead of ± 15 mm.** The promise then looks narrower than it is, so a value could be called PASS although part of it is outside the requirement. Repaired here. The public service had it until 2026-12-31 (`76a7601`; repaired in `6100fa59dd51`). Results made there before with a tolerance in per cent should be checked again. None of the 98 known documents is affected; how often it occurs in other documents is unknown.

## 2. What is read

| Written | Read as |
|---|---|
| `300 -10/+30 mm`, `300 -10, +30 mm`, `300 (-10/+30) mm`, `300 mm (+30 / -10)`, `300 mm -10 mm, +30 mm` | 300, minus 10, plus 30 |
| `300 0/-10 mm` | 300, minus 10, plus 0 |
| own column "Tolerance" with `-10, +30` or `±5%` | with the nominal value of its row |
| `300 mm ±5%` | 300 ± 15 mm |
| `80 ±5 %` for an item in per cent | 80 ± 5 %, as before |

Left to a person, on purpose: `300-10+30` (may be a product code), `+10/+30` (both limits above the value), `-10, +30` without a value, `-40/+85 °C`.

For answers of the AI the signs in the document decide which number is the lower side, not the order in the answer. An answer with one side only is shown as text.

## 3. Checks

| Check | Result |
|---|---|
| Stored replies, 98 known documents, 872 items, second design, kill switch on | no row changed (693 handled right, as in [CA-157](SPEC_EXTRACTOR_0_13_0.md)) |
| Fault injection on the same replies, 3,896 rows | identical |
| New tests with the spellings above (SYNTHETIC) | `tests/test_tolerance.py`, 41 pass |

`PUBLIC_PROXY`, labels by AI, all documents known: this shows that nothing broke, **not** how well such tolerances are read in unseen documents. Not one of the 872 results depends on the new spellings. No paid call was made with such a document.

Command: `scripts/score_labelled_ai.py FOLDER --design fields --stored --out data/processed/spec-tol/{h1,h2,fin,v7}`; faults: `scripts/spec_fault_injection_fields.py`.
