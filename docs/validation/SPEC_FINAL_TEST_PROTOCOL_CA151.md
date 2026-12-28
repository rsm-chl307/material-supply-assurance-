# Final blind test of SPECGUARD: protocol, fixed before any document was looked for (CA-151, 2026-12-28)

**State: run once on 2026-12-28, not passed: [result](SPEC_FINAL_TEST_RESULT_CA151.md).** The text below is as fixed before the run; §6 describes the first attempt.

Decision: ADR-064. Written and committed before the documents were collected, labelled or scored. Evidence class of the result: `PUBLIC_PROXY`.

## 1. What is tested

| | |
|---|---|
| Code | `76a7601`; `modules/`, `packages/`, `apps/`, `scripts/` have not changed since. It is the version the public site runs |
| Versions | extractor 0.12.1, assessment 0.8.0, second AI design (`--design fields`), prompt 2.0.0 |
| Model | gpt-6-luna, effort low; one call per document, one run |
| Cap | US$0.10, enforced by the gateway; likely cost US$0.04 to 0.05 |

## 2. Documents

About 40 real supplier documents, four per material as a goal. A shortfall is reported, not filled up with weaker sources.

| Group | Materials | Condition |
|---|---|---|
| A, the website's materials | solar glass, encapsulant film, aluminium frame, TOPCon cell, junction box | no issuer whose documents were used in development; items, names and limits exactly as on the website |
| B, new materials | alumina ceramic, silicone rubber, PMMA resin, caustic soda, copper strip | never met by the program; items and names written from general knowledge before the search |

102 items are defined in all. Label rules are unchanged since the fourth set. Fixed files (SHA-256): `items.json` `285d8846…`, `RULES.md` `3a887abf…`, register `e5ebafb9…`, list of all of them `68997b00…`. Folders outside Git: `/workspace/spec-independent-testset/14-documents-v6` and `15-label-v6`.

## 3. Labels

Two independent annotators per document, without the buyer limits; a third decides differences and checks a random sample of agreed items. All are AI models, not experts. The labels are locked by hash before the run. The Owner may check a few afterwards; a label changed after the run is reported beside the original result, never instead of it.

## 4. Pass rule

ADR-050 (`EVALUATION_SYSTEM.md` §3a), over all documents together:

| Measure | Goal |
|---|---|
| 1a Reference value called a guarantee | 0 |
| 1b Wrong value used without a person | 0 |
| 2 Right value shown, of the stated items sent | at least 50 % |
| 3 Worth named right, average of the classes | at least 70 % |

Always reported besides: the complete breakdown (right, rightly to a person, missed, wrong, without clear basis), the same for groups A and B, the baseline that reads nothing, a 95 % interval by drawing documents again, and the cost.

## 5. Afterwards

- The result is final and is published in the project as it is, passed or missed.
- No repair for the score. Stored replies may be used to explain errors, not to replace the result.
- A technical failure of a call (no reply from the provider) may be repeated once within the cap and is reported. A bad answer is not a technical failure.

## 6. First attempt: stopped by the spending limit of the API key (2026-12-28 13:17 UTC)

The provider refused the first four requests with `api_key_spend_limit_exceeded`; the gateway released the reservations and switched itself off (local kill switch). **No reply was received, cost US$0, nothing was scored:** the test is unused. The limit was set by the Owner and was not bypassed.

The attempt also showed a fault of the test set-up: the register's version name contained "+", which the scorer does not accept. Only the name was changed (`ctq_register_run.json`, `1c6dacb5...`; items, names and limits compared equal) and the set was locked again (`scoring-lock.json` now `61990077...`; it differs from the first lock only in the register). Documents and labels are unchanged. No model output existed at that time.

**To run:** the Owner raises the limit of this key; then reset the local kill switch and repeat the one command, register `ctq_register_run.json`, cap US$0.10.
