# Event Intelligence: offline evidence scoring and matching

P7-WP1 and the Owner-authorized SYNTHETIC-only P7-WP2 matching/evaluation slice under `PROJECT_SCOPE.md` §8. This component accepts synthetic evidence claims and structured synthetic event proposals. It performs no fetching, LLM calls, persistence or ETA writes. Results always remain `POTENTIAL`; confirmation is reserved for a later validated workflow.

`Evidence` requires an evidence reference, an assumed independent `source_id`, an aware observation time, authority and relevance values in `[0, 1]`, and separate event/impact signals (`-1` contradicts, `0` is silent, `1` supports). Inputs are validated, including future timestamps and duplicate references. Source identity and authority are caller assertions; this module does not verify either.

For each dimension, the strongest claim per publisher and direction is retained. Recency decreases linearly to zero at 30 days. Corroboration is 0/0.5/1 for one/two/three or more supporting publishers. The provisional heuristic is `0.30 authority + 0.25 recency + 0.25 corroboration + 0.20 relevance`, multiplied by `(1 - contradiction_ratio)`; the ratio uses the summed authority × recency × relevance strengths of supporting and contradicting claims. Zero-strength support yields zero. These weights and the 30-day horizon are **synthetic test assumptions**, not calibrated probabilities, real-world source policy, or approval thresholds. `rule_version` preserves the calculation version.

`matching.py` compares a structured event proposal with a server-trusted shipment exposure window. Port-wide candidates require matching UN/LOCODE, main-carriage stage and time overlap. Vessel-specific candidates also require the same vessel IMO and a document-backed shipment-vessel link. This is possible exposure only, never proof of delay. `benchmark.py` evaluates a fixed labelled synthetic CSV; it does not run an LLM extractor. The fixture includes deliberately hidden berth/direction effects and a wrong shipment window to expose false positives and a false negative.

Run offline checks:

```bash
cd modules/event_intelligence
uv sync --locked --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest -q
uv run python -m event_intelligence.benchmark tests/fixtures/matching_cases.csv
```

See `docs/development/15_EVENT_EVIDENCE_SCORING_P7.md` and `docs/validation/EVENT_MATCHING_SYNTHETIC.md` for stage status and reproducible evaluation, and the C11 source decision brief for future source onboarding. No real-world accuracy or calibration claim is made.
