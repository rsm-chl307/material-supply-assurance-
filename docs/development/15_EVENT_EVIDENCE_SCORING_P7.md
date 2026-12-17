# 15: Offline event evidence scoring and matching (P7-WP1, P7-WP2 synthetic slice)

## 1. Status and scope

**Done for the Owner-authorized SYNTHETIC-only P7-WP1 slice** (2026-12-17). `PROJECT_SCOPE.md` §8 and `docs/planning/DEVELOPMENT_PLAN.md` P7-WP1 are the scope. The full P7 source prerequisite C11 remains **OPEN**. No live event source, paid API, external data collection, shipment matching, recalculation or authoritative ETA write is part of this unit.

CA-036 extends this stage with the separately authorized SYNTHETIC-only P7-WP2 matching/evaluation slice. It adds structured fixture proposals and candidate matching. No live source, LLM extraction call, or authoritative ETA write was added.

## 2. What was built

`modules/event_intelligence` is an independent `uv` component. `Evidence` captures reference, assumed publisher identity, observed time, authority, separate event/impact relevance and separate support/contradiction signals. `assess_event` returns two `EvidenceScore` records, evidence references, a rule version and `RiskEventStatus.POTENTIAL`. It reuses the existing `domain_contracts.risk.RiskEventStatus`; no shared contract changed. The component is included in `scripts/check_all.sh` and CI.

`docs/research/EVENT_SOURCE_C11_DECISION_BRIEF.md` records the source/licensing options and the outstanding Owner decision.

P7-WP2 adds `matching.py` (source-neutral event-to-shipment candidate rules), `evaluation.py` (TP/FP/FN/TN, precision and recall), `benchmark.py` (reproducible fixture runner), and 14 labelled synthetic cases in `tests/fixtures/matching_cases.csv`.

## 3. Methods and design decisions

- **Separate dimensions:** an event can be well evidenced while its shipment impact remains unknown. Event and impact signals/relevance are scored separately.
- **Deterministic heuristic:** authority, recency, independent-source corroboration and relevance are combined with explicit provisional weights; contradictory evidence reduces the result. Same-publisher repeats do not increase corroboration. Inputs are rejected for missing identity, invalid ranges, naïve/future time or duplicate references.
- **No probability claim:** the weights and 30-day decay horizon are synthetic assumptions, not calibrated probabilities or operational freshness policy. Publisher independence and authority are input assertions requiring future source governance.
- **Candidate-only boundary:** all assessments remain `POTENTIAL`, even if the heuristic score is high. Only a later validated workflow may confirm an event or change authoritative ETA.
- **Matching rule:** port, main-carriage stage and time-window overlap create a possible port-wide exposure. A vessel-specific match additionally requires an exact vessel IMO and a document-backed shipment link. A vessel track alone cannot create a shipment association. Every result remains `POTENTIAL`.
- **Evaluation labels:** the fixed 14-case synthetic fixture includes independently assigned impact labels, including berth/direction details absent from rule inputs and an intentionally wrong forecast exposure window. This makes both false positives and a false negative visible. No threshold was tuned on the set.

## 4. How to run and verify

```bash
cd modules/event_intelligence
uv sync --locked --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
MSA_LLM_KILL_SWITCH=1 uv run pytest -q
uv run python -m event_intelligence.benchmark tests/fixtures/matching_cases.csv
cd ../..
scripts/check_all.sh
```

## 5. Results and evidence

Evidence class: **SYNTHETIC / Assumption-based**. Ten unit tests cover separate scores, corroboration, duplicate publisher, contradiction, order independence, stale/zero-strength claims, candidate-only status and invalid input. `scripts/check_all.sh` passed across 11 components: **870 passed, 11 skipped, 0 failed**, with Ruff, formatting, mypy and the LLM import guard passing. The 11 skips are opt-in local DB checks (retrieval 2, backend 7, collector 2) because DB URLs were not loaded. This verifies code behavior only; it does not measure real-world event precision, recall, impact prediction or calibration.

Source metadata and licence evidence checked on 2026-12-17 is linked in the [C11 brief](../research/EVENT_SOURCE_C11_DECISION_BRIEF.md). No P7 dataset was downloaded.

CA-031 later inspected the official Navigation Notices response **in memory** without retaining a dataset. Its [source-fit report](../validation/EVENT_SOURCE_FIT_C11.md) found 1,916 distinct notice codes in 7,612 GeoJSON features and narrowed this source to a supplementary maritime-hazard role. This is PUBLIC_PROXY evidence for the shipment-disruption task, separate from the SYNTHETIC scoring tests. CA-031 changed documentation only; code regression was not rerun for that research unit.

## 6. Limitations and open items

C11 source permissions and operational limits require Owner selection. CWA platform terms could not be fully inspected with the read-only browser and remain VERIFY. Real publisher independence, source authority weights, recency horizon and any threshold require evidence. P7-WP2 real-source extraction/gateway evaluation and P7-WP3 scoped recalculation remain open. Vessel data alone cannot link a shipment to an event.

The official Kaohsiung port-control status page is a more direct candidate for port interruption than Navigation Notices; its reuse terms and history remain VERIFY. See the C11 brief and CA-031 report.

CA-033 read-only source follow-up found a [TIPC website open-data declaration](https://kh.twport.com.tw/ind/Service/Articles?a=2232) (OGDL v1, attribution, stated exceptions) and confirmed that the [port-control page](https://kh-vtc1.twport.com.tw/DelphiWWW/VDMSWWW_MET_v2.0.html) displays current inbound/outbound status by entrance/area, time and reason. The declaration's applicability to the separate `kh-vtc1` subdomain, automated access and historical availability remain VERIFY. No live feed was integrated or saved.

CA-036 P7-WP2 synthetic slice: `16 passed` in the component, 0 failed/skipped. The fixed 14-case benchmark reports TP=5, FP=2, FN=1, TN=6, precision=5/7 (0.7143) and recall=5/6 (0.8333). See [the evaluation report](../validation/EVENT_MATCHING_SYNTHETIC.md) for definitions, baseline, case errors and limitations. Full regression is recorded in CA-036.

## 7. Handover notes

Use `assess_event` only for a candidate constructed from documented evidence. Preserve the source reference and original timestamps. Do not treat `value` as a probability or as authorization to confirm an event. `ShipmentExposure` must come from trusted backend records; its vessel link reference cannot be invented by a caller. Source adapters, LLM extraction and backend state changes need their own gates/work packages and C11 decision. CA-029 continues independently in git-ignored local data; preserve its manifest and cap.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-030 for the scoring commit, CA-031 for Navigation Notices source fit and CA-033 for port-control rights/history research.

CA-036: SYNTHETIC-only matching and labelled evaluation on `dev/foundation` (resolve with `git log -1 -- docs/development/15_EVENT_EVIDENCE_SCORING_P7.md`).
