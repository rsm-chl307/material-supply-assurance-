# ADR-029: Bounded Stage 3A logistics observation

- **Date:** 2026-12-17
- **Status:** CONFIRMED (Owner selected option C)
- **Scope:** P5-WP4 offline milestone candidate intake, local synthetic-only collector persistence/freshness, then a bounded Kaohsiung TWPort observation.

## Context

CA-026 completed offline MPB/TWPort adapters, but the Stage 3A checklist still lacked shipment milestone intake, cross-batch revisions and measured source behavior. The Owner was offered three sequential authorization scopes: A, offline candidate intake only; B, A plus synthetic-only local persistence; C, B plus a limited public-source observation. The Owner selected C.

## Decision

1. Implement P5-WP4 manual/CSV candidate validation against trusted backend shipment, line and document indexes. A vessel-to-shipment link requires document evidence. Authoritative business-state writes remain behind backend validation and audit.
2. Use the local PostgreSQL `msa_dev` only with SYNTHETIC data to test collector event revisions, idempotency and freshness. The existing `logistics` schema and `msa_collector_rw` group role may be used; a local collector login may be configured with its secret outside Git.
3. Observe only Kaohsiung TWPort type 5/6/7 for at most 48 hours and 24 attempted requests total, no more than four requests per feed per UTC day. Implement a hard deadline, durable attempt counter, no automatic retry on errors/rate limiting, local git-ignored raw-file storage and a retention-review point before starting. The selected implementation samples at six-hour intervals and retains local raw snapshots for 30 days after the deadline pending a retention decision.

## Consequences and limits

- The bounded observation may support sampled field-shape and change/freshness analysis. It cannot establish every 10-minute update, long-term uptime, cross-port identity, source timezone or shipment-level ETA value.
- Any extension of duration, request count, port, paid provider, public-data database write or cloud deployment requires separate Owner authorization.
- The observation is in progress; success and final counts must be taken from the local manifest and a subsequent validation report. Initial source access is not final technical verification.

## Evidence

- Owner selection of option C in the 2026-12-17 conversation.
- [P5 work packages](../planning/DEVELOPMENT_PLAN.md), [offline adapters](../development/11_OFFLINE_LOGISTICS_PROVIDERS_P5.md), [milestone intake](../development/12_MILESTONE_IMPORT_P5.md), [collector storage](../development/13_LOGISTICS_STORAGE_FRESHNESS_P5.md), [bounded observation](../development/14_TWPORT_BOUNDED_OBSERVATION_P5.md).
