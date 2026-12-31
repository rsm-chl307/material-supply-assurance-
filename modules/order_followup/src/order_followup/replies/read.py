# ruff: noqa: RUF001
"""From the words of a message to statements about order lines. No AI, no network.

The text is untrusted: it is only searched for known words. What is not understood goes to a person.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from followup_contracts import DateBasis, MessageWarning, OpenPoLine, OtherSentence, Part
from order_followup.replies import places as at
from order_followup.replies import words as w
from order_followup.replies.dates import FoundDate, chinese_number, find_dates
from order_followup.replies.facts import Part as ReadPart
from order_followup.replies.facts import (
    Reading,
    blank,
    blank_all,
    number,
    read_facts,
    unit_class,
)
from order_followup.replies.places import BLANK, Scope

LineKey = tuple[str, int]
LONGEST_LINE = 2000
MOST_DATES = 20  # in one sentence


@dataclass
class Statement:
    scope: Scope
    reading: Reading
    po_id: str | None = None
    line_no: int | None = None
    material_id: str | None = None
    candidates: list[LineKey] = field(default_factory=list)


@dataclass
class MessageReading:
    statements: list[Statement]
    other_sentences: list[OtherSentence]
    warnings: list[MessageWarning]
    missing_attachments: list[str]
    old_text: str


@dataclass
class Target:
    """What one place of the message names; empty fields come from the words before it."""

    po_id: str | None = None
    unknown_po: bool = False
    inherited_po: bool = False
    line_no: int | None = None
    materials: set[str] = field(default_factory=set)
    named: bool = False  # by its name, not by its number
    fragment: bool = False  # only a part of the name was said
    scope: Scope | None = None


@dataclass
class Token:
    start: int
    end: int
    kind: str  # PO, LINE, MATERIAL, NAME, SCOPE
    po_id: str | None = None
    lines: list[int] = field(default_factory=list)
    materials: set[str] = field(default_factory=set)
    fragment: bool = False
    scope: Scope | None = None


def split_old_text(body: str) -> tuple[str, list[tuple[int, int]]]:
    """The body with quoted mails, mail headers and signatures blanked out, and their places."""
    old: list[tuple[int, int]] = []

    # 1. Lines that begin with ">".
    for m in re.finditer(r"^[ \t]*[>＞][^\n]*", body, re.MULTILINE):
        old.append((m.start(), m.end()))
    text = re.sub(r"^[ \t]*[>＞][^\n]*", lambda m: " " * len(m[0]), body, flags=re.MULTILINE)

    # 2. Everything from the first marker on. If nothing stands before it, the user copied the
    #    mail together with its own header, or forwarded it: then only the header goes.
    start = 0
    while True:
        marker = at.MARKER.search(text, start)
        if marker is None:
            break
        head = text[start : marker.start()]
        forwarded = at.FORWARD.search(marker[0]) and not re.search(r"\d", head)
        answered_above = head.strip() and not forwarded
        quoted_with_signs = any(marker.end() <= a <= marker.end() + 5 for a, _ in old)
        if quoted_with_signs:
            old.append((marker.start(), marker.end()))  # an answer may stand below the quote
            start = marker.end()
            continue
        if answered_above:
            old.append((marker.start(), len(text)))
            text = text[: marker.start()]
            break
        end = marker.end()
        for line in re.finditer(r"[^\n]*(?:\n|$)", text[marker.start() :]):
            position = marker.start() + line.start()
            if position >= marker.end() and line[0].strip() and not at.HEADER.match(line[0]):
                break
            end = max(end, marker.start() + line.end())
            if not line[0]:
                break
        old.append((marker.start(), end))
        start = end

    # 3. The signature, except for a line that speaks of the delivery.
    signature = False
    position = 0
    for line_text in text.split("\n"):
        after = position + len(line_text)
        if at.CLOSING.match(line_text):
            signature = True
            old.append((position, after))
        elif (
            signature and line_text.strip() and not at.KEEP_AFTER_CLOSING.search(w.plain(line_text))
        ):
            old.append((position, after))
        position = after + 1

    out: list[str] = list(body)
    for a, b in old:
        for i in range(a, b):
            if out[i] != "\n":
                out[i] = " "
    return "".join(out), sorted(old)


def tolerant(identifier: str) -> str:
    """A pattern for an order or material number written with other signs between its parts."""
    text = w.plain(identifier)
    chunks: list[str] = re.findall(r"[A-Za-z]+|\d+|[^\W\d_A-Za-z]+", text)
    if not chunks:
        return re.escape(text)
    signs = r"[\s\-_#/.:()\[\]]{0,3}"
    if len(chunks) == 2 and chunks[0].upper() == "PO":
        no = r"(?:no\.?|number|單號)?"
        return r"P\.?\s?O\.?" + signs + no + signs + chunks[1]
    pattern = signs.join(re.escape(chunk) for chunk in chunks)
    if len(chunks) == 1 and chunks[0].isdigit() and len(chunks[0]) < 4:
        # A short number alone could be a quantity.
        pattern = r"(?:PO|order|material|訂單|採購單|單號|料號)[\s#:.]{0,3}" + pattern
    return pattern


def name_fragments(name: str) -> dict[str, bool]:
    """Spellings of a part name; True if the spelling begins the name with whole words."""
    tokens = w.plain(name).lower().split()
    out: dict[str, bool] = {}
    for i in range(len(tokens)):
        for j in range(i + 1, len(tokens) + 1):
            piece = " ".join(tokens[i:j])
            if len(re.findall(r"[^\W\d_]", piece)) >= 2:
                out[piece] = out.get(piece, False) or i == 0
        token = tokens[i]
        if re.fullmatch(r"[\u4e00-\u9fff]{3,}", token):
            for size in range(2, len(token)):
                out.setdefault(token[:size], False)
                out.setdefault(token[-size:], False)
    return out


def read_message(
    subject: str,
    body: str,
    attachments: tuple[str, ...],
    received_on: date,
    own: list[OpenPoLine],
    orders: tuple[OpenPoLine, ...],
    parts: tuple[Part, ...],
) -> MessageReading:
    """`own` are the open lines of the supplier, `orders` those of everybody."""
    result = MessageReading([], [], [], [], "")
    current, old = split_old_text(body)
    result.old_text = "\n".join(body[a:b] for a, b in old if body[a:b].strip())

    # The user pasted the mail with its own header: the subject stands there.
    if not subject.strip() and old and not body[: old[0][0]].strip():
        header = body[old[0][0] : old[0][1]]
        in_header = re.search(
            r"^[\s>*]*(?:Subject|主旨|主題|主题)\s?[:：]([^\n]{1,300})", header, re.I | re.M
        )
        if in_header:
            subject = "Re: " + in_header[1].strip()

    # A new subject may hold the message; behind "Re:" stand the words of the buyer.
    answered = re.match(
        r"\s*(?:re|fw|fwd|回覆|回复|答覆|轉寄|轉發)\s?[:：]", subject, re.IGNORECASE
    )
    title = subject.replace("\n", " ")
    original = title + "\n" + current
    text = w.plain(original)
    lower = text.lower()

    # 1. Order numbers, material numbers and names that are searched for.
    own_keys = sorted({(o.po_id, o.line_no) for o in own})
    material_of = {(o.po_id, o.line_no): o.material_id for o in own}
    own_pos = sorted({o.po_id for o in own})
    po_patterns = []
    for po in sorted({o.po_id for o in orders}, key=len, reverse=True):
        chunks = re.findall(r"\d+", po)
        pattern = tolerant(po)
        if chunks and len(chunks[-1]) >= 5:
            unit_or_money = r"(?!\s?(?:" + w.UNIT + r"|元|%))"
            pattern = r"(?:" + pattern + r"|(?<![\d,.-])" + chunks[-1] + unit_or_money + r")"
        elif chunks and len(chunks[-1]) == 4:
            before_line = r"(?=\s?(?:第|項次|-\d{1,3}\b|item|line))"
            pattern = r"(?:" + pattern + r"|(?<![\d,.-])" + chunks[-1] + before_line + r")"
        po_patterns.append(
            (po, re.compile(r"(?<![A-Za-z0-9])" + pattern + r"(?![0-9A-Za-z])", re.I))
        )
    own_materials = sorted({o.material_id for o in own}, key=len, reverse=True)
    material_patterns = []
    for material in own_materials:
        pattern = r"(?<![A-Za-z0-9])" + tolerant(material) + r"(?![0-9A-Za-z])"
        material_patterns.append((material, re.compile(pattern, re.I)))
    prefixes = {
        re.escape(m[0]) for m in (re.match(r"[A-Za-z]+", o.material_id) for o in orders) if m
    }
    foreign = re.compile(
        r"(?<![A-Za-z0-9])(?:" + "|".join(sorted(prefixes) or ["\x02"]) + r")[-_ ]?\d{2,}[\w-]*",
        re.I,
    )
    names: dict[str, dict[str, bool]] = {}
    for part in parts:
        if part.material_id in own_materials:
            for piece, begins in name_fragments(part.name).items():
                names.setdefault(piece, {})[part.material_id] = begins
    for part in parts:
        if part.material_id not in own_materials:
            names.setdefault(" ".join(w.plain(part.name).lower().split()), {})
    name_patterns = []
    for piece in sorted(names, key=len, reverse=True):
        spelled = r"\s?".join(re.escape(token) for token in piece.split())
        if re.match(r"[a-z]", piece):
            spelled = r"(?<![a-z])" + spelled
        if re.search(r"[a-z]$", piece):
            spelled += r"(?:e?s)?(?![a-z])"
        compiled = re.compile(spelled)
        if compiled.search(lower):
            name_patterns.append((piece, compiled))
    supplier_names = sorted({w.plain(o.supplier_name) for o in own}, key=len, reverse=True)

    # 2. A line that was broken by the mail program is joined with the next one.
    lines = text.split("\n")
    joined = ""
    for i, line in enumerate(lines[:-1]):
        following = lines[i + 1].lstrip()
        stops = re.search(r"[.!?。;:|]\s*$", line)
        broken = re.search(
            r"[，,、為到至於在]\s*$|\b(?:to|is|at|by|on|the|your|for|of|and|be|will|from)\s*$",
            line,
            re.I,
        )
        table = "|" in line or "\t" in line
        goes_on = i > 0 and line.strip() and not stops and not table
        joined += line + (
            " " if goes_on and (broken or re.match(r"[a-z]{2,}", following)) else "\n"
        )
    text = joined + lines[-1]

    # In a message without Chinese words 1/8 is unclear, unless another date shows the order.
    order_of_date = "MD" if re.search(r"[\u4e00-\u9fff]", text) else ""
    if not order_of_date:
        pairs = re.findall(r"(?<![\d/.A-Za-z])(\d{1,2})/(\d{1,2})(?![\d/])", text)
        shown = {"MD" for a, b in pairs if int(a) <= 12 < int(b)}
        shown |= {"DM" for a, b in pairs if int(b) <= 12 < int(a)}
        order_of_date = shown.pop() if len(shown) == 1 else ""

    # A message about one order may name it once, even at the end.
    orders_said = {po for po, pattern_ in po_patterns if pattern_.search(text)}
    without_known = text
    for _, pattern_ in po_patterns:
        without_known = blank_all(without_known, pattern_)
    only_order_of_message = None
    if (
        len(orders_said) == 1
        and orders_said <= set(own_pos)
        and not at.UNKNOWN_PO.search(without_known)
    ):
        only_order_of_message = next(iter(orders_said))

    # 3. Sentence by sentence.
    context: list[Target] = []
    heading = DateBasis.UNKNOWN
    columns: list[str] = []
    border = ""
    all_dates_are: DateBasis | None = None
    previous = ""
    position = 0
    for number_of_line, line in enumerate(text.split("\n")):
        line_start = position
        position += len(line) + 1
        if not line.strip():
            columns = []
            continue
        if len(line) > LONGEST_LINE:
            # No person writes such a line. It is not read, and the person is told.
            start_of_line = original[line_start : line_start + 300].strip()
            result.other_sentences.append(OtherSentence(quote=start_of_line, code="NOT_READ"))
            continue

        # 3a. A table: a line of headings, then rows with as many cells.
        row = line.strip()
        if "\t" in line:
            row = line.strip(" \r")  # an empty first cell counts
        elif row.startswith("|"):
            row = row[1:].removesuffix("|")
        if re.fullmatch(r"[\s|:+=-]+", line):
            continue
        headings: list[str] = []
        for pattern in at.CELL_BORDERS:
            cells = re.split(pattern, row)
            headings = []
            for cell in cells:
                kinds = [kind for kind, known in at.COLUMNS if known.search(cell.strip())]
                headings.append(kinds[0] if kinds else "")
            if len(cells) >= 2 and all(headings):
                border = pattern
                break
            headings = []
        if headings and {"PO", "LINE", "MATERIAL", "NAME"} & set(headings):
            columns = headings
            days = [c for c in columns if c in ("ARRIVAL", "SHIPMENT", "DAY")]
            heading = (
                DateBasis(days[0]) if days in (["ARRIVAL"], ["SHIPMENT"]) else DateBasis.UNKNOWN
            )
            continue
        cells = re.split(border, row) if columns else []
        if columns and ("|" in line or "\t" in line) and 2 <= len(cells) < len(columns):
            cells += [""] * (len(columns) - len(cells))
        if columns and len(cells) == len(columns):
            quote = original[line_start : line_start + len(line)].strip()
            target = Target()
            reading = Reading(quote=quote)
            day: date | None = None
            basis = DateBasis.UNKNOWN
            quantity = None
            unit = None
            for kind, raw in zip(columns, cells, strict=True):
                cell = raw.strip()
                if not cell or cell in ("-", "/", "N/A", "n/a"):
                    continue
                if kind == "PO":
                    known = [po for po, pattern_ in po_patterns if pattern_.fullmatch(cell)]
                    target.po_id = known[0] if known and known[0] in own_pos else None
                    target.unknown_po = target.po_id is None
                elif kind == "LINE" and re.fullmatch(r"第?\s?\d{1,5}\s?項?\.?", cell):
                    target.line_no = int(re.sub(r"\D", "", cell))
                elif kind == "MATERIAL":
                    known = [mat for mat, pattern_ in material_patterns if pattern_.fullmatch(cell)]
                    target.materials = set(known) or {cell}
                elif kind == "NAME":
                    whole = " ".join(cell.lower().split())
                    target.materials = target.materials or set(names.get(whole, {}))
                    target.named = bool(target.materials)
                elif kind in ("ARRIVAL", "SHIPMENT", "DAY"):
                    dates = find_dates(cell, received_on, order_of_date)
                    if w.CONFIRM.search(cell) or w.NO_CHANGE.search(cell) or cell == "同上":
                        reading.same.add("DATE")
                    elif (
                        len(dates) == 1
                        and dates[0].value
                        and dates[0].value >= received_on
                        and not w.HEDGE.search(cell)
                    ):
                        if day is not None and basis is DateBasis.ARRIVAL:
                            if kind != "SHIPMENT":
                                reading.unclear.append(quote)
                            continue
                        day = dates[0].value
                        basis = DateBasis.UNKNOWN if kind == "DAY" else DateBasis(kind)
                    else:
                        reading.unclear.append(quote)
                elif kind == "QUANTITY":
                    m = w.QUANTITY.fullmatch(cell)
                    if m and not m[2]:
                        quantity, unit = number(m[1]), unit_class(m[3])
                    elif not (w.CONFIRM.search(cell) or w.NO_CHANGE.search(cell)):
                        reading.unclear.append(quote)
                elif kind == "PRICE":
                    m = re.search(w.NUM, cell)
                    if m:
                        reading.price = number(m[0])
                        reading.price_quote = quote
                    elif not (w.CONFIRM.search(cell) or w.NO_CHANGE.search(cell)):
                        reading.unclear.append(quote)
                if kind in ("CURRENCY", "PRICE"):
                    for code, pattern in w.CURRENCIES.items():
                        if re.search(pattern, cell, re.IGNORECASE):
                            reading.currency = code
                            reading.price_quote = quote
                if kind == "REMARK":
                    if w.NO_CHANGE.search(cell) or (
                        w.CONFIRM.search(cell) and not w.NEGATION.search(cell)
                    ):
                        reading.same.add("DATE")
                    elif re.search(r"\d", cell) or any(
                        known.search(cell)
                        for known in (
                            w.HEDGE,
                            w.PENDING,
                            w.NEGATION,
                            w.CHANGE,
                            w.SHIPMENT,
                            w.QUESTION,
                        )
                    ):
                        reading.unclear.append(quote)
            if day is not None or quantity is not None:
                reading.parts.append(ReadPart(day, quantity, basis, quote, unit))
            if target.po_id is None and not target.unknown_po and context:
                target.po_id = context[0].po_id
                target.unknown_po = context[0].unknown_po
            if target.po_id:
                context = [Target(po_id=target.po_id)]  # the next rows may leave it out
            if target.line_no or target.materials:
                add_statement(result, target, reading, own_keys, material_of, own_pos)
            elif not reading.is_empty():
                result.statements.append(Statement(Scope.OPEN, reading, candidates=own_keys))
            continue
        columns = []

        # 3b. Sentences. A full stop ends one only before a new beginning.
        ends = [
            m.end()
            for m in re.finditer(
                r"[。!?;]+|\.(?=\s+(?:[A-Z#]|[\u4e00-\u9fff]))(?<!\bNo\.)(?<!Mr\.)(?<!Ms\.)(?<!Co\.)(?<!Dr\.)(?<!P\.O\.)",
                line,
            )
        ]
        ends.append(len(line))
        begin = 0
        for end in ends:
            start, stop = line_start + begin, line_start + end
            begin = end
            sentence = text[start:stop]
            quote = original[start:stop].strip()
            if not sentence.strip():
                continue
            is_title = number_of_line == 0
            buyers_words = is_title and answered is not None
            context_only = is_title and (
                answered is not None
                or not re.search(r"到|交|改|延|漲|deliver|ship|arriv|delay|postpon", sentence, re.I)
                or not re.search(r"\d{1,2}[/月]\d|%|\d{4}-\d", sentence)
            )

            # Warnings. The account line may be broken into two sentences.
            both = previous + sentence
            previous = sentence
            is_bank = False
            if w.BANK.search(sentence):
                is_bank = True
                if w.BANK_CHANGE.search(both):
                    result.warnings.append(MessageWarning(code="BANK_ACCOUNT_CHANGED", quote=quote))
            elif w.BANK.search(both) and re.search(r"變更|更改|更換|\d{6,}|\bchang", sentence):
                is_bank = True
                result.warnings.append(MessageWarning(code="BANK_ACCOUNT_CHANGED", quote=quote))
            if w.INSTRUCTION.search(sentence):
                result.warnings.append(MessageWarning(code="INSTRUCTION_IN_MESSAGE", quote=quote))
                continue
            is_specification = w.SPECIFICATION.search(sentence) is not None
            if is_specification and not buyers_words:
                result.warnings.append(MessageWarning(code="SPECIFICATION_MESSAGE", quote=quote))
            if not buyers_words:
                files = w.FILE_NAME.findall(sentence)
                given = {name.lower() for name in attachments}
                missing_files = [name for name in files if name.lower() not in given]
                if files and missing_files:
                    result.missing_attachments += missing_files
                elif not files and not attachments and w.ATTACHMENT.search(sentence):
                    result.missing_attachments.append(quote)

            # 3c. What the sentence names. Dates come first: "1/18" is no line and no order.
            for m in re.finditer(r"^\s*(?:[-*•‧·]|\(?\d{1,2}[.)、](?!\d))\s*", sentence):
                sentence = blank(sentence, m.start(), m.end())
            for supplier in supplier_names:
                sentence = sentence.replace(supplier, BLANK * len(supplier))
            tokens: list[Token] = []
            work = sentence
            for po, pattern_ in po_patterns:
                for m in list(pattern_.finditer(work)):
                    token = Token(m.start(), m.end(), "PO", po_id=po if po in own_pos else "")
                    lines_of_po = {n for p, n in own_keys if p == po}
                    # PO-1-3, PO-1/3, PO-1 #3, PO-1 (3), or a row "PO-1  3  RM-5 ..."
                    tail = re.match(
                        r"\s?[-/#._]\s?#?(\d{1,5})"
                        + at.NOT_A_LINE
                        + r"(?!-\d)|\s?\((\d{1,5})\)|[\s|]+(\d{1,5})(?=[\s|])"
                        + at.NOT_A_LINE,
                        work[m.end() :],
                    )
                    if tail:
                        line_no = int(tail[1] or tail[2] or tail[3])
                        if line_no in lines_of_po or tail[1]:
                            token.lines = [line_no]
                            token.end += tail.end()
                    tokens.append(token)
                    work = blank(work, token.start, token.end)
            for m in list(at.UNKNOWN_PO.finditer(work)):
                tokens.append(Token(m.start(), m.end(), "PO", po_id=""))
                work = blank(work, m.start(), m.end())
            for material, pattern_ in material_patterns:
                for m in list(pattern_.finditer(work)):
                    tokens.append(Token(m.start(), m.end(), "MATERIAL", materials={material}))
                    work = blank(work, m.start(), m.end())
            for m in list(foreign.finditer(work)):
                tokens.append(Token(m.start(), m.end(), "MATERIAL", materials={m[0]}))
                work = blank(work, m.start(), m.end())
            for line_words in at.LINE_WORDS:
                for m in list(line_words.finditer(work)):
                    said = m[1].lower()
                    if said in at.ORDINALS:
                        numbers = [at.ORDINALS.index(said) + 1]
                    else:
                        found = re.findall(r"\d+|" + at.CHINESE, said)
                        numbers = [chinese_number(n) for n in found]
                        if (
                            len(numbers) == 2
                            and re.search(r"[~到至-]|\bto\b", said)
                            and 0 < numbers[1] - numbers[0] < 200
                        ):
                            numbers = list(range(numbers[0], numbers[1] + 1))
                    tokens.append(
                        Token(m.start(), m.end(), "LINE", lines=[n for n in numbers if n > 0])
                    )
                    work = blank(work, m.start(), m.end())
            # A row may begin with its line number: "3  RM-5  4500  1/18".
            first = min((t.start for t in tokens if t.kind == "MATERIAL"), default=0)
            m0 = re.fullmatch(r"\s*(\d{1,5})[\s|.]+", sentence[:first]) if first else None
            if m0:
                tokens.append(Token(0, m0.end(1), "LINE", lines=[int(m0[1])]))
                work = blank(work, 0, m0.end(1))
            dates = find_dates(work, received_on, order_of_date)
            if len(dates) > MOST_DATES:
                result.other_sentences.append(OtherSentence(quote=quote[:300], code="NOT_READ"))
                continue
            for d in dates:
                work = blank(work, d.start, d.end)
            low = work.lower()
            for piece, compiled in name_patterns:
                for m in list(compiled.finditer(low)):
                    materials = set(names[piece])
                    whole_word = any(names[piece].values()) or not names[piece]
                    token = Token(m.start(), m.end(), "NAME", materials=materials or {"?" + piece})
                    token.fragment = not whole_word
                    tokens.append(token)
                    low = blank(low, m.start(), m.end())
                    work = blank(work, m.start(), m.end())
            for scope, pattern_ in at.SCOPES:
                for m in list(pattern_.finditer(work)):
                    if re.search(r"以上\s*$|\babove\s*$", work[: m.start()]):
                        continue
                    tokens.append(Token(m.start(), m.end(), "SCOPE", scope=scope))
                    work = blank(work, m.start(), m.end())
            tokens.sort(key=lambda t: t.start)

            # "The rest on 1/25" without a quantity before it means the other lines.
            names_one = any(t.kind in ("LINE", "MATERIAL", "NAME") or t.lines for t in tokens)
            rest = w.REST.search(work) or re.search(r"其他|其它", work)
            if rest and names_one and not any(t.scope for t in tokens):
                before = work[: rest.start()]
                after = work[rest.end() :]
                day_next = any(0 <= d.start - rest.end() < 8 for d in dates)
                if (
                    day_next
                    and not w.QUANTITY.search(before)
                    and not w.QUANTITY.search(after)
                    and not w.PERCENT.search(before)
                ):
                    tokens.append(Token(rest.start(), rest.end(), "SCOPE", scope=Scope.OTHERS))
                    work = blank(work, rest.start(), rest.end())
                    tokens.sort(key=lambda t: t.start)

            # 3d. "All dates are arrival dates", and headings that say the same for what follows.
            ships = w.SHIPMENT.search(sentence)
            arrives = w.ARRIVAL.search(blank_all(sentence, w.SHIPMENT))
            if (
                not dates
                and not names_one
                and w.DATES_ARE.search(sentence)
                and bool(ships) != bool(arrives)
            ):
                if at.HEADING.search(sentence):
                    heading = DateBasis.SHIPMENT if ships else DateBasis.ARRIVAL
                    if not tokens:
                        continue
                elif not w.CONFIRM.search(sentence) and re.search(
                    r"為|是|指|\bare\b|\bmean|皆|均|都", sentence
                ):
                    all_dates_are = DateBasis.SHIPMENT if ships else DateBasis.ARRIVAL
                    continue
            elif (
                not dates
                and at.HEADING.search(sentence)
                and re.fullmatch(r"\W*(?:eta|到貨日?|到廠日?|交期)\W*", sentence, re.I)
            ):
                heading = DateBasis.ARRIVAL

            # 3e. Neighbouring names belong together: "item 3 of PO-1".
            excepting = at.EXCEPT.search(sentence) is not None  # "except item 3, all as ordered"
            groups: list[list[Token]] = []
            orders_here = [t for t in tokens if t.kind == "PO"]
            no_order_yet = not any(t.po_id or t.unknown_po for t in context)
            if not orders_here and no_order_yet and only_order_of_message:
                context = [Target(po_id=only_order_of_message)] if tokens else context
            if len(orders_here) == 1 and (excepting or no_order_yet):
                only = orders_here[0].po_id  # "item 3 is late, the rest of PO-1 is on time"
                context = [Target(po_id=only or None, unknown_po=not only)]
            for token in tokens:
                apart = (
                    excepting
                    and token.kind == "SCOPE"
                    and bool(groups)
                    and any(t.kind != "PO" or t.lines for t in groups[-1])
                )
                if groups and not apart:
                    between = work[groups[-1][-1].end : token.start]
                    no_date_between = not any(
                        groups[-1][-1].end <= d.start < token.start for d in dates
                    )
                    # "of PO-1 the 500 black panels": the order belongs to the name behind it.
                    order_alone = all(t.kind == "PO" and not t.lines for t in groups[-1])
                    same_clause = not re.search(r"[，,;。]", between) and token.kind in (
                        "LINE",
                        "MATERIAL",
                        "NAME",
                    )
                    if order_alone and same_clause and no_date_between and len(between) < 60:
                        groups[-1].append(token)
                        continue
                    if no_date_between and len(between) < 60 and not at.GLUE.sub("", between):
                        groups[-1].append(token)
                        continue
                groups.append([token])

            # "Item 3 is late (PO-1)": the order stands behind the lines it belongs to.
            if len(groups) > 1 and len(orders_here) == 1 and groups[-1] == orders_here:
                behind = work[groups[-1][-1].end :]
                if not orders_here[0].lines and not re.search(r"\w", behind.replace(BLANK, "")):
                    named_order = groups.pop()[0].po_id
                    context = [Target(po_id=named_order or None, unknown_po=not named_order)]

            question = w.QUESTION.search(blank_all(sentence, w.POLITE)) is not None
            used_price = False
            asked_generally = False
            pieces: list[tuple[list[Target], int, int]] = []
            carried = False
            if groups:
                # Values stand behind the names, or before them: "1/18 for item 3, 1/20 for 5".
                last_end = groups[-1][-1].end
                value_after = any(d.start >= last_end for d in dates) or re.search(
                    r"\d", work[last_end:]
                )
                value_before = any(d.start < groups[0][0].start for d in dates)
                names_first = len(groups) == 1 or not value_before
                for i, group in enumerate(groups):
                    targets = make_targets(group, context)
                    if len(groups) == 1:
                        piece_start, piece_end = 0, len(sentence)
                    elif names_first:
                        # A piece begins with the clause: "but the price for MX-2 is 5".
                        starts = []
                        for g, before_group in zip(groups, [None, *groups], strict=False):
                            low_end = before_group[-1].end if before_group else 0
                            gap = sentence[low_end : g[0].start]
                            marks = [
                                m.end()
                                for m in re.finditer(r"[，,;。]|\bbut\b|\band\b|但", gap, re.I)
                            ]
                            starts.append(low_end + marks[-1] if marks else g[0].start)
                        starts.append(len(sentence))
                        piece_start, piece_end = starts[i], starts[i + 1]
                    elif not value_after:
                        piece_start = groups[i - 1][-1].end if i else 0
                        piece_end = group[-1].end
                    else:
                        piece_start, piece_end = 0, len(sentence)
                        question = True  # which date belongs to which line is not certain
                    pieces.append((targets, piece_start, piece_end))
                    context = [
                        t for t in targets if t.scope not in (Scope.OTHERS, Scope.OTHER_ORDERS)
                    ] or context
                before_all = (
                    sentence[: groups[0][0].start] if names_first and len(groups) > 1 else ""
                )
                question = question or w.HEDGE.search(blank_all(before_all, w.POLITE)) is not None
            else:
                pieces.append((context, 0, len(sentence)))
                carried = True

            for targets, piece_start, piece_end in pieces:
                if context_only or is_bank:
                    break
                piece = work[piece_start:piece_end]
                quote_here = (
                    original[start + piece_start : start + piece_end].strip(" \t\r\n，,、;；")
                    or quote
                )
                here = [
                    FoundDate(d.start - piece_start, d.end - piece_start, d.value)
                    for d in dates
                    if piece_start <= d.start < piece_end
                ]
                reading = read_facts(piece, quote_here, here, question, work, heading, received_on)

                # "All prices rise by 3%" is no price of the line that is named beside it.
                if reading.says_price() and w.GENERAL_PRICE.search(piece):
                    reading.price = reading.price_percent = reading.price_by = reading.currency = (
                        None
                    )

                # A confirmation behind the order alone covers the order, a date may not.
                short_all = at.ALL_SHORT.search(piece) is not None
                only_order = (
                    len(targets) == 1 and not targets[0].line_no and not targets[0].materials
                )
                if carried:
                    has_value = bool(reading.parts or reading.says_price())
                    if reading.weak and not any(t.line_no or t.materials for t in targets):
                        result.other_sentences.append(
                            OtherSentence(quote=quote, code="CONFIRMATION_WITHOUT_ORDER")
                        )
                        break
                    general = re.search(r"全面|所有|全部|各|\ball\b|\bevery", sentence, re.I)
                    if reading.says_price() and (
                        general or reading.price_percent is not None or not targets
                    ):
                        # No line is named: shown among the other sentences.
                        reading.price = reading.price_percent = reading.price_by = (
                            reading.currency
                        ) = None
                    if reading.is_empty():
                        if dates and not re.search(
                            r"來信|來函|郵件|\be?-?mail\b|\bletter\b", sentence, re.I
                        ):
                            result.other_sentences.append(OtherSentence(quote=quote, code="DATE"))
                        break
                    if not has_value and any(
                        known.search(sentence) for _, known in w.OTHER_SENTENCES
                    ):
                        break  # shown among the other sentences
                    speaks_of_delivery = (
                        w.ARRIVAL.search(work) or w.SHIPMENT.search(work) or w.DELIVERY.search(work)
                    )
                    open_context = bool(result.statements) and result.statements[-1].reading.parts
                    if (
                        not has_value
                        and not reading.same
                        and not (speaks_of_delivery or w.CHANGE.search(work))
                    ):
                        break
                    if (
                        here
                        and open_context
                        and not speaks_of_delivery
                        and not reading.says_price()
                    ):
                        result.other_sentences.append(OtherSentence(quote=quote, code="DATE"))
                        break
                    if not targets:
                        if len(own_pos) == 1 and not has_value and reading.same:
                            targets = [Target(po_id=own_pos[0])]
                        elif reading.same and not has_value and not reading.unclear:
                            result.other_sentences.append(
                                OtherSentence(quote=quote, code="CONFIRMATION_WITHOUT_ORDER")
                            )
                            break
                        else:
                            result.statements.append(
                                Statement(Scope.OPEN, reading, candidates=own_keys)
                            )
                            used_price = True
                            break
                elif question and only_order and not here and not w.CHANGE.search(piece):
                    asked_generally = True  # "may we invoice PO-1 earlier?"
                    continue
                elif reading.is_empty():
                    if is_specification or question:
                        continue
                    exact = [t for t in targets if t.line_no or (t.materials and not t.fragment)]
                    if not exact:
                        continue
                    targets = exact
                if is_specification and not here and not reading.says_price():
                    continue

                used_price = used_price or reading.says_price() or "PRICE" in reading.same
                if at.RESPECTIVELY.search(piece) and len(targets) > 1:
                    if len(reading.parts) == len(targets):
                        for target, said_part in zip(targets, reading.parts, strict=True):
                            single = Reading(
                                quote=quote_here,
                                parts=[said_part],
                                unclear=[u for u in reading.unclear if len(here) != len(targets)],
                            )
                            add_statement(result, target, single, own_keys, material_of, own_pos)
                        continue
                    reading.unclear.append(quote_here)
                for target in targets:
                    if only_order and target.scope is None and short_all:
                        target.scope = Scope.ALL
                    add_statement(result, target, reading, own_keys, material_of, own_pos)

            # 3f. What else a person has to see.
            if context_only or is_bank:
                continue
            for code, pattern_ in w.OTHER_SENTENCES:
                if pattern_.search(sentence):
                    result.other_sentences.append(OtherSentence(quote=quote, code=code))
                    break
            else:
                speaks_of_price = w.PRICE_WORD.search(work) or w.PRICE_CHANGE.search(work)
                if w.PERCENT.search(work) and not used_price:
                    result.other_sentences.append(OtherSentence(quote=quote, code="PERCENT"))
                elif (
                    w.MONEY.search(work) or w.AMOUNT.search(work) or speaks_of_price
                ) and not used_price:
                    result.other_sentences.append(OtherSentence(quote=quote, code="PRICE"))
                elif (
                    question
                    and (carried or asked_generally)
                    and re.search(r"\d|交|貨|期|deliver|ship|order", work, re.I)
                ):
                    result.other_sentences.append(OtherSentence(quote=quote, code="QUESTION"))

    # 4. "All dates are shipping dates" holds for dates before and behind it.
    if all_dates_are is not None:
        for statement in result.statements:
            for read_part in statement.reading.parts:
                if all_dates_are is DateBasis.SHIPMENT or read_part.basis is DateBasis.UNKNOWN:
                    read_part.basis = all_dates_are

    # 5. The quoted part and the signature are searched for a new bank account only.
    for a, b in old:
        for old_line in body[a:b].split("\n"):
            plain_line = w.plain(old_line)
            if w.BANK.search(plain_line) and re.search(
                r"變更|更改|更換|新|\bchang|\bnew\b", plain_line, re.I
            ):
                result.warnings.append(
                    MessageWarning(code="BANK_ACCOUNT_CHANGED", quote=old_line.strip())
                )
    result.other_sentences = list(dict.fromkeys(result.other_sentences))
    result.warnings = list(dict.fromkeys(result.warnings))
    result.missing_attachments = list(dict.fromkeys(result.missing_attachments))
    return result


def make_targets(group: list[Token], context: list[Target]) -> list[Target]:
    """The lines or orders a group of neighbouring names means."""
    targets: list[Target] = []
    for token in group:
        last = targets[-1] if targets else None
        if token.kind == "PO":
            fits = (
                last is not None
                and (last.po_id is None or last.inherited_po)
                and not last.unknown_po
            )
            if last is not None and fits:
                for target in targets:
                    if target.po_id is None or target.inherited_po:
                        target.po_id = token.po_id or None
                        target.unknown_po = not token.po_id
                        target.inherited_po = False
            elif last is None or last.po_id != token.po_id or last.line_no or last.materials:
                last = Target(po_id=token.po_id or None, unknown_po=not token.po_id)
                targets.append(last)
            else:
                last = targets[-1]
            if token.lines:
                targets[-1].line_no = token.lines[0]
        elif token.kind == "LINE":
            for i, line_no in enumerate(token.lines):
                if last is not None and i == 0 and last.line_no is None and last.scope is None:
                    last.line_no = line_no
                    continue
                same_order = targets[-1] if targets else Target()
                targets.append(
                    Target(
                        po_id=same_order.po_id,
                        unknown_po=same_order.unknown_po,
                        inherited_po=True,
                        line_no=line_no,
                    )
                )
        elif token.kind in ("MATERIAL", "NAME"):
            named = token.kind == "NAME"
            if (
                last is not None
                and last.scope is None
                and (not last.materials or (named and not last.named))
            ):
                if last.materials and named and not last.materials & token.materials:
                    last.materials = last.materials | {"?"}  # the number and the name disagree
                elif not last.materials:
                    last.materials = set(token.materials)
                    last.fragment = token.fragment
                last.named = last.named or (named and not last.materials - token.materials)
                if not named:
                    last.named = False
                elif last.line_no is None and last.materials == token.materials:
                    last.named = True
            elif last is not None and named and last.materials & token.materials:
                continue
            else:
                po_id = last.po_id if last else None
                unknown = last.unknown_po if last else False
                targets.append(
                    Target(
                        po_id=po_id,
                        unknown_po=unknown,
                        inherited_po=True,
                        materials=set(token.materials),
                        named=named,
                        fragment=token.fragment,
                    )
                )
        elif last is not None and (last.line_no or last.materials):
            if token.scope in (Scope.ALL, Scope.OPEN):
                continue  # "item 3, the whole order quantity"
            targets.append(Target(po_id=last.po_id, inherited_po=True, scope=token.scope))
        elif last is not None and last.scope is None:
            last.scope = token.scope
        else:
            targets.append(Target(scope=token.scope))

    # An order named before holds until another one is named.
    known = [t for t in context if t.po_id or t.unknown_po]
    if known and len({t.po_id for t in known}) == 1:
        for target in targets:
            if target.po_id is None and not target.unknown_po:
                target.po_id = known[0].po_id
                target.unknown_po = known[0].unknown_po
                target.inherited_po = True
    return targets


def add_statement(
    result: MessageReading,
    target: Target,
    reading: Reading,
    own_keys: list[LineKey],
    material_of: dict[LineKey, str],
    own_pos: list[str],
) -> None:
    """Finds the order line of a target, or leaves it to a person with the lines that fit."""
    po_id = target.po_id
    if po_id is None and not target.unknown_po and len(own_pos) == 1:
        po_id = own_pos[0]
    if target.scope in (Scope.ALL_ORDERS, Scope.OTHER_ORDERS):
        result.statements.append(Statement(target.scope, reading))
        return
    if target.scope in (Scope.ALL, Scope.OTHERS):
        if po_id is None and target.scope is Scope.OTHERS and result.statements:
            po_id = result.statements[-1].po_id  # the other lines of the order spoken of last
        if po_id is not None:
            result.statements.append(Statement(target.scope, reading, po_id))
        elif reading.same and not reading.parts and not reading.unclear:
            code = "CONFIRMATION_WITHOUT_ORDER"  # of which order?
            result.other_sentences.append(OtherSentence(quote=reading.quote, code=code))
        else:
            fits = [] if target.unknown_po else own_keys
            result.statements.append(Statement(Scope.OPEN, reading, candidates=fits))
        return
    if target.scope is None and po_id and not target.line_no and not target.materials:
        lines_of_po = [k for k in own_keys if k[0] == po_id]
        if len(lines_of_po) == 1:
            statement = Statement(Scope.LINE, reading, po_id, lines_of_po[0][1])
        else:
            statement = Statement(Scope.ORDER, reading, po_id)
        result.statements.append(statement)
        return

    fits = [k for k in own_keys if po_id is None or k[0] == po_id]
    if target.unknown_po:
        fits = []
    by_line = [k for k in fits if target.line_no is None or k[1] == target.line_no]
    by_both = [k for k in by_line if not target.materials or material_of[k] in target.materials]
    disagrees = bool(by_line) and not by_both
    contradiction = "?" in target.materials or (
        disagrees and (target.line_no is not None or not target.inherited_po)
    )
    if target.scope is None and len(by_both) == 1 and not contradiction:
        exact = target.line_no is not None or not target.fragment
        by_number = bool(target.materials) and not target.named
        order_known = po_id is not None or target.line_no is None or by_number
        if exact and order_known:
            result.statements.append(Statement(Scope.LINE, reading, *by_both[0]))
            return

    # A material that this order does not hold may stand in another order of the supplier.
    by_material = [k for k in own_keys if material_of[k] in target.materials]
    if (
        target.inherited_po
        and target.line_no is None
        and len(by_material) == 1
        and not target.fragment
        and not contradiction
        and not target.unknown_po
    ):
        result.statements.append(Statement(Scope.LINE, reading, *by_material[0]))
        return
    if (
        target.materials
        and target.line_no is None
        and not target.unknown_po
        and not by_material
        and target.named
    ):
        candidates: list[LineKey] = []
    elif contradiction:
        candidates = sorted(set(by_line) | set(by_material))
    else:
        candidates = by_both or by_material or fits
    known = target.materials & set(material_of.values())
    material = next(iter(known)) if len(known) == 1 else None
    result.statements.append(
        Statement(Scope.OPEN, reading, po_id, target.line_no, material, candidates)
    )
