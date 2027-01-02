# Design: production trial (產銷試算)

ADR-076 (1). Replaces the Control Tower for production planning. Status: built locally (CA-188, `docs/development/39_PRODUCTION_TRIAL.md`); independent check open.

**One question:** a customer orders more, wants it earlier, or a line stops: which orders will be late, and why?

## Steps on the page

1. Choose one change: more pieces of an order line, an earlier delivery date, or a line that stands still from one day to another.
2. See which orders become late, against the present plan.
3. See the reason for each: material (which one, from which day) or hours (which line, which week).

The result can be added to the meeting mode as a point. Nothing is written to the ERP.

## Calculation

Data of the same ERP morning as chase list and meeting mode. New read-only views in `mart` are needed: routing, hours per line and day, and work orders with their order line (`core.routing`, `core.work_center_day`, `core.work_order` exist).

1. Start with the plan as it is. Work orders keep their days.
2. Apply the change.
   - **More pieces:** one added work order. Its materials follow the quantities per piece of the work orders of the same product. It is placed in the free hours after the work that is already planned.
   - **Earlier date:** only the promised date changes.
   - **Line stands still:** the hours of those days are 0. Work planned there moves to the next free hours, in the order of the plan. Later work moves only if it has to.
3. Move the material needs with their work orders, then run the **existing** shortage calculation (`order_followup.chase`).
4. Judge each order with the **existing** rule of the meeting page "orders to customers" (`customer_page`).

Steps 3 and 4 reuse the present code. So without a change the trial gives the same orders as the meeting mode; this is the first acceptance test. If it cannot be reached, the trial is dropped (Owner decision).

## Limits to state on the page

No overtime, no second supplier, no change of sequence by the program. It shows the effect; the planner decides.

## Acceptance

- No change: equal to the meeting mode for all 30 mornings.
- Ten cases calculated by hand, by someone other than the developer.
- A stopped line never makes an order earlier; fewer hours never let an order leave sooner. (Corrected in CA-188: the *number* of orders at risk can fall, because production may move behind a delivery.)
- Answer within 2 seconds.

After acceptance the old Control Tower pages leave menu and cover of the local version. The public site stays as it is until the Owner approves a publication.
