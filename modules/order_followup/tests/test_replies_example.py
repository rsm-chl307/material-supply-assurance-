"""Open orders for the reply tests. SYNTHETIC; the messages are invented."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from followup_contracts import LineResult, OpenPoLine, Part, ReplyComparison
from order_followup.replies import compare_message, read_message

MONDAY = date(2027, 3, 8)
ROWS = [
    # order, line, schedule, material, supplier, quantity, received, unit, due, price, per, currency
    ("PO-4711", 1, 1, "MX-10", "S-A", 1000, 0, "PCS", date(2027, 3, 15), "12.5", 1, "TWD"),
    ("PO-4711", 2, 1, "MX-20", "S-A", 500, 0, "PCS", date(2027, 3, 18), "14", 1, "TWD"),
    ("PO-4711", 3, 1, "MX-30", "S-A", 2400, 400, "PCS", date(2027, 3, 22), "3.2", 1, "TWD"),
    ("PO-4820", 1, 1, "MX-40", "S-A", 300, 0, "PCS", date(2027, 3, 12), "80", 1, "USD"),
    ("PO-4820", 2, 1, "MX-50", "S-A", 10000, 0, "PCS", date(2027, 3, 25), "52", 1000, "TWD"),
    ("PO-4820", 4, 1, "MX-30", "S-A", 200, 0, "PCS", date(2027, 3, 30), "3.2", 1, "TWD"),
    ("PO-4820", 4, 2, "MX-30", "S-A", 200, 0, "PCS", date(2027, 4, 6), "3.2", 1, "TWD"),
    ("PO-5000", 1, 1, "MX-90", "S-B", 70, 0, "KG", date(2027, 3, 16), "9", 1, "TWD"),
]
NAMES = {
    "MX-10": "導光板",
    "MX-20": "導光板 黑色",
    "MX-30": "散熱片",
    "MX-40": "風扇 12V",
    "MX-50": "Rubber Gasket",
    "MX-90": "錫膏",
}


def orders() -> list[OpenPoLine]:
    out = []
    for po, line, schedule, material, supplier, qty, received, unit, due, price, per, cur in ROWS:
        out.append(
            OpenPoLine(
                po_id=po,
                line_no=line,
                schedule_no=schedule,
                material_id=material,
                supplier_id=supplier,
                supplier_name={"S-A": "Testwerk", "S-B": "Lotfabrik"}[supplier],
                ordered_qty=Decimal(qty),
                received_qty=Decimal(received),
                unit=unit,
                due_date=due,
                unit_price=Decimal(price),
                price_per=Decimal(per),
                currency=cur,
            )
        )
    return out


def parts() -> tuple[Part, ...]:
    return tuple(Part(material_id=m, name=n, unit="PCS") for m, n in NAMES.items())


def compare(
    body: str,
    subject: str = "",
    received_on: date = MONDAY,
    attachments: tuple[str, ...] = (),
    own: list[OpenPoLine] | None = None,
) -> tuple[ReplyComparison, list[list[tuple[str, int]]]]:
    everybody = orders()
    mine = own if own is not None else [o for o in everybody if o.supplier_id == "S-A"]
    reading = read_message(subject, body, attachments, received_on, mine, tuple(everybody), parts())
    return compare_message("R-1", "S-A", mine, reading)


def short(line: LineResult) -> str:
    """SAME, UNCLEAR, or the differences: "DATE 2027-03-20 +5"."""
    if not line.differences:
        return line.status.value
    out = []
    for d in line.differences:
        out.append(f"{d.field.value} {d.replied}" + (f" {d.days:+}" if d.days is not None else ""))
    return " | ".join(out) + (" | unclear" if line.unclear else "")


def summary(comparison: ReplyComparison) -> dict[str, str]:
    """Only the lines the message speaks of."""
    out = {}
    for line in comparison.lines:
        if line.status.value != "NOT_MENTIONED":
            out[f"{line.po_id[3:]}/{line.line_no}"] = short(line)
    return out
