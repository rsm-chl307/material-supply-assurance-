"""The meeting mode: one block of data per page (ADR-072, docs/architecture/MEETING_MODE.md).

Only numbers and codes; the website words them. The shortages are those of the follow-up tool, so
that managers and material control see the same figures. The rest comes from the marts.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Request
from followup_contracts import ChaseItem, ChaseList, ChaseState
from order_followup.chase.calculate import add_workdays
from order_followup.chase.scenarios import compare

from msa_backend.errors import ApiError
from msa_backend.followup.chase_routes import Store, chase_list, day_data
from msa_backend.followup.erp_source import connect

router = APIRouter()

# Assumptions, not confirmed by managers. Each is part of the answer, so the page can show it.
WEEKS_COMPARED = 6  # deliveries of the last weeks against as many weeks before
FEWEST_RECEIPTS = 3  # below this in either period nothing is said about a change
CLEARLY_WORSE = 0.3  # share of deliveries on time fell by this much
PLAN_REACHED = 0.9  # good pieces against the plan of the last full week
MOST_POINTS = 5


@router.get("/meeting")
def get_meeting(request: Request, store: Store, day: date | None = None) -> dict[str, Any]:
    mart: str | None = request.app.state.mart
    if mart is None:
        raise ApiError(409, "erp_not_connected", "The meeting mode needs the ERP pipeline")
    with store.lock:
        chase = chase_list(store, day)
        scenarios = compare(day_data(store, chase.as_of), chase.settings)
    with connect(mart) as conn:
        rows: dict[str, list[dict[str, Any]]] = {}
        for view in (
            "supplier_delivery",
            "followup_order",
            "production_day",
            "capacity_week",
            "customer_order",
        ):
            found = conn.execute(f"SELECT * FROM mart.{view} WHERE as_of = %s", (chase.as_of,))
            rows[view] = found.fetchall()
    if not rows["capacity_week"]:
        raise ApiError(404, "day_unknown", "The ERP pipeline has no data for this day")

    material = material_page(chase)
    suppliers = supplier_page(chase.as_of, rows["supplier_delivery"], rows["followup_order"])
    production = production_page(chase.as_of, rows["production_day"])
    capacity = capacity_page(rows["capacity_week"])
    customers = customer_page(chase, rows["customer_order"])
    points = points_of(material, suppliers, production, capacity, customers)
    return {
        "as_of": chase.as_of,
        "data_origin": chase.data_origin,
        "points": points[:MOST_POINTS],
        "more_points": points[MOST_POINTS:],
        "material": material,
        "suppliers": suppliers,
        "production": production,
        "capacity": capacity,
        "customers": customers,
        "scenarios": {"horizon_end": chase.horizon_end, "rows": scenarios},
    }


def stops_of(chase: ChaseList) -> list[ChaseItem]:
    return [i for i in chase.items if i.state is not ChaseState.SOLVED and i.stop_date is not None]


def material_page(chase: ChaseList) -> dict[str, Any]:
    stops = stops_of(chase)
    work_orders: set[str] = set()
    items = []
    for i in stops:
        assert i.stop_date is not None
        work_orders |= set(i.work_orders)
        covered = None if i.days_late is None else i.stop_date + timedelta(days=i.days_late)
        items.append(
            {
                "material_id": i.material_id,
                "material_name": i.material_name,
                "unit": i.unit,
                "stop_date": i.stop_date,
                "soon": i.stop_date <= chase.near_end,
                "missing_total": i.missing_total,
                "work_orders": i.work_orders,
                # Without an order that ends it, released goods do.
                "covered_by": i.ended_by.promised_date if i.ended_by else covered,
                "days_short": i.days_late,
                "supplier_name": i.supplier_name,
                "next_party": i.next_party,
                "state": i.state,
                "in_inspection_qty": i.in_inspection_qty,
                "recommendation": i.recommendation,
            }
        )
    return {
        "near_end": chase.near_end,
        "horizon_end": chase.horizon_end,
        "items": items,
        "soon": len([i for i in items if i["soon"]]),
        "without_cover": len([i for i in items if i["covered_by"] is None]),
        "work_orders": len(work_orders),
        "below_safety": chase.below_safety,
        "waiting_release": chase.waiting_release,
        "undetermined": [
            {
                "material_id": u.material_id,
                "material_name": u.material_name,
                "first_need_date": u.first_need_date,
                "codes": sorted({p.code for p in u.problems}),
            }
            for u in chase.undetermined
        ],
    }


def supplier_page(
    as_of: date, receipts: list[dict[str, Any]], open_orders: list[dict[str, Any]]
) -> dict[str, Any]:
    """On time: received not later than the date agreed first."""
    # A receipt without a readable date cannot be judged; it is counted apart.
    judged = [r for r in receipts if r["days_late_first"] is not None]
    recent_from = as_of - timedelta(weeks=WEEKS_COMPARED)
    before_from = recent_from - timedelta(weeks=WEEKS_COMPARED)

    suppliers: dict[str, dict[str, Any]] = {}
    weeks: dict[date, dict[str, Any]] = {}
    for r in judged:
        if r["receipt_date"] < before_from:
            continue
        on_time = r["days_late_first"] <= 0
        row = suppliers.setdefault(r["supplier_no"], new_supplier(r))
        if r["receipt_date"] >= recent_from:
            row["receipts"] += 1
            row["on_time"] += on_time
            row["days_late"] += max(r["days_late_first"], 0)
        else:
            row["receipts_before"] += 1
            row["on_time_before"] += on_time
        monday = r["receipt_date"] - timedelta(days=r["receipt_date"].weekday())
        week = weeks.setdefault(monday, {"week_start": monday, "receipts": 0, "on_time": 0})
        week["receipts"] += 1
        week["on_time"] += on_time

    # What is late and has not come would be missing in the share, so it stands beside it.
    for o in open_orders:
        if o["first_due_date"] is not None and o["first_due_date"] < as_of:
            row = suppliers.setdefault(o["supplier_id"], new_supplier(o))
            row["late_and_open"] += 1

    for row in suppliers.values():
        days_late = row.pop("days_late")
        row["average_days_late"] = (
            round(days_late / row["receipts"], 1) if row["receipts"] else None
        )
        row["change"] = None
        if min(row["receipts"], row["receipts_before"]) >= FEWEST_RECEIPTS:
            now = row["on_time"] / row["receipts"]
            row["change"] = round(now - row["on_time_before"] / row["receipts_before"], 3)

    def order(row: Mapping[str, Any]) -> tuple[float, float]:
        share = row["on_time"] / row["receipts"] if row["receipts"] else 1.0
        return (share, -(row["average_days_late"] or 0))

    rows = sorted(suppliers.values(), key=order)
    return {
        "weeks_compared": WEEKS_COMPARED,
        "recent_from": recent_from,
        "receipts": sum(r["receipts"] for r in rows),
        "on_time": sum(r["on_time"] for r in rows),
        "receipts_before": sum(r["receipts_before"] for r in rows),
        "on_time_before": sum(r["on_time_before"] for r in rows),
        "not_judged": len(receipts) - len(judged),
        "weeks": [weeks[w] for w in sorted(weeks)],
        "rows": rows,
    }


def new_supplier(row: Mapping[str, Any]) -> dict[str, Any]:
    number = row.get("supplier_no") or row.get("supplier_id")
    return {
        "supplier_id": number,
        "supplier_name": row["supplier_name"] or number,
        "receipts": 0,
        "on_time": 0,
        "days_late": 0,
        "receipts_before": 0,
        "on_time_before": 0,
        "late_and_open": 0,
    }


def production_page(as_of: date, days: list[dict[str, Any]]) -> dict[str, Any]:
    """Weeks from Monday; the present week only up to yesterday."""
    this_monday = as_of - timedelta(days=as_of.weekday())
    weeks: dict[date, dict[str, Any]] = {}
    centers: dict[str, dict[str, Any]] = {}
    for d in days:
        monday = d["work_date"] - timedelta(days=d["work_date"].weekday())
        if d["work_date"] >= as_of or monday < this_monday - timedelta(weeks=8):
            continue
        week = weeks.setdefault(
            monday,
            {
                "week_start": monday,
                "complete": monday < this_monday,
                "planned": 0,
                "good": 0,
                "scrap": 0,
            },
        )
        week["planned"] += int(d["planned_qty"] or 0)
        week["good"] += int(d["good_qty"] or 0)
        week["scrap"] += int(d["scrap_qty"] or 0)
        if monday == this_monday - timedelta(weeks=1):
            name = d["work_center_name"] or d["work_center"]
            center = centers.setdefault(
                d["work_center"], {"work_center_name": name, "planned": 0, "good": 0}
            )
            center["planned"] += int(d["planned_qty"] or 0)
            center["good"] += int(d["good_qty"] or 0)
    return {
        "weeks": [weeks[w] for w in sorted(weeks)],
        "last_week": weeks.get(this_monday - timedelta(weeks=1)),
        "last_week_centers": [centers[c] for c in sorted(centers)],
    }


def capacity_page(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Only the weeks for which work orders exist: later ones look free but are not planned yet."""
    planned_until = max((r["week_start"] for r in rows if r["needed_hours"] > 0), default=None)
    weeks = []
    for r in sorted(rows, key=lambda r: (r["work_center"], r["week_start"])):
        if planned_until is None or r["week_start"] > planned_until:
            continue
        available = r["available_hours"]
        weeks.append(
            {
                "work_center": r["work_center"],
                "work_center_name": r["work_center_name"] or r["work_center"],
                "week_start": r["week_start"],
                "needed_hours": float(r["needed_hours"]),
                "overdue_hours": float(r["overdue_hours"]),
                "available_hours": None if available is None else float(available),
                "use": round(float(r["needed_hours"] / available), 3) if available else None,
            }
        )
    return {"planned_until": planned_until, "weeks": weeks}


