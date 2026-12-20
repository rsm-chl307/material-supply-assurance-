# 14: Bounded Kaohsiung TWPort observation (Stage 3A; P5-WP3)

## 1. Status and scope

**PASS WITH LIMITATIONS**, final offline audit 2026-12-19. The Owner selected option C on 2026-12-17: observe only Kaohsiung TWPort type 5/6/7, at most 48 hours and 24 attempted requests. The deadline was 2026-12-19T03:33:51Z. See the final evidence and cadence gaps in `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md`.

## 2. What was built

- `services/logistics-collector/src/logistics_collector/pilot.py`: official endpoint allowlist, one-shot or resumed local loop, six-hour spacing, per-feed UTC-day and total request caps, 48-hour deadline, 5 MB response cap, no retries, source-error stop, and atomic manifest/raw-file writes. CA-032 bounded local sleeps to 60 seconds so the loop rechecks wall-clock deadlines after an environment clock/suspension anomaly.
- `services/logistics-collector/tests/test_pilot.py`: offline cap/deadline, early call, source error, malformed/oversized response, interrupted attempt and per-feed-day cap tests.
- Local raw files, `manifest.json`, `pilot.pid` and `pilot.log` are in git-ignored `data/public/twport_pilot/`. No public payload entered `msa_dev`.

## 3. Methods and design decisions

- The official dataset pages identify the three direct KHH XML URLs. A request is reserved and written to the manifest **before** network access, so an interrupted attempt still counts. An interrupted request or any source/parse/rate-limit error stops the pilot without an automatic retry.
- A successful response is limited to 5 MB, parsed with the existing Big5 XML parser and saved with its SHA-256 hash. Source event times remain raw text; the source timezone is not asserted.
- The local loop sleeps no more than 60 seconds between wall-clock checks and reads the same durable manifest after a restart. The manifest caps attempts and records the deadline. The local workspace is retained for review until 30 days after the deadline; no automatic deletion is performed.
- The official pages advertise a 10-minute refresh, but this pilot samples every six hours. Its result can reveal sampled changes and gaps, not establish every intervening update or a shipment-level ETA label.

## 4. How to run and verify

```bash
cd services/logistics-collector
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
MSA_LLM_KILL_SWITCH=1 uv run pytest -q tests/test_pilot.py
cd ../..
scripts/check_all.sh

# Read local status without fetching:
python3 -m json.tool data/public/twport_pilot/manifest.json
ps -p "$(cat data/public/twport_pilot/pilot.pid)" -o pid=,stat=,etime=,args=
```

After the deadline or an early stop, inspect the manifest and source files, compare hashes, compute per-feed row/field/change counts, and write the final result in `docs/validation/`. Do not infer vessel-to-shipment links.

## 5. Results and evidence

- Official source pages checked 2026-12-17: [forecast type 5](https://data.gov.tw/dataset/8157), [actual type 6/7](https://data.gov.tw/dataset/16826), [OGDL v1](https://data.gov.tw/license/). They list a 10-minute advertised update frequency, free access and source-attribution requirement. Direct links are on those pages.
- Initial local round at 2026-12-17T03:33:51Z: **3 attempts, 3 successful snapshots, 0 errors**. Type 5: 63 rows, 51,115 bytes, SHA-256 `672879c96189d61ecfc8353f6cba5f361716330d27f81cb8707417aa2ae6ebb6`; type 6: 80 rows, 68,722 bytes, `8100cfc8d63fb96491db7b0f233f58c3f934a78bf00e9bac22191efdacb3e317`; type 7: 36 rows, 31,337 bytes, `b47158cbf2cb6e2e05bc66f637f5fb38b977cdf60840a49d5babbc95f893d645`.
- CA-032 interim check at 2026-12-17T11:21Z found the background process alive but asleep after the scheduled 09:33:51Z round, with only 3 attempts in the manifest. The cause of the overlong sleep is unverified. One already-due round was executed at 11:22:10Z under the unchanged manifest caps: type 5/6/7 returned 51/85/32 rows and 41,523/72,809/27,847 bytes; all three were OK. Manifest then held **6/24 attempts, 6 successful, 0 errors**, `rounds_completed=2`, next round 17:22:10Z, original deadline unchanged. The 09:33→11:22 timing gap must be disclosed in the final cadence analysis. The old sleeping process was stopped after the manifest showed no reserved attempt; the bounded-sleep version was started with a new PID in the existing `pilot.pid`. No request count or deadline was reset.
- All six saved raw files were checked against the manifest byte counts and SHA-256 digests after recovery; all matched.
- These are **REAL_OBSERVED vessel-level** public snapshots. The six pilot unit tests use invented fixture XML. Initial source success does not establish long-term reliability or shipment ETA accuracy.
- At CA-029 launch, full offline regression was **860 passed, 11 optional DB skips, 0 failed** across ten components. CA-032's focused pilot check passed **7 tests, 0 skipped/failed**. CA-032 then reran `scripts/check_all.sh`: **871 passed, 11 optional DB skips, 0 failed** across eleven components (collector: 96 passed, 2 skipped). The local observation remains in progress.

## 6. Limitations and open items

- The 48-hour period has elapsed. The manifest contains 18 successful attempts in six rounds, no errors, and a null stop reason. The final scheduled round before the deadline was missed; the local log says `DONE`, but the cause of the missed round is unverified. No request or deadline extension was performed.
- The second sample was late relative to its scheduled time. The 60-second sleep cap limits future wall-clock recheck delay but cannot reconstruct missed updates or guarantee that the host stays awake. Preserve actual request timestamps in the final report.
- Only KHH is sampled. Cross-port identity, official timezone basis, source uptime over longer periods, shipment links and real-world ETA predictive value remain VERIFY.
- **CA-057 collector fixes (2026-12-20, offline, Owner request).** `pilot.py` now (1) persists why a run ended: `stopped_reason` (`deadline reached`, `request cap reached`, `round cap reached`, or the abnormal reasons), plus `final_status` (`DONE` normal / `STOPPED` abnormal) and `stopped_at`; and (2) appends a `ROUND_MISSED` entry to `schedule_events` (`due_at`, `detected_at`, `late_seconds`, `outcome` `RUN_LATE` or `NOT_RUN_BEFORE_DEADLINE`) whenever a round starts more than 15 minutes late or never starts before the deadline. Manifests without `final_status` keep their old meaning (a set `stopped_reason` means STOPPED). The CA-029 manifest was not rewritten; its gaps remain documented only in the validation report. Code analysis: no cap was reached when the last CA-029 round was due, and the only path that ends without running a due round is waking after the deadline, so the process most likely did not run between 23:45Z and the deadline (for example a suspended host). This is an inference, not verified. The fixes make such gaps auditable; they do not keep the host awake.
- The manifest and raw files are git-ignored; a future handover must access the same local workspace to verify them.

## 7. Handover notes

Check `docs/validation/TWPORT_BOUNDED_OBSERVATION_CA029.md` and the local `data/public/twport_pilot/manifest.json` for evidence. Preserve the raw snapshots and manifest until the recorded retention-review date. Any further sampling, different port or production use requires separate authorization. The source's timezone, cross-port consistency and shipment linkage remain open.

## 8. Commits

CA-029: pilot implementation and initial observation commit on `dev/foundation`. CA-032: bounded-sleep recovery and second observation round. CA-047: final offline audit and report. CA-057: stop-reason and missed-round recording (offline); see `CODING_AGENT_LOG.md` for verification and commits.
