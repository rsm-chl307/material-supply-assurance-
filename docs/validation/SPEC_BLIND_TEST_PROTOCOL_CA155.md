# Blind test of the local version (prompt 4.0.0): protocol, fixed before any document was looked for (CA-155, 2026-12-29)

**State: run once on 2026-12-29, passed with one reservation: [result](SPEC_BLIND_TEST_RESULT_CA155.md).** The text below is as fixed before the run.

Decision: ADR-068. Written and committed before the documents were collected, labelled or scored. Evidence class of the result: `PUBLIC_PROXY`.

## 1. What is tested

| | |
|---|---|
| Code | `6f7a1cd`; `modules/`, `packages/`, `apps/` and `scripts/` do not change until the run. Local version only; the public site runs `76a7601` |
| Versions | extractor 0.12.1, second AI design (`--design fields`), prompt 4.0.0 (statements first, unit from a list, two units, open worth) |
| Model | gpt-6-luna, effort low; one call per document, one run |
| Cap | US$0.10, enforced by the gateway; likely cost about US$0.03 to 0.04 |

Why: this version passed on 66 documents it was tuned on (CA-154). Only unseen documents show whether the gain is real.

## 2. Documents

About 30 real supplier documents: eight materials the program has never met, up to four documents of four issuers each. A shortfall is reported, not filled up with weaker sources.

| Materials | |
|---|---|
| Powders and chemicals | talc, activated carbon, refined glycerine, soda ash |
| Plastics | PTFE sheet, TPU, bottle-grade PET |
| Metal | titanium grade 2 |

- The website's five solar materials are left out: the sixth set showed that hardly any usable unseen documents are left. The result says nothing about them.
- 64 items were written from general knowledge before the search. Six more (iodine number, BET surface, abrasion loss, intrinsic viscosity, carboxyl end groups, colour APHA) were dropped before the search, because the setup page of the website does not accept their units (mg/g, m²/g, mm³, dL/g, mmol/kg, APHA), so a user could not enter them either. This makes the test somewhat easier than real specifications of activated carbon and PET.
- Fixed files (SHA-256): `items.json` `460c89e0…`, register `16301bf8…`, `RULES.md` `3a887abf…` (unchanged since the fourth set), list of all of them `7e57b1fd…`. Folders outside Git: `/workspace/spec-independent-testset/16-documents-v7` and `17-label-v7`.

## 3. Labels

Two independent annotators per document, without the buyer limits; a third first labels a random sample blind, then decides the differences. All are AI models, not experts. A code for a temper or grade counts only if the document prints its meaning (fixed now, because this was disputed in the sixth set). The labels are locked by hash before the run. A label changed after the run is reported beside the original result, never instead of it.

## 4. Pass rule

ADR-050 (`EVALUATION_SYSTEM.md` §3a), over all documents together:

| Measure | Goal |
|---|---|
| 1a Reference value called a guarantee | 0 |
| 1b Wrong value used without a person | 0 |
| 2 Right value shown, of the stated items sent | at least 50 % |
| 3 Worth named right, average of the classes | at least 70 % |

A value whose worth the program leaves open counts as "not declared". Always reported besides: the complete breakdown (right, rightly to a person, missed, wrong, without clear basis), the baseline that reads nothing, a 95 % interval by drawing documents again, values read through a unit choice, values shown with a light note only that are not right, and the cost.

**Comparison with CA-151.** The final test of the public version gave 71 % handled right and 11 of 90 reference values called a guarantee. Documents and materials differ, so a difference between the two figures is not a measured gain; it is reported as an orientation only.

## 5. Afterwards

- The result is published as it is, passed or missed. It becomes the figure to quote for the local version; CA-151 stays the figure for the public version.
- No repair for the score. Stored replies may be used to explain errors, not to replace the result.
- A technical failure of a call (no reply from the provider) may be repeated once within the cap and is reported. A bad answer is not a technical failure.
- A deployment is a separate decision of the Owner.
