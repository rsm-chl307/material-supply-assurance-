# 14: Bounded Kaohsiung TWPort observation (Stage 3A; P5-WP3)

## 1. Status and scope

**IN PROGRESS**, started 2026-12-17T03:33:51Z. The Owner selected option C on 2026-12-17: observe only Kaohsiung TWPort type 5/6/7, at most 48 hours and 24 attempted requests. The deadline is 2026-12-19T03:33:51Z. This stage is not complete until the final manifest is reviewed and the validation report is written.

## 2. What was built

- `services/logistics-collector/src/logistics_collector/pilot.py`: official endpoint allowlist, one-shot or resumed local loop, six-hour spacing, per-feed UTC-day and total request caps, 48-hour deadline, 5 MB response cap, no retries, source-error stop, and atomic manifest/raw-file writes.
- `services/logistics-collector/tests/test_pilot.py`: offline cap/deadline, early call, source error, malformed/oversized response, interrupted attempt and per-feed-day cap tests.
- Local raw files, `manifest.json`, `pilot.pid` and `pilot.log` are in git-ignored `data/public/twport_pilot/`. No public payload entered `msa_dev`.

## 3. Methods and design decisions

- The official dataset pages identify the three direct KHH XML URLs. A request is reserved and written to the manifest **before** network access, so an interrupted attempt still counts. An interrupted request or any source/parse/rate-limit error stops the pilot without an automatic retry.
- A successful response is limited to 5 MB, parsed with the existing Big5 XML parser and saved with its SHA-256 hash. Source event times remain raw text; the source timezone is not asserted.
- The local loop sleeps between rounds and reads the same durable manifest after a restart. The manifest caps attempts and records the deadline. The local workspace is retained for review until 30 days after the deadline; no automatic deletion is performed.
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
- These are **REAL_OBSERVED vessel-level** public snapshots. The six pilot unit tests use invented fixture XML. Initial source success does not establish long-term reliability or shipment ETA accuracy.
- Full offline regression: **860 passed, 11 optional DB skips, 0 failed** across ten components. The local observation remains in progress.

## 6. Limitations and open items

- The 48-hour period has not elapsed. Future requests depend on this local machine/process staying alive. A stopped process is not silently restarted; inspect `manifest.json` and report the exact result.
- Only KHH is sampled. Cross-port identity, official timezone basis, source uptime over longer periods, shipment links and real-world ETA predictive value remain VERIFY.
- The manifest and raw files are git-ignored; a future handover must access the same local workspace to verify them.

## 7. Handover notes

Check `data/public/twport_pilot/manifest.json` first. The background process PID is in `pilot.pid`; its log is `pilot.log`. If the process is absent before the deadline, inspect `stopped_reason` and reserved attempts before any restart. The absolute cap remains 24 attempted requests and the deadline remains 2026-12-19T03:33:51Z. Do not change or reset the manifest to gain additional requests. At the end, write a reproducible final report, update `CODING_AGENT_LOG.md`, this stage document and `HANDOFF.md`, run affected tests and `scripts/check_all.sh`, then commit/push the verified unit.

## 8. Commits

CA-029: pilot implementation and initial observation commit on `dev/foundation`; resolve with `git log -1 --format=%h -- docs/development/14_TWPORT_BOUNDED_OBSERVATION_P5.md`.
