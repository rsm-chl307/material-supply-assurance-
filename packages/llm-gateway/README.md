# llm-gateway (`msa-llm-gateway`)

The **single choke point** for every paid LLM or embedding call (V10 application-level spend guard; P1-WP5 of `docs/planning/DEVELOPMENT_PLAN.md`).

> **Status (2026-12-23):** the adapter for the OpenAI Responses API exists (`providers/openai_responses.py`, plain HTTPS, no SDK) and is tested against a local server. Real runs: CA-080, CA-083, CA-090, CA-091, CA-093. Every paid run needs Owner approval; the kill switch stays on otherwise.
>
> API facts read on 2026-12-23 from developers.openai.com: model page `gpt-6-luna`, pricing, and the guides on structured outputs, reasoning, error codes and data controls. API data is not used for training by default; abuse-monitoring logs are kept for up to 30 days, also with `store: false`. To be confirmed by V7/V8: the full request and response shape. Cache writes cost US$0.125 per million tokens (30-minute cache), more than normal input, and are now part of the cost.

## What it enforces (in order, before any provider call)

1. **Kill switch** — manual DB flag, `MSA_LLM_KILL_SWITCH` environment override, or auto-trip on provider billing errors. If the switch cannot be read, it counts as **active** (fail-closed).
2. **Known model** — only models in the versioned price table (`config/price_table.toml`) are allowed.
3. **Request rules** — text models require `max_output_tokens` ≤ the budget cap and model limit; embedding requests must not set it; input above the model limit is rejected; long-context (> 272K input) is rejected unless the budget allows it.
4. **Preflight estimate** — conservative local token estimate × safety factor; output reserved at `max_output_tokens`; × reservation safety multiplier. Cached-input discounts are never assumed in advance.
5. **Atomic reservation** — global lifetime, global daily, per-user daily, per-agent daily and per-request caps are checked and the reservation inserted in one transaction.

After the call: settle the actual cost from response `usage`; on timeout/unknown outcome keep the **full** reservation; on billing errors release, trip the kill switch and never retry; on rate limits release and retry with a new reservation (honouring `Retry-After`). Ledger events are append-only.

## Configuration

| File | Content |
|---|---|
| `config/price_table.toml` | Official list prices (USD / 1M tokens) for `gpt-6-luna` and `text-embedding-3-small`, source URL, check dates 2026-12-15 / 2026-12-23. Re-verify before any paid run. |
| `config/budget.example.toml` | Example caps. **ADR-023 (D5):** LLM and embedding calls share one US$5 ceiling; application global cap US$4.50. Daily / per-user / per-agent / per-request sub-caps are proposals. |

## Limitations

- `gcs_ledger.py` keeps the SQLite ledger as one Cloud Storage object for a service with a single instance (SPEC website, ADR-043). It refuses when the object is missing, unreadable or changed by someone else. A PostgreSQL ledger for several instances is not implemented.
- The token estimator is a conservative heuristic, not the model tokenizer.
- Possible regional-processing price uplift is not in the price table (UNVERIFIED); provider-side hard limits remain the final backstop.
- "Deterministic endpoints keep working when the switch is on" can only be tested once the backend exists (P9); here it is guaranteed structurally (no other package depends on this one).

## Commands (verified 2026-12-15)

```bash
cd packages/llm-gateway
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests
```

The repository-wide rule "only this package may import a provider SDK" is checked by `scripts/check_llm_imports.py`.
