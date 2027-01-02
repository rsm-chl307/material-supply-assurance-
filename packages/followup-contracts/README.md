# followup-contracts 0.11.0

Data shared by the chase list, the supplier replies and the website (ADR-071, `docs/planning/PRODUCT_DIRECTION.md`). No business logic.

- `erp.py`: the three imported ERP exports, parts, contacts, history of promised dates
- `chase.py`: the chase list
- `replies.py`: a supplier's message and its comparison with the orders
- `report.py`: the internal report (`followup-report/1`) and the draft to a supplier. They share no parent; the draft has no field for internal data

After a change: raise `SCHEMA_VERSION`, run `uv run python -m followup_contracts.schema_export schemas`, and update every producer and consumer. A separate package, because a new version of `domain-contracts` would require new replay artifacts.
