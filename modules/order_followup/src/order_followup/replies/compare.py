# ruff: noqa: RUF001
"""Statements of a message against the open order lines. In doubt a line is UNCLEAR."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from followup_contracts import (
    DateBasis,
    Delivery,
    Difference,
    DifferenceField,
    LineResult,
    LineStatus,
    OpenPoLine,
    OtherSentence,
    PromisedDate,
    PromiseSource,
    ReplyComparison,
    ReplyLine,
    Topic,
)
from order_followup.replies import words as w
from order_followup.replies.facts import Part, Reading, blank_all, unit_class
from order_followup.replies.places import Scope
from order_followup.replies.read import LineKey, MessageReading, Statement

PRICE_FIELDS = (DifferenceField.PRICE, DifferenceField.CURRENCY)
TYPED = "（人工輸入）"  # the quote of a value that a person typed


def show(value: Decimal) -> str:
    return format(value.normalize(), "f")


def open_quantity(schedule: OpenPoLine) -> Decimal:
    return max(schedule.ordered_qty - schedule.received_qty, Decimal(0))


def plan(deliveries: list[tuple[date, Decimal]]) -> str:
    return "; ".join(f"{day.isoformat()} {show(quantity)}" for day, quantity in deliveries)


def ordered_deliveries(schedules: list[OpenPoLine]) -> tuple[Delivery, ...]:
    """The deliveries as the order has them, for words that say "as ordered"."""
    out = []
    for s in sorted(schedules, key=lambda s: (s.due_date, s.schedule_no)):
        quantity = open_quantity(s)
        out.append(Delivery(promised_date=s.due_date, quantity=quantity, basis=DateBasis.ARRIVAL))
    return tuple(out)


def topics_of(quotes: list[str], day_in_doubt: bool) -> tuple[Topic, ...]:
    """What the unclear words are about, for the question to the supplier."""
    topics = []
    for quote in quotes:
        text = w.plain(quote)
        found = []
        if w.CANCEL.search(blank_all(text, w.POLITE)):
            found.append(Topic.CANCEL)
        about_price = w.PRICE_WORD.search(text) or w.MONEY.search(text) or w.PERCENT.search(text)
        if about_price or w.PRICE_CHANGE.search(text):
            found.append(Topic.PRICE)
        if w.FIELD_WORDS["QUANTITY"].search(text) or w.MISSING_QUANTITY_WORDS.search(text):
            found.append(Topic.QUANTITY)
        about_day = w.FIELD_WORDS["DATE"].search(text) or w.ARRIVAL.search(text)
        about_day = about_day or w.DITTO.search(text) or re.search(r"交貨|deliver", text, re.I)
        if about_day or w.SHIPMENT.search(text) or w.LATER.search(text) or w.EARLIER.search(text):
            found.append(Topic.DATE)
        topics += found
    if day_in_doubt and Topic.CANCEL not in topics:
        topics.append(Topic.DATE)
    if not topics and quotes:
        topics.append(Topic.OTHER)
    return tuple(topic for topic in Topic if topic in topics)


def compare_line(schedules: list[OpenPoLine], readings: list[Reading]) -> LineResult:
    """One order line with all its delivery schedules against all that was said about it."""
    schedules = sorted(schedules, key=lambda s: (s.due_date, s.schedule_no))
    first = schedules[0]
    total = sum((open_quantity(s) for s in schedules), Decimal(0))
    ordered = sum((s.ordered_qty for s in schedules), Decimal(0))
    same: set[str] = set()
    unclear: list[str] = []
    parts: list[Part] = []
    new_day = any(
        p.day and p.day != first.due_date and p.basis is DateBasis.ARRIVAL
        for r in readings
        for p in r.parts
    )
    for reading in readings:
        same |= reading.same
        if reading.announces and new_day:
            continue  # "Item 2 is delayed. New arrival date: 3/24."
        unclear += reading.unclear
        parts += reading.parts
    quote = readings[0].quote
    giving = [r.quote for r in readings if r.parts or r.says_price()]
    all_words = " / ".join(dict.fromkeys(giving)) or quote  # every value stands in the quote
    if all(r.is_empty() for r in readings):
        unclear.append(quote)  # the line is named, and nothing was understood

    # 1. A day that only says when the goods leave is no arrival date.
    kept: list[Part] = []
    has_arrival = any(p.day and p.basis is DateBasis.ARRIVAL for p in parts)
    for part in parts:
        if part.basis is DateBasis.SHIPMENT and has_arrival:
            continue
        agreed = (
            part.day == first.due_date and len(schedules) == 1 and same & {"DATE", "DAY_AGREED"}
        )
        if part.basis is DateBasis.UNKNOWN and part.day and agreed:
            part = Part(part.day, part.quantity, DateBasis.ARRIVAL, part.quote, part.unit)
        elif part.day and part.basis is not DateBasis.ARRIVAL:
            unclear.append(part.quote)
        if part.unit is not None and part.unit != unit_class(first.unit):
            unclear.append(part.quote)  # "5 boxes" of a material ordered in pieces
        repeated = any(k.day == part.day and k.quantity == part.quantity for k in kept)
        if not repeated:
            kept.append(part)
    parts = kept

    # 2. A date in one sentence and its quantity in another one belong together.
    days = [p for p in parts if p.day is not None]
    loose = [p for p in parts if p.day is None and p.quantity is not None]
    if len(loose) > 1:
        loose = [p for p in loose if p.quantity not in (total, ordered)]
    if len(loose) > 1:
        unclear += [p.quote for p in loose]
    bare = [p for p in days if p.quantity is None and not p.rest]
    for part in bare:
        if len(days) > 1 and any(p.day == part.day and p is not part for p in days):
            days.remove(part)
    if len(days) == 1 and len(loose) == 1 and days[0].quantity is None:
        days[0] = Part(days[0].day, loose[0].quantity, days[0].basis, days[0].quote, loose[0].unit)
        quantity_quote = loose[0].quote
        loose = []
    else:
        quantity_quote = (days or loose or [Part(None, None, DateBasis.UNKNOWN, quote)])[0].quote
        said = sum((p.quantity for p in days if p.quantity is not None), Decimal(0))
        loose = [p for p in loose if not days or p.quantity != said]
        if days and loose:
            unclear += [p.quote for p in loose]

    # 3. "The balance on 1/25": the rest of the order.
    rests = [p for p in parts if p.rest]
    if rests:
        whole = next((r.total for r in readings if r.total is not None), total)
        others = sum((p.quantity for p in parts if p.quantity is not None), Decimal(0))
        if len(rests) == 1 and Decimal(0) < others < whole:
            rests[0].quantity = whole - others
        else:
            unclear += [p.quote for p in rests]

    # 4. Date and quantity.
    differences: list[Difference] = []
    replied = sorted((p for p in days if p.day), key=lambda p: p.day or date.max)
    complete = [(p.day, p.quantity) for p in replied if p.day and p.quantity is not None]
    planned = [(s.due_date, open_quantity(s)) for s in schedules]
    date_known = "DATE" in same
    moves_the_other_way = False
    hardly = False  # the quantity does not fit this line at all
    if len(schedules) == 1 and len(replied) == 1 and replied[0].day:
        direction = next((r.moves for r in readings if r.moves), 0)
        if (replied[0].day - first.due_date).days * direction < 0 or (
            direction and replied[0].day == first.due_date
        ):
            unclear.append(replied[0].quote)  # "postponed" to the old date or an earlier one
            moves_the_other_way = True
    typed = any(r.typed for r in readings)
    amounts = [p.quantity for p in [*replied, *loose] if p.quantity is not None]
    if amounts and not typed:
        said_in_all = sum(amounts, Decimal(0))
        if said_in_all * 10 < total or said_in_all > max(total, ordered) * 10:
            unclear += [p.quote for p in [*replied, *loose]]  # hardly this order line
            hardly = True
    if len(schedules) > 1 and loose and not replied:
        unclear += [p.quote for p in loose if p.quantity not in (total, ordered)]  # on which day?
    elif len(replied) > 1 or (len(schedules) > 1 and replied):
        if len(complete) < len(replied):
            unclear += [p.quote for p in replied]  # which quantity on which day?
        elif complete == planned:
            date_known = True
        else:
            words = " / ".join(dict.fromkeys(p.quote for p in replied))
            field = DifferenceField.SPLIT
            differences.append(
                Difference(field=field, ordered=plan(planned), replied=plan(complete), quote=words)
            )
            total_replied = sum((quantity for _, quantity in complete), Decimal(0))
            if total_replied not in (total, ordered) and not typed:  # typed: one decision
                differences.append(
                    Difference(
                        field=DifferenceField.QUANTITY,
                        ordered=show(total),
                        replied=show(total_replied),
                        quote=words,
                    )
                )
    else:
        if replied and replied[0].day:
            date_known = True
            moved = (replied[0].day - first.due_date).days
            if moved:
                differences.append(
                    Difference(
                        field=DifferenceField.DATE,
                        ordered=first.due_date.isoformat(),
                        replied=replied[0].day.isoformat(),
                        quote=replied[0].quote,
                        days=moved,
                    )
                )
        quantity = next((p.quantity for p in [*replied, *loose] if p.quantity is not None), None)
        if quantity is not None and quantity not in (total, ordered):
            differences.append(
                Difference(
                    field=DifferenceField.QUANTITY,
                    ordered=show(total),
                    replied=show(quantity),
                    quote=quantity_quote,
                )
            )
    if unclear:
        differences = []  # the words are shown; a value in doubt is not offered for acceptance

    # 5. Price. An uncertain date does not hide a certain new price, and the other way round.
    in_doubt = bool(unclear)
    topics = set(topics_of(unclear, any(p.day for p in replied)) if unclear else ())
    for reading in readings:
        if reading.price_unclear:
            topics |= {Topic.PRICE, *topics_of(reading.price_unclear, False)} - {Topic.DATE}
    suggested_price: Decimal | None = None
    for reading in readings:
        unclear += reading.price_unclear
    prices: set[Decimal] = set()
    for reading in readings:
        if not reading.says_price() and reading.currency is None:
            continue
        if first.unit_price is None:
            unclear.append(reading.price_quote)  # nothing to compare with
            continue
        price = first.unit_price
        if reading.price is not None:
            price = reading.price
            if reading.price_per is not None:
                price = price / reading.price_per * first.price_per
        elif reading.price_percent is not None:
            price = price * (1 + reading.price_percent / 100)
        elif reading.price_by is not None:
            price = price + reading.price_by
        price = round(price, 6)
        if not reading.price_certain:
            all_understood = all(r.may_suggest for r in readings) and not reading.from_later
            if reading.price is not None and all_understood and price != first.unit_price:
                suggested_price = Decimal(show(price))
            continue
        other_currency = reading.currency and reading.currency != first.currency
        if (
            not typed
            and not other_currency
            and abs(price - first.unit_price) * 2 > first.unit_price
        ):
            unclear.append(reading.price_quote)  # another price base, or a slip
            continue
        if price != first.unit_price and price not in prices:
            prices.add(price)
            differences.append(
                Difference(
                    field=DifferenceField.PRICE,
                    ordered=show(first.unit_price),
                    replied=show(price),
                    quote=reading.price_quote,
                    amount=round((price - first.unit_price) / first.price_per * total, 2),
                    from_later=reading.from_later,
                )
            )
        if reading.currency and first.currency and reading.currency != first.currency:
            differences.append(
                Difference(
                    field=DifferenceField.CURRENCY,
                    ordered=first.currency,
                    replied=reading.currency,
                    quote=reading.price_quote,
                )
            )
    if len(prices) > 1:
        differences = [d for d in differences if d.field is not DifferenceField.PRICE]
        unclear += [r.price_quote for r in readings if r.says_price()]
    single: dict[DifferenceField, Difference] = {}
    for difference in differences:
        single.setdefault(difference.field, difference)

    # 6. SAME only if the message says so, and at least for the date.
    shown = {d.quote for d in single.values()}
    not_read = []
    for r in readings:
        if r.leftover and r.quote not in shown and not (r.announces and new_day):
            not_read.append(r.quote)
    if not single and not unclear and not date_known:
        not_read.append(quote)
    unclear += not_read
    if not_read:
        topics |= set(topics_of(not_read, False))
    elif unclear and not topics:
        topics.add(Topic.PRICE)  # another price base, or a price the order does not have
    if single:
        status = LineStatus.CHANGED
    elif unclear:
        status = LineStatus.UNCLEAR
    else:
        status = LineStatus.SAME
    deliveries = []
    for part in [*replied, *loose]:
        deliveries.append(
            Delivery(promised_date=part.day, quantity=part.quantity, basis=part.basis)
        )

    # 7. A value was read, and only its meaning or a word beside it is in doubt: then the person
    #    can confirm it with one click.
    suggested: tuple[Delivery, ...] = ()
    one_plan = bool(replied) and len(complete) == len(replied)
    one_plan = one_plan or (len(replied) == 1 and len(schedules) == 1)
    on_the_way = any(p.basis is DateBasis.SHIPMENT for p in replied)
    not_fixed = loose or on_the_way or moves_the_other_way or hardly
    not_fixed = not_fixed or not all(r.may_suggest for r in readings)
    words_of_doubt = blank_all(w.plain(" ".join(unclear)), w.NO_CHANGE)
    may_change = w.CHANGE.search(words_of_doubt) or w.NEGATION.search(words_of_doubt)
    if (in_doubt or not_read) and not not_fixed and Topic.CANCEL not in topics:
        if one_plan:
            suggested = tuple(deliveries)
        elif not replied and date_known and not may_change:
            suggested = ordered_deliveries(schedules)
    if status is not LineStatus.UNCLEAR and not in_doubt:
        suggested = ()

    # 8. Days in the unclear words: the person is asked what they mean. Not if the words refuse
    #    a day, leave one out or ask.
    mentioned: list[date] = []
    if status is LineStatus.UNCLEAR and not refuses_or_asks(unclear):
        mentioned = sorted({day for r in readings for day in r.mentioned})
    return LineResult(
        po_id=first.po_id,
        line_no=first.line_no,
        material_id=first.material_id,
        status=status,
        differences=tuple(single.values()),
        deliveries=tuple(deliveries),
        quote=all_words,
        unclear=tuple(dict.fromkeys(unclear)),
        topics=tuple(topic for topic in Topic if topic in topics),
        suggested=suggested,
        suggested_price=suggested_price,
        mentioned_days=tuple(mentioned),
    )


def refuses_or_asks(quotes: list[str]) -> bool:
    text = blank_all(w.plain(" ".join(quotes)), w.WITHOUT_TAX)
    text = blank_all(blank_all(text, w.POLITE), w.NO_CHANGE)
    patterns = (w.NEGATION, w.QUESTION, w.CANCEL, w.NOT_THIS_DAY, w.CONDITION_BESIDE_DAY)
    return any(pattern.search(text) for pattern in patterns)


def compare_message(
    message_id: str, supplier_id: str, own: list[OpenPoLine], message: MessageReading
) -> tuple[ReplyComparison, list[list[LineKey]]]:
    """All open lines of the supplier; and for each reading not assigned the lines that fit."""
    schedules: dict[LineKey, list[OpenPoLine]] = {}
    for order in own:
        schedules.setdefault((order.po_id, order.line_no), []).append(order)

    specific: dict[LineKey, list[Reading]] = {}
    wide: list[Statement] = []
    not_assigned: list[ReplyLine] = []
    candidates: list[list[LineKey]] = []
    doubtful: set[LineKey] = set()  # a statement not assigned yet may mean this line
    for s in message.statements:
        if s.scope is Scope.LINE and s.po_id and s.line_no:
            specific.setdefault((s.po_id, s.line_no), []).append(s.reading)
        elif s.scope is Scope.OPEN:
            not_assigned.append(to_reply_line(s))
            candidates.append(s.candidates)
            doubtful |= set(s.candidates)
        else:
            wide.append(s)
    named_orders = {s.po_id for s in message.statements if s.po_id}

    lines: list[LineResult] = []
    used: set[int] = set()  # the readings that were compared with a line
    for key in sorted(schedules):
        readings = list(specific.get(key, []))
        said_day = any(p.day for r in readings for p in r.parts)
        for s in wide:
            covered = s.po_id == key[0] and (s.scope is not Scope.OTHERS or key not in specific)
            if s.scope is Scope.ALL_ORDERS:
                covered = True
            elif s.scope is Scope.OTHER_ORDERS:
                covered = key[0] not in named_orders
            if readings and all(x.is_empty() for x in specific.get(key, [])) and key in specific:
                covered = False  # "all as ordered except item 3": of item 3 nothing is known
            if not covered:
                continue
            r = s.reading
            if s.scope is Scope.ORDER and (r.parts or r.says_price()):
                # The order has several lines, and the words do not say "all".
                if not said_day:
                    alone = not any(o.code == "DATE" for o in message.other_sentences)
                    doubtful_part = Reading(quote=r.quote, parts=r.parts, unclear=[r.quote])
                    doubtful_part.mentioned = r.mentioned
                    doubtful_part.may_suggest = alone and r.may_suggest
                    readings.append(doubtful_part)
                    used.add(id(r))
            elif any(p.quantity is not None for p in r.parts):
                readings.append(Reading(quote=r.quote, unclear=[r.quote], may_suggest=False))
                used.add(id(r))
            elif said_day and not r.says_price():
                continue  # the line has its own date
            elif r.same and not (r.parts or r.unclear or r.price_unclear) and key in doubtful:
                continue  # "the rest as ordered" while it is open which line is meant before
            else:
                readings.append(r)
                used.add(id(r))
        if readings:
            lines.append(compare_line(schedules[key], readings))
        else:
            lines.append(
                LineResult(
                    po_id=key[0],
                    line_no=key[1],
                    material_id=schedules[key][0].material_id,
                    status=LineStatus.NOT_MENTIONED,
                )
            )
    # A subject like "PO-1 delay" is explained if the text tells something new about a line.
    news = any(line.status in (LineStatus.CHANGED, LineStatus.UNCLEAR) for line in lines)
    loose = list(message.loose)
    if message.topic and not news and not not_assigned and not message.warnings:
        loose.append(message.topic)

    # What is not understood and tied to no line may take back every confirmation.
    for i, line in enumerate(lines):
        if loose and line.status is LineStatus.SAME:
            topics = topics_of(loose[:5], False)
            update: dict[str, Any] = {
                "status": LineStatus.UNCLEAR,
                "unclear": tuple(loose[:5]),
                "topics": topics,
            }
            days = {d.promised_date for d in line.deliveries if d.promised_date is not None}
            if not refuses_or_asks(loose):
                update["mentioned_days"] = tuple(sorted(days))
            lines[i] = line.model_copy(update=update)
        elif loose and line.status is LineStatus.UNCLEAR:
            # Words that are not understood may speak of this line, too: nothing is suggested.
            nothing: dict[str, Any] = {"suggested": (), "suggested_price": None}
            if refuses_or_asks(loose):
                nothing["mentioned_days"] = ()
            lines[i] = line.model_copy(update=nothing)

    # Nothing is passed over: what no line shows stands among the other sentences.
    shown = [quote for line in lines for quote in (*line.unclear, line.quote or "")]
    shown += [d.quote for line in lines for d in line.differences]
    shown += [s.quote for s in message.other_sentences] + [x.quote for x in message.warnings]
    shown += [r.quote for r in not_assigned] + message.missing_attachments
    not_shown = loose
    for s in wide:
        r = s.reading
        says_more = r.leftover or r.unclear or r.price_unclear or r.parts or r.says_price()
        if id(r) not in used and says_more:
            not_shown.append(r.quote)
    others = list(message.other_sentences)
    for i, sentence in enumerate(others):
        if sentence.code in ("NOT_READ", "NOT_UNDERSTOOD") and w.CANCEL.search(
            w.plain(sentence.quote)
        ):
            others[i] = sentence.model_copy(update={"code": "CANCEL"})
    for quote in dict.fromkeys(not_shown):
        if not any(quote in words for words in shown):  # `shown` may join several quotes
            code = "CANCEL" if w.CANCEL.search(w.plain(quote)) else "NOT_UNDERSTOOD"
            others.append(OtherSentence(quote=quote, code=code))

    comparison = ReplyComparison(
        message_id=message_id,
        supplier_id=supplier_id,
        lines=tuple(lines),
        not_assigned=tuple(not_assigned),
        other_sentences=tuple(others),
        old_text=message.old_text,
        missing_attachments=tuple(message.missing_attachments),
        warnings=tuple(message.warnings),
    )
    return comparison, candidates


def to_reply_line(statement: Statement) -> ReplyLine:
    """What the contract cannot hold (per cent, price base, "the balance") goes to `unclear`."""
    r = statement.reading
    unclear = [*r.unclear, *r.price_unclear]
    not_held = r.price_percent is not None or r.price_by is not None or r.price_per is not None
    if not_held or any(p.rest or p.unit == "OTHER" for p in r.parts):
        unclear.append(r.quote)
    deliveries = []
    for p in r.parts:
        deliveries.append(Delivery(promised_date=p.day, quantity=p.quantity, basis=p.basis))
    return ReplyLine(
        po_id=statement.po_id,
        line_no=statement.line_no,
        material_id=statement.material_id,
        deliveries=tuple(deliveries),
        unit_price=r.price,
        currency=r.currency,
        confirmed_unchanged="DATE" in r.same and not r.parts,
        quote=r.quote,
        unclear=tuple(dict.fromkeys(unclear)),
    )


def assign_line(
    schedules: list[OpenPoLine], present: LineResult | None, reply: ReplyLine
) -> LineResult:
    """A person says which order line the words mean."""
    reading = Reading(
        quote=reply.quote,
        price=reply.unit_price,
        currency=reply.currency,
        price_quote=reply.quote,
        price_certain=not reply.unclear,
        same={"DATE"} if reply.confirmed_unchanged else set(),
        unclear=list(reply.unclear),
    )
    for d in reply.deliveries:
        reading.parts.append(Part(d.promised_date, d.quantity, d.basis, reply.quote))
        if d.promised_date is not None and d.basis is not DateBasis.SHIPMENT:
            reading.mentioned.append(d.promised_date)
    result = compare_line(schedules, [reading])
    if present is None or present.status in (LineStatus.NOT_MENTIONED, LineStatus.SAME):
        return result

    # The message already said something else about this line: both stay visible.
    fields = {d.field for d in present.differences} | {d.field for d in result.differences}
    both_days = present.deliveries and result.deliveries
    if both_days or len(fields) < len(present.differences) + len(result.differences):
        words = [present.quote or "", *present.unclear, reply.quote]
        conflict = Topic.DATE if both_days else Topic.PRICE
        return LineResult(
            po_id=result.po_id,
            line_no=result.line_no,
            material_id=result.material_id,
            status=LineStatus.UNCLEAR,
            deliveries=(*present.deliveries, *result.deliveries),
            quote=reply.quote,
            unclear=tuple(dict.fromkeys(word for word in words if word)),
            topics=tuple(t for t in Topic if t in (*present.topics, *result.topics, conflict)),
        )
    differences = (*present.differences, *result.differences)
    unclear = tuple(dict.fromkeys((*present.unclear, *result.unclear)))
    return LineResult(
        po_id=result.po_id,
        line_no=result.line_no,
        material_id=result.material_id,
        status=LineStatus.CHANGED if differences else LineStatus.UNCLEAR,
        differences=differences,
        deliveries=present.deliveries or result.deliveries,
        quote=present.quote or reply.quote,
        unclear=unclear,
        topics=tuple(t for t in Topic if t in (*present.topics, *result.topics)),
        suggested=present.suggested or result.suggested,
        suggested_price=present.suggested_price or result.suggested_price,
        mentioned_days=() if differences else present.mentioned_days or result.mentioned_days,
    )


def correct_line(
    schedules: list[OpenPoLine],
    present: LineResult,
    deliveries: list[Delivery],
    unit_price: Decimal | None,
    by: str | None = None,
) -> LineResult:
    """A person typed what the message means. A typed day is an arrival day.

    `by` is None if the person only confirmed what the program suggested."""
    quote = present.quote or TYPED
    reading = Reading(quote=quote, price=unit_price, price_quote=quote, same={"DATE"}, typed=True)
    for d in deliveries:
        basis = d.basis
        if basis is DateBasis.UNKNOWN:
            basis = DateBasis.ARRIVAL
        reading.parts.append(Part(d.promised_date, d.quantity, basis, quote))
    result = compare_line(schedules, [reading])
    differences = [d.model_copy(update={"corrected_by": by}) for d in result.differences]

    # What the person did not touch stays: words about the price, or those about the delivery.
    about_price = [q for q in present.unclear if Topic.PRICE in topics_of([q], False)]
    price_open = Topic.PRICE in present.topics
    suggested_price = present.suggested_price
    if deliveries:
        old = present.differences if unit_price is None else ()
        differences += [d for d in old if d.field in PRICE_FIELDS]
        unclear = list(result.unclear)
        topics = set(result.topics)
        if price_open and unit_price is None:
            unclear += about_price or present.unclear
            topics.add(Topic.PRICE)
        else:
            suggested_price = None
        known = result.deliveries
        suggested = result.suggested
    else:
        differences = [d for d in present.differences if d.field not in PRICE_FIELDS] + differences
        topics = set(present.topics) - {Topic.PRICE}
        unclear = list(present.unclear)
        if price_open and not topics:
            unclear = []  # only the price was open
        suggested_price = None
        known = present.deliveries
        suggested = present.suggested

    if differences:
        status = LineStatus.CHANGED
    elif unclear:
        status = LineStatus.UNCLEAR
    elif deliveries or known or present.status is LineStatus.SAME:
        status = LineStatus.SAME
    else:
        status = LineStatus.NOT_MENTIONED
    return present.model_copy(
        update={
            "status": status,
            "differences": tuple(differences),
            "deliveries": known,
            "quote": quote,
            "unclear": tuple(dict.fromkeys(unclear)),
            "topics": tuple(topic for topic in Topic if topic in topics),
            "suggested": suggested,
            "suggested_price": suggested_price,
            "mentioned_days": () if deliveries else present.mentioned_days,
        }
    )


def promises_for(
    schedules: list[OpenPoLine],
    line: LineResult,
    accepted: set[DifferenceField],
    known_on: date,
    newest: Callable[[OpenPoLine], date],
    reply_id: str,
    entered_by: str | None = None,
    erp_open: Callable[[OpenPoLine], Decimal] = open_quantity,
) -> list[PromisedDate]:
    """The dates and quantities a person accepted, for each delivery schedule of the line.

    `newest`: the date known today, which may be a date accepted before and not yet in the ERP.
    `erp_open`: what is open in the ERP. `schedules` may show less: a part without a date.
    """
    schedules = sorted(schedules, key=lambda s: (s.due_date, s.schedule_no))
    first = schedules[0]
    entries: list[tuple[int, date, Decimal | None]] = []
    if DifferenceField.SPLIT in accepted:
        # The deliveries fill the schedules one after the other.
        left = [open_quantity(s) for s in schedules]
        for d in line.deliveries:
            quantity = d.quantity or Decimal(0)
            if d.promised_date is None:
                continue
            for i, schedule in enumerate(schedules):
                last = i == len(schedules) - 1
                part = quantity if last else min(quantity, left[i])
                if part > 0:
                    entries.append((schedule.schedule_no, d.promised_date, part))
                    left[i] = max(left[i] - part, Decimal(0))
                    quantity -= part
        filled = {number for number, _, _ in entries}
        for s in schedules:
            if s.schedule_no not in filled:
                entries.append((s.schedule_no, newest(s), Decimal(0)))  # nothing comes any more
    elif len(schedules) == 1 and line.deliveries:
        said = line.deliveries[0]
        day = said.promised_date if DifferenceField.DATE in accepted else None
        quantity = open_quantity(first)
        if DifferenceField.QUANTITY in accepted and said.quantity is not None:
            if said.quantity != quantity:
                day = day or newest(first)
            quantity = said.quantity
        if day is not None:
            # Without a quantity the date is for everything open. A part must say how much it is,
            # otherwise the pieces without a date would get this date too.
            whole = quantity >= erp_open(first)
            entries.append((first.schedule_no, day, None if whole else quantity))
    out = []
    for schedule_no, day, quantity_said in entries:
        out.append(
            PromisedDate(
                po_id=line.po_id,
                line_no=line.line_no,
                schedule_no=schedule_no,
                known_on=known_on,
                promised_date=day,
                quantity=quantity_said,
                source=PromiseSource.SUPPLIER_REPLY,
                entered_by=entered_by,
                reply_id=reply_id,
            )
        )
    return out
