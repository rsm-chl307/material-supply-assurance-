# Demo access, quotas, controls and trusted indexes (P9-WP2)

Status: offline design and process-local admission prototype. Production identity and live service wiring are not authorized. Replay is available without an invite or LLM.

## Identity and quota flow

1. A trusted administrator provisions a random invite code outside Git. Store only its digest and a stable invite ID. A real deployment needs a secret-peppered password KDF or equivalent credential store, expiry, revocation, attempt throttling and an authenticated administrator. The local `DemoAccess` fixture uses SHA-256 only to test policy behavior; it is not a production credential verifier.
2. On each live request, resolve the invite on the server. Never accept an `invite_id` supplied by the client as authority. Reject when the global kill switch is on, the invite is invalid/revoked, its daily allowance is exhausted, or the UTC-day global allowance is exhausted.
3. The admission counter must be transactionally shared across all instances before a production route is enabled. The current process-local fixture cannot guarantee distributed limits. The existing LLM gateway then performs token/cost preflight, per-user/per-agent/global cap reservation and provider kill-switch checks; use the stable invite ID as its `user_id`. A quota admission is not a paid-call authorization.
4. An operator needs a one-click **Disable live mode** control that takes effect server-side before the next admission. The UI shows `Replay available`, `Live disabled/enabled`, today’s per-invite and global remaining allowance, and the last control change. Enabling live mode requires authenticated administrator identity and an explicit confirmation of the current budget and provider authorization. A client-side toggle is never the source of truth.

Offline UI wireframe:

```text
Demo mode: Replay [available]    Live mode: OFF
LLM kill switch: ON              Today: invite 0/2; global 0/20
[Disable live mode]  (enabled only for trusted admin)
[Enable live mode]   (disabled unless a separately authorized live run is configured)
```

UI state is read from a backend status response after every control action. A failed or stale status read displays `UNKNOWN` and blocks enabling. No public admin route is installed in this task.

## Trusted shipment and document indexes

`TrustedMilestoneContext` already defines server-owned `Shipment`, `ShipmentLine` and `verified_evidence: document_reference → shipment_id` indexes. The milestone route is default closed until trusted principal/context providers are installed. The backing source must be an authoritative shipment registry and a separately verified document registry with document hash, issuer, observed time, shipment identity and review status. Client payloads may carry a reference but cannot register or verify it. A vessel event never supplies a shipment association by itself. A production binder must verify shipment-line membership and document-to-shipment ownership before calling `persist_milestones`.

## Offline evidence and remaining work

`apps/backend/tests/test_demo_access.py` tests default-closed behavior, invalid codes, per-invite and UTC-day global limits, day rollover and emergency disable. The fixture performs no paid calls. Before live use: choose a credential store, shared transactional quota ledger, admin authentication, rate limiting, gateway binding, persistent control audit and a status/action UI backed by a trusted route. These need a separate production integration decision; no new schema or role was created here.