def customer_page(chase: ChaseList, orders: list[dict[str, Any]]) -> dict[str, Any]:
    """Open orders and why one may be late. A shipment leaves on the workday after production."""
    lacking: dict[str, list[ChaseItem]] = {}
    for i in stops_of(chase):
        for work_order in i.work_orders:
            lacking.setdefault(work_order, []).append(i)

    rows = []
    for o in orders:
        if o["open_qty"] <= 0:
            continue
        materials: dict[str, str | None] = {}
        for work_order in o["open_work_orders"] or []:
            for i in lacking.get(work_order, []):
                materials[i.material_id] = i.material_name
        promised = o["promised_date"]
        reason = None
        if promised is None:
            reason = "NO_DATE"
        elif promised < chase.as_of:
            reason = "OVERDUE"
        elif materials:
            reason = "MATERIAL_MISSING"
        elif o["last_plan_date"] is not None:
            ready = max(o["last_plan_date"], chase.as_of)
            if add_workdays(ready, 1, chase.settings) > promised:
                reason = "PLANNED_TOO_LATE"
        rows.append(
            {
                "so_no": o["so_no"],
                "line_no": o["line_no"],
                "customer_name": o["customer_name"] or o["customer_no"],
                "item_name": o["item_name"] or o["item_no"],
                "open_qty": int(o["open_qty"]),
                "unit": o["unit"],
                "promised_date": promised,
                "last_plan_date": o["last_plan_date"],
                "open_work_orders": o["open_work_orders"] or [],
                "reason": reason,
                "materials": [{"material_id": m, "material_name": n} for m, n in materials.items()],
            }
        )
    rows.sort(key=lambda r: (r["reason"] is None, r["promised_date"] or date.min, r["so_no"]))
    return {"rows": rows, "at_risk": len([r for r in rows if r["reason"]])}


