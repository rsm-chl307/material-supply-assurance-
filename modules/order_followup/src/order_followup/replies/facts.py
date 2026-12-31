# ruff: noqa: RUF001
"""What a piece of a message says about the delivery it speaks of: dates, quantities, a price."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from followup_contracts import DateBasis
from order_followup.replies import words as w
from order_followup.replies.dates import FoundDate, chinese_number
from order_followup.replies.places import BLANK

THOUSANDS = {"千": 1000, "仟": 1000, "k": 1000, "m": 1000, "thousand": 1000, "百": 100}
THOUSANDS |= {"hundred": 100, "萬": 10000, "1000": 1000, "10000": 10000, "100": 100}
ALL_FIELDS = {"DATE", "QUANTITY", "PRICE"}


@dataclass
class Part:
    """One delivery as the message tells it."""

    day: date | None
    quantity: Decimal | None
    basis: DateBasis
    quote: str
    unit: str | None = None
    rest: bool = False  # "the balance": the program calculates the quantity


@dataclass
class Reading:
    quote: str
    parts: list[Part] = field(default_factory=list)
    total: Decimal | None = None
    price: Decimal | None = None
    price_per: Decimal | None = None  # None: not said, so the same base as in the order
    price_percent: Decimal | None = None
    price_by: Decimal | None = None
    currency: str | None = None
    price_quote: str = ""
    price_certain: bool = True
    same: set[str] = field(default_factory=set)
    weak: bool = False  # only "OK" or "no problem", without saying what
    unclear: list[str] = field(default_factory=list)
    price_unclear: list[str] = field(default_factory=list)  # in doubt is only the price
    leftover: str = ""  # words that are not understood: they may change what stands beside them
    price_named: bool = False  # the clause of the price names the line itself
    moves: int = 0  # 1: "postponed", -1: "brought forward"
    typed: bool = False  # by a person, so an unusual value is meant
    from_later: bool = False  # the price holds for later orders
    announces: bool = False  # only "is delayed": the day may stand in another sentence
    mentioned: list[date] = field(default_factory=list)  # days in the words, whatever they mean
    may_suggest: bool = True  # False: the words themselves say that the day is not fixed

    def says_price(self) -> bool:
        return any(v is not None for v in (self.price, self.price_percent, self.price_by))

    def is_empty(self) -> bool:
        doubts = self.unclear or self.price_unclear
        return not (self.parts or self.same or doubts or self.currency or self.says_price())


def blank(text: str, start: int, end: int) -> str:
    return text[:start] + BLANK * (end - start) + text[end:]


def blank_all(text: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda m: BLANK * len(m[0]), text)


def unexplained(text: str, beside_value: bool = False) -> str:
    """The words of `text` that are not known. What was read is blanked out by the caller."""
    known = [w.POLITE, w.REASON, w.NO_CHANGE, w.CONFIRM, w.HARMLESS]
    if beside_value:
        known = [w.POLITE, w.REASON, w.ANOTHER, w.NOT_QUANTITY, w.DURATION, w.NO_CHANGE, w.CONFIRM]
        known += [w.BESIDE_VALUE, w.HARMLESS]
    requests = [m[0] for m in w.REQUEST.finditer(text)]
    for pattern in known:
        text = blank_all(text, pattern)
    return " ".join(requests + re.findall(r"[^\W_]+", text))


def number(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def unit_class(text: str | None) -> str | None:
    if text is None:
        return None
    for name, pattern in w.UNITS.items():
        if re.fullmatch(pattern, text, re.IGNORECASE):
            return name
    return text.upper()


def read_facts(
    text: str,
    quote: str,
    dates: list[FoundDate],
    question: bool,
    around: str,
    heading: DateBasis,
    received_on: date,
) -> Reading:
    """`text` is plain and its order numbers and dates are blanked out.

    `dates` count from the start of `text`. `around` is the whole sentence, `heading` what a
    heading above said about the dates.
    """
    reading = Reading(quote=quote)
    if question:
        # A question or a proposal is no promise; the person reads it.
        days = [d.value.isoformat() for d in dates if d.value and d.in_words]
        reading.unclear.append(quote + (f" ({', '.join(days)})" if days else ""))
        return reading

    # A number is taken whole or not at all. "7,65" beside a currency is a decimal comma, which
    # the person confirms; everything else that is no usual number is not read.
    as_written = text
    price_words = w.PRICE_WORD.search(text) or w.CURRENCY.search(text) or w.MONEY.search(text)
    for odd in w.ODD_NUMBER.finditer(as_written):
        if re.fullmatch(w.NUM, odd[0]):
            continue
        if price_words and w.DECIMAL_COMMA.fullmatch(odd[0]):
            text = text[: odd.start()] + odd[0].replace(",", ".") + text[odd.end() :]
            reading.price_unclear.append(quote)
            reading.price_certain = False
        elif price_words:
            text = blank(text, odd.start(), odd.end())
            reading.price_unclear.append(quote)
            reading.may_suggest = False
        elif "," in odd[0] or "." in odd[0]:
            text = blank(text, odd.start(), odd.end())
            reading.unclear.append(quote)
            reading.may_suggest = False

    # Several prices, or a price for a certain quantity: which one holds is a question.
    prices = 0
    quantities_said = 0
    without_base = blank_all(text, w.PRICE_BASE)
    for figure in re.finditer(r"(?<![\d.a-z])" + w.NUM, without_base, re.IGNORECASE):
        if re.match(r"\s?" + w.UNIT, without_base[figure.end() :], re.IGNORECASE):
            quantities_said += 1
        elif not w.PERCENT.match(without_base, figure.start()):
            prices += 1
    changed = quantities_said < 2 and w.PRICE_MOVES.search(text)
    several = prices > 1 and quantities_said > 0 and not changed
    if price_words and prices and (several or w.SCALE.search(without_base)):
        reading.price_quote = quote
        reading.price_unclear.append(quote)
        reading.unclear.append(quote)
        reading.may_suggest = False
        return reading
    is_discount = w.DISCOUNT.search(text)
    if is_discount:
        text = blank_all(blank_all(text, w.PERCENT), w.DISCOUNT)
        reading.price_quote = quote
        reading.price_unclear.append(quote)
        reading.may_suggest = False

    whole_text = text
    text = blank_all(blank_all(text, w.POLITE), w.REASON)
    unread = text  # what is understood below is blanked out; the rest is `leftover`
    # "3/25, the price changes to 15": this change says nothing about the day.
    around = blank_all(blank_all(around, w.POLITE), w.PRICE_CLAUSE)
    no_dates = text  # the caller blanked the dates out, too; prices follow below

    # 1. Clauses. A comma inside a number does not end one.
    borders = [0]
    for m in re.finditer(
        r"，|;|\(|\)|,(?!\d)|\n|\bbut\b|但|\bhowever\b|(?<=[元片個支件\d\x01])、(?=\s*(?:數量|單價|價格|交期|到貨|日期))",
        no_dates,
    ):
        borders += [m.start(), m.end()]
    borders.append(len(text))
    clauses = [(a, b) for a, b in zip(borders[::2], borders[1::2], strict=True) if b > a]

    # 2. The price. Its numbers are blanked out, so they cannot be taken for a quantity.
    price_clauses = []
    for a, b in clauses:
        clause = no_dates[a:b]
        condition = w.OTHER_SENTENCES[0][1].search(clause) or w.OTHER_SENTENCES[1][1].search(clause)
        percent = w.PERCENT.search(clause)
        percent_of_price = percent and (w.UP.search(clause) or w.DOWN.search(clause))
        money = w.MONEY.search(clause)
        if condition or w.AMOUNT.search(clause):
            if money or condition:
                clause = re.sub(w.NUM, lambda m: BLANK * len(m[0]), clause)
                no_dates = no_dates[:a] + clause + no_dates[b:]
            continue
        if not (w.PRICE_WORD.search(clause) or money or percent_of_price):
            if percent:
                reading.unclear.append(quote)  # "80% on 1/18"
                reading.may_suggest = False
                no_dates = blank(no_dates, a + percent.start(), a + percent.end())
            continue
        price_clauses.append((a, b))
        without_dates = clause
        for d in dates:
            if a <= d.start < b:
                without_dates = blank(without_dates, d.start - a, min(d.end, b) - a)
        effective = any(a <= d.start < b for d in dates) and re.search(
            r"起|生效|\bfrom\b|\beffective\b|\bstarting\b|\bas of\b", clause, re.IGNORECASE
        )
        reading.from_later = bool(w.FROM_LATER.search(clause) or effective)
        reading.price_named = bool(re.search(BLANK, without_dates))
        whole_clause = clause
        reading.price_quote = quote
        currency = w.CURRENCY.search(clause)
        if currency:
            for code, pattern in w.CURRENCIES.items():
                if re.fullmatch(pattern, currency[1], re.IGNORECASE):
                    reading.currency = code
        base = w.PRICE_BASE.search(clause)
        each = w.PRICE_EACH.search(clause)
        if base:
            reading.price_per = Decimal(THOUSANDS[base[1].lower().replace(",", "")])
            clause = blank(clause, base.start(), base.end())
        elif each:
            reading.price_per = Decimal(1)
            clause = blank(clause, each.start(), each.end())
        if percent:
            clause = blank(clause, percent.start(), percent.end())
        numbers = []
        for m in re.finditer(r"(?<![\d.a-z])" + w.NUM, clause, re.IGNORECASE):
            unit_after = re.match(r"\s?" + w.UNIT, clause[m.end() :], re.IGNORECASE)
            if not unit_after:
                numbers.append(m)
        to = list(w.PRICE_TO.finditer(clause))
        by = w.PRICE_BY.search(clause)
        if to:
            reading.price = number(to[-1][1])
        elif by:
            sign = -1 if w.DOWN.search(by[0]) else 1
            if not w.DOWN.search(by[0]) and not w.UP.search(by[0]) and w.DOWN.search(clause):
                sign = -1  # "reduced by 3"
            reading.price_by = sign * number(by[1])
        elif len(numbers) == 1:
            reading.price = number(numbers[0][0])
        elif percent:
            size = Decimal(percent[2]) if percent[2] else Decimal(0)
            if percent[3]:
                size = Decimal(
                    chinese_number(percent[3]) if not percent[3][0].isdigit() else percent[3]
                )
            down = percent[1] == "-" or (w.DOWN.search(clause) and not w.UP.search(clause))
            up = percent[1] == "+" or w.UP.search(clause)
            if down or up:
                reading.price_percent = -size if down else size
            else:
                reading.price_unclear.append(quote)
        elif len(numbers) > 1:
            reading.price_unclear.append(quote)
        # Certain is only a price whose words are all understood: "+3" and "one piece 3 dearer"
        # name no price, and nobody knows whether the price of the order includes the tax.
        difference = re.search(r"[+-]\s?" + w.ANY_MONEY + r"?\s?\d", whole_clause)
        if difference and not percent and not by:
            reading.price = None
            reading.price_unclear.append(quote)
        if by and not money:
            reading.price_by = None
            reading.price_unclear.append(quote)
        strange = blank_all(blank_all(whole_clause, w.MONEY), w.FROM_LATER)
        for beside in (w.PRICE_BASE, w.PRICE_EACH, w.PERCENT, w.PRICE_BESIDE, w.CURRENCY):
            strange = blank_all(strange, beside)
        if reading.says_price() and unexplained(re.sub(w.NUM, " ", strange), beside_value=True):
            reading.price_certain = False
            reading.price_unclear.append(quote)
        if reading.says_price():
            unread = blank(unread, a, b)
        for m in numbers:
            clause = blank(clause, m.start(), m.end())
        no_dates = no_dates[:a] + clause + no_dates[b:]
    rises = w.PRICE_CHANGE.search(blank_all(no_dates, w.NO_CHANGE))
    if rises and not reading.says_price():
        reading.price_quote = quote
        reading.price_unclear.append(quote)  # a change without a number

    if w.TAX.search(text) and price_clauses:
        reading.price_certain = False
        reading.price_unclear.append(quote)

    # "The price is 15, effective 4/1": from another clause.
    if reading.says_price() and w.FROM_DAY.search(text):
        reading.from_later = True

    # A suggestion needs a sentence of which every other word is understood and harmless.
    other_words = whole_text
    beside_price = ""
    for a, b in price_clauses:
        beside_price += " " + whole_text[a:b]
        other_words = blank(other_words, a, b)
    beside_price = blank_all(blank_all(beside_price, w.WITHOUT_TAX), w.MONEY)
    beside_price = re.sub(w.NUM, " ", beside_price)
    for beside in (w.PRICE_BASE, w.PRICE_EACH, w.PRICE_BESIDE, w.CURRENCY):
        beside_price = blank_all(beside_price, beside)
    other_words = blank_all(other_words, w.QUANTITY)
    not_harmless = bool(unexplained(other_words) or unexplained(beside_price))
    without_no_change = blank_all(blank_all(other_words, w.POLITE), w.NO_CHANGE)
    for doubtful in (w.RESTRICTS, w.NEGATION, w.CHANGE, w.REASON, w.REASON_TO_DOUBT):
        not_harmless = not_harmless or doubtful.search(without_no_change) is not None
    if not_harmless or w.NEGATION.search(beside_price):
        reading.may_suggest = False

    # 3. Which dates speak of this delivery, and what the day means.
    known_doubts = len(reading.unclear)
    doubt = False
    used: list[tuple[int, date | None, DateBasis]] = []
    unsaid = blank_all(blank_all(text, w.NO_LATER), w.NO_CHANGE)
    if w.LATER.search(unsaid) or w.EARLIER.search(unsaid):
        reading.moves = 1 if w.LATER.search(unsaid) else -1
    changes = bool(w.CHANGE.search(unsaid) or w.NEGATION.search(unsaid))
    current = []
    all_dates = []
    for i, d in enumerate(dates):
        a, b = next(c for c in clauses if c[0] <= d.start < c[1] or c[1] >= len(text))
        begin = max(a, dates[i - 1].end) if i else a
        before = text[begin : d.start]
        later = any(other.value is not None for other in dates[i + 1 :])
        is_old = w.OLD_BEFORE.search(before) and (later or changes or i > 0)
        moved_from = later and (
            w.FROM_BEFORE.search(before) or w.CHANGED_AFTER.search(text[d.end : b])
        )
        all_dates.append((d, a, b))
        if not is_old and not moved_from:
            current.append((d, a, b))
        elif not later:
            doubt = True
    for a, b in clauses:
        inside = [c for c in all_dates if c[1] == a]
        refusal = w.NEGATION.search(unsaid[a:b])
        if not refusal:
            continue
        doubt = True
        if inside:
            middle = a + refusal.start()
            nearest = min(
                inside, key=lambda c: min(abs(c[0].start - middle), abs(c[0].end - middle))
            )
            if nearest in current:
                current.remove(nearest)  # the day on which it does not work
        clause = re.sub(w.NUM, lambda m: BLANK * len(m[0]), no_dates[a:b])
        no_dates = no_dates[:a] + clause + no_dates[b:]
    for d, a, b in current:
        clause = no_dates[a:b]
        way = [(m.start(), m.end(), DateBasis.SHIPMENT) for m in w.SHIPMENT.finditer(clause)]
        for m in w.ARRIVAL.finditer(clause):
            if not any(s < m.end() and m.start() < e for s, e, _ in way):
                way.append((m.start(), m.end(), DateBasis.ARRIVAL))
        way.sort()
        in_clause = [c for c in current if c[1] == a]
        reply = w.REPLY_AFTER.search(text[d.end : b]) or w.REPLY_BEFORE.search(
            text[max(a, d.start - 60) : d.start]
        )
        in_price = (a, b) in price_clauses and not re.search(r"交|deliver", clause, re.IGNORECASE)
        if reply or (not way and (w.NOT_A_DELIVERY.search(clause) or in_price)):
            continue  # the day of an answer, a holiday, a new price
        if w.SAMPLE.search(clause):
            reading.unclear.append(quote)
            continue
        kinds = {kind for _, _, kind in way}
        if len(kinds) == 1:
            basis = kinds.pop()
        elif len(way) == len(in_clause) and len(kinds) == 2:
            basis = way[in_clause.index((d, a, b))][2]  # "left on 1/15 and arrives on 1/18"
        elif len(kinds) == 2:
            distance = []
            for s, e, kind in way:
                distance.append((min(abs(d.start - a - e), abs(s - (d.end - a))), kind))
            distance.sort(key=lambda x: x[0])
            tie = distance[0][0] == distance[1][0] and distance[0][1] is not distance[1][1]
            basis = DateBasis.UNKNOWN if tie else distance[0][1]
        elif w.DELIVERY.search(clause):
            basis = DateBasis.ARRIVAL  # the delivery date is what the order holds, too
        else:
            basis = DateBasis.UNKNOWN
            shipped = w.SHIPMENT.search(around)
            arrives = w.ARRIVAL.search(blank_all(around, w.SHIPMENT))
            if shipped and not arrives:
                basis = DateBasis.SHIPMENT
            elif not shipped and (arrives or w.DELIVERY.search(around)):
                basis = DateBasis.ARRIVAL
            elif not shipped:
                basis = heading
        used.append((d.start, d.value, basis))
        if d.value is None:
            reading.unclear.append(quote)
        elif basis is not DateBasis.SHIPMENT and d.value < received_on:
            used[-1] = (d.start, None, basis)  # a promise does not lie in the past
            reading.unclear.append(quote)
        elif basis is not DateBasis.SHIPMENT:
            reading.mentioned.append(d.value)
    if any(basis is DateBasis.ARRIVAL for _, _, basis in used):
        used = [u for u in used if u[2] is not DateBasis.SHIPMENT]

    # 4. Quantities.
    body = blank_all(no_dates, w.NOT_QUANTITY)
    quantities: list[tuple[int, Decimal | None, str | None, bool]] = []
    for m in list(w.DURATION.finditer(body)):
        if not used and w.CHANGE.search(unsaid):
            reading.unclear.append(quote)  # "three days later": later than what?
        body = blank(body, m.start(), m.end())
    for a, b in clauses:
        clause = body[a:b]
        found = list(w.QUANTITY.finditer(clause))
        for m in found:
            before, after = clause[max(0, m.start() - 40) : m.start()], clause[m.end() :]
            value = number(m[1])
            if m[2]:
                value *= THOUSANDS[m[2].lower()]
            said = m[3] or w.QUANTITY_WORD.search(clause) or w.REST.search(clause)
            if not said and not (used and value == value.to_integral_value()):
                if used or w.DELIVERY.search(clause):
                    reading.unclear.append(quote)
                continue
            if w.MISSING_QUANTITY.search(before):
                reading.unclear.append(quote)
                continue
            more = len(found) > 1 or any(w.QUANTITY.search(body[c:d]) for c, d in clauses if c > a)
            unread = blank(unread, a + m.start(), a + m.end())
            if not more and w.ONLY_OLD.search(before):
                reading.unclear.append(quote)  # "(before: 450)": and now?
                continue
            if more and (
                w.OLD_QUANTITY.search(before) or re.match(r"\s?(?:之?中|當中|裡|改)", after)
            ):
                continue
            # The number is the quantity of the delivery only if every word beside it says so:
            # not "50 in a box", "100 of them are defective" or "400 + 600".
            if unexplained(blank_all(clause, w.QUANTITY), beside_value=True):
                reading.unclear.append(quote)
            is_total = bool(w.TOTAL_BEFORE.search(before))
            quantities.append((a + m.start(), value, unit_class(m[3]), is_total))
        rest = w.REST.search(clause)
        if rest and not found and any(a <= u[0] < b for u in used):
            quantities.append((a + rest.start(), None, None, False))
    if len(quantities) > max(1, len(used)):
        totals = [q for q in quantities if q[3]]
        known = [q[1] for q in quantities if q[1] is not None]
        sums = [q for q in quantities if q[1] is not None and q[1] * 2 == sum(known)]
        whole = totals or sums
        if whole:
            reading.total = whole[0][1]
            quantities.remove(whole[0])

    single = len(quantities) == 1 and quantities[0][1] is not None and len(used) < 2
    if single and w.FIRST_PART.search(text):
        reading.unclear.append(quote)  # "600 first": and the others?

    if w.ANOTHER.search(text) and used and (len(used) < 2 or len(quantities) < len(used)):
        reading.unclear.append(quote)  # "another batch on 1/20" says nothing of this delivery
    if w.DITTO.search(text) and not used:
        reading.unclear.append(quote)  # the same day as which one?

    # 5. One delivery for each date.
    if len(quantities) == len(used) or not quantities:
        for i, (_, day, basis) in enumerate(used):
            part = Part(day, None, basis, quote)
            if quantities:
                part.quantity, part.unit = quantities[i][1], quantities[i][2]
                part.rest = quantities[i][1] is None
            reading.parts.append(part)
    elif not used:
        for _, amount, unit, _ in quantities:
            reading.parts.append(Part(None, amount, DateBasis.UNKNOWN, quote, unit))
    else:
        for _, day, basis in used:
            reading.parts.append(Part(day, None, basis, quote))
        reading.unclear.append(quote)

    if len(reading.unclear) > known_doubts:
        reading.may_suggest = False  # in doubt is more than the meaning of the day

    # 6. "As ordered": only for the values the words name.
    named_before: set[str] = set()
    for a, b in clauses:
        clause = text[a:b]
        named = {name for name, pattern in w.FIELD_WORDS.items() if pattern.search(clause)}
        no_change = w.NO_CHANGE.search(clause)
        confirms = no_change or w.CONFIRM.search(clause)
        refused = w.NEGATION.search(unsaid[a:b])
        has_value = any(a <= u[0] < b for u in used) or any(a <= q[0] < b for q in quantities)
        if confirms and not refused and not has_value and (a, b) not in price_clauses:
            fields = named or named_before or ALL_FIELDS
            if not named and w.ON_TIME.search(clause):
                fields = {"DATE"}
            is_weak = (
                not named and not named_before and w.WEAK_CONFIRM.search(clause.strip(" .。!~"))
            )
            reading.weak = bool(is_weak) and (reading.weak or not reading.same)
            reading.same |= fields
        elif confirms and not refused and (a, b) in price_clauses and not reading.says_price():
            reading.same |= named | {"PRICE"}
        elif confirms and not refused and any(a <= u[0] < b for u in used):
            for part in reading.parts:
                if part.basis is DateBasis.UNKNOWN:
                    reading.same.add("DAY_AGREED")  # "1/18 is fine"
        named_before = set() if confirms or has_value else named  # "the price, no problem"

    # 7. Words that make it uncertain.
    has_day = any(p.day is not None and p.basis is not DateBasis.SHIPMENT for p in reading.parts)
    has_quantity = any(p.quantity is not None for p in reading.parts)
    says_change = w.CHANGE.search(blank_all(unsaid, w.MATERIAL_COST))
    something = has_day or has_quantity or reading.says_price()
    conditional = w.OTHER_SENTENCES[3][1].search(text)
    reading.leftover = unexplained(unread)
    # "Not possible on 1/15, at the earliest it reaches your plant on 1/18" names one day.
    hedged = text
    if doubt and has_day:
        hedged = blank_all(hedged, w.EARLIEST_ARRIVAL)
    if w.HEDGE.search(hedged) or w.PENDING.search(text) or conditional:
        reading.unclear.append(quote)
        reading.price_certain = False
        reading.may_suggest = False
    if says_change and not something and not reading.unclear and reading.moves:
        more = doubt or bool(reading.same) or bool(unexplained(unread, beside_value=True))
        reading.announces = not (more or reading.price_unclear)
    if (doubt and not has_day) or (says_change and not something):
        reading.unclear.append(quote)
    if w.SHIPMENT.search(no_dates) and not has_day and "DATE" not in reading.same:
        reading.unclear.append(quote)
    reading.unclear = list(dict.fromkeys(reading.unclear))
    reading.price_unclear = list(dict.fromkeys(reading.price_unclear))
    return reading
