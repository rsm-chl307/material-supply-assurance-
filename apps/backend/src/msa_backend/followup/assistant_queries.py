"""What the assistant may look up (ADR-076). Every query only reads, with functions of the pages.

An answer holds codes and values; the page writes the words in the language of the user. So no
number ever passes through a model on its way to the screen.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import Request
from followup_contracts import ChaseItem, ChaseList

from msa_backend.followup.chase_routes import chase_list
from msa_backend.followup.erp_source import connect
from msa_backend.followup.mail_routes import list_mail
from msa_backend.followup.meeting_routes import customer_page, supplier_page
from msa_backend.followup.reply_routes import list_replies
from msa_backend.followup.store import FollowupStore

Finding = dict[str, Any]  # {"code", "values", "screen": {"page", ...} or None}


class Desk:
    """The data of one morning, read once for a question or a case."""

    def __init__(self, request: Request, store: FollowupStore, day: date | None) -> None:
        self.chase: ChaseList = chase_list(store, day)
        self.snapshot = store.snapshot(self.chase.as_of)
        self.replies = list_replies(store)
        self.mails: list[dict[str, Any]] = list_mail(request, store)["mails"]
        self.orders: list[dict[str, Any]] = []
        self.suppliers: list[dict[str, Any]] = []
        if request.app.state.mart is not None:
            rows: dict[str, list[dict[str, Any]]] = {}
            with connect(request.app.state.mart) as conn:
                for view in ("customer_order", "supplier_delivery", "followup_order"):
                    found = conn.execute(
                        f"SELECT * FROM mart.{view} WHERE as_of = %s", (self.chase.as_of,)
                    )
                    rows[view] = found.fetchall()
            self.orders = customer_page(self.chase, rows["customer_order"])["rows"]
            self.suppliers = supplier_page(
                self.chase.as_of, rows["supplier_delivery"], rows["followup_order"]
            )["rows"]

        # What a person can name: number -> name.
        self.materials = {p.material_id: p.name for p in self.snapshot.parts}
        self.supplier_names = {s.supplier_id: s.supplier_name for s in self.snapshot.suppliers}
        for supplier in self.suppliers:
            self.supplier_names.setdefault(supplier["supplier_id"], supplier["supplier_name"])
        self.order_numbers = {r["so_no"]: r["customer_name"] for r in self.orders}

    def item(self, material_id: str) -> ChaseItem | None:
        for item in self.chase.items:
            if item.material_id == material_id and item.stop_date is not None:
                return item
        return None


def shortages(desk: Desk) -> list[Finding]:
    rows = [
        {
            "material_id": i.material_id,
            "name": i.material_name or i.material_id,
            "stop_date": i.stop_date,
            "missing": i.missing_total,
            "unit": i.unit,
        }
        for i in desk.chase.items
        if i.stop_date is not None
    ]
    values: dict[str, Any] = {
        "rows": rows,
        "horizon_end": desk.chase.horizon_end,
        "near_end": desk.chase.near_end,
    }
    return [{"code": "SHORTAGES", "values": values, "screen": {"page": "chase"}}]


def material(desk: Desk, material_id: str) -> list[Finding]:
    """The state of one material: when it stops, what is here, what is ordered, what to do."""
    name = desk.materials.get(material_id, material_id)
    screen = {"page": "chase", "material": material_id}
    item = desk.item(material_id)
    if item is None:
        for unknown in desk.chase.undetermined:
            if unknown.material_id == material_id:
                values: dict[str, Any] = {"material_id": material_id, "name": name}
                return [{"code": "UNDETERMINED", "values": values, "screen": {"page": "chase"}}]
        out: list[Finding] = [
            {
                "code": "NOT_SHORT",
                "values": {"name": name, "horizon_end": desk.chase.horizon_end},
                "screen": None,
            }
        ]
        for waiting in desk.chase.waiting_release:
            if waiting.material_id == material_id:
                values = {
                    "release_by": waiting.release_by,
                    "stop_date": waiting.stop_date_if_not,
                    "quantity": waiting.quantity,
                    "unit": waiting.unit,
                }
                out.append({"code": "RELEASE_BY", "values": values, "screen": {"page": "chase"}})
        return out

    out = [
        {
            "code": "STOP",
            "values": {
                "name": name,
                "stop_date": item.stop_date,
                "missing": item.missing_total,
                "unit": item.unit,
                "work_orders": len(item.work_orders),
            },
            "screen": screen,
        }
    ]
    if item.in_inspection_qty > 0:
        values = {"quantity": item.in_inspection_qty, "unit": item.unit}
        out.append({"code": "IN_INSPECTION", "values": values, "screen": screen})
    delivery = item.ended_by or item.next_delivery
    if delivery is None:
        out.append({"code": "NO_DELIVERY", "values": {}, "screen": screen})
    else:
        values = {
            "supplier": item.supplier_name,
            "po_id": delivery.po_id,
            "line_no": delivery.line_no,
            "quantity": delivery.quantity,
            "unit": item.unit,
            "promised": delivery.promised_date,
            "usable_from": delivery.usable_from,
            "overdue_days": delivery.overdue_days,
            "days_late": item.days_late,
        }
        code = "DELIVERY_OVERDUE" if delivery.usable_from is None else "DELIVERY"
        out.append({"code": code, "values": values, "screen": screen})
    if item.times_later > 0:
        out.append({"code": "MOVED_LATER", "values": {"n": item.times_later}, "screen": screen})
    if item.recommendation is not None:
        values = {
            "action": item.recommendation.action,
            "needed_by": item.recommendation.needed_by,
            "party": item.next_party,
        }
        out.append({"code": "ADVICE", "values": values, "screen": screen})
    return out


def supplier(desk: Desk, supplier_id: str) -> list[Finding]:
    """How a supplier delivers, and which of its messages wait for somebody."""
    name = desk.supplier_names.get(supplier_id, supplier_id)
    out: list[Finding] = []
    for row in desk.suppliers:
        if row["supplier_id"] == supplier_id:
            values: dict[str, Any] = {
                "supplier": name,
                "receipts": row["receipts"],
                "on_time": row["on_time"],
                "average_days_late": row["average_days_late"],
                "late_and_open": row["late_and_open"],
            }
            screen = {"page": "meeting", "view": "suppliers"}
            out.append({"code": "SUPPLIER_RECORD", "values": values, "screen": screen})
    waiting = [
        m
        for m in desk.mails
        if m["record"] is not None
        and m["record"]["supplier_id"] == supplier_id
        and m["next"] != "DONE"
    ]
    for mail in waiting[:5]:
        values = {"supplier": name, "subject": mail["subject"], "next": mail["next"]}
        screen = {"page": "mail", "mail": mail["mail_id"]}
        out.append({"code": "MAIL_WAITING", "values": values, "screen": screen})
    in_mails = {m["record"]["reply_id"] for m in waiting}
    for reply in desk.replies:
        open_reply = reply["status"] in ("OPEN", "WAITING") and reply["reply_id"] not in in_mails
        if reply["supplier_name"] == name and open_reply:
            values = {"supplier": name, "received_on": reply["received_on"]}
            screen = {"page": "reply", "reply": reply["reply_id"]}
            out.append({"code": "REPLY_WAITING", "values": values, "screen": screen})
    if not waiting and not any(f["code"] == "REPLY_WAITING" for f in out):
        out.append({"code": "NO_MESSAGE", "values": {"supplier": name}, "screen": None})
    return out


def customers(desk: Desk, material_id: str | None = None) -> list[Finding]:
    """The customer orders at risk; with a material only those that lack it."""
    rows = [
        r for r in desk.orders if r["reason"] in ("OVERDUE", "MATERIAL_MISSING", "PLANNED_TOO_LATE")
    ]
    if material_id is not None:
        rows = [r for r in rows if any(m["material_id"] == material_id for m in r["materials"])]
    screen = {"page": "meeting", "view": "customers", "show": material_id}
    if not rows:
        return [{"code": "NO_ORDER_AT_RISK", "values": {}, "screen": None}]
    first = rows[0]
    values: dict[str, Any] = {
        "n": len(rows),
        "customer": first["customer_name"],
        "so_no": first["so_no"],
        "promised": first["promised_date"],
        "names": sorted({r["customer_name"] for r in rows}),
    }
    return [{"code": "ORDERS_AT_RISK", "values": values, "screen": screen}]


def customer_order(desk: Desk, so_no: str) -> list[Finding]:
    out: list[Finding] = []
    for row in desk.orders:
        if row["so_no"] == so_no:
            keys = ("so_no", "line_no", "customer_name", "item_name", "promised_date", "reason")
            values: dict[str, Any] = {k: row[k] for k in keys}
            values["materials"] = [m["material_name"] or m["material_id"] for m in row["materials"]]
            screen = {"page": "meeting", "view": "customers"}
            out.append({"code": "ORDER", "values": values, "screen": screen})
    return out


def waiting_work(desk: Desk) -> list[Finding]:
    steps: dict[str, int] = {}
    for mail in desk.mails:
        if mail["next"] != "DONE":
            steps[mail["next"]] = steps.get(mail["next"], 0) + 1
    values: dict[str, Any] = {"mails": sum(steps.values()), "steps": steps}
    return [{"code": "WAITING_WORK", "values": values, "screen": {"page": "replies"}}]


def other_suppliers(desk: Desk, material_id: str) -> list[Finding]:
    item = desk.item(material_id)
    options = item.recommendation.options if item and item.recommendation else ()
    out: list[Finding] = []
    for option in options:
        if item is not None and option.supplier_id == item.supplier_id:
            continue  # the one that is late already
        values: dict[str, Any] = {
            "supplier": option.supplier_name,
            "arrives": option.arrives,
            "min_qty": option.min_qty,
            "unit": item.unit if item else "",
            "in_time": option.days_after_stop <= 0,
        }
        screen = {"page": "chase", "material": material_id}
        out.append({"code": "OTHER_SUPPLIER", "values": values, "screen": screen})
    return out or [{"code": "NO_OTHER_SUPPLIER", "values": {}, "screen": None}]


def documents(desk: Desk, material_id: str) -> list[Finding]:
    """Specification documents for the material that came with mails."""
    out: list[Finding] = []
    for mail in desk.mails:
        for spec in (mail["record"] or {"specs": []})["specs"]:
            if spec.get("material_id") == material_id:
                values: dict[str, Any] = {
                    "file": spec["file"],
                    "fail": spec["counts"].get("FAIL", 0),
                    "open": spec["counts"].get("NEEDS_REVIEW", 0)
                    + spec["counts"].get("UNKNOWN", 0),
                    "signed": spec["signed_by"] is not None,
                }
                screen = {"page": "mail", "mail": mail["mail_id"]}
                out.append({"code": "DOCUMENT", "values": values, "screen": screen})
    return out or [{"code": "NO_DOCUMENT", "values": {}, "screen": None}]
