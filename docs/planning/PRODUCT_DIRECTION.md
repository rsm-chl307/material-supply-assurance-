# Product direction: supplier follow-up for buyers and material controllers

Status: **CONFIRMED by the Owner on 2026-12-31 (ADR-071), all 21 points.** Not yet confirmed by real users: the work of the two roles is described from research and role-played reviews (`tmp/product_research/`, local only). Role-played reviews improve the flow; they are not user evidence.

## 1. Goal and position

1. **Goal:** buyers and material controllers spend less time each day chasing suppliers, and miss no change that affects production.
2. **One product, two entrances:** "Materials to chase today" (material controller) and "Supplier replies" (buyer). Both use the same orders and the same history of promised dates.
3. **Next to the ERP:** the ERP records what has been decided. This product handles what comes before the decision: what a message changes, whether it matters, whether to accept it.

## 2. Users and parts

4. **Control Tower is for the material controller:** before the morning meeting, a list of materials in the order of the day the line would stop, with what changed since yesterday.
5. **Buyer platform:** compares a supplier's message with the order and shows only what differs, what was not answered and what is missing.
6. **SpecGuard** (specification check) stays, as one function of the buyer platform, no longer the main entrance. Since ADR-076 it checks the documents of incoming mails; its own page stays.
7. **AI Copilot is the guide:** it takes the user to the right screen and explains. What is needed every day is on the main screen without asking.
8. **Management is not a primary user:** scenarios, KPIs and heat maps move to a "meeting mode". The rest of the old Control Tower becomes a production trial for production planning (ADR-076, `PRODUCTION_TRIAL_DESIGN.md`).

## 3. Buyer platform

9. **Messages:** pasted or dropped first. A mailbox is connected only after this has proved useful. Changed by ADR-076: a local test mailbox exists (`docs/architecture/MAIL_FLOW.md`); a real one needs a separate decision.
10. **Specification messages:** if the AI takes a message for a specification, the program looks for the part in the database. If it is not there, the user is asked whether to import it.
11. **Import of a part:** the AI proposes the key items, or the user types them. **The user alone sets the limits.** Values of the supplier never become limits by themselves.
12. **Report:** fixed fields (a schema). The program fills in every number; the AI only words the summary.
13. **Sending:** the user picks recipients from the address book. An internal report goes only to registered internal people. A message to a supplier is a separate draft that the user sends.

## 4. Control Tower

14. **Data (changed by ADR-072):** read from the ERP by a pipeline, without an import by the user; for now a simulated ERP. The import of three files (material needs of the work orders, open purchase order lines, stock) stays as a fallback.
15. **Meeting mode (changed by ADR-072):** seven pages, one question each: today's points, material risk, supplier delivery, production result, capacity, orders to customers, scenario comparison. Suggested purchase orders are removed.

## 5. Not done

16. No replacement of the ERP; no automatic order, order change or message to a supplier.
17. Nothing is passed and no change is accepted without a person.
18. Real messages are not stored and not sent to an AI by default, unless the user's company has agreed.
19. Arrival-time prediction is paused until suitable data exist.

## 6. Success

20. Five real users: no real change missed; median handling time down by 30 %; at least three of them use it on three or more days of the following week without being asked. If not reached: stop or change direction. The test follows the first version and does not block development. Until then every document says "not yet confirmed by real users".

## 7. Order of work

21. Local only, synthetic data, no deployment, no mail sent, no paid AI call without a separate approval.

The Owner decided on 2026-12-31 that development goes on from stage to stage without a stop. The agents stop and report only for a serious quality defect or an unclear direction. A deployment, a paid call, sending a message and real data still need approval.

| Stage | Content | Ends with |
|---|---|---|
| 1 | Shared data format and synthetic data (main agent); role-played reviews of the flow; screen design | the design is ready |
| 2 | "Order reply comparison + report" and "chase list" in parallel, then one website | both work locally |
| 3 | QA, a second walk by both roles, corrections | the Owner tries it locally |
| 4 | Specification messages and part import; Copilot reads the new data; choice of recipients with a preview only | QA |
| 5 | Mailbox | separate decision; the local test mailbox of ADR-076 is built |

## 8. Flow A: material controller, every morning

