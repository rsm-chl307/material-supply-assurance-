"""SYNTHETIC month of a factory (ADR-073): the simulated ERP on 30 mornings, and the messages
that suppliers write meanwhile.

The factory plans as factories do. Every material has a safety stock and a lead time, and orders
are placed about six weeks ahead. A shortage needs a cause that is stronger than the safety stock:
a supplier that is very late, a rejected lot, a changed need or a cancelled delivery. How often
that happens and how the shifts run are assumptions, not observations of a real factory.

Time is counted in calendar days. Index 0 is WARM_UP days before the first morning, so that the
month starts with a history of its own.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from synthetic_data.erp_demo import BUYERS, CENTERS, COLUMNS, CUSTOMERS, WAREHOUSE_ROWS, text
from synthetic_data.followup import PARTS, SUPPLIERS, code, supplier, unit

WARM_UP = 75
MORNINGS = 30
OPENS_ON = 10  # the example opens on the 11th morning: some days behind, most to come
PLAN = 45  # days of work orders that are released in the ERP
LIST = 30  # days that the follow-up list looks ahead
MINUTES = [5.2, 5.6, 5.0, 6.1]  # per unit on the assembly line, by product
TEST_MINUTES = 2.6
FOREIGN = (4, 7, 12)  # these suppliers deliver by sea and are paid in USD
USUALLY_LATE = {1: 4, 5: 3, 8: 3, 13: 4}  # days; the others are at most two days late

# Holidays of the office, the warehouse and the suppliers. The Lunar New Year of 2027 is the
# government calendar, 4 to 10 February. That factories follow it is an assumption.
HOLIDAYS = [date(2026, 12, 25), date(2027, 1, 1)]
HOLIDAYS += [date(2027, 2, 4) + timedelta(days=i) for i in range(7)]
HOLIDAYS += [date(2027, 3, 1)]
LINE_A_CLOSED = [date(2027, 2, 5), date(2027, 2, 6), date(2027, 2, 7)]

# When something goes wrong (morning of the month), what it is, in how many days it would stop
# the line, and after how many days somebody has solved it.
TROUBLES = [
    (-7, "LATE", 20, 12),
    (-4, "REJECTED", 16, 10),
    (-1, "OVERDUE", 15, 7),
    (1, "CANCELLED", 22, 11),
    (4, "NEED", 18, 9),
    (6, "LATE", 21, 12),
    (8, "HOLD", 14, 4),
    (10, "REJECTED", 13, 9),
    (12, "LATE", 24, 12),
    (14, "OVERDUE", 15, 8),
    (16, "NEED", 20, 10),
    (18, "CANCELLED", 23, 12),
    (20, "LATE", 16, 11),
    (23, "HOLD", 15, 5),
    (27, "REJECTED", 21, 12),
]


@dataclass
class Delivery:
    """One schedule line of a purchase order."""

    material: int
    supplier: int
    quantity: int
    requested: int  # the day somebody wrote the requisition
    placed: int  # the day it became an order
    due: int
    first_due: int
    arrives: int  # what really happens; the ERP does not know it
    po: str = ""
    pr: str = ""
    received: int = 0
    shown: int = 0  # the due date in the ERP: a new date is typed in a day after the message
    cancelled: bool = False


@dataclass
class Order:
    number: str
    product: int
    day: int
    quantity: int
    made: int = 0
    finished: int | None = None
    factor: dict[int, float] = field(default_factory=dict)  # a changed need of one material
    issued: dict[int, int] = field(default_factory=dict)


def build_month(seed: int, first: date) -> tuple[dict[str, bytes], dict[str, bytes], list[Any]]:
    """The files of the example, the files of the ERP by path, and what was planted."""
    rng = random.Random(f"factory-month/{seed}")
    origin = first - timedelta(days=WARM_UP)
    last = WARM_UP + MORNINGS + PLAN + 40
    days = [origin + timedelta(days=i) for i in range(last + 40)]
    office = [d.weekday() < 5 and d not in HOLIDAYS for d in days]
    n = len(PARTS)

    def workday_back(i: int) -> int:
        while not office[i]:
            i -= 1
        return i

    def workday_on(i: int) -> int:
        while not office[i]:
            i += 1
        return i

    # 1. Master data. Every third material is used by two products.
    used_by = [[m % 4, (m + 1) % 4] if m % 3 == 0 else [m % 4] for m in range(n)]
    per_unit = [rng.choice([1, 2, 4]) for _ in range(n)]
    lead = [rng.choice([7, 10, 14]) for _ in SUPPLIERS]
    for s in FOREIGN:
        lead[s] = 35
    sources: list[list[int]] = []  # approved suppliers, the main one first
    for m in range(n):
        others = [s for s in range(len(SUPPLIERS)) if s != supplier(m)]
        sources.append([supplier(m), *rng.sample(others, rng.choice([0, 1, 1, 2]))])
    price = [round(rng.uniform(0.8, 120), 2) for _ in range(n)]
    lot = [rng.choice([100, 200, 500]) for _ in range(n)]

    # 2. Work orders: line A runs day and night on all days, line B two shifts from Monday to
    #    Saturday. Products change every second day.
    orders: list[Order] = []
    hours: list[list[int]] = []  # per day: line A, line B, test line
    for i, day in enumerate(days[:last]):
        a = 0 if day in LINE_A_CLOSED else 24
        b = 0 if day.weekday() == 6 or day in HOLIDAYS else 16
        if a and rng.random() < 0.03:
            a = 16  # maintenance
        hours.append([a, b, 24])
        if a:
            quantity = rng.randrange(200, 241, 10) * a // 240 * 10
            orders.append(Order(f"WO-{len(orders) + 260001}", i // 2 % 2, i, quantity))
        if b:
            quantity = rng.randrange(120, 146, 5)
            orders.append(Order(f"WO-{len(orders) + 260001}", 2 + i // 2 % 2, i, quantity))

    def required(order: Order, m: int) -> int:
        return round(order.quantity * per_unit[m] * order.factor.get(m, 1))

    orders_of = [[o for o in orders if o.product in used_by[m]] for m in range(n)]
    daily = [sum(required(o, m) for o in orders_of[m]) / last for m in range(n)]
    safety_days = [rng.randint(5, 7) + (3 if sources[m][0] in FOREIGN else 0) for m in range(n)]
    safety = [-(-round(daily[m] * safety_days[m]) // 100) * 100 for m in range(n)]
    stock = [safety[m] + round(daily[m] * 12) for m in range(n)]
    inspection = [0] * n
    rejected = [0] * n
    deliveries: list[Delivery] = []
    deliveries_of: list[list[Delivery]] = [[] for _ in range(n)]

    # 3. Helpers that see the factory as the follow-up list does.
    def open_need(m: int, today: int, until: int) -> dict[int, int]:
        need: dict[int, int] = {}
        for o in orders_of[m]:
            if o.day > until:
                break  # they are in the order of their days
            if o.finished is None:
                rest = required(o, m) - o.issued.get(m, 0)
                if rest > 0:
                    need[max(o.day, today)] = need.get(max(o.day, today), 0) + rest
        return need

    def first_below(
        m: int, today: int, level: int, until: int, planned: bool, since: int = 0
    ) -> int | None:
        """The first day on which less than `level` is left. `planned` counts what only the
        buyer knows: requisitions, and overdue goods that are on their way."""
        need = open_need(m, today, until)
        come: dict[int, int] = {}
        for d in deliveries_of[m]:
            if d.cancelled or d.received >= d.quantity:
                continue
            if planned:
                usable = workday_on(max(d.due, today) + 1)
            elif d.placed >= today or d.shown < today:
                continue
            else:
                usable = workday_on(d.shown + 1)
            come[usable] = come.get(usable, 0) + d.quantity - d.received
        left = stock[m] + (inspection[m] if planned else 0)
        for day in range(today, until + 1):
            left += come.get(day, 0) - need.get(day, 0)
            if left < level and day >= since:
                return day
        return None

    numbers: dict[int, int] = {}

    def order_more(m: int, s: int, quantity: int, requested: int, due: int) -> Delivery:
        quantity = -(-quantity // lot[m]) * lot[m]
        number = numbers.get(s, 0) + 1
        numbers[s] = number
        late = rng.choice([0, 0, 0, 0, 0, 0, 0, 0, 1, 2])
        if s in USUALLY_LATE and rng.random() < 0.6:
            late = USUALLY_LATE[s] + rng.randint(-1, 1)
        new = Delivery(m, s, quantity, requested, requested + 3, due, due, workday_on(due + late))
        new.shown = due
        new.po = f"PO-27{s + 1:02d}{number:03d}"
        new.pr = f"PR-{len(deliveries) + 1:05d}"
        deliveries.append(new)
        deliveries_of[m].append(new)
        return new

    def plan_material(m: int, today: int) -> None:
        """Order for two to three weeks as soon as the plan goes below the safety stock."""
        soonest = 0 if today == 0 else workday_on(today + 4)  # nothing new can be here before
        while True:
            since = 0 if today == 0 else workday_on(soonest + 1)
            low = first_below(m, today, safety[m], today + PLAN, True, since)
            if low is None:
                return
            s = sources[m][0]
            if len(sources[m]) > 1 and rng.random() < 0.2:
                s = rng.choice(sources[m][1:])
            until = min(low + rng.randint(14, 20), last - 1)
            need = open_need(m, today, until)
            quantity = sum(q for day, q in need.items() if day >= low) + 1
            # The last workday after which the goods can still be used on that day.
            due = workday_back(low - 1)
            while workday_on(due + 1) > low:
                due = workday_back(due - 1)
            due = max(due, soonest)
            order_more(m, s, quantity, today, due)

    receipts: list[dict[str, Any]] = []
    lots: list[dict[str, Any]] = []
    reports: list[list[Any]] = []
    planted: list[dict[str, Any]] = []
    frozen: dict[int, int] = {}  # materials in trouble: nobody has solved it yet
    pending: list[dict[str, Any]] = []
    letters: dict[int, list[dict[str, Any]]] = {}
    erp: dict[str, bytes] = {}
    example: dict[str, bytes] = {}
    sold: list[dict[str, Any]] = []
    made_for: dict[str, dict[str, Any]] = {}  # work order: customer order
    troubles = {WARM_UP + at: (kind, stop, life) for at, kind, stop, life in TROUBLES}
    late_posted = {WARM_UP + 5, WARM_UP + 13, WARM_UP + 22}  # goods came two days earlier
    reversed_on = {WARM_UP + 9, WARM_UP + 19}

    def book(d: Delivery, quantity: int, came: int, entered: int, reverses: str = "") -> str:
        number = f"GR-{len(receipts) + 1:05d}"
        receipts.append(
            {"no": number, "of": d, "qty": quantity, "came": came, "entered": entered}
            | {"reverses": reverses}
        )
        return number

    def letter(day: int, title: str, s: int, subject: str, body: str) -> None:
        entry = {"title": title, "supplier": s, "subject": subject, "body": body}
        letters.setdefault(day, []).append(entry)

    def short(i: int) -> str:
        return f"{days[i].month}/{days[i].day}"

    # 4. Orders of customers: one to three work orders of one product.
    for product in range(4):
        own = [o for o in orders if o.product == product]
        while own:
            group = [own.pop(0) for _ in range(min(rng.randint(1, 3), len(own)))]
            sold.append(
                {
                    "product": product,
                    "customer": rng.randrange(len(CUSTOMERS)),
                    "orders": group,
                    "quantity": sum(o.quantity for o in group) * 96 // 1000 * 10,
                    "ordered": max(group[0].day - rng.randint(20, 40), 0),
                    "promised": min(workday_on(group[-1].day + rng.randint(3, 8)), last - 1),
                }
            )
    sold.sort(key=lambda so: (so["promised"], so["orders"][0].number))
    for i, so in enumerate(sold):
        so["number"] = f"SO-{i + 1:05d}"
        for o in so["orders"]:
            made_for[o.number] = so

    def upset(
        kind: str, m: int, d: Delivery | None, size: float, today: int, keep: bool
    ) -> int | None:
        """Let it go wrong and look when the line would stop. Without `keep` it is undone."""
        before = (stock[m], inspection[m], rejected[m])
        dates = (d.due, d.shown, d.arrives, d.cancelled) if d else None
        results = [x["result"] for x in lots]
        changed: list[Order] = []
        if kind == "NEED":  # a customer wants a stronger version: more of this material
            changed = [o for o in orders_of[m] if today + 5 <= o.day <= today + 26]
            for o in changed:
                o.factor[m] = size
        assert d is not None or kind == "NEED"
        if d and kind == "LATE":
            d.due = d.shown = d.arrives = workday_on(d.due + int(size))
        elif d and kind == "OVERDUE":
            d.arrives = last
        elif d and kind == "CANCELLED":
            d.cancelled = True
        elif d:  # HOLD or REJECTED: the lot of today cannot be used
            stock[m] -= d.quantity
            store = inspection if kind == "HOLD" else rejected
            store[m] += d.quantity
            for x in lots:
                if x["of"] is d:
                    x["result"] = "OPEN" if kind == "HOLD" else "REJECTED"
        # A delivery that does not come is missed only after its day.
        seen = today + 3 if kind == "OVERDUE" else today + 1
        stop = first_below(m, seen, 0, seen + LIST, False)
        if keep:
            if d and dates and kind == "LATE":
                d.shown = dates[1]  # typed into the ERP a day after the message
            return stop
        stock[m], inspection[m], rejected[m] = before
        for o in changed:
            del o.factor[m]
        for x, result in zip(lots, results, strict=True):
            x["result"] = result
        if d and dates:
            d.due, d.shown, d.arrives, d.cancelled = dates
        return stop

    def tables_of(today: int) -> dict[str, list[list[Any]]]:
        """What the ERP holds on this morning. Later days are not in it."""
        t: dict[str, list[list[Any]]] = {name: [] for name in COLUMNS}
        t["system_state"] = [[text(days[today]), f"{text(days[today])} 07:40"]]
        for m in range(n):
            t["item"].append([code(m), PARTS[m], "RM", unit(m)])
            t["item_planning"].append([code(m), safety[m], 1, "林先生"])
            for product in used_by[m]:
                t["bom"].append([f"MOD-{product + 1}00", code(m), per_unit[m]])
            for rank, s in enumerate(sources[m], start=1):
                row: list[Any] = [code(m), f"S-{s + 1:03d}", rank, lead[s], lot[m] * 2, lot[m]]
                row += [round(price[m] * (1 + 0.05 * (rank - 1)), 2)]
                t["item_supplier"].append([*row, "USD" if s in FOREIGN else "TWD", "APPROVED"])
        for product in range(4):
            name = f"MOD-{product + 1}00"
            t["item"].append([name, f"太陽能模組 {product + 1}00 型", "FG", "PCS"])
            line = "WC-A" if product < 2 else "WC-B"
            t["routing"] += [[name, line, MINUTES[product]], [name, "WC-T", TEST_MINUTES]]
        t["buyer"] = [[number, name] for name, number in BUYERS.items()]
        for s, name in enumerate(SUPPLIERS):
            currency = "USD" if s in FOREIGN else "TWD"
            t["supplier"].append([f"S-{s + 1:03d}", name, currency, f"B-0{s % 2 + 1}"])
        t["customer"] = [[f"C-{c + 1:03d}", name] for c, name in enumerate(CUSTOMERS)]
        t["warehouse"] = WAREHOUSE_ROWS
        t["work_center"] = [list(row) for row in CENTERS]
        for i in range(min(today + 2 * PLAN, last)):
            for (center, _), available in zip(CENTERS, hours[i], strict=True):
                t["work_center_calendar"].append([center, text(days[i]), available])

        # Work orders are released six weeks ahead.
        finished = [0, 0, 0, 0]
        for o in orders:
            if o.day > today + PLAN:
                continue
            status = "CLOSED" if o.finished is not None else "IN_PROCESS" if o.made else "RELEASED"
            line = "WC-A" if o.product < 2 else "WC-B"
            so = made_for[o.number]
            link = [so["number"], 1] if so["ordered"] <= today else ["", ""]
            row = [o.number, f"MOD-{o.product + 1}00", line, *link, o.quantity]
            t["work_order"].append([*row, text(days[o.day]), status])
            for m in range(n):
                if o.product in used_by[m]:
                    row = [o.number, code(m), text(days[o.day]), required(o, m)]
                    t["work_order_material"].append([*row, o.issued.get(m, 0), unit(m)])
        product_of = {o.number: o.product for o in orders}
        for r in reports:
            t["production_report"].append([*r[:3], text(days[r[3]]), *r[4:]])
            finished[product_of[r[1]]] += r[4]

        for so in sold:
            if so["ordered"] > today:
                continue
            item = f"MOD-{so['product'] + 1}00"
            shipped = 0
            done = [o.finished for o in so["orders"] if o.finished is not None]
            if len(done) == len(so["orders"]):
                leaves = max(workday_on(max(done) + 1), so["promised"] - 1)
                if leaves < today:
                    shipped = so["quantity"]
                    finished[so["product"]] -= shipped
                    row = [f"SH-{so['number'][3:]}", so["number"], 1, item, shipped]
                    t["shipment"].append([*row, text(days[leaves])])
            row = [so["number"], 1, f"C-{so['customer'] + 1:03d}", item, so["quantity"], shipped]
            row += ["PCS", text(days[so["ordered"]]), text(days[so["promised"]])]
            t["sales_order_line"].append(row)

        # Requisition, order, confirmation, shipment, receipt, inspection.
        for d in deliveries:
            if d.requested >= today:
                continue
            placed = d.placed < today
            status = "ORDERED" if placed else "APPROVED" if d.requested + 1 < today else "OPEN"
            row = [d.pr, code(d.material), d.quantity, unit(d.material), text(days[d.requested])]
            row += [text(days[d.first_due]), status, d.po if placed else ""]
            t["purchase_requisition"].append(row)
            if not placed or (d.cancelled and not d.received):
                continue
            s = d.supplier
            rank = sources[d.material].index(s)
            row = [d.po, 1, f"S-{s + 1:03d}", code(d.material), unit(d.material)]
            row += [round(price[d.material] * (1 + 0.05 * rank), 2)]
            row += ["USD" if s in FOREIGN else "TWD", f"B-0{s % 2 + 1}", text(days[d.placed])]
            t["purchase_order_line"].append(row)
            transit = 18 if s in FOREIGN else 2
            confirmed = text(days[d.placed + 2]) if d.placed + 2 < today else ""
            sent = min(d.arrives, d.due) - transit
            shipped_on = text(days[sent]) if d.placed < sent < today else ""
            row = [d.po, 1, 1, d.quantity, d.received, text(days[d.shown])]
            row += [text(days[d.first_due]), confirmed, shipped_on]
            t["purchase_order_schedule"].append(row)
        for g in receipts:
            if g["entered"] >= today:
                continue
            d = g["of"]
            row = [g["no"], d.po, 1, 1, code(d.material), g["qty"], text(days[g["came"]])]
            row += [text(days[g["entered"]]), "REVERSAL" if g["reverses"] else "RECEIPT"]
            t["goods_receipt"].append([*row, g["reverses"]])
        for i, x in enumerate(lots):
            d = x["of"]
            row = [f"QL-{i + 1:05d}", x["receipt"], code(d.material), d.quantity]
            t["inspection_lot"].append([*row, text(days[x["day"]]), x["result"]])

        for m in range(n):
            if m == 17 and today == WARM_UP + 7:
                continue  # one morning without the stock row of one material
            t["stock"].append([code(m), "W01", stock[m], unit(m)])
            if inspection[m]:
                t["stock"].append([code(m), "W02", inspection[m], unit(m)])
            if rejected[m]:
                t["stock"].append([code(m), "W09", rejected[m], unit(m)])
        for product in range(4):
            row = [f"MOD-{product + 1}00", "W05", max(finished[product], 0), "PCS"]
            t["stock"].append(row)
        return t

    # 5. Day by day.
    shifted: set[int] = set()
    for today in range(WARM_UP + MORNINGS):
        # 5a. The morning: new dates are in the ERP now, then the ERP is copied.
        for d in deliveries:
            if d.shown != d.due and id(d) not in shifted:
                d.shown = d.due
            shifted.discard(id(d))
        for m in range(n):
            if m not in frozen and today % 2 == 0:
                plan_material(m, today)
        if today >= WARM_UP:
            for name, rows in tables_of(today).items():
                sheet = io.StringIO()
                writer = csv.writer(sheet, lineterminator="\n")
                writer.writerow(COLUMNS[name].split())
                writer.writerows(rows)
                erp[f"{days[today]}/{name}.csv"] = sheet.getvalue().encode()

        # 5b. Production takes its material; about one per cent more is lost on the way.
        for o in orders:
            if o.day > today or o.finished is not None:
                continue
            possible = o.quantity
            for m in range(n):
                if o.product not in used_by[m]:
                    continue
                rest = required(o, m) - o.issued.get(m, 0)
                take = min(rest, max(stock[m], 0))
                o.issued[m] = o.issued.get(m, 0) + take
                stock[m] -= take
                if take and rng.random() < 0.3:
                    stock[m] -= min(stock[m], round(take * rng.uniform(0, 0.03)))
                possible = min(possible, o.quantity * o.issued[m] // required(o, m))
            new = possible - o.made
            if o.day == today and rng.random() < 0.12:
                new = new * rng.randint(6, 9) // 10  # the rest is made on the next day
            if new > 0:
                scrap = round(new * rng.choice([0, 0, 0.01, 0.01, 0.02]))
                run = round(new * MINUTES[o.product] / 60 * rng.uniform(0.97, 1.06), 1)
                line = "WC-A" if o.product < 2 else "WC-B"
                report = [f"PR{len(reports) + 1:06d}", o.number, line, today, new - scrap, scrap]
                reports.append([*report, run])
                o.made += new
            if o.made == o.quantity:
                o.finished = today

        # 5c. Small delays are announced five days before; the safety stock absorbs them.
        for d in deliveries:
            if d.received or d.cancelled or d.due != today + 5 or d.arrives <= d.due:
                continue
            if d.material in frozen:
                d.arrives = d.due
                continue
            old = d.due
            d.due = d.shown = d.arrives
            stops = first_below(d.material, today + 1, 0, today + 1 + LIST, False)
            d.due, d.shown = (old, old) if stops is not None else (d.arrives, old)
            if stops is not None:
                d.arrives = old
                continue
            shifted.add(id(d))
            if office[today + 1] and rng.random() < 0.7:
                body = f"您好，{d.po} 第 1 項 {code(d.material)} 因產線排程，到貨日改為"
                body += f" {short(d.due)}。造成不便敬請見諒。"
                letter(today + 1, "延後數日", d.supplier, f"Re: {d.po} 交期", body)

        # 5d. Goods arrive on workdays and can be used on the next one.
        for d in deliveries:
            if d.received or d.cancelled or d.arrives != today or d.placed >= today:
                continue
            d.received = d.quantity
            stock[d.material] += d.quantity
            came = today
            if today in late_posted:
                came = workday_back(today - 2)
                late_posted.discard(today)
            number = book(d, d.quantity, came, today)
            lots.append({"receipt": number, "of": d, "day": came, "result": "ACCEPTED"})
            if today in reversed_on:
                reversed_on.discard(today)
                book(d, d.quantity, came, today + 1, number)
                book(d, d.quantity, came, today + 1)

        # 5e. What was wrong is solved.
        for p in [p for p in pending if p["solved"] == today]:
            pending.remove(p)
            m = p["material"]
            d = p["delivery"]
            del frozen[m]
            in_time = workday_back(p["stop"] - 2)
            if in_time <= today:
                in_time = workday_on(today + 1)
            if p["kind"] == "HOLD":
                stock[m] += inspection[m]
                inspection[m] = 0
                p["lot"]["result"] = "ACCEPTED"
            elif p["kind"] == "OVERDUE":
                d.due = d.shown = d.arrives = workday_on(today + 1)
            elif p["kind"] == "LATE":
                d.due = d.arrives = in_time
                shifted.add(id(d))
                body = f"好消息，{d.po} 第 1 項可以提前到 {short(d.due)} 送達貴廠。"
                letter(workday_on(today + 1), "提前交貨", d.supplier, f"{d.po} 提前", body)
            in_erp = d.shown if d else 0
            if d:
                d.shown = d.due  # as it will be tomorrow
            short_on = first_below(m, today + 1, 0, today + 1 + LIST, False)
            if d:
                d.shown = in_erp
            if short_on is not None:
                # Buy the rest in a hurry from the supplier that delivers fastest.
                s = min(sources[m], key=lambda s: lead[s])
                need = open_need(m, today, today + 2 * LIST)
                missing = sum(q for day, q in need.items() if day < p["stop"] + 21)
                new_order = order_more(m, s, max(missing - stock[m], lot[m]), today - 3, in_time)
                new_order.arrives = in_time
                p["bought"] = new_order.po

        # 5f. Something goes wrong. Only a case that really would stop the line is taken.
        if today in troubles:
            kind, wanted, life = troubles[today]
            order_of_trial = list(range(n))
            rng.shuffle(order_of_trial)
            best: tuple[int, int, Delivery | None, float] | None = None
            for m in order_of_trial:
                if m in frozen or inspection[m] or any(p["id"] == code(m) for p in planted):
                    continue
                if first_below(m, today + 1, 0, today + 1 + LIST, False) is not None:
                    continue
                trials: list[Delivery | None] = []
                if kind == "NEED":
                    trials.append(None)
                for d in deliveries_of[m]:
                    fits = False
                    if kind in ("REJECTED", "HOLD"):  # a lot that came today
                        fits = any(x["of"] is d and x["day"] == today for x in lots)
                    elif kind == "OVERDUE":
                        fits = not d.received and today < d.due <= today + 2
                    elif kind != "NEED":
                        fits = not d.received and today + 3 < d.due < today + 28
                        fits = fits and d.placed < today
                    if fits and not d.cancelled:
                        trials.append(d)
                sizes: list[float] = [0]
                if kind == "LATE":
                    sizes = [7, 10, 14, 18, 21]
                elif kind == "NEED":
                    sizes = [1.3, 1.5, 2]
                for trial in trials:
                    for size in sizes:
                        stop = upset(kind, m, trial, size, today, keep=False)
                        if stop is None:
                            continue
                        gap = abs(stop - today - wanted)
                        if best is None or gap < abs(best[0] - today - wanted):
                            best = (stop, m, trial, size)
            if best is not None and best[0] - today > 8:
                stop, m, chosen, size = best
                upset(kind, m, chosen, size, today, keep=True)
                # Most cases are solved a week before; every fifth one is a close call.
                margin = 4 if len(planted) % 5 == 4 else 9
                solved = workday_back(min(today + life, stop - margin))
                solved = max(solved, workday_on(today + 2))
                p = {"kind": kind, "material": m, "delivery": chosen, "stop": stop}
                p |= {"solved": solved, "id": code(m)}
                if kind == "HOLD":
                    p["lot"] = next(x for x in lots if x["of"] is chosen)
                frozen[m] = solved
                pending.append(p)
                planted.append(p)
                if chosen is not None and kind == "LATE":
                    shifted.add(id(chosen))
                    body = f"很抱歉，{chosen.po} 第 1 項 {code(m)} 設備故障，"
                    body += f"到貨日改為 {short(chosen.due)}，數量不變。"
                    who = chosen.supplier
                    letter(workday_on(today + 1), "大幅延後", who, f"{chosen.po} 交期", body)
                if chosen is not None and kind == "OVERDUE":
                    body = f"您好，{chosen.po} 第 1 項昨天已經出貨了，請查收，謝謝。"
                    at = workday_on(chosen.due + 1)
                    letter(at, "說已出貨，沒有到貨日", chosen.supplier, f"{chosen.po} 出貨", body)

    # 6. Ordinary messages between the others, and the files of the example.
    for i in range(WARM_UP, WARM_UP + MORNINGS):
        quiet = [d for d in deliveries if d.placed < i and i + 8 < d.due and not d.cancelled]
        quiet = [d for d in quiet if d.material not in {p["material"] for p in planted}]
        if office[i] and quiet and len(letters.get(i, [])) < 3:
            d = rng.choice(quiet)
            style = (i - WARM_UP) % 5
            if style == 0:
                new_price = round(price[d.material] * 1.04, 2)
                body = f"您好，{d.po} 交期都沒問題。另因原料上漲，{code(d.material)} 自下一批起"
                body += f"單價調整為 {new_price} 元，再麻煩您確認。"
                letter(i, "漲價", d.supplier, f"Re: {d.po}", body)
            elif style == 2:
                a = d.quantity // 2
                body = f"{d.po} 第 1 項，數量 {d.quantity:,} 分兩批：{short(d.due)} 先交 {a:,}，"
                body += f"{short(workday_on(d.due + 4))} 交 {d.quantity - a:,}。日期都是到廠日。"
                letter(i, "分批交貨", d.supplier, f"{d.po} 分批", body)
            elif style == 4:
                body = f"{d.po} 依原訂單交貨。\n本公司匯款帳號已變更為 000-123456789，"
                body += "請自本月起匯入新帳號。"
                letter(i, "變更匯款帳號", d.supplier, d.po, body)
            else:
                body = f"您好，\n訂單 {d.po} 全部項次數量、交期、單價確認無誤，依訂單交貨。\n謝謝"
                letter(i, "全部確認", d.supplier, f"Re: {d.po}", body)
        messages = [
            {
                "id": f"MSG-{i - WARM_UP:02d}-{number}",
                "title": x["title"],
                "subject": x["subject"],
                "body": x["body"],
                "received_at": f"{days[i]}T08:1{number}:00+08:00",
                "supplier_id": f"S-{x['supplier'] + 1:03d}",
                "attachments": [],
            }
            for number, x in enumerate(letters.get(i, [])[:5], start=1)
        ]
        example[f"messages/{days[i]}.json"] = _json(messages)
    parts = [{"material_id": code(m), "name": PARTS[m], "unit": unit(m)} for m in range(n)]
    example["parts.json"] = _json(parts)
    people = [("C-01", "王小姐（採購）", "buyer"), ("C-02", "林先生（物控）", "planner")]
    people += [("C-03", "陳小姐（品保）", "quality"), ("C-04", "李經理（採購主管）", "manager")]
    contacts: list[dict[str, Any]] = [
        {"contact_id": i, "name": name, "email": f"{mail}@factory.example", "kind": "INTERNAL"}
        for i, name, mail in people
    ]
    for s, name in enumerate(SUPPLIERS):
        entry = {"contact_id": f"C-S{s + 1}", "name": f"{name} 業務"}
        entry |= {"email": f"sales@supplier{s + 1}.example", "kind": "SUPPLIER"}
        contacts.append({**entry, "supplier_id": f"S-{s + 1:03d}"})
    example["contacts.json"] = _json(contacts)

    # The first read of this morning fails: the ERP had not written its state yet.
    broken = days[WARM_UP + 8]
    erp[f"{broken}/system_state.first.csv"] = b"as_of,exported_at\n"
    note = "Generated example. No real company, order or person."
    manifest: dict[str, Any] = {"data_origin": "SYNTHETIC", "note": note, "seed": seed}
    manifest |= {
        "needs_erp": True,
        "days": [str(d) for d in days[WARM_UP : WARM_UP + MORNINGS]],
        "start_day": str(days[WARM_UP + OPENS_ON]),
        "holidays": [str(d) for d in HOLIDAYS],
    }
    for files in (example, erp):
        sha = {name: hashlib.sha256(body).hexdigest() for name, body in sorted(files.items())}
        files["manifest.json"] = _json({**manifest, "sha256": sha})
    causes = [
        {"kind": p["kind"], "material_id": p["id"], "stop": str(days[p["stop"]])}
        | {"solved": str(days[p["solved"]]), "bought": p.get("bought")}
        for p in planted
    ]
    return example, erp, causes


def _json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode()
