"""The simulated ERP of the follow-up example (ADR-072, SYNTHETIC only).

One folder per morning with one CSV per ERP table (services/erp-pipeline, migration 0001). Needs,
purchase orders and stock are taken from the example files as they are, with their faults, so that
both ways into the follow-up tool can be compared. The rest is added around them: production,
receipts, orders of customers, capacity and twelve weeks of history.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from synthetic_data.followup import (
    PARTS,
    SUPPLIERS,
    WORKDAYS,
    code,
    supplier,
    unit,
    work_orders,
    workdays,
)

HISTORY = 60  # workdays before the first morning
BUYERS = {"王小姐": "B-01", "張先生": "B-02"}
CUSTOMERS = ["日昇能源", "Helio Projects", "南方電力工程", "Greenfield Solar", "聯華建設"]
WAREHOUSES = {"原料倉": "W01", "待驗倉": "W02", "不良倉": "W09"}
WAREHOUSE_ROWS: list[list[Any]] = [
    ["W01", "原料倉", "AVAILABLE"],
    ["W02", "待驗倉", "INSPECTION"],
    ["W05", "成品倉", "FINISHED"],
    ["W09", "不良倉", "SCRAP"],
]
# Two assembly lines and one test line that every product passes.
CENTERS = [["WC-A", "組裝一線"], ["WC-B", "組裝二線"], ["WC-T", "測試包裝線"]]
MINUTES = [5.2, 5.6, 5.0, 6.1]  # per unit on the assembly line, by product
TEST_MINUTES = 2.6
# Workdays a supplier is usually late, by its number; the others are punctual.
USUALLY_LATE = {1: 4, 5: 3, 8: 2, 13: 5}

COLUMNS = {
    "system_state": "as_of exported_at",
    "item": "item_no item_name item_type uom",
    "buyer": "buyer_code buyer_name",
    "supplier": "supplier_no supplier_name currency buyer_code",
    "customer": "customer_no customer_name",
    "bom": "parent_item component_item qty_per",
    "warehouse": "warehouse_code warehouse_name usage_type",
    "stock": "item_no warehouse_code qty uom",
    "work_center": "work_center work_center_name",
    "work_center_calendar": "work_center work_date available_hours",
    "routing": "item_no work_center minutes_per_unit",
    "sales_order_line": "so_no line_no customer_no item_no order_qty shipped_qty uom order_date"
    " promised_date",
    "shipment": "ship_no so_no line_no item_no qty ship_date",
    "work_order": "wo_no item_no work_center so_no so_line_no plan_qty plan_date status",
    "work_order_material": "wo_no item_no need_date required_qty issued_qty uom",
    "production_report": "report_no wo_no work_center report_date good_qty scrap_qty run_hours",
    "purchase_order_line": "po_no line_no supplier_no item_no uom unit_price currency buyer_code"
    " order_date",
    "purchase_order_schedule": "po_no line_no schedule_no ordered_qty received_qty due_date"
    " first_due_date confirmed_date shipped_date",
    "goods_receipt": "receipt_no po_no line_no schedule_no item_no qty receipt_date entry_date"
    " movement reverses",
    # Only the realistic month fills these; here the ERP is as if nobody maintained them.
    "item_planning": "item_no safety_stock receiving_days planner",
    "item_supplier": "item_no supplier_no priority lead_days min_qty multiple_qty unit_price"
    " currency status",
    "purchase_requisition": "pr_no item_no qty uom request_date need_date status po_no",
    "inspection_lot": "lot_no receipt_no item_no qty lot_date result",
}


@dataclass
class CustomerOrder:
    product: int
    customer: int
    work_orders: list[str]
    quantity: int
    ordered: int  # index of a workday
    promised: int
    number: str = ""


def text(day: date) -> str:
    return day.strftime("%Y/%m/%d")


def number(value: str) -> int:
    return int(value.replace(",", ""))


def read_morning(folder: Path) -> tuple[list[list[str]], list[list[Any]], list[list[str]]]:
    """The rows of the three example files without their headers."""
    needs = list(csv.reader(io.StringIO((folder / "needs.csv").read_text("utf-8-sig"))))
    sheet = load_workbook(folder / "orders.xlsx").worksheets[0]
    orders = [list(row) for row in sheet.iter_rows(min_row=4, values_only=True)]
    stock = list(csv.reader(io.StringIO((folder / "stock.csv").read_text("cp950"))))
    return needs[1:], orders, stock[1:]


def build_erp(example: Path) -> dict[str, dict[str, list[list[Any]]]]:
    """The tables of each morning."""
    manifest = json.loads((example / "manifest.json").read_text("utf-8"))
    seed = manifest["seed"]
    mornings = [date.fromisoformat(d) for d in manifest["days"]]
    first = mornings[0]
    future = workdays(first, WORKDAYS + 20)
    past: list[date] = []
    day = first
    while len(past) < HISTORY:
        day -= timedelta(days=1)
        if day.weekday() < 5:
            past.insert(0, day)
    calendar = past + future  # the first morning has the index HISTORY
    per_unit, plan = work_orders(random.Random(f"followup/{seed}"))
    rng = random.Random(f"erp-demo/{seed}")

    # 1. Master data: the same every morning.
    master: dict[str, list[list[Any]]] = {name: [] for name in COLUMNS}
    for m, name in enumerate(PARTS):
        master["item"].append([code(m), name, "RM", unit(m)])
        master["bom"].append([f"MOD-{m % 4 + 1}00", code(m), per_unit[m]])
    for p in range(4):
        master["item"].append([f"MOD-{p + 1}00", f"太陽能模組 {p + 1}00 型", "FG", "PCS"])
        line = "WC-A" if p < 2 else "WC-B"
        master["routing"].append([f"MOD-{p + 1}00", line, MINUTES[p]])
        master["routing"].append([f"MOD-{p + 1}00", "WC-T", TEST_MINUTES])
    master["buyer"] = [[number_, name] for name, number_ in BUYERS.items()]
    for s, name in enumerate(SUPPLIERS):
        currency = "USD" if s in (4, 7, 12) else "TWD"
        master["supplier"].append([f"S-{s + 1:03d}", name, currency, f"B-0{s % 2 + 1}"])
    for c, name in enumerate(CUSTOMERS):
        master["customer"].append([f"C-{c + 1:03d}", name])
    master["warehouse"] = WAREHOUSE_ROWS
    master["work_center"] = [list(row) for row in CENTERS]
    for work_day in calendar:
        for center, _ in CENTERS:
            hours = 16
            if rng.random() < 0.04:
                hours = 8  # maintenance
            master["work_center_calendar"].append([center, text(work_day), hours])

    # 2. Work orders of the twelve weeks before, then those of the example.
    orders: list[tuple[str, int, int, int]] = []
    for index in range(HISTORY):
        for product in (index % 4, (index + 2) % 4):
            quantity = rng.randrange(110, 180, 10)  # what the lines can do in a day
            orders.append((f"WO-26{len(orders) + 1:04d}", product, index, quantity))
    orders += [(wo, product, HISTORY + index, quantity) for wo, product, index, quantity in plan]

    # 3. Orders of customers: one to three work orders of one product each.
    customer_orders: list[CustomerOrder] = []
    order_of: dict[str, tuple[str, int]] = {}
    sold_on: dict[str, int] = {}
    for product in range(4):
        own = [x for x in orders if x[1] == product]
        while own:
            group = [own.pop(0) for _ in range(min(rng.randint(1, 3), len(own)))]
            last = max(x[2] for x in group)
            so = CustomerOrder(
                product=product,
                customer=rng.randrange(len(CUSTOMERS)),
                work_orders=[x[0] for x in group],
                quantity=sum(x[3] for x in group) * 97 // 1000 * 10,  # room for scrap
                ordered=max(group[0][2] - rng.randint(10, 20), 0),
                promised=min(last + rng.randint(1, 4), len(calendar) - 1),
            )
            customer_orders.append(so)
    customer_orders.sort(key=lambda so: (so.promised, so.work_orders[0]))
    for i, so in enumerate(customer_orders):
        so.number = f"SO-{i + 1:05d}"
        sold_on[so.number] = so.ordered
        for wo in so.work_orders:
            order_of[wo] = (so.number, 1)

    # 4. What was made. The past: most work orders on their day, some up to four days late.
    reports: list[dict[str, Any]] = []
    made: dict[str, int] = {}  # units of a work order, also the scrapped ones
    completed: dict[str, int] = {}

    def report(wo: str, product: int, quantity: int, index: int) -> None:
        scrap = min(quantity, round(quantity * rng.choice([0, 0, 0.01, 0.01, 0.02])))
        hours = round(quantity * MINUTES[product] / 60 * rng.uniform(0.97, 1.12), 1)
        reports.append(
            {
                "row": [f"PR-{len(reports) + 1:05d}", wo, "WC-A" if product < 2 else "WC-B"],
                "index": index,
                "values": [quantity - scrap, scrap, hours],
            }
        )

    for wo, product, index, quantity in orders:
        if index >= HISTORY:
            continue
        part = quantity
        rest_on = index
        if rng.random() < 0.15:
            rest_on = min(index + rng.randint(1, 4), HISTORY - 1)
        if rest_on > index:
            part = quantity * rng.randint(4, 8) // 10
            report(wo, product, quantity - part, rest_on)
        report(wo, product, part, index)
        made[wo] = quantity
        completed[wo] = rest_on

    # 5. Purchase orders of the past, all received. One supplier gets better, one worse.
    old_lines: list[list[Any]] = []
    old_schedules: list[list[Any]] = []
    receipts: list[tuple[int, list[Any]]] = []
    row: list[Any]
    for s in range(len(SUPPLIERS)):
        materials = [m for m in range(len(PARTS)) if supplier(m) == s]
        for round_no in range(10):
            due = 3 + round_no * 5 + rng.randint(0, 3)
            late = max(0, round(rng.gauss(0, 0.8)))
            if s in USUALLY_LATE:
                late = max(0, USUALLY_LATE[s] + rng.randint(-2, 2))
            if s == 5:
                late = max(0, late + 3 - round_no)
            if s == 8:
                late = max(0, late - 3 + round_no)
            arrived = min(due + late, HISTORY - 1)
            # Half of the late deliveries got a new date in the ERP before they came.
            new_due = arrived if late > 1 and rng.random() < 0.5 else due
            po = f"PO-26{s + 1:02d}{round_no}"
            m = materials[round_no % len(materials)]
            quantity = rng.randrange(1000, 6000, 100)
            row = [po, 1, f"S-{s + 1:03d}", code(m), unit(m), round(rng.uniform(0.8, 120), 2)]
            row += ["USD" if s in (4, 7, 12) else "TWD", f"B-0{s % 2 + 1}"]
            old_lines.append([*row, text(calendar[due] - timedelta(days=28))])
            dates = [text(calendar[new_due]), text(calendar[due])]
            old_schedules.append([po, 1, 1, quantity, quantity, *dates, "", ""])
            receipts.append((arrived, [po, 1, 1, code(m), quantity]))

    # 6. Morning by morning: the example files, and what follows from them.
    result: dict[str, dict[str, list[list[Any]]]] = {}
    seen_lines: dict[tuple[str, int, int], list[Any]] = {}
    received: dict[tuple[str, int, int], int] = {}
    first_due: dict[tuple[str, int, int], str] = {}
    need_date: dict[tuple[str, str], str] = {}
    for t, morning in enumerate(mornings):
        today = HISTORY + t
        needs, open_orders, stock = read_morning(example / "days" / str(morning))
        tables = {name: list(rows) for name, rows in master.items()}
        tables["system_state"] = [[text(morning), f"{text(morning)} 07:40"]]

        # Material of the work orders. A row that is not in the file any more is fully issued.
        issued: dict[tuple[str, str], tuple[int, int]] = {}
        uom_of: dict[tuple[str, str], str] = {}
        for wo, _, item, _, day_text, required, taken, uom in needs:
            need_date[wo, item] = day_text
            issued[wo, item] = (number(required), number(taken))
            uom_of[wo, item] = uom
        for wo, product, index, quantity in orders:
            for m in range(len(PARTS)):
                if m % 4 != product:
                    continue
                key = (wo, code(m))
                full = quantity * per_unit[m]
                required_qty, issued_qty = issued.get(key, (full, full))
                needed_on = need_date.get(key, text(calendar[index]))
                uom = uom_of.get(key, unit(m))
                row = [wo, code(m), needed_on, required_qty, issued_qty, uom]
                tables["work_order_material"].append(row)

        # Yesterday's production: as many units as the scarcest material allowed.
        for wo, product, index, quantity in orders:
            if index < HISTORY or index >= today or made.get(wo, 0) == quantity:
                continue
            possible = quantity
            for m in range(len(PARTS)):
                if m % 4 == product:
                    required_qty, issued_qty = issued.get((wo, code(m)), (1, 1))
                    possible = min(possible, quantity * issued_qty // required_qty)
            new = possible - made.get(wo, 0)
            if new > 0:
                report(wo, product, new, today - 1)
                made[wo] = possible
            if possible == quantity:
                completed[wo] = today - 1
        for r in reports:
            row = [*r["row"], text(calendar[r["index"]]), *r["values"]]
            tables["production_report"].append(row)
        for wo, product, index, quantity in orders:
            done = made.get(wo, 0)
            status = "CLOSED" if done == quantity else "IN_PROCESS" if done else "RELEASED"
            line = "WC-A" if product < 2 else "WC-B"
            # Planned before the customer ordered: the work order names no order yet.
            known = sold_on[order_of[wo][0]] <= today
            row = [wo, f"MOD-{product + 1}00", line, *(order_of[wo] if known else ("", ""))]
            row.append(quantity)
            tables["work_order"].append([*row, text(calendar[index]), status])

        # A customer order leaves in one shipment, when its last work order is complete.
        finished = [0, 0, 0, 0]
        for r in reports:
            product = next(x[1] for x in orders if x[0] == r["row"][1])
            finished[product] += r["values"][0]
        for so in customer_orders:
            if so.ordered > today:
                continue
            item = f"MOD-{so.product + 1}00"
            shipped = 0
            if all(wo in completed for wo in so.work_orders):
                ready = max(completed[wo] for wo in so.work_orders) + 1
                leaves = max(ready, so.promised - 1)
                if leaves < today:
                    shipped = so.quantity
                    finished[so.product] -= shipped
                    sent: list[Any] = [f"SH-{so.number[3:]}", so.number, 1, item, shipped]
                    tables["shipment"].append([*sent, text(calendar[leaves])])
            row = [so.number, 1, f"C-{so.customer + 1:03d}", item, so.quantity, shipped]
            row += ["PCS", text(calendar[so.ordered]), text(calendar[so.promised])]
            tables["sales_order_line"].append(row)

        # Purchase orders: the open ones as in the file, the others as last seen and received.
        tables["purchase_order_line"] = list(old_lines)
        tables["purchase_order_schedule"] = list(old_schedules)
        open_now: set[tuple[str, int, int]] = set()
        for cells in open_orders:
            po, line_no, schedule_no, item, _, supplier_no, _, ordered, got = cells[:9]
            uom, due, price, currency, buyer = cells[9:14]
            key3 = (po, line_no, schedule_no)
            due_text = text(due) if isinstance(due, datetime) else str(due)
            first_due.setdefault(key3, due_text)
            seen_lines[key3] = [supplier_no, item, uom, price, currency, BUYERS[buyer], ordered]
            row = [*key3, ordered, got, due_text, first_due[key3], "", ""]
            tables["purchase_order_schedule"].append(row)  # a doubled row stays doubled
            open_now.add(key3)
            if got > received.get(key3, 0):
                quantity = got - received.get(key3, 0)
                receipts.append((today - 1, [*key3, item, quantity]))
                received[key3] = got
        for key3, seen in seen_lines.items():
            if key3 not in open_now:
                if received.get(key3, 0) < seen[6]:
                    quantity = seen[6] - received.get(key3, 0)
                    receipts.append((today - 1, [*key3, seen[1], quantity]))
                    received[key3] = seen[6]
                row = [*key3, seen[6], seen[6], first_due[key3], first_due[key3], "", ""]
                tables["purchase_order_schedule"].append(row)
        for po, line_no in sorted({(k[0], k[1]) for k in seen_lines}):
            seen = next(v for k, v in seen_lines.items() if k[:2] == (po, line_no))
            ordered_on = text(first - timedelta(days=21))
            tables["purchase_order_line"].append([po, line_no, *seen[:6], ordered_on])
        for i, (index, row) in enumerate(receipts):
            came = text(calendar[index])
            receipt = [f"GR-{i + 1:05d}", *row, came, came, "RECEIPT", ""]
            tables["goods_receipt"].append(receipt)

        for item, _, warehouse, on_hand, uom in stock:
            tables["stock"].append([item, WAREHOUSES[warehouse], int(on_hand), uom])
        for product in range(4):
            row = [f"MOD-{product + 1}00", "W05", max(finished[product], 0), "PCS"]
            tables["stock"].append(row)
        result[str(morning)] = tables
    return result


def write_erp(example: Path, out: Path) -> int:
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    hashes: dict[str, str] = {}
    for morning, tables in build_erp(example).items():
        (out / morning).mkdir(parents=True)
        for name, rows in tables.items():
            body = io.StringIO()
            writer = csv.writer(body, lineterminator="\n")
            writer.writerow(COLUMNS[name].split())
            writer.writerows(rows)
            data = body.getvalue().encode("utf-8")
            (out / morning / f"{name}.csv").write_bytes(data)
            hashes[f"{morning}/{name}.csv"] = hashlib.sha256(data).hexdigest()
    note = "Generated example. No real company, order or person."
    manifest = {"data_origin": "SYNTHETIC", "note": note, "sha256": hashes}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", "utf-8")
    return len(hashes)
