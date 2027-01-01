"""What to do about each material that will lack, and which ones fall below their safety stock.

Fixed rules, the same for everybody: first what is here already, then what is ordered, then a new
purchase. Nothing is ordered here, and the approved suppliers are listed without a ranking by cost.
"""

from __future__ import annotations

import math
from datetime import timedelta
from decimal import ROUND_CEILING, Decimal

from followup_contracts import (
    ActionCode,
    ChaseItem,
    ChaseList,
    LowStock,
    PurchaseOption,
    Recommendation,
)
from order_followup.chase.calculate import DayData, add_workdays, balance_of, material_states

ZERO = Decimal(0)


def with_actions(chase: ChaseList, day: DayData) -> ChaseList:
    settings = chase.settings
    as_of = chase.as_of
    states, _ = material_states(day, settings)
    safety = {p.material_id: p.safety_stock for p in day.snapshot.planning}
    names = {p.material_id: p.name for p in day.snapshot.parts}
    until_usable = settings.workdays_until_usable + settings.inspection_workdays
    on_its_way = {
        (o.po_id, o.line_no, o.schedule_no) for o in day.snapshot.orders if o.shipped_date
    }

    items: list[ChaseItem] = []
    for item in chase.items:
        stop = item.stop_date
        if stop is None:
            items.append(item)
            continue
        state = states[item.material_id]
        # item.days and not the state: after an undecided count the list keeps the older stock.
        on_hand = state.on_hand
        if item.days:
            on_hand = item.days[0].balance - item.days[0].incoming + item.days[0].needed
        supplies = [(r.usable_from, r.quantity) for r in state.receipts if r.usable_from]

        # 1. The last workday on which goods may come so that they can be used on the stop date.
        needed_by = stop
        while add_workdays(needed_by, until_usable, settings) > stop:
            needed_by = add_workdays(needed_by, -1, settings)
        in_time = needed_by >= as_of

        # 2. How much is missing until the stock never falls below the safety stock again.
        balances = [d.balance for d in item.days if d.day <= chase.horizon_end]
        lowest = min([on_hand, *balances])
        target = safety.get(item.material_id, ZERO)
        buy = max(target - lowest, ZERO)

        # 3. What each approved supplier would deliver, and when.
        options: list[PurchaseOption] = []
        for s in day.snapshot.suppliers:
            if s.material_id != item.material_id:
                continue
            late = math.ceil(s.usual_days_late or 0)
            arrives = as_of + timedelta(days=s.lead_days + late)
            # The next workday, or this day itself if it is one.
            arrives = add_workdays(arrives - timedelta(days=1), 1, settings)
            usable = add_workdays(arrives, until_usable, settings)
            quantity = max(buy, s.min_qty)
            if s.multiple_qty > 0:
                lots = (quantity / s.multiple_qty).to_integral_value(rounding=ROUND_CEILING)
                quantity = lots * s.multiple_qty
            options.append(
                PurchaseOption(
                    supplier_id=s.supplier_id,
                    supplier_name=s.supplier_name,
                    priority=s.priority,
                    lead_days=s.lead_days,
                    usual_days_late=s.usual_days_late,
                    arrives=arrives,
                    days_after_stop=(usable - stop).days,
                    min_qty=s.min_qty,
                    quantity=quantity,
                    unit_price=s.unit_price,
                    currency=s.currency,
                )
            )
        options.sort(key=lambda o: (o.priority, o.supplier_id))

        # 4. The first action that helps.
        requisition = None
        for r in day.snapshot.requisitions:
            earlier = requisition is None or (r.need_date or stop) < (requisition.need_date or stop)
            if r.material_id == item.material_id and earlier:
                requisition = r
        released = balance_of(on_hand + state.inspection, state.needs, supplies).stop_date
        overdue = [r for r in state.receipts if r.usable_from is None]
        ended_by = item.ended_by
        order = None
        arrives_helps = item.overdue and (
            item.stop_date_if_overdue_arrives is None or item.stop_date_if_overdue_arrives > stop
        )
        if state.inspection > 0 and (released is None or released > stop):
            action = ActionCode.RELEASE_INSPECTION
        elif overdue and arrives_helps:
            action = ActionCode.GET_OVERDUE
            order = overdue[0]
        elif (
            ended_by is not None
            and in_time
            and (ended_by.po_id, ended_by.line_no, ended_by.schedule_no) not in on_its_way
        ):
            action = ActionCode.PULL_FORWARD
            order = ended_by
        elif requisition is not None:
            action = ActionCode.ORDER_REQUESTED
        elif any(o.days_after_stop <= 0 for o in options):
            action = ActionCode.BUY
        else:
            action = ActionCode.BUY_AND_RESCHEDULE
        recommendation = Recommendation(
            action=action,
            needed_by=needed_by if in_time else None,
            order=order,
            requisition=requisition,
            safety_stock=safety.get(item.material_id),
            lowest_balance=lowest,
            buy_qty=buy,
            options=tuple(options),
        )
        items.append(item.model_copy(update={"recommendation": recommendation}))

    # 5. No lack, but less than the safety stock for a time.
    lacking = {i.material_id for i in items if i.stop_date is not None}
    low: list[LowStock] = []
    for material, target in safety.items():
        state_of = states.get(material)
        if state_of is None or material in lacking:
            continue
        balances_by_day = [(as_of, state_of.on_hand)]
        balances_by_day += [
            (d.day, d.balance) for d in state_of.balance.days if d.day <= chase.horizon_end
        ]
        below = [(d, b) for d, b in balances_by_day if b < target]
        if not below:
            continue
        lowest_on, lowest = min(below, key=lambda x: (x[1], x[0]))
        low.append(
            LowStock(
                material_id=material,
                material_name=names.get(material),
                unit=state_of.unit,
                safety_stock=target,
                below_from=below[0][0],
                lowest_balance=lowest,
                lowest_on=lowest_on,
            )
        )
    low.sort(key=lambda x: (x.below_from, x.material_id))
    return chase.model_copy(update={"items": tuple(items), "below_safety": tuple(low)})
