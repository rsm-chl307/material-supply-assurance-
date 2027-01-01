# Meeting mode

Decision: ADR-072. Data: `GET /api/followup/meeting?day=` (`meeting_routes.py`), SYNTHETIC only.
What managers want to see is an assumption; no manager has confirmed it yet.

**Form.** One page answers one question: a sentence with the conclusion, then one or two charts or
a short list. Pages are changed like slides (menu, arrows, keyboard). Causes and single documents
appear only after a click on the chart. The date is chosen as in the follow-up tool, also back.

| Page | Question | Time | Data |
|---|---|---|---|
| 今日重點 | What must this meeting talk about? | present | `points` (at most 5, most pressing first), `more_points` |
| 物料風險 | Which material stops production, and when? | future | `material` |
| 供應商交期 | Who delivers late, and is it getting better? | past | `suppliers` |
| 生產達成 | Did we make what was planned? | past | `production` |
| 產能運用 | In which week is there too much work? | future | `capacity` |
| 訂單交付 | Which customers may wait, and why? | future | `customers` |
| 情境比較 | What changes if we act, or if deliveries slip? | future | `scenarios` |

**Definitions**

- Shortages are the list of the follow-up tool itself, not a second calculation. `soon`: within
  seven days. Each item carries the recommended action; `below_safety` lists what lacks nothing but
  falls below its safety stock. `covered_by`: null when no order ends the shortage.
- On time: received not later than the date agreed **first**; a postponed date does not make a
  delivery punctual. Last 6 weeks against the 6 before. `change` is null with fewer than 3
  deliveries in a period. `late_and_open`: late and not received, so not in the share.
- Production weeks start on Monday; the present week counts only up to yesterday (`complete` false).
- Capacity: hours of open work orders against the hours that are left. Overdue work stands in the
  present week, so late in a week its `use` can be several times 1; show hours beside it. Weeks
  after the last planned work order are left out: they are not free, they are not planned.
- Reason of an order, first that applies: `NO_DATE`, `OVERDUE`, `MATERIAL_MISSING`,
  `PLANNED_TOO_LATE` (production ends less than one workday before the promised date).
- Scenarios (`order_followup/chase/scenarios.py`): the shortage calculation with one assumption
  changed. `PRESENT`; `INSPECTION_TODAY` (goods in inspection are released today); `OVERDUE_TODAY`
  (overdue goods come today); `EARLIER` / `LATER` (every dated delivery 3 workdays earlier, as far
  as possible, or later); `ALL_ACTIONS` (the three actions together). `solved`, `later`, `worse`
  compare with the present. Materials that cannot be calculated are in none of them. Nobody has
  said that a supplier can do it, and nothing is stored.
- Points: `STOPS_SOON`, `ORDERS_OVERDUE`, `NO_COVER`, `UNDETERMINED`, `ORDERS_AT_RISK`,
  `CAPACITY_FULL`, `SUPPLIER_WORSE` (share on time down by 30 points or more), `PLAN_MISSED`
  (below 90 % in the last full week). The limits are constants at the top of the module.

Errors: 409 `erp_not_connected`, 503 `erp_unreachable`, 404 `day_unknown`, 404 `nothing_imported`.
