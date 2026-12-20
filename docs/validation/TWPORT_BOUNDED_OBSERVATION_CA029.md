# CA-029 bounded Kaohsiung TWPort observation

Status: **PASS WITH LIMITATIONS**. Final offline audit on 2026-12-19. The saved XML is **REAL_OBSERVED at vessel-list level**; its use for shipment prediction is **PUBLIC_PROXY**. No shipment-to-vessel relationship or ETA accuracy was established.

## Scope and method

ADR-029 authorized only Kaohsiung (`KHH`) type 5/6/7 snapshots for at most 48 hours, 24 attempts total and four attempts per feed per UTC day. The pilot began at 2026-12-17T03:33:51.921628Z and its immutable deadline was 2026-12-19T03:33:51.921628Z. It requested a round every six hours without automatic retry. Raw XML and the manifest are local and git-ignored under `data/public/twport_pilot/`; the manifest records official endpoint URLs, byte counts and SHA-256 digests. The source pages and OGDL link are recorded in that manifest and ADR-029. No new network request was made for this audit.

The audit checked all 18 saved files against manifest byte counts and SHA-256, parsed them with `logistics_collector.providers.twport.reader.parse_snapshot`, and compared row counts. All 18 checks passed. Manifest status: **18 OK, 0 ERROR, 0 RESERVED**, six complete three-feed rounds. Per feed per UTC day: three attempts on December 17 and three on December 18, below the four-attempt cap. Total attempts were below 24.

| Feed | Saved row counts in time order | Distinct field names in each snapshot | Inter-sample hours |
|---|---|---:|---|
| 5 | 63, 51, 50, 58, 60, 56 | 22 | 7.81, 12.37, 6.00, 6.00, 6.02 |
| 6 | 80, 85, 87, 87, 93, 92 | 22 | 7.81, 12.37, 6.00, 6.00, 6.02 |
| 7 | 36, 32, 34, 38, 36, 37 | 22 | 7.81, 12.37, 6.00, 6.00, 6.02 |

The set of 22 field names stayed stable across the saved samples. Row counts changed, and these snapshots show that the returned lists are not static. The records do not prove the source's advertised update frequency: the sampler itself has gaps, and a changed list does not timestamp the underlying source update. `VISA_NO` is duplicated in types 5 and 6, so it was not treated as a unique vessel or shipment key. In the final saved snapshot, missing `IMO` values were 15/56, 28/92 and 3/37 for types 5, 6 and 7 respectively. Source timestamp timezone semantics remain unverified.

## Cadence and process termination

The second round was due at 2026-12-17T09:33:51Z but occurred at 11:22:10Z after the sleeping process was found late (CA-032). The third round followed 12.37 hours after the second. Later saved rounds were approximately six hours apart. The last completed round was 2026-12-18T17:45:49Z; `next_round_at` was 2026-12-18T23:45:49Z, before the deadline, but that round was not saved. The local log says `DONE` and the PID is now a defunct process. The manifest's `stopped_reason` is null because the normal deadline path does not persist a stop reason. The exact reason the due round was missed is **unverified**; neither the log nor manifest establishes that its request was attempted. The deadline and request caps were not extended or reset.

## Verification and limits

Reproduce the file check locally with `uv run --project services/logistics-collector --no-sync python` and `parse_snapshot`, comparing each attempt's `filename`, `bytes`, `sha256` and `rows` in the manifest. From `services/logistics-collector`, the offline tests passed with `uv run --no-sync pytest -q tests` (96 passed, 2 optional local-DB skips). An initial root-directory `pytest` invocation under only the collector environment was invalid because other components use separate environments; it collected nine unrelated dependency errors and was corrected by the component-scoped command. No paid API or cloud resource was used in this final audit. Retention review is due 30 days after the original deadline, as recorded in the manifest; local raw files were preserved for that review.

This 48-hour bounded sample supports only sampled KHH field shape and list-change analysis. It does not validate ten-minute freshness, other ports, long-term availability, reliable vessel identity, cargo association, shipment ETA value or commercial performance. Additional collection requires separate Owner authorization under ADR-029.

## Follow-up (CA-057, 2026-12-20)

The two process gaps found here are fixed in code for any future authorized observation: a normal end now persists `stopped_reason`, `final_status` and `stopped_at`, and a late or never-run round is recorded as `ROUND_MISSED` in `schedule_events`. The CA-029 manifest and raw files were not modified and no request was made. See `docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md` §6.
