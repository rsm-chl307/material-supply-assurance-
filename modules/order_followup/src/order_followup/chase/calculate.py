"""The chase list: which material stops a work order first, by how much, and whom to ask.

Everything is counted in Decimal from the three exports, the history of promised dates, counted
stock and the settings. A material that cannot be calculated is listed with its reason.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

from followup_contracts import (
    ChaseItem,
    ChaseList,
    ChaseSettings,
    ChaseState,
    CountConflict,
    DayBalance,
    ErpSnapshot,
    ImportProblem,
    InspectionLot,
    LotUse,
    ManualCount,
    NextParty,
    OpenPoLine,
    Part,
    PromisedDate,
    PromiseSource,
    ReceiptUse,
    ReleaseNeeded,
    SolvedReason,
    SourceFile,
    Undetermined,
)
from order_followup.chase.importer import RowProblem

ZERO = Decimal(0)


@dataclass(frozen=True)
class DayData:
    """All that is known on one import day."""

    snapshot: ErpSnapshot
    files: Sequence[SourceFile] = ()
    problems: Sequence[RowProblem] = ()
    promises: Sequence[PromisedDate] = ()  # known on this day, oldest first
    counts: Sequence[ManualCount] = ()  # they replace the stock of this export
    old_counts: Sequence[ManualCount] = ()  # older than this export, and nobody decided yet
    # What had no date when the newest dates of a delivery schedule were entered.
    undated: Mapping[tuple[str, int, int], Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class Need:
    day: date  # when it must lie ready; never before today
    work_order_id: str
    quantity: Decimal


@dataclass(frozen=True)
class Balance:
    """The stock day by day until the last need and delivery."""

    days: tuple[DayBalance, ...]
    stop_date: date | None
    missing: Decimal
    # The stop ends on the first later day that closes without a lack; only a delivery can do that.
    # Needs after that day may open a new stop. That one is not mixed in here: `days` shows it and
    # `lacking` names its work orders, and it is the stop of the list once the first one is over.
    ends: date | None
    lacking: tuple[Need, ...]


@dataclass(frozen=True)
class MaterialState:
    material_id: str
    unit: str
    on_hand: Decimal  # as it counts here, possibly counted by a person
    erp_stock: Decimal
    inspection: Decimal
    counted: bool
    conflict: CountConflict | None
    undated: Decimal
    needs: tuple[Need, ...]
    receipts: tuple[ReceiptUse, ...]
    lots: tuple[LotUse, ...]  # in inspection, with a known arrival
    supplies: tuple[tuple[date, Decimal], ...]  # receipts and lots that count, from which day
    orders: tuple[OpenPoLine, ...]
    balance: Balance


def add_workdays(day: date, number: int, settings: ChaseSettings) -> date:
    """The n-th workday after the day, or before it if the number is negative."""
    step = timedelta(days=1 if number > 0 else -1)
    left = abs(number)
    while left > 0:
        day += step
        is_workday = day.weekday() < 5 or (day.weekday() == 5 and settings.saturday_is_workday)
        if day in settings.holidays:
            is_workday = False
        if day in settings.extra_workdays:
            is_workday = True
        if is_workday:
            left -= 1
    return day


def balance_of(
    stock: Decimal, needs: Sequence[Need], supplies: Sequence[tuple[date, Decimal]]
) -> Balance:
    """`needs` in the order in which they are served."""
    incoming: dict[date, Decimal] = {}
    for day, quantity in supplies:
        incoming[day] = incoming.get(day, ZERO) + quantity
    needed: dict[date, Decimal] = {}
    for need in needs:
        needed[need.day] = needed.get(need.day, ZERO) + need.quantity

    days: list[DayBalance] = []
    left = stock
    stop_date: date | None = None
    missing = ZERO
    ends: date | None = None
    for day in sorted(incoming.keys() | needed.keys()):
        come, go = incoming.get(day, ZERO), needed.get(day, ZERO)
        left += come - go
        days.append(DayBalance(day=day, incoming=come, needed=go, balance=left))
        if stop_date is None and go > 0 and left < 0:
            stop_date = day
            missing = -left
        elif stop_date is not None and ends is None and left >= 0:
            ends = day

    # Every need that the supply of its day does not cover any more.
    lacking: list[Need] = []
    total = ZERO
    for need in needs:
        total += need.quantity
        supply = stock
        for day, quantity in supplies:
            if day <= need.day:
                supply += quantity
        if total > supply:
            lacking.append(need)
    return Balance(tuple(days), stop_date, missing, ends, tuple(lacking))


def promise_groups(entries: Sequence[PromisedDate]) -> list[list[PromisedDate]]:
    """The history of one delivery schedule, newest last.

    Entries with the same day, source and reply belong together: a split delivery.
    """
    groups: dict[tuple[date, PromiseSource, str | None], list[PromisedDate]] = {}
    for entry in entries:
        key = (entry.known_on, entry.source, entry.reply_id)
        group = groups.pop(key, [])
        groups[key] = [*group, entry]
    return list(groups.values())


def receipts_of(
    order: OpenPoLine,
    history: Sequence[PromisedDate],
    as_of: date,
    settings: ChaseSettings,
    undated: Decimal = ZERO,
) -> list[ReceiptUse]:
    """What still comes for one delivery schedule, and from when it can be used.

    `undated` had no date when the newest dates were entered. What was received since then
    belongs to the dated part, so the undated part is taken off first."""
    still_open = order.ordered_qty - order.received_qty
    if still_open <= 0:
        return []

    # The ERP date, unless a person entered something newer.
    deliveries: list[tuple[date, Decimal]] = [(order.due_date, still_open)]
    groups = promise_groups(history)
    if groups and groups[-1][-1].source is not PromiseSource.ERP_EXPORT:
        newest = groups[-1]
        by_date = {p.promised_date: p.quantity for p in newest if p.quantity is not None}
        if by_date:
            # Not more than is still open. The latest dates are filled first: the early ones may
            # have been received already, and too late is safer than too early.
            deliveries = []
            left = max(still_open - undated, ZERO)
            for day in sorted(by_date, reverse=True):
                quantity = min(by_date[day], left)
                left -= quantity
                if quantity > 0:
                    deliveries.append((day, quantity))
            deliveries.reverse()
        else:
            deliveries = [(newest[-1].promised_date, still_open)]

    receipts: list[ReceiptUse] = []
    for day, quantity in deliveries:
        usable_from: date | None = None  # overdue: nobody knows when it comes
        if day >= as_of:
            workdays = settings.workdays_until_usable + settings.inspection_workdays
            usable_from = add_workdays(day, workdays, settings)
        receipts.append(
            ReceiptUse(
                po_id=order.po_id,
                line_no=order.line_no,
                schedule_no=order.schedule_no,
                quantity=quantity,
                promised_date=day,
                usable_from=usable_from,
                overdue_days=max((as_of - day).days, 0),
                not_yet_in_erp=(day, quantity) != (order.due_date, still_open),
                supplier_id=order.supplier_id,
            )
        )
    return receipts


def material_states(
    day: DayData, settings: ChaseSettings, only: str | None = None
) -> tuple[dict[str, MaterialState], list[Undetermined]]:
    """Every material of the day: calculated, or undetermined with its reasons."""
    snapshot = day.snapshot
    as_of = snapshot.as_of
    names = {p.material_id: p.name for p in snapshot.parts}
    counts = {c.material_id: c.counted_qty for c in day.counts}
    stock = {s.material_id: s for s in snapshot.stock}
    old_counts = {c.material_id: c for c in day.old_counts if c.material_id not in counts}
    history: dict[tuple[str, int, int], list[PromisedDate]] = {}
    for promise in day.promises:
        key = (promise.po_id, promise.line_no, promise.schedule_no)
        history.setdefault(key, []).append(promise)

    # Finished and over-issued needs are zero and take no part.
    first_need: dict[str, date] = {}
    needs: dict[str, list[Need]] = {}
    units: dict[str, str] = {}
    for n in sorted(snapshot.needs, key=lambda n: (n.need_date, n.work_order_id)):
        units[n.material_id] = n.unit
        quantity = n.required_qty - n.issued_qty
        if quantity > 0:
            ready = add_workdays(n.need_date, -settings.preparation_workdays, settings)
            first_need.setdefault(n.material_id, n.need_date)
            need = Need(max(ready, as_of), n.work_order_id, quantity)
            needs.setdefault(n.material_id, []).append(need)
    lots_of: dict[str, list[InspectionLot]] = {}
    for lot in sorted(snapshot.lots, key=lambda x: (x.arrived_on, x.lot_no), reverse=True):
        lots_of.setdefault(lot.material_id, []).append(lot)
    orders: dict[str, list[OpenPoLine]] = {}
    for order in snapshot.orders:
        orders.setdefault(order.material_id, []).append(order)

    blocking: dict[str, list[ImportProblem]] = {}
    for p in day.problems:
        if p.blocks and p.material_id:
            # A counted quantity makes up for an unreadable stock row, but not for its unit.
            of_stock = p.problem.file == "stock" and p.problem.code != "DIFFERENT_UNITS"
            if not (of_stock and p.material_id in counts):
                blocking.setdefault(p.material_id, []).append(p.problem)
    for material in needs:
        # Missing in the stock file is not the same as zero.
        if material not in stock and material not in counts and material not in blocking:
            missing = ImportProblem(file="stock", row=None, code="NO_STOCK_ROW", detail=material)
            blocking[material] = [missing]

    states: dict[str, MaterialState] = {}
    for material in sorted(units.keys() | orders.keys() | stock.keys()):
        if material in blocking or (only is not None and material != only):
            continue
        row = stock.get(material)
        on_hand = row.on_hand_qty if row else ZERO
        receipts: list[ReceiptUse] = []
        still_open = ZERO
        for order in orders.get(material, []):
            key = (order.po_id, order.line_no, order.schedule_no)
            before = day.undated.get(key, ZERO)
            receipts += receipts_of(order, history.get(key, []), as_of, settings, before)
            still_open += max(order.ordered_qty - order.received_qty, ZERO)
        receipts.sort(key=lambda r: (r.promised_date, r.po_id, r.line_no, r.schedule_no))
        on_hand = counts.get(material, on_hand)
        # A person counted, a newer export disagrees, nobody decided: the smaller number counts.
        conflict: CountConflict | None = None
        if row and material in old_counts and old_counts[material].counted_qty != on_hand:
            counted = old_counts[material]
            conflict = CountConflict(
                material_id=material,
                material_name=names.get(material),
                unit=row.unit,
                counted_qty=counted.counted_qty,
                counted_at=counted.counted_at,
                counted_by=counted.counted_by,
                erp_qty=on_hand,
            )
            on_hand = min(on_hand, counted.counted_qty)
        supplies = [(r.usable_from, r.quantity) for r in receipts if r.usable_from is not None]
        # Goods in inspection come as planned until the expected day has passed. Not more than the
        # stock in inspection; the latest lots are filled first: too late is safer than too early.
        inspection = row.in_inspection_qty if row else ZERO
        lots: list[LotUse] = []
        left = inspection
        for lot in lots_of.get(material, []):
            quantity = min(lot.quantity, left)
            left -= quantity
            if quantity <= 0:
                continue
            workdays = settings.workdays_until_usable + settings.inspection_workdays
            expected = add_workdays(lot.arrived_on, workdays, settings)
            lots.append(
                LotUse(
                    lot_no=lot.lot_no,
                    quantity=quantity,
                    arrived_on=lot.arrived_on,
                    expected_on=expected,
                    counts=expected >= as_of,
                )
            )
            if expected >= as_of:
                supplies.append((expected, quantity))
        lots.reverse()
        unit = units.get(material)
        if unit is None:
            unit = row.unit if row else orders[material][0].unit
        states[material] = MaterialState(
            material_id=material,
            unit=unit,
            on_hand=on_hand,
            erp_stock=row.on_hand_qty if row else ZERO,
            inspection=inspection,
            counted=material in counts or (conflict is not None and on_hand < conflict.erp_qty),
            conflict=conflict,
            undated=still_open - sum((r.quantity for r in receipts), ZERO),
            needs=tuple(needs.get(material, [])),
            receipts=tuple(receipts),
            lots=tuple(lots),
            supplies=tuple(supplies),
            orders=tuple(orders.get(material, [])),
            balance=balance_of(on_hand, needs.get(material, []), supplies),
        )

    undetermined = [
        Undetermined(
            material_id=material,
            material_name=names.get(material),
            first_need_date=first_need.get(material),
            problems=tuple(problems),
        )
        for material, problems in blocking.items()
    ]
    undetermined.sort(key=lambda u: (u.first_need_date or date.max, u.material_id))
    return states, undetermined


def horizon_end(as_of: date, settings: ChaseSettings) -> date:
    return as_of + timedelta(days=settings.horizon_days)


def stop_date(day: DayData, settings: ChaseSettings, material_id: str) -> date | None:
    """The stop date of one material as the list shows it; None: no stop within the horizon."""
    states, _ = material_states(day, settings, only=material_id)
    if material_id not in states:
        return None
    stop = states[material_id].balance.stop_date
    if stop is None or stop > horizon_end(day.snapshot.as_of, settings):
        return None
    return stop


def solved_reason(
    before: MaterialState, now: MaterialState, day: DayData, previous: DayData, end: date
) -> SolvedReason:
    """Why the stop of the previous day is gone from the horizon, which ends on `end`."""
    supplies = now.supplies
    if now.counted:
        with_erp_stock = balance_of(now.erp_stock, now.needs, supplies).stop_date
        if with_erp_stock is not None and with_erp_stock <= end:
            return SolvedReason.STOCK_CORRECTED  # only the count solves it

    # New goods in inspection: they arrived, and without them it would still stop.
    known_lots = {lot.lot_no for lot in before.lots}
    if any(lot.counts and lot.lot_no not in known_lots for lot in now.lots):
        ordered = [(r.usable_from, r.quantity) for r in now.receipts if r.usable_from]
        without = balance_of(now.on_hand, now.needs, ordered).stop_date
        if without is not None and without <= end:
            return SolvedReason.RECEIVED

    # How much came into the ERP stock: its growth and what the work orders took meanwhile.
    # A person's count is no movement: mixed in, it would look like stock that came or went.
    issued_now: dict[str, Decimal] = {}
    for n in day.snapshot.needs:
        if n.material_id == now.material_id:
            issued_now[n.work_order_id] = issued_now.get(n.work_order_id, ZERO) + n.issued_qty
    taken = ZERO
    issued_before: dict[str, Decimal] = {}
    for n in previous.snapshot.needs:
        if n.material_id != now.material_id:
            continue
        if n.work_order_id in issued_now:
            done = issued_before.get(n.work_order_id, ZERO)
            issued_before[n.work_order_id] = done + n.issued_qty
        elif n.need_date < day.snapshot.as_of:
            # The work order is gone and was due: it took what it still needed.
            taken += max(n.required_qty - n.issued_qty, ZERO)
    for work_order, quantity in issued_before.items():
        taken += issued_now[work_order] - quantity
    came_in = now.erp_stock - before.erp_stock + taken

    if came_in > 0:
        received_now = {(o.po_id, o.line_no, o.schedule_no): o.received_qty for o in now.orders}
        for order in before.orders:
            key = (order.po_id, order.line_no, order.schedule_no)
            # A finished order line is no longer in the export of open lines.
            if key not in received_now or received_now[key] > order.received_qty:
                return SolvedReason.RECEIVED
        if now.inspection < before.inspection:
            return SolvedReason.RECEIVED

    # Would the orders of today have been enough yesterday?
    with_orders = balance_of(before.on_hand, before.needs, supplies).stop_date
    if with_orders is None or with_orders > end:
        return SolvedReason.ORDER_CHANGED
    if came_in > 0:
        return SolvedReason.STOCK_CORRECTED
    # Would it still stop today with the stock that counted yesterday, less what was taken?
    stock_left = max(before.on_hand - taken, ZERO)
    with_old_stock = balance_of(stock_left, now.needs, supplies).stop_date
    if with_old_stock is not None and with_old_stock <= end:
        return SolvedReason.STOCK_CORRECTED
    if now.needs != before.needs:
        return SolvedReason.NEED_CHANGED
    return SolvedReason.UNKNOWN


def build_list(
    day: DayData, previous: DayData | None, settings: ChaseSettings, history_since: date
) -> ChaseList:
    """The list of one import day, compared with the import day before it."""
    as_of = day.snapshot.as_of
    end = horizon_end(as_of, settings)
    names = {p.material_id: p.name for p in day.snapshot.parts}
    states, undetermined = material_states(day, settings)
    conflicts = [s.conflict for s in states.values() if s.conflict is not None]
    states_before: dict[str, MaterialState] = {}
    names_before: dict[str, str] = {}
    end_before = end
    if previous is not None:
        names_before = {p.material_id: p.name for p in previous.snapshot.parts}
        states_before, _ = material_states(previous, settings)
        end_before = horizon_end(previous.snapshot.as_of, settings)

    # Yesterday's material is not in today's stock file: that does not solve anything.
    in_stock_file = {s.material_id for s in day.snapshot.stock}
    in_stock_file |= {c.material_id for c in day.counts}
    in_stock_file |= {u.material_id for u in undetermined}
    for material, before in states_before.items():
        listed = before.balance.stop_date is not None and before.balance.stop_date <= end_before
        if listed and material not in in_stock_file:
            gone = ImportProblem(file="stock", row=None, code="NO_STOCK_ROW", detail=material)
            undetermined.append(
                Undetermined(
                    material_id=material,
                    material_name=names_before.get(material),
                    first_need_date=None,
                    problems=(gone,),
                )
            )
            states.pop(material, None)

    incomplete = any(p.problem.code == "FILE_INCOMPLETE" for p in day.problems)
    items: list[ChaseItem] = []
    for material, now in states.items():
        stop = now.balance.stop_date
        old = states_before.get(material)
        stop_before = old.balance.stop_date if old else None
        if stop_before is not None and stop_before > end_before:
            stop_before = None  # it was not on the list
        if stop is not None and stop > end:
            stop = None  # not on the list yet; `days` still shows it
        if stop is None and stop_before is None:
            continue

        overdue = [r for r in now.receipts if r.usable_from is None]
        supplies = now.supplies

        # Only a stock that nobody has decided on would solve it: the stop stays, with the stock
        # of the list before.
        if stop is None and old and now.conflict and now.on_hand > old.on_hand:
            same_stock = balance_of(old.on_hand, now.needs, supplies)
            if same_stock.stop_date is not None and same_stock.stop_date <= end:
                now = replace(now, on_hand=old.on_hand, balance=same_stock)
                stop = same_stock.stop_date

        # What changed since the export before?
        reason: SolvedReason | None = None
        if previous is None:
            state = ChaseState.FIRST
        elif old is None or stop_before is None:
            state = ChaseState.NEW
        elif stop is None:
            state = ChaseState.SOLVED
            reason = solved_reason(old, now, day, previous, end)
            if incomplete:
                reason = SolvedReason.FILE_INCOMPLETE  # the missing rows may be the reason
        else:
            dates_before: dict[tuple[str, int, int], set[date]] = {}
            for r in old.receipts:
                key = (r.po_id, r.line_no, r.schedule_no)
                dates_before.setdefault(key, set()).add(r.promised_date)
            moved = False
            for r in now.receipts:
                known = dates_before.get((r.po_id, r.line_no, r.schedule_no))
                if known is not None and r.promised_date not in known:
                    moved = True
            overdue_before = [r for r in old.receipts if r.usable_from is None]
            # A stop that has begun is "today" every day: a day that passes moves no stop.
            stop_then, missing_then = max(stop_before, as_of), old.balance.missing
            if moved:
                state = ChaseState.DATE_MOVED
            elif stop < stop_then or len(overdue) > len(overdue_before):
                state = ChaseState.WORSE
            elif stop > stop_then:
                state = ChaseState.BETTER
            elif now.balance.missing > missing_then:
                state = ChaseState.WORSE
            elif now.balance.missing < missing_then:
                state = ChaseState.BETTER
            else:
                state = ChaseState.UNCHANGED
            # More stock is no good news while nobody has decided which number is right.
            if state is ChaseState.BETTER and now.conflict and now.on_hand > old.on_hand:
                same_stock = balance_of(old.on_hand, now.needs, supplies)
                if (
                    same_stock.stop_date is not None
                    and same_stock.stop_date <= stop_then
                    and same_stock.missing >= missing_then
                ):
                    state = ChaseState.UNCHANGED

        # As if the overdue goods came today.
        stop_if_arrives: date | None = None
        if overdue and stop is not None:
            workdays = settings.workdays_until_usable + settings.inspection_workdays
            usable = add_workdays(as_of, workdays, settings)
            arrived = [(usable, r.quantity) for r in overdue]
            stop_if_arrives = balance_of(now.on_hand, now.needs, [*supplies, *arrived]).stop_date

        # Whom to ask. Goods in inspection help if the line would run longer with them.
        if stop is None:
            party = NextParty.NOBODY
        else:
            has_order = bool(now.receipts) or now.undated > 0
            party = NextParty.BUYER if has_order else NextParty.PURCHASE_REQUEST
            if now.inspection > 0:
                ordered = [(r.usable_from, r.quantity) for r in now.receipts if r.usable_from]
                released = balance_of(now.on_hand + now.inspection, now.needs, ordered)
                if released.stop_date is None or released.stop_date > stop:
                    party = NextParty.QUALITY

        # The next delivery is the earliest one still open, an overdue one before all others.
        delivery = now.receipts[0] if now.receipts else None

        # The largest lack until a delivery ends the stop; without one, until the horizon ends.
        ends = now.balance.ends if stop is not None else None
        missing_total = ZERO
        if stop is not None:
            for balance in now.balance.days:
                if stop <= balance.day <= (ends or end):
                    missing_total = max(missing_total, -balance.balance)
        # Of several deliveries on that day the largest one matters most.
        ended_by: ReceiptUse | None = None
        for r in now.receipts:
            on_that_day = ends is not None and r.usable_from == ends
            if on_that_day and (ended_by is None or r.quantity > ended_by.quantity):
                ended_by = r

        # The order to chase is the one that ends the stop. Without it: the next delivery, or an
        # open order that has no date at all.
        order: OpenPoLine | None = None
        moves: list[date] = []
        chased = ended_by or delivery
        for o in now.orders:
            if chased is None:
                if order is None and o.ordered_qty > o.received_qty:
                    order = o
            elif (o.po_id, o.line_no, o.schedule_no) == (
                chased.po_id,
                chased.line_no,
                chased.schedule_no,
            ):
                order = o
        if order is not None:
            schedule = (order.po_id, order.line_no, order.schedule_no)
            entries = [p for p in day.promises if (p.po_id, p.line_no, p.schedule_no) == schedule]
            groups = promise_groups(entries)
            for number, group in enumerate(groups):
                # A typed date that was replaced on the same day was a correction, not a move.
                typed = (group[0].reply_id or "").startswith("T-")
                newer = groups[number + 1] if number + 1 < len(groups) else None
                if typed and newer is not None and newer[0].known_on == group[0].known_on:
                    continue
                # A split delivery is complete with its last part.
                split = [p.promised_date for p in group if p.quantity is not None]
                moves.append(max(split) if split else group[-1].promised_date)
        times_later = 0
        times_earlier = 0
        for earlier, later in pairwise(moves):
            if later > earlier:
                times_later += 1
            elif later < earlier:
                times_earlier += 1

        lines = {(o.po_id, o.line_no) for o in now.orders}
        work_orders: list[str] = []
        for need in now.balance.lacking:
            if need.day <= end and need.work_order_id not in work_orders:
                work_orders.append(need.work_order_id)
        items.append(
            ChaseItem(
                rank=1,
                material_id=material,
                material_name=names.get(material),
                unit=now.unit,
                stop_date=stop,
                first_work_order=work_orders[0] if work_orders else None,
                work_orders=tuple(work_orders),
                missing_qty=now.balance.missing if stop is not None else ZERO,
                missing_total=missing_total,
                ended_by=ended_by,
                undated_qty=now.undated,
                next_delivery=delivery,
                days_late=(ends - stop).days if stop is not None and ends is not None else None,
                supplier_id=order.supplier_id if order else None,
                supplier_name=order.supplier_name if order else None,
                buyer=order.buyer if order else None,
                first_promised=moves[0] if moves else None,
                times_later=times_later,
                times_earlier=times_earlier,
                overdue=bool(overdue),
                in_inspection_qty=now.inspection,
                lots=now.lots,
                state=state,
                previous_stop_date=stop_before,
                previous_missing_qty=old.balance.missing if old and stop_before else None,
                solved_reason=reason,
                stop_date_if_overdue_arrives=stop_if_arrives,
                next_party=party,
                counted=now.counted,
                days=now.balance.days,
                receipts=now.receipts,
                promises=tuple(p for p in day.promises if (p.po_id, p.line_no) in lines),
            )
        )

    # The first stop on top; then what has no reliable delivery; solved ones at the end.
    items.sort(
        key=lambda i: (
            i.stop_date or date.max,
            i.days_late is not None,
            -(i.days_late or 0),
            -len(i.work_orders),
            -(i.times_later + i.times_earlier),
            i.material_id,
        )
    )
    ranked = [item.model_copy(update={"rank": n}) for n, item in enumerate(items, start=1)]

    # What would happen without the goods in inspection that are counted on.
    waiting: list[ReleaseNeeded] = []
    for material, now in states.items():
        counting = tuple(lot for lot in now.lots if lot.counts)
        if not counting:
            continue
        ordered = [(r.usable_from, r.quantity) for r in now.receipts if r.usable_from]
        without = balance_of(now.on_hand, now.needs, ordered).stop_date
        stop = now.balance.stop_date
        if without is None or without > end or (stop is not None and stop <= without):
            continue
        waiting.append(
            ReleaseNeeded(
                material_id=material,
                material_name=names.get(material),
                unit=now.unit,
                quantity=sum((lot.quantity for lot in counting), ZERO),
                lots=counting,
                release_by=max(add_workdays(without, -1, settings), as_of),
                stop_date_if_not=without,
            )
        )
    waiting.sort(key=lambda w: (w.stop_date_if_not, w.material_id))

    in_list = [p.problem for p in day.problems]
    for u in undetermined:
        in_list += [p for p in u.problems if p not in in_list]
    needed = {n.material_id for n in day.snapshot.needs if n.required_qty > n.issued_qty}
    stopping = {i.material_id for i in ranked if i.stop_date is not None}
    without_stop = [
        Part(material_id=m, name=names.get(m) or m, unit=states[m].unit)
        for m in sorted((needed & states.keys()) - stopping)
    ]
    return ChaseList(
        as_of=as_of,
        previous_as_of=previous.snapshot.as_of if previous else None,
        data_origin=day.snapshot.data_origin,
        horizon_end=end,
        near_end=as_of + timedelta(days=settings.near_days),
        history_since=history_since,
        settings=settings,
        files=tuple(day.files),
        items=tuple(ranked),
        undetermined=tuple(undetermined),
        materials_checked=len(needed & states.keys()),
        without_stop=tuple(without_stop),
        waiting_release=tuple(waiting),
        count_conflicts=tuple(conflicts),
        problems=tuple(in_list),
    )
