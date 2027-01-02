"""Production trial (ADR-076): one change, and which customer orders would be late.

  GET    /trial/options   open orders and lines to choose from
  POST   /trial           calculate; nothing is stored and nothing is written to the ERP
  POST   /trial/meeting   calculate, and keep the change for the meeting of this morning
  GET    /trial/meeting   the kept change, calculated again
  DELETE /trial/meeting   take it out again

Shortages and late orders come from the same functions as the chase list and the meeting page, so
without a change the result equals the meeting mode.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from followup_contracts import ErpCode, WorkOrderNeed
from order_followup.chase.calculate import DayData, add_workdays, build_list
from order_followup.trial import (
    CalendarTooShort,
    Schedule,
    WorkOrder,
    days_later,
    place,
    schedule,
)
from pydantic import Field, TypeAdapter

from domain_contracts.base import ContractModel
from msa_backend.errors import ApiError
from msa_backend.followup.chase_routes import Store, day_data
from msa_backend.followup.erp_source import connect, plain
from msa_backend.followup.meeting_routes import customer_page
from msa_backend.followup.store import FollowupStore

router = APIRouter()

SMALLEST = Decimal("0.000001")
ADDED = "ZZ-TRIAL"  # the work order that does not exist yet; planned work of a day comes first
MOST_DAYS = 31  # a line that stands still longer is another question


class MorePieces(ContractModel):
    kind: Literal["MORE"]
    so_no: ErpCode
    line_no: int = Field(ge=1)
    pieces: int = Field(ge=1, le=100_000)


class EarlierDate(ContractModel):
    kind: Literal["EARLIER"]
    so_no: ErpCode
    line_no: int = Field(ge=1)
    new_date: date


class LineStop(ContractModel):
    kind: Literal["STOP"]
    line: ErpCode
    first_day: date
    last_day: date


Change = Annotated[MorePieces | EarlierDate | LineStop, Field(discriminator="kind")]


def read_plan(mart: str | None, day: date) -> dict[str, list[dict[str, Any]]]:
    if mart is None:
        raise ApiError(409, "erp_not_connected", "The trial needs the ERP pipeline")
    rows: dict[str, list[dict[str, Any]]] = {}
    with connect(mart) as conn:
        for view in ("open_work_order", "routing_step", "work_center_hours", "customer_order"):
            found = conn.execute(f"SELECT * FROM mart.{view} WHERE as_of = %s", (day,))
            rows[view] = found.fetchall()
    if not rows["work_center_hours"]:
        raise ApiError(404, "day_unknown", "The ERP pipeline has no data for this day")
    return rows


def morning(store: FollowupStore, day: date | None) -> date:
    """The day that is looked at; without one the latest."""
    days = store.days()
    if not days:
        raise ApiError(404, "nothing_imported", "No export has been imported yet")
    if day is not None and day not in days:
        raise ApiError(404, "day_unknown", "This day is not imported")
    return day or days[-1]


def calculate(
    store: FollowupStore, day: date, plan: dict[str, list[dict[str, Any]]], change: Change | None
) -> dict[str, Any]:
    settings = store.settings()
    days = store.days()
    data = day_data(store, day)
    before_days = [d for d in days if d < day]
    previous = day_data(store, before_days[-1]) if before_days else None
    names = {r["work_center"]: r["work_center_name"] for r in plan["work_center_hours"]}

    # 1. The plan as it is.
    work_orders = [
        WorkOrder(
            wo_no=r["wo_no"],
            item_no=r["item_no"],
            line=r["work_center"],
            pieces=max(r["plan_qty"] - r["good_qty"], Decimal(0)),
            plan_date=r["plan_date"],
        )
        for r in plan["open_work_order"]
    ]
    minutes = {
        (r["item_no"], r["work_center"]): r["minutes_per_unit"] for r in plan["routing_step"]
    }
    hours = {
        (r["work_center"], r["work_date"]): r["available_hours"] for r in plan["work_center_hours"]
    }
    orders = [dict(r) for r in plan["customer_order"]]
    changed_orders = [dict(r) for r in orders]
    chosen: dict[str, Any] | None = None
    if change is not None and change.kind != "STOP":
        for row in changed_orders:
            if (row["so_no"], row["line_no"]) == (change.so_no, change.line_no):
                chosen = row
        if chosen is None or chosen["open_qty"] <= 0:
            raise ApiError(404, "customer_order_unknown", "There is no such open order line")

    # 2. The change: what moves, and what comes in addition.
    moved: dict[str, int] = {}
    added: dict[str, Any] | None = None
    extra_needs: list[WorkOrderNeed] = []
    try:
        if change is None:
            pass
        elif change.kind == "STOP":
            if change.line not in names:
                raise ApiError(404, "line_unknown", "There is no such line")
            length = (change.last_day - change.first_day).days + 1
            if change.first_day < day or not 1 <= length <= MOST_DAYS:
                raise ApiError(422, "days_not_possible", "These days cannot be calculated")
            fewer = dict(hours)
            for n in range(length):
                fewer[(change.line, change.first_day + timedelta(days=n))] = Decimal(0)
            present = schedule(work_orders, minutes, hours, day)
            moved = days_later(present, schedule(work_orders, minutes, fewer, day))
        elif change.kind == "EARLIER":
            assert chosen is not None
            promised = chosen["promised_date"]
            if change.new_date < day or (promised is not None and change.new_date >= promised):
                raise ApiError(422, "date_not_earlier", "The new date is not earlier")
            chosen["promised_date"] = change.new_date
        else:
            assert chosen is not None
            present = schedule(work_orders, minutes, hours, day)
            added, extra_needs = additional_work(
                change, chosen, plan, data, present, minutes, day, settings
            )
            chosen["open_qty"] += change.pieces
            chosen["open_work_orders"] = [*(chosen["open_work_orders"] or []), ADDED]
            chosen["last_plan_date"] = max(chosen["last_plan_date"] or day, added["finish"])
    except CalendarTooShort as reason:
        raise ApiError(409, "calendar_too_short", "The calendar has too few hours") from reason

    # 3. Work orders and their materials move together.
    new_plan = {w.wo_no: w.plan_date for w in work_orders}
    for wo_no, later in moved.items():
        new_plan[wo_no] = max(new_plan[wo_no], day) + timedelta(days=later)
    for row in changed_orders:
        if any(wo in moved for wo in row["open_work_orders"] or []):
            known = [new_plan[wo] for wo in row["open_work_orders"] if wo in new_plan]
            row["last_plan_date"] = max([row["last_plan_date"], *known])
    needs: list[WorkOrderNeed] = []
    for need in data.snapshot.needs:
        later = moved.get(need.work_order_id, 0)
        if later > 0:
            need = need.model_copy(
                update={"need_date": max(need.need_date, day) + timedelta(days=later)}
            )
        needs.append(need)
    snapshot = data.snapshot.model_copy(update={"needs": (*needs, *extra_needs)})

    # 4. The same calculation as chase list and meeting mode, before and after.
    chase_before = build_list(data, previous, settings, days[0])
    chase_after = build_list(replace(data, snapshot=snapshot), previous, settings, days[0])
    rows_before = customer_page(chase_before, orders)["rows"]
    rows_after = customer_page(chase_after, changed_orders)["rows"]

    # 5. Which orders are late, and whether the change is the reason.
    line_of = {w.wo_no: w.line for w in work_orders}
    was = {(r["so_no"], r["line_no"]): r for r in rows_before}
    late = []
    for row in rows_after:
        if row["reason"] is None:
            continue
        before = was[(row["so_no"], row["line_no"])]
        ready = None
        if row["last_plan_date"] is not None:
            ready = add_workdays(max(row["last_plan_date"], day), 1, settings)
        # From the promised day to the shipment, if the materials are there.
        days_late = 0
        if ready is not None and row["promised_date"] is not None:
            days_late = max((ready - row["promised_date"]).days, 0)
        days_late_before = 0
        if before["last_plan_date"] is not None and before["promised_date"] is not None:
            shipped = add_workdays(max(before["last_plan_date"], day), 1, settings)
            days_late_before = max((shipped - before["promised_date"]).days, 0)
        lines = {line_of[wo] for wo in row["open_work_orders"] if wo in line_of}
        if added is not None and ADDED in row["open_work_orders"]:
            lines.add(added["line"])
        known_before = {m["material_id"] for m in before["materials"]}
        late.append(
            {
                **row,
                "new": before["reason"] is None,
                "reason_before": before["reason"],
                "ready": ready,
                "days_late": days_late,
                "days_late_before": days_late_before,
                "lines": sorted(names[line] or line for line in lines),
                "new_materials": [
                    m["material_id"]
                    for m in row["materials"]
                    if m["material_id"] not in known_before
                ],
            }
        )
    late.sort(key=lambda r: (not r["new"], r["promised_date"] or date.max, r["so_no"]))

    stop_before = {i.material_id: i.stop_date for i in chase_before.items if i.stop_date}
    materials = []
    for item in chase_after.items:
        if item.stop_date is None:
            continue
        old = stop_before.get(item.material_id)
        if old is None or item.stop_date < old:
            materials.append(
                {
                    "material_id": item.material_id,
                    "material_name": item.material_name,
                    "unit": item.unit,
                    "stop_before": old,
                    "stop_date": item.stop_date,
                    "missing_total": item.missing_total,
                }
            )
    # A work order that moves may need its material only after the next delivery.
    still = {(r["so_no"], r["line_no"]) for r in late}
    relieved = [
        {k: r[k] for k in ("so_no", "line_no", "customer_name", "item_name", "promised_date")}
        for r in rows_before
        if r["reason"] and (r["so_no"], r["line_no"]) not in still
    ]
    return {
        "as_of": day,
        "change": change,
        "line_name": names.get(change.line) if change and change.kind == "STOP" else None,
        "order": None
        if chosen is None
        else {k: chosen[k] for k in ("so_no", "line_no", "customer_name", "item_name", "unit")},
        "relieved": relieved,
        "late": late,
        "newly_late": len([r for r in late if r["new"]]),
        "late_before": len([r for r in rows_before if r["reason"]]),
        "orders": len(rows_after),
        "moved_work_orders": len(moved),
        "most_days_later": max(moved.values(), default=0),
        "added": None
        if added is None
        else {**added, "line": names[added["line"]] or added["line"]},
        "materials": materials,
    }


def additional_work(
    change: MorePieces,
    order: dict[str, Any],
    plan: dict[str, list[dict[str, Any]]],
    data: DayData,
    present: Schedule,
    minutes: dict[tuple[str, str], Decimal],
    day: date,
    settings: Any,
) -> tuple[dict[str, Any], list[WorkOrderNeed]]:
    """One more work order of the product: when it can be made, and what it needs."""
    same = [r for r in plan["open_work_order"] if r["item_no"] == order["item_no"]]
    # The materials for one piece, as the newest work order of this product has them.
    pattern: list[WorkOrderNeed] = []
    for model in sorted(same, key=lambda r: (r["plan_date"], r["wo_no"]), reverse=True):
        pattern = [n for n in data.snapshot.needs if n.work_order_id == model["wo_no"]]
        if pattern:
            break
    if not pattern:
        raise ApiError(409, "no_work_order_to_copy", "No open work order shows the materials")

    # After the work that is planned for this order; if that is too late, as early as possible.
    pieces = Decimal(change.pieces)
    line = model["work_center"]
    for start in (max(order["last_plan_date"] or day, day), day):
        finish, made = place(present, order["item_no"], line, pieces, minutes, start)
        ready = add_workdays(finish, 1, settings)
        if order["promised_date"] is None or ready <= order["promised_date"]:
            break

    # Every day needs the materials for the pieces that are made on it.
    needs: list[WorkOrderNeed] = []
    for work_day, made_then in made.items():
        for n in pattern:
            quantity = (n.required_qty * made_then / model["plan_qty"]).quantize(SMALLEST)
            needs.append(
                n.model_copy(
                    update={
                        "work_order_id": ADDED,
                        "need_date": work_day,
                        "required_qty": plain(quantity),
                        "issued_qty": Decimal(0),
                    }
                )
            )
    return {"line": line, "first_day": min(made), "finish": finish}, needs


@router.get("/trial/options")
def get_options(request: Request, store: Store, day: date | None = None) -> dict[str, Any]:
    with store.lock:
        day = morning(store, day)
    plan = read_plan(request.app.state.mart, day)
    lines: dict[str, str] = {}
    for r in plan["work_center_hours"]:
        lines[r["work_center"]] = r["work_center_name"] or r["work_center"]
    orders = [
        {
            "so_no": r["so_no"],
            "line_no": r["line_no"],
            "customer_name": r["customer_name"] or r["customer_no"],
            "item_name": r["item_name"] or r["item_no"],
            "open_qty": int(r["open_qty"]),
            "unit": r["unit"],
            "promised_date": r["promised_date"],
        }
        for r in plan["customer_order"]
        if r["open_qty"] > 0
    ]
    orders.sort(key=lambda o: (o["promised_date"] or date.max, o["so_no"], o["line_no"]))
    return {
        "as_of": day,
        "orders": orders,
        "lines": [{"line": k, "name": v} for k, v in sorted(lines.items())],
    }


@router.post("/trial")
def post_trial(
    request: Request, store: Store, change: Change, day: date | None = None
) -> dict[str, Any]:
    with store.lock:
        day = morning(store, day)
        return calculate(store, day, read_plan(request.app.state.mart, day), change)


@router.post("/trial/meeting")
def post_to_meeting(
    request: Request, store: Store, change: Change, day: date | None = None
) -> dict[str, Any]:
    with store.lock:
        day = morning(store, day)
        result = calculate(store, day, read_plan(request.app.state.mart, day), change)
        store.write(f"trials/{day}", change.model_dump(mode="json"))
        return result


@router.get("/trial/meeting")
def get_of_meeting(request: Request, store: Store, day: date | None = None) -> dict[str, Any]:
    with store.lock:
        day = morning(store, day)
        kept = store.read(f"trials/{day}", None)
        if kept is None:
            return {"kept": None}
        change: Change = TypeAdapter(Change).validate_python(kept)
        plan = read_plan(request.app.state.mart, day)
        return {"kept": calculate(store, day, plan, change)}


@router.delete("/trial/meeting")
def delete_from_meeting(store: Store, day: date | None = None) -> dict[str, bool]:
    with store.lock:
        store.write(f"trials/{morning(store, day)}", None)
    return {"in_meeting": False}