def points_of(
    material: dict[str, Any],
    suppliers: dict[str, Any],
    production: dict[str, Any],
    capacity: dict[str, Any],
    customers: dict[str, Any],
) -> list[dict[str, Any]]:
    """What the meeting should talk about, the most pressing first. No point without a reason."""
    points: list[dict[str, Any]] = []

    soon = [i for i in material["items"] if i["soon"]]
    if soon:
        points.append({"code": "STOPS_SOON", "page": "material", "count": len(soon), "items": soon})

    overdue = [r for r in customers["rows"] if r["reason"] == "OVERDUE"]
    if overdue:
        points.append(
            {"code": "ORDERS_OVERDUE", "page": "customers", "count": len(overdue), "items": overdue}
        )

    waiting = material["waiting_release"]
    if waiting:
        points.append(
            {"code": "RELEASE_NEEDED", "page": "material", "count": len(waiting), "items": waiting}
        )

    uncovered = [i for i in material["items"] if i["covered_by"] is None and not i["soon"]]
    if uncovered:
        points.append(
            {
                "code": "NO_COVER",
                "page": "material",
                "count": len(uncovered),
                "items": uncovered,
            }
        )

    later = [i for i in material["items"] if i["covered_by"] is not None and not i["soon"]]
    if later:
        points.append(
            {"code": "STOPS_LATER", "page": "material", "count": len(later), "items": later}
        )

    unknown = material["undetermined"]
    if unknown:
        points.append(
            {"code": "UNDETERMINED", "page": "material", "count": len(unknown), "items": unknown}
        )

    threatened = [r for r in customers["rows"] if r["reason"] not in (None, "OVERDUE")]
    if threatened:
        points.append(
            {
                "code": "ORDERS_AT_RISK",
                "page": "customers",
                "count": len(threatened),
                "items": threatened,
            }
        )

    full = [w for w in capacity["weeks"] if w["use"] is not None and w["use"] > 1]
    if full:
        full.sort(key=lambda w: (w["week_start"], -w["use"]))
        points.append(
            {"code": "CAPACITY_FULL", "page": "capacity", "count": len(full), "items": full}
        )

    worse = [
        r for r in suppliers["rows"] if r["change"] is not None and r["change"] <= -CLEARLY_WORSE
    ]
    if worse:
        points.append(
            {"code": "SUPPLIER_WORSE", "page": "suppliers", "count": len(worse), "items": worse}
        )

    last = production["last_week"]
    if last and last["planned"] and last["good"] < PLAN_REACHED * last["planned"]:
        points.append({"code": "PLAN_MISSED", "page": "production", "count": 1, "items": [last]})
    return points
