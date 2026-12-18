# 20: Offline demo access and trusted-index design (P9-WP2)

## 1. Status and scope

CA-040 implements the offline, process-local admission policy and documents the UI and trusted-index design authorized by the Owner on 2026-12-18. P9-WP2 production binding remains open. The policy is not installed on a public HTTP route.

## 2. What was built

`apps/backend/src/msa_backend/demo_access.py` provides invite digest lookup, default-closed live mode, UTC-day per-invite/global attempt caps and emergency disable. `docs/architecture/DEMO_ACCESS_DESIGN.md` specifies the kill-switch UI and server-owned shipment/document index binding. Tests live in `apps/backend/tests/test_demo_access.py`.

## 3. Methods and design decisions

The local policy uses a lock for atomic process-local counters. It models the admission boundary before the existing `llm-gateway` cost reservation. It does not claim distributed quotas or secure credential storage; production requires a shared transactional ledger, credential KDF/pepper, authenticated operator, abuse controls and gateway binding. The existing `TrustedMilestoneContext` remains server-owned and the HTTP route stays closed until trusted providers are installed.

## 4. How to run and verify

```bash
cd apps/backend
uv run pytest -q tests/test_demo_access.py
uv run pytest -q
uv run ruff check src/msa_backend/demo_access.py tests/test_demo_access.py
uv run ruff format --check src/msa_backend/demo_access.py tests/test_demo_access.py
uv run mypy src tests
```

## 5. Results and evidence

SYNTHETIC fixture tests: 2 focused passed; backend regression 93 passed, 13 optional local-DB skipped, 0 failed. Ruff and mypy passed. No live invite, API call or cloud resource was used.

## 6. Limitations and open items

The kill-switch UI is a design wireframe, not a live control. `DemoAccess` is process-local and cannot protect multi-instance production traffic. No production identity provider or document registry is connected. The gateway maintains its separate cost caps and kill switch.

## 7. Handover notes

Keep replay independent of this admission policy. Never trust a client-supplied verified document index or invite ID. Bind the UI only after a trusted operator route and persistent control audit exist.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-040.
