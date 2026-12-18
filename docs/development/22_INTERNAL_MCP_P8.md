# 22: Internal MCP tool contracts (P8-WP4)

## 1. Status and scope

CA-042 implements an Owner-authorized, in-process `tools/list` and `tools/call` shaped interface. No MCP listener, transport, public route or external client is installed. This is the internal contract slice of P8-WP4.

## 2. What was built

`apps/backend/src/msa_backend/internal_mcp.py` exposes `get_shipment_status`, `get_material_shortage_risk` and `submit_spec_draft`. Input schemas come from Pydantic and are advertised as `inputSchema`; results use MCP text content and `isError`. The controlled write adapter calls the existing backend `submit_spec_draft` service. Tests in `apps/backend/tests/test_internal_mcp.py` use synthetic records and a mock writer.

## 3. Methods and design decisions

The host is constructed by a trusted internal caller with a Principal and server-owned read indexes. Tool arguments cannot select a principal or register their own shipment/document index. The write requires an agent with `SPEC_DRAFT_WRITER`, validates a `DRAFT` contract and calls the backend service; that service enforces the development database's SYNTHETIC-only rule and stores only in `work`. Review, approval and formal verdict are intentionally absent from the tool set. No generic SQL tool exists.

The interface follows the MCP tool discovery/call shapes described in the [official Python SDK tool docs](https://py.sdk.modelcontextprotocol.io/servers/tools/) and [first steps](https://py.sdk.modelcontextprotocol.io/get-started/first-steps/) (accessed 2026-12-18). It is a local contract, not a conformance-tested MCP server; a future SDK transport must preserve these checks.

## 4. How to run and verify

```bash
cd apps/backend
uv run pytest -q tests/test_internal_mcp.py
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
```

## 5. Results and evidence

SYNTHETIC/mock evidence: 2 focused tests passed; backend suite 96 passed, 13 optional local-DB skips, 0 failed. Ruff and mypy passed. The tests prove schema discovery, trusted read lookup, role rejection, invalid tool argument rejection and draft-only delegation; no production network or provider call occurred.

## 6. Limitations and open items

No actual MCP SDK server or client compatibility test has run. The read indexes are injected fixtures, not live business loaders. A real connector must supply trusted identity and indexes and bind the writer to the existing backend service with an authorized local connection. No public exposure is authorized.

## 7. Handover notes

Keep tools limited and explicit. Preserve backend authority checks even when an MCP SDK validates input. Never take a principal or trusted evidence map from tool parameters. Add a transport only after internal identity and permission boundaries are wired and tested.

## 8. Commits

See `CODING_AGENT_LOG.md` CA-042.
