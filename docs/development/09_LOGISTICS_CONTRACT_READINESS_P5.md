# 09: Logistics-event contract readiness (Stage 2; P5-WP1 preparation)

## 1. Status and scope

Readiness review **done**; the final `packages/logistics-contracts` schema remains **BLOCKED** pending separate Owner authorization. Source: `CODING_AGENT_LOG.md` Stage 2 and `docs/planning/DEVELOPMENT_PLAN.md` P5-WP1. No schema or provider code was implemented in this batch.

## 2. What was built

- `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`: prerequisite matrix, source evidence, business-label boundaries, candidate contract scope, alternatives and a bounded Owner decision request.
- `packages/logistics-contracts/README.md`: corrected prerequisites already resolved by ADR-017, ADR-018 and the confirmed Physical Arrival definition; retained the final-schema gate.
- Root progress records and handover: evidence status and next task updated without marking the Stage 2 checklist item complete.

## 3. Methods and design decisions

- Compared the package README against confirmed decisions before proposing a new decision. ADR-018 had already chosen Pydantic v2 plus JSON Schema; `PROJECT_SCOPE.md` §6.1 had already defined Physical Arrival as destination-facility receipt. Neither is reopened.
- Inspected existing git-ignored Big5 TWPort XML snapshots (types 5, 6, 7) and the MPB profile. Counted present fields without copying raw public rows into the repository. The snapshots are vessel-level and lack shipment identifiers and timezone offsets.
- Rechecked official dataset metadata and the OGDL v1 license on 2026-12-16. Kept observed vessel calls distinct from shipment-level events and from the synthetic enterprise transaction chain.
- Proposed a shared event boundary with source-specific port semantics and document-backed shipment linkage. Final field names, enums, validators and code remain for the separately authorized P5-WP1 implementation.

## 4. How to run and verify

```bash
git status --short --branch
scripts/check_all.sh
scripts/secrets_status.sh
sha256sum data/public/logistics_samples/twport_KHH_type5.xml data/public/logistics_samples/twport_KHH_type6.xml data/public/logistics_samples/twport_KHH_type7.xml
git diff --check
```

The decision brief records the sample-profiling method and official source URLs. The samples are git-ignored and available only on the Owner's development machine.

## 5. Results and evidence

- Baseline `scripts/check_all.sh`: 802 passed, 9 skipped (opt-in DB tests), 0 failed, across nine components. No implementation code changed in this review.
- Existing TWPort snapshots: 65 forecast, 74 actual-inbound, 31 actual-outbound vessel rows; 22 fields each. `VISA_NO` is present in all sampled rows; `IMO` is missing in 19, 28 and 2 rows respectively. Details and source SHA-256 values are in the decision brief.
- MPB history: 81 files, 254,882 deduplicated vessel calls, vessel-level REAL_OBSERVED; see `docs/research/logistics/MPB_99641_PROFILE.md`. It has no shipment linkage or Taiwan port-of-call field.
- Official URLs, access date and evidence limits are in `docs/architecture/LOGISTICS_EVENT_CONTRACT_DECISION_BRIEF.md`. This is REAL_OBSERVED / PUBLIC_PROXY source profiling, not evidence of real-world shipment ETA accuracy.

## 6. Limitations and open items

- Only Kaohsiung TWPort snapshots from one retrieval time are available. Other-port consistency, uptime and timestamp timezone basis remain VERIFY.
- Public port data has no B/L, booking, container or cargo fields. Shipment-to-vessel linkage must be document-backed; no real shipment data was supplied.
- The Stage 2 final schema is BLOCKED until the Owner authorizes P5-WP1. Continuous TWPort collection and new database objects remain separate gates.

## 7. Handover notes

Start with the decision brief. If the Owner approves its bounded Option A, implement the contract in `packages/logistics-contracts`, with synthetic and documented fixture shapes, then update each producer/consumer together and rerun affected tests plus `scripts/check_all.sh`. Preserve raw/normalized timestamp distinctions and never infer a shipment link from an IMO or port call alone.

## 8. Commits

CA-023 (this readiness review); final P5-WP1 implementation awaits Owner authorization.