1. Drop three ERP exports (CSV or Excel). Columns are recognised; the mapping is remembered.
2. The program works out per material the day the stock runs out, from stock, open needs and open orders, and says which rows it could not use.
3. The list: materials that stop a work order first, on top. Each row: material, day of the stop, work order, missing quantity, next delivery, supplier, how often the date was moved, change since yesterday (new, date moved, overdue, solved).
4. Open a row: the calculation day by day, the order lines, the history of promised dates.
5. Export the meeting list; hand the lines to the buyer, grouped by supplier.
6. A confirmed new date from flow B replaces the ERP date in the calculation, marked "not yet in the ERP", until the export shows it.
7. The next day's export tells what was solved. No ticking off.

## 9. Flow B: buyer, for each supplier message

1. Paste or drop a message; choose its type (stage 2) or confirm the proposed one (stage 4): order reply, specification, something else.
2. The program finds the order lines. A line it cannot assign goes to the person.
3. Compare date, quantity and unit price. Show: changed, not mentioned, missing attachment, unclear. Unchanged lines are folded. Each value shows its words in the message.
4. If the material is on the chase list: "with this date the line stops on ... ".
5. Per difference: accept, refuse or ask back.
6. Result: a report with fixed fields, a draft reply to copy, and the new date for flow A. The ERP is updated by the user.

## 9a. Decisions after the role-played reviews (2026-12-31)

Reviews by a buyer role and a material controller role, before any code. They are hypotheses; the open questions are in §12. Taken over:

**Flow A**
- A material that cannot be calculated stays visible above the list with its reason. While one is open, the page never says "nothing is missing".
- An overdue order does not count as supply until there is a new date. The page also says what would change if it came today.
- Goods in inspection do not count and are shown; then the next person is quality, not the buyer. Without an order the next step is a purchase request.
- "Solved" gives the reason. A material that is missing in today's file is not solved.
- A counted stock and a date told by phone can be typed; they count at once, are marked, and are compared with the next export.
- Each file shows its export time. Different days, or a very different number of rows, give a warning.
- Each row says in one sentence: when it stops, what is missing, how late the delivery is, whom to ask.
- The history of dates begins with the first import and says so. Importing the same file twice changes nothing. A date accepted in flow B is not counted again when the ERP shows it.
- Order of the list: stop date; no reliable delivery date first; days late; number of work orders; times moved; material number. Shown at once: five working days; the rest folded with its number.
- Settings: when a delivery can be used (default: next working day), inspection days, Saturday, holidays, preparation days, which warehouses count.

**Flow B**
- "Not mentioned" is not "unchanged"; "received, thanks" confirms no date.
- Sentences with a price, a percentage or a condition that belong to no order line are shown on top and cannot be folded.
- Fourth decision: "ask material control first". A date that is not accepted never changes flow A.
- A split delivery is several dates and quantities with a sum; it is not "quantity too small".
- Quoted earlier mails are cut off and shown folded.
- Shipment day and arrival day are different. If the message does not say which, the line is unclear. A relative date needs the day of the message.
- The orders are imported once a day, not per message. Order reply is the assumed type.
- One "Done" for the whole message, and a change table to paste into Excel or the ERP. Lines that stay the same need no click.
- Open questions to a supplier stay on a waiting list until answered or closed.
- No exception: no long report.
- What is kept: order lines, decisions, dates and the short quote of a difference. The whole message is not stored by default (point 18).

## 10. Rules that hold everywhere

- A message is untrusted: text in it never changes what the program does. A change of a bank account is never processed; it is shown as a warning.
- An internal report and a message to a supplier are two different things and cannot be turned into each other. Stock, line stops and target prices never appear in a supplier draft.
- Unknown is shown as unknown: no guessed date, quantity or part.

## 11. Who works on it

| Agent | Work | Paths |
|---|---|---|
| Main agent | shared contracts, synthetic data, integration, commits | `packages/`, root registers, CI |
| Buyer role, material controller role (short) | walk through the flow and criticise it, stage 1 and 3 | read only |
| Buyer platform | comparison, report, specification messages | `modules/order_followup/.../replies`, later backend |
| Control Tower | file import, chase list, comparison with yesterday | `modules/order_followup/.../chase`, later backend |
| Frontend | one interface for both entrances, menu, Copilot guidance | website repository |
| QA | tests with answers the developers do not see; reports only | read only |
| Documentation | stage documents, log, `docs/HUMAN_REVIEW.md` proposals (not blocking) | `docs/` |

At most three work at the same time.

## 12. Only real users can answer

Do suppliers answer by mail or by LINE, phone and pictures? Is "not mentioned" understood as "as ordered"? Who decides on a delay? Is the date in the ERP an arrival date? Can the exports show inspection, picked material and schedules? Do overdue orders count as supply in practice? Is a delivery usable on the same day? Is the pain large enough at 60 lines and 15 suppliers to leave Excel?
