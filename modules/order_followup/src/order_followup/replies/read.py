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
    unexplained,
    unit_class,
)
from order_followup.replies.places import BLANK, Scope

LineKey = tuple[str, int]
LONGEST_LINE = 2000
MOST_DATES = 20  # in one sentence
MOST_LINES = 1000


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
    loose: list[str] = field(default_factory=list)  # not understood, may mean any line
    topic: str = ""  # a subject such as "PO-1 delay"; the text should say more about it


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
class Known:
    """What the text is searched for, and what holds for the whole message."""

    own_keys: list[LineKey]
    own_pos: list[str]
    material_of: dict[LineKey, str]
    po_patterns: list[tuple[str, re.Pattern[str]]]
    material_patterns: list[tuple[str, re.Pattern[str]]]
    foreign: re.Pattern[str]  # numbers that look like those of our materials
    names: dict[str, dict[str, bool]]
    name_patterns: list[tuple[str, re.Pattern[str]]]
    supplier_names: list[str]
    attachments: tuple[str, ...]
    received_on: date
    order_of_date: str = ""
    only_order: str | None = None  # the one order the message names


@dataclass
class State:
    """What earlier lines of the message said for the following ones."""

    context: list[Target] = field(default_factory=list)
    heading: DateBasis = DateBasis.UNKNOWN
    columns: list[str] = field(default_factory=list)
    border: str = ""
    all_dates_are: DateBasis | None = None
    previous: str = ""
    announced: str = ""  # "in two deliveries:", and no date has followed yet
    in_list: bool = False
    orders_in_line: list[str] = field(default_factory=list)  # named in this line of the text
    later_orders: bool = False  # the words speak of later orders, until a line is named again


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


def split_old_text(
    body: str, supplier_names: tuple[str, ...] = ()
) -> tuple[str, list[tuple[int, int]]]:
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

    # 3. The signature: lines in which nothing but names, companies and addresses stands, next
    #    to a closing word or a telephone number. Every other line is read, wherever it stands.
    places: list[tuple[int, int, str]] = []
    position = 0
    for line_text in text.split("\n"):
        if line_text.strip():
            places.append(
                (position, position + len(line_text), signature_part(line_text, supplier_names))
            )
        position += len(line_text) + 1
    in_signature = [kind in ("CLOSING", "CONTACT") for _, _, kind in places]
    for i in range(1, len(places)):  # a name below a closing word, a title below any such line
        above = places[i - 1][2]
        fits = places[i][2] == "TITLE" or (places[i][2] == "NAME" and above != "CONTACT")
        if fits and in_signature[i - 1]:
            in_signature[i] = True
    for i in range(len(places) - 2, 0, -1):  # and above it, but not the greeting at the top
        if places[i][2] in ("NAME", "TITLE") and in_signature[i + 1]:
            in_signature[i] = True
    for i in range(len(places) - 1, 0, -1):  # a title at the very end needs no closing word
        if not in_signature[i]:
            if places[i][2] != "TITLE":
                break
            in_signature[i] = True
    for i, (a, b, _) in enumerate(places):
        if in_signature[i]:
            old.append((a, b))

    out: list[str] = list(body)
    for a, b in old:
        for i in range(a, b):
            if out[i] != "\n":
                out[i] = " "
    text = "".join(out)

    # 4. "To: ..." and "From: ..." above the text, and a name behind the last sentence:
    #    "... on time. Testwerk 小吳". They are shown with the old text, so nothing is hidden.
    lines = [m for m in re.finditer(r"[^\n]+", text) if m[0].strip()]
    names: list[tuple[int, int]] = []
    for m in lines:
        if not at.ADDRESSES.match(m[0]) or re.search(r"\d", m[0]):
            break
        names.append((m.start(), m.end()))
    if lines:
        # "Amy," alone in the first line.
        first = lines[0]
        if re.search(r"[,，:：]\s*$", first[0]) and signature_part(first[0], ()) == "NAME":
            names.append((first.start(), first.end()))
        last = lines[-1]
        line_text = w.plain(last[0])
        name_start = max(line_text.rfind(sign) for sign in "。!~") + 1
        name = line_text[name_start:]
        if name_start and name.strip() and signature_part(name, supplier_names):
            names.append((last.start() + name_start, last.end()))

    for a, b in names:
        text = text[:a] + " " * (b - a) + text[b:]
    return text, sorted(old + names)


def signature_part(line: str, supplier_names: tuple[str, ...]) -> str:
    """CLOSING, CONTACT (address, telephone, company), TITLE (a person or a job), NAME for what
    may be a name, and empty if anything else stands in the line."""
    text = w.plain(line)
    if len(text) > 300 or w.BANK.search(text):
        return ""

    # What a supplier may want to say, also inside a name or beside a telephone number.
    without_jobs = at.JOB.sub(" ", at.MAIL_ADDRESS.sub(" ", text))
    without_jobs = re.sub(r"\bChang\b|(?i:^\s*sent from my)", " ", without_jobs)
    without_jobs = w.SMALL_TALK.sub(" ", without_jobs)
    news = [w.CHANGE, w.NEGATION, w.RESTRICTS, w.CANCEL, w.PRICE_WORD, w.MONEY, w.PERCENT]
    news += [w.CONFIRM, w.DELIVERY, w.SHIPMENT, w.ARRIVAL, at.NEWS]
    if any(pattern.search(without_jobs) for pattern in news):
        return ""
    if at.THANKS.match(text):
        return "CLOSING"

    rest = text
    for _ in range(3):  # "Thanks / Best regards, Lin"
        rest = at.CLOSING.sub("", rest)
    closing = rest != text
    fields = " ".join(m[0] for m in at.CONTACT_FIELD.finditer(rest))
    if re.search(r"(?<!\d)20[23]\d(?!\d)", fields):
        return ""  # hardly a telephone number: "04 05 2027 11"
    contact = any(supplier in rest for supplier in supplier_names)
    for pattern in (at.CONTACT_FIELD, at.ADDRESS, at.COMPANY):
        contact = contact or pattern.search(rest) is not None
        rest = pattern.sub(" ", rest)
    for supplier in supplier_names:
        rest = rest.replace(supplier, " ")
    if re.search(r"\d\s?/\s?\d", rest):
        return ""  # a day
    is_address = at.ADDRESS_WORD.search(rest) is not None
    title = at.PERSON.search(rest) or at.JOB.search(rest)
    rest = at.JOB.sub(" ", at.PERSON.sub(" ", rest))
    names = 0
    for word in re.findall(r"[^\s,，、./()|·&:;+*_~\-]+", rest):
        if is_address and re.fullmatch(r"\d{1,6}[A-Z]?", word):
            continue
        surname = word in at.SURNAME and re.search(r"[A-Za-z]", rest)  # "Tina 林"
        if not surname and not at.CAPITAL_WORD.fullmatch(word):
            return ""
        names += 1
    if names > (10 if is_address else 5):
        return ""
    if closing:
        return "CLOSING"
    if contact or is_address:
        return "CONTACT"
    return "TITLE" if title else "NAME"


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
    names_of_supplier = set()
    for o in own:
        name = w.plain(o.supplier_name)
        names_of_supplier.add(name)
        if re.match(r"[\u4e00-\u9fff]{4}", name):
            names_of_supplier.add(name[:2])
    longest_first = tuple(sorted(names_of_supplier, key=len, reverse=True))
    current, old = split_old_text(body, longest_first)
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
    original = subject.replace("\n", " ") + "\n" + current
    text = w.plain(original)
    known = what_to_search(text, received_on, attachments, own, orders, parts)
    original = mask_accounts(original, known.po_patterns)

    # Words below the closing that are not understood and hold nothing an order can mean: shown
    # once, and no line becomes unclear through them.
    below = below_the_closing(w.plain(body), text, len(text) - len(current), known)
    if below:
        words_below = " / ".join(original[a:b].strip() for a, b in below)
        result.other_sentences.append(OtherSentence(quote=words_below, code="NOT_UNDERSTOOD"))
        for a, b in below:
            text = text[:a] + " " * (b - a) + text[b:]
    text = join_broken_lines(text)

    # Line by line, and in a line sentence by sentence.
    state = State()
    position = 0
    lines_read = 0
    for number_of_line, line in enumerate(text.split("\n")):
        line_start = position
        position += len(line) + 1
        if not line.strip():
            state.columns = []
            continue
        lines_read += 1
        state.orders_in_line = []
        too_many = lines_read > MOST_LINES
        if len(line) > LONGEST_LINE or too_many:
            # No person writes such a line. It is not read, and the person is told.
            start_of_line = original[line_start : line_start + 300].strip()
            result.other_sentences.append(OtherSentence(quote=start_of_line, code="NOT_READ"))
            result.loose.append(start_of_line)
            if too_many:
                break
            continue
        quote_of_line = original[line_start : line_start + len(line)].strip()
        if read_row(line, quote_of_line, known, state, result):
            continue
        state.columns = []

        # A full stop ends a sentence only before a new beginning.
        ends = [
            m.end()
            for m in re.finditer(
                r"[。!?;]+|\.(?=\s+(?:[A-Z#]|[\u4e00-\u9fff]))(?<!\bNo\.)(?<!Mr\.)(?<!Ms\.)(?<!Mrs\.)(?<!incl\.)(?<!excl\.)(?<!Co\.)(?<!Dr\.)(?<!P\.O\.)",
                line,
            )
        ]
        # "..., all of them on time" speaks of every line named before, not only of the last one.
        ends += [m.end() for m in at.BEFORE_ALL_ABOVE.finditer(line)]
        ends.sort()
        ends.append(len(line))
        begin = 0
        for end in ends:
            start, stop = line_start + begin, line_start + end
            begin = end
            if not text[start:stop].strip():
                continue
            title = ""
            if number_of_line == 0:
                title = "BUYER" if answered else "SUBJECT"
            read_sentence(text[start:stop], original[start:stop], title, known, state, result)
    if state.announced:
        result.loose.append(state.announced)

    # "All dates are shipping dates" holds for dates before and behind it.
    if state.all_dates_are is not None:
        for statement in result.statements:
            for read_part in statement.reading.parts:
                if (
                    state.all_dates_are is DateBasis.SHIPMENT
                    or read_part.basis is DateBasis.UNKNOWN
                ):
                    read_part.basis = state.all_dates_are

    # "+3%" at the end of the line about the last order may mean all of them.
    lines_named = {
        (s.po_id, s.line_no, s.material_id) for s in result.statements if s.scope is not Scope.ALL
    }
    for statement in result.statements:
        r = statement.reading
        if r.price_percent is None and r.price_by is None:
            continue
        if not r.price_named and len(lines_named) > 1:
            r.price_certain = False
            r.price_unclear.append(r.price_quote)
            result.loose.append(r.price_quote)

    # The quoted part and the signature: a new bank account, and words the supplier typed there.
    for a, b in old:
        for old_line in body[a:b].split("\n"):
            plain_line = w.plain(old_line)
            if w.BANK.search(plain_line) and re.search(
                r"變更|更改|更換|新|\bchang|\bnew\b", plain_line, re.I
            ):
                quote = mask_accounts(old_line, known.po_patterns).strip()
                result.warnings.append(MessageWarning(code="BANK_ACCOUNT_CHANGED", quote=quote))
    for typed in typed_in_old_text(body, old):
        quote = mask_accounts(typed, known.po_patterns).strip()
        result.warnings.append(MessageWarning(code="TEXT_IN_QUOTED_MAIL", quote=quote))
        result.loose.append(quote)
    for marked in marked_in_old_text(body, known):
        quote = mask_accounts(marked, known.po_patterns).strip()
        result.warnings.append(MessageWarning(code="TEXT_IN_QUOTED_MAIL", quote=quote))
    result.other_sentences = list(dict.fromkeys(result.other_sentences))
    # One warning about specifications, with all its sentences.
    about = [x.quote for x in result.warnings if x.code == "SPECIFICATION_MESSAGE"]
    result.warnings = [x for x in result.warnings if x.code != "SPECIFICATION_MESSAGE"]
    if about:
        quote = " / ".join(dict.fromkeys(about))
        result.warnings.append(MessageWarning(code="SPECIFICATION_MESSAGE", quote=quote))
    result.warnings = list(dict.fromkeys(result.warnings))
    result.missing_attachments = list(dict.fromkeys(result.missing_attachments))
    result.loose = list(dict.fromkeys(result.loose))
    return result


def mask_accounts(text: str, po_patterns: list[tuple[str, re.Pattern[str]]]) -> str:
    """Account numbers in and below a line about a bank, without their digits except the last 3."""
    out = []
    below = 0
    for line in text.split("\n"):
        if w.BANK.search(w.plain(line)):
            below = 5
        for m in list(re.finditer(r"\d(?:[ -]?\d){5,33}", line)) if below else []:
            is_date = re.fullmatch(r"20\d\d-?\d\d-?\d\d", m[0])
            is_order = any(pattern.fullmatch(m[0]) for _, pattern in po_patterns)
            if is_date or is_order:
                continue
            masked = re.sub(r"\d", "*", m[0][:-3]) + m[0][-3:]
            line = line[: m.start()] + masked + line[m.end() :]
        out.append(line)
        below = max(below - 1, 0)
    return "\n".join(out)


def what_to_search(
    text: str,
    received_on: date,
    attachments: tuple[str, ...],
    own: list[OpenPoLine],
    orders: tuple[OpenPoLine, ...],
    parts: tuple[Part, ...],
) -> Known:
    """Patterns for order numbers, material numbers and names, and the order of day and month."""
    lower = text.lower()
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
    only_order = None
    if (
        len(orders_said) == 1
        and orders_said <= set(own_pos)
        and not at.UNKNOWN_PO.search(without_known)
    ):
        only_order = next(iter(orders_said))
    return Known(
        own_keys=own_keys,
        own_pos=own_pos,
        material_of=material_of,
        po_patterns=po_patterns,
        material_patterns=material_patterns,
        foreign=foreign,
        names=names,
        name_patterns=name_patterns,
        supplier_names=supplier_names,
        attachments=attachments,
        received_on=received_on,
        order_of_date=order_of_date,
        only_order=only_order,
    )


def below_the_closing(body: str, text: str, begin: int, known: Known) -> list[tuple[int, int]]:
    """Places of the lines below a closing word that hold nothing an order can mean.

    `text` is the plain text that is still to be read; the message in it starts at `begin`. The
    closing words are already blanked there, so they are looked for in `body`."""
    out: list[tuple[int, int]] = []
    closed = False
    position = 0
    lines = body.split("\n")
    if len(lines) > MOST_LINES or len(max(lines, key=len)) > LONGEST_LINE:
        return []  # no usual mail; the reader itself deals with it
    for line in lines:
        start, end = begin + position, begin + position + len(line)
        position += len(line) + 1
        if at.MARKER.match(line):
            break
        by_name = any(line.strip().startswith(name) for name in known.supplier_names)
        thanks = re.search(r"謝謝|感謝|\bthank", line, re.IGNORECASE) and not unexplained(line)
        closing = at.CLOSING.match(line) or at.THANKS.match(line) or thanks
        closed = closed or by_name or bool(closing)
        left = text[start:end]
        if not left.strip():
            continue
        if means_an_order(left, known):
            out = []  # the message goes on: the lines before are read as always
            closed = False
        elif closed and unexplained(blank_all(left, w.SMALL_TALK)):
            out.append((start, end))
    return out


def means_an_order(line: str, known: Known) -> bool:
    """A date, an order, an item, a quantity, a price, a confirmation, a change, a refusal, a
    condition or a question stands in the line."""
    rest = at.ADDRESS.sub(" ", at.CONTACT_FIELD.sub(" ", line))
    quantity = re.search(w.NUM + r"\s?" + w.UNIT, rest, re.IGNORECASE)
    names = [pattern for _, pattern in (*known.po_patterns, *known.material_patterns)]
    names += [at.UNKNOWN_PO, at.ALL_SHORT, known.foreign, *at.LINE_WORDS]
    meanings = [w.MONEY, w.PRICE_WORD, w.PERCENT, w.DISCOUNT, w.CONFIRM, w.NO_CHANGE, w.CHANGE]
    meanings += [w.CANCEL, w.NEGATION, w.DIFFICULT, w.RESTRICTS, w.QUESTION, w.HEDGE, w.PENDING]
    meanings += [w.BANK, w.INSTRUCTION, w.SPECIFICATION, w.ATTACHMENT, w.DURATION]
    meanings += [pattern for _, pattern in w.OTHER_SENTENCES]
    tokens, _, dates = find_names(rest, known)
    if quantity or tokens or dates:
        return True
    return any(pattern.search(rest) for pattern in (*names, *meanings))


def join_broken_lines(text: str) -> str:
    """A line that was broken by the mail program is joined with the next one."""
    lines = text.split("\n")
    joined = ""
    for i, line in enumerate(lines[:-1]):
        following = lines[i + 1].lstrip()
        stops = re.search(r"[.!?。;:|]\s*$", line)
        broken = re.search(
            r"[，,、為至於在]\s*$|(?<![可會能才前就先])到\s*$|\b(?:to|is|at|by|on|the|your|for|of|and|be|will|from)\s*$",
            line,
            re.I,
        )
        table = "|" in line or "\t" in line
        greets = re.match(r"\s*(?:dear|hi|hello)\b", line, re.I)
        goes_on = i > 0 and line.strip() and not stops and not table and not greets
        joined += line + (
            " " if goes_on and (broken or re.match(r"[a-z]{2,}", following)) else "\n"
        )
    return joined + lines[-1]


def read_row(line: str, quote: str, known: Known, state: State, result: MessageReading) -> bool:
    """A table: a line of headings, then rows with as many cells. False: the line is no table."""
    row = line.strip()
    if "\t" in line:
        row = line.strip(" \r")  # an empty first cell counts
    elif row.startswith("|"):
        row = row[1:].removesuffix("|")
    if re.fullmatch(r"[\s|:+=-]+", line):
        return True
    headings: list[str] = []
    for pattern in at.CELL_BORDERS:
        cells = re.split(pattern, row)
        headings = []
        for cell in cells:
            kinds = [kind for kind, title in at.COLUMNS if title.search(cell.strip())]
            headings.append(kinds[0] if kinds else "")
        if len(cells) >= 2 and all(headings):
            state.border = pattern
            break
        headings = []
    if headings and {"PO", "LINE", "MATERIAL", "NAME"} & set(headings):
        state.columns = headings
        days = [c for c in state.columns if c in ("ARRIVAL", "SHIPMENT", "DAY")]
        state.heading = (
            DateBasis(days[0]) if days in (["ARRIVAL"], ["SHIPMENT"]) else DateBasis.UNKNOWN
        )
        return True
    cells = re.split(state.border, row) if state.columns else []
    if state.columns and ("|" in line or "\t" in line) and 2 <= len(cells) < len(state.columns):
        cells += [""] * (len(state.columns) - len(cells))
    if state.columns and len(cells) == len(state.columns):
        target = Target()
        reading = Reading(quote=quote)
        day: date | None = None
        basis = DateBasis.UNKNOWN
        quantity = None
        unit = None
        for kind, raw in zip(state.columns, cells, strict=True):
            cell = raw.strip()
            if not cell or cell in ("-", "/", "N/A", "n/a"):
                continue
            if kind == "PO":
                matching = [po for po, pattern_ in known.po_patterns if pattern_.fullmatch(cell)]
                target.po_id = matching[0] if matching and matching[0] in known.own_pos else None
                target.unknown_po = target.po_id is None
            elif kind == "LINE" and re.fullmatch(r"第?\s?\d{1,5}\s?項?\.?", cell):
                target.line_no = int(re.sub(r"\D", "", cell))
            elif kind == "MATERIAL":
                matching = [
                    mat for mat, pattern_ in known.material_patterns if pattern_.fullmatch(cell)
                ]
                target.materials = set(matching) or {cell}
            elif kind == "NAME":
                whole = " ".join(cell.lower().split())
                target.materials = target.materials or set(known.names.get(whole, {}))
                target.named = bool(target.materials)
            elif kind in ("ARRIVAL", "SHIPMENT", "DAY"):
                dates = find_dates(cell, known.received_on, known.order_of_date)
                if w.CONFIRM.search(cell) or w.NO_CHANGE.search(cell) or cell == "同上":
                    reading.same.add("DATE")
                elif (
                    len(dates) == 1
                    and dates[0].value
                    and dates[0].value >= known.received_on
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
                odd = [x[0] for x in w.ODD_NUMBER.finditer(cell) if not re.fullmatch(w.NUM, x[0])]
                if m and len(odd) == 1 and w.DECIMAL_COMMA.fullmatch(odd[0]):
                    reading.price = number(odd[0].replace(",", "."))
                    reading.price_quote = quote
                    reading.price_certain = False
                    reading.price_unclear.append(quote)
                elif odd or w.PERCENT.search(cell) or w.DISCOUNT.search(cell):
                    reading.price_unclear.append(quote)
                    reading.price_quote = quote
                    reading.may_suggest = False
                elif m:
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
                    doubt.search(cell)
                    for doubt in (
                        w.HEDGE,
                        w.PENDING,
                        w.NEGATION,
                        w.CHANGE,
                        w.SHIPMENT,
                        w.QUESTION,
                    )
                ):
                    reading.unclear.append(quote)
                else:
                    reading.leftover += unexplained(cell)
        if reading.unclear or reading.leftover:
            reading.may_suggest = False
        if day is not None or quantity is not None:
            reading.parts.append(ReadPart(day, quantity, basis, quote, unit))
        if target.po_id is None and not target.unknown_po and state.context:
            target.po_id = state.context[0].po_id
            target.unknown_po = state.context[0].unknown_po
        if target.po_id:
            state.context = [Target(po_id=target.po_id)]  # the next rows may leave it out
        if target.line_no or target.materials:
            add_statement(result, target, reading, known.own_keys, known.material_of, known.own_pos)
        elif not reading.is_empty():
            result.statements.append(Statement(Scope.OPEN, reading, candidates=known.own_keys))
        elif reading.leftover:
            result.loose.append(quote)
        return True
    return False


def find_names(sentence: str, known: Known) -> tuple[list[Token], str, list[FoundDate]]:
    """What a sentence names, the sentence without it, and its dates."""
    # Dates come first: "1/18" is no line and no order.
    for m in re.finditer(r"^\s*(?:[-*•‧·]|\(?\d{1,2}[.)、](?!\d))\s*", sentence):
        sentence = blank(sentence, m.start(), m.end())
    for supplier in known.supplier_names:
        sentence = sentence.replace(supplier, BLANK * len(supplier))
    tokens: list[Token] = []
    work = sentence
    for po, pattern_ in known.po_patterns:
        for m in list(pattern_.finditer(work)):
            token = Token(m.start(), m.end(), "PO", po_id=po if po in known.own_pos else "")
            lines_of_po = {n for p, n in known.own_keys if p == po}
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
    for material, pattern_ in known.material_patterns:
        for m in list(pattern_.finditer(work)):
            tokens.append(Token(m.start(), m.end(), "MATERIAL", materials={material}))
            work = blank(work, m.start(), m.end())
    for m in list(known.foreign.finditer(work)):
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
            tokens.append(Token(m.start(), m.end(), "LINE", lines=[n for n in numbers if n > 0]))
            work = blank(work, m.start(), m.end())
    # A row may begin with its line number: "3  RM-5  4500  1/18".
    first = min((t.start for t in tokens if t.kind == "MATERIAL"), default=0)
    m0 = re.fullmatch(r"\s*(\d{1,5})[\s|.]+", sentence[:first]) if first else None
    if m0:
        tokens.append(Token(0, m0.end(1), "LINE", lines=[int(m0[1])]))
        work = blank(work, 0, m0.end(1))
    dates = find_dates(work, known.received_on, known.order_of_date)
    if len(dates) > MOST_DATES:
        return tokens, work, dates  # the caller does not read such a sentence
    for d in dates:
        work = blank(work, d.start, d.end)
    low = work.lower()
    for piece, compiled in known.name_patterns:
        for m in list(compiled.finditer(low)):
            materials = set(known.names[piece])
            whole_word = any(known.names[piece].values()) or not known.names[piece]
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
    return tokens, work, dates


def cut_into_pieces(
    sentence: str,
    work: str,
    tokens: list[Token],
    dates: list[FoundDate],
    known: Known,
    state: State,
) -> tuple[list[tuple[list[Target], int, int]], bool]:
    """Which part of the sentence speaks of which lines; True if that is not certain."""
    # Neighbouring names belong together: "item 3 of PO-1".
    excepting = at.EXCEPT.search(sentence) is not None  # "except item 3, all as ordered"
    groups: list[list[Token]] = []
    orders_here = [t for t in tokens if t.kind == "PO"]
    no_order_yet = not any(t.po_id or t.unknown_po for t in state.context)
    if not orders_here and no_order_yet and known.only_order:
        state.context = [Target(po_id=known.only_order)] if tokens else state.context
    if len(orders_here) == 1 and (excepting or no_order_yet):
        only = orders_here[0].po_id  # "item 3 is late, the rest of PO-1 is on time"
        state.context = [Target(po_id=only or None, unknown_po=not only)]
    for token in tokens:
        apart = (
            excepting
            and token.kind == "SCOPE"
            and bool(groups)
            and any(t.kind != "PO" or t.lines for t in groups[-1])
        )
        if groups and not apart:
            between = work[groups[-1][-1].end : token.start]
            no_date_between = not any(groups[-1][-1].end <= d.start < token.start for d in dates)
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
            state.context = [Target(po_id=named_order or None, unknown_po=not named_order)]

    question = w.QUESTION.search(blank_all(sentence, w.POLITE)) is not None
    pieces: list[tuple[list[Target], int, int]] = []
    if groups:
        # Values stand behind the names, or before them: "1/18 for item 3, 1/20 for 5".
        last_end = groups[-1][-1].end
        value_after = any(d.start >= last_end for d in dates) or re.search(r"\d", work[last_end:])
        value_before = any(d.start < groups[0][0].start for d in dates)
        names_first = len(groups) == 1 or not value_before
        for i, group in enumerate(groups):
            targets = make_targets(group, state.context)
            if len(groups) == 1:
                piece_start, piece_end = 0, len(sentence)
            elif names_first:
                # A piece begins with the clause: "but the price for MX-2 is 5".
                starts = []
                for g, before_group in zip(groups, [None, *groups], strict=False):
                    low_end = before_group[-1].end if before_group else 0
                    gap = sentence[low_end : g[0].start]
                    marks = [
                        m.end() for m in re.finditer(r"[，,;。]|\bbut\b|\band\b|但", gap, re.I)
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
            state.context = [
                t for t in targets if t.scope not in (Scope.OTHERS, Scope.OTHER_ORDERS)
            ] or state.context
        before_all = sentence[: groups[0][0].start] if names_first and len(groups) > 1 else ""
        question = question or w.HEDGE.search(blank_all(before_all, w.POLITE)) is not None
    else:
        pieces.append((state.context, 0, len(sentence)))
    return pieces, question


def add_loose(result: MessageReading, words: str, quote: str) -> None:
    """Words that no line was found for and that are not understood."""
    if unexplained(words):
        result.loose.append(quote)


def read_sentence(
    sentence: str, original: str, title: str, known: Known, state: State, result: MessageReading
) -> None:
    """`title`: "BUYER" for a subject behind "Re:", "SUBJECT" for a new one, else empty."""
    quote = original.strip()

    # 1. Warnings. The account line may be broken into two sentences.
    both = state.previous + sentence
    state.previous = sentence
    is_bank = w.BANK.search(sentence) and w.BANK_CHANGE.search(both)
    if not is_bank and w.BANK.search(both):
        is_bank = re.search(r"變更|更改|更換|\d{6,}|\bchang", sentence)
    if is_bank:
        result.warnings.append(MessageWarning(code="BANK_ACCOUNT_CHANGED", quote=quote))
    if w.INSTRUCTION.search(sentence):
        result.warnings.append(MessageWarning(code="INSTRUCTION_IN_MESSAGE", quote=quote))
        if re.search(r"\d", blank_all(sentence, at.UNKNOWN_PO)) or w.CHANGE.search(sentence):
            result.loose.append(quote)
        return
    is_specification = title != "BUYER" and w.SPECIFICATION.search(sentence) is not None
    if is_specification:
        result.warnings.append(MessageWarning(code="SPECIFICATION_MESSAGE", quote=quote))
        if w.CHANGE.search(sentence) or w.RESTRICTS.search(sentence):
            result.loose.append(quote)
    if title != "BUYER":
        files = w.FILE_NAME.findall(sentence)
        given = {name.lower() for name in known.attachments}
        missing_files = [name for name in files if name.lower() not in given]
        if files and missing_files:
            result.missing_attachments += missing_files
        elif not files and not known.attachments and w.ATTACHMENT.search(sentence):
            result.missing_attachments.append(quote)

    # 2. What the sentence names.
    for m in re.finditer(r"^\s*(?:[-*•‧·]|\(?\d{1,2}[.)、](?!\d))\s*", sentence):
        sentence = blank(sentence, m.start(), m.end())
    for supplier in known.supplier_names:
        sentence = sentence.replace(supplier, BLANK * len(supplier))
    sentence = blank_all(blank_all(sentence, w.SMALL_TALK), w.GREETING)
    for m in list(at.PHONE.finditer(sentence)):
        if not any(pattern.search(m[0]) for _, pattern in known.po_patterns):
            sentence = blank(sentence, m.start(), m.end())

    # "All five on time" and "all of the above": the lines named before, or the whole order.
    counted = at.COUNTED.search(sentence)
    above = counted or at.ALL_ABOVE.search(sentence)
    whole_order = False
    if above:
        named: list[LineKey] = []
        for s in result.statements:
            if s.scope is Scope.LINE and s.po_id and s.line_no:
                named.append((s.po_id, s.line_no))
        named = list(dict.fromkeys(named))
        without = blank(sentence, above.start(), above.end())
        tokens, work, dates = find_names(without, known)
        orders_said = {t.po_id for t in tokens if t.kind == "PO"}
        orders_said = orders_said or {t.po_id for t in state.context} or {known.only_order}
        amount = len(named)
        if counted:
            amount = chinese_number(counted[1].replace("兩", "二"))
        lines_of_order = [k for k in known.own_keys if k[0] in orders_said]
        if named and amount == len(named) and not tokens and not dates:
            state.context = [Target(po_id=po, line_no=line_no) for po, line_no in named]
            sentence = without
            # "All of the above arrive": now the meaning of the days before is known.
            arrives_all = w.ARRIVAL.search(work) and not w.SHIPMENT.search(work)
            doubts = (w.HEDGE, w.PENDING, w.NEGATION, w.CHANGE, w.QUESTION, w.ON_TIME, w.RESTRICTS)
            if arrives_all and not any(pattern.search(work) for pattern in doubts):
                for s in result.statements:
                    for part in s.reading.parts if s.scope is Scope.LINE else []:
                        if part.basis is DateBasis.UNKNOWN:
                            part.basis = DateBasis.ARRIVAL
        elif counted and amount == len(lines_of_order) and len(orders_said) == 1:
            whole_order = True
            sentence = without
    tokens, work, dates = find_names(sentence, known)
    state.orders_in_line += [t.po_id for t in tokens if t.kind == "PO" and t.po_id]
    if whole_order and above:
        tokens.append(Token(above.start(), above.end(), "SCOPE", scope=Scope.ALL))
        tokens.sort(key=lambda t: t.start)
    if len(dates) > MOST_DATES:
        result.other_sentences.append(OtherSentence(quote=quote[:300], code="NOT_READ"))
        result.loose.append(quote[:300])
        return
    if is_bank:
        if tokens or any(d.value for d in dates):
            result.loose.append(quote)
        return
    names_one = any(t.kind in ("LINE", "MATERIAL", "NAME") or t.lines for t in tokens)

    # 3. "All dates are arrival dates", and headings that say the same for what follows.
    ships = w.SHIPMENT.search(sentence)
    arrives = w.ARRIVAL.search(blank_all(sentence, w.SHIPMENT))
    if (
        not dates
        and not names_one
        and w.DATES_ARE.search(sentence)
        and bool(ships) != bool(arrives)
    ):
        if at.HEADING.search(sentence):
            state.heading = DateBasis.SHIPMENT if ships else DateBasis.ARRIVAL
            if not tokens:
                add_loose(result, work, quote)
                return
        elif not (w.CONFIRM.search(sentence) or w.NO_CHANGE.search(sentence)) and re.search(
            r"為|是|指|\bare\b|\bmean|皆|均|都", sentence
        ):
            state.all_dates_are = DateBasis.SHIPMENT if ships else DateBasis.ARRIVAL
            add_loose(result, work, quote)
            return
    elif (
        not dates
        and at.HEADING.search(sentence)
        and re.fullmatch(r"\W*(?:eta|到貨日?|到廠日?|交期)\W*", sentence, re.I)
    ):
        state.heading = DateBasis.ARRIVAL

    # 4. "In several deliveries:", and the dates follow in the next lines.
    if state.announced and not dates:
        result.loose.append(state.announced)
        state.in_list = False
    state.announced = ""
    state.in_list = state.in_list and bool(dates)
    pieces, question = cut_into_pieces(sentence, work, tokens, dates, known, state)
    if (
        re.search(r":\s*$", sentence)
        and not title
        and not dates
        and (w.DELIVERY.search(work) or ships or arrives)
        and not w.QUANTITY.search(blank_all(work, w.NOT_QUANTITY))
        and not w.CONFIRM.search(work)
        and not unexplained(work, beside_value=True)
    ):
        state.announced = quote
        state.in_list = True
        if bool(ships) != bool(arrives):
            state.heading = DateBasis.SHIPMENT if ships else DateBasis.ARRIVAL
        return

    # 5. A subject only says what the message is about, unless it speaks of a delivery.
    if title == "BUYER":
        return
    if title and (
        not re.search(r"到|交|改|延|漲|deliver|ship|arriv|delay|postpon", sentence, re.I)
        or not re.search(r"\d{1,2}[/月]\d|%|\d{4}-\d", sentence)
    ):
        changes = w.CHANGE.search(work) or w.NEGATION.search(work) or w.RESTRICTS.search(work)
        if unexplained(work) and not unexplained(blank_all(work, w.TOPIC)):
            result.topic = quote
        elif changes:
            result.loose.append(quote)
        elif unexplained(work):
            result.other_sentences.append(OtherSentence(quote=quote, code="NOT_UNDERSTOOD"))
        return

    # 6. Words outside of all pieces belong to no line.
    excepting = at.EXCEPT.search(sentence) is not None
    if w.FROM_LATER.search(sentence):
        state.later_orders = True
    elif tokens:
        state.later_orders = False
    if tokens:
        work = blank_all(work, at.EXCEPT)
    outside = work
    for _, piece_start, piece_end in pieces:
        outside = blank(outside, piece_start, piece_end)
    add_loose(result, outside, quote)
    carried = not tokens  # the lines were named in an earlier sentence
    without_polite = blank_all(sentence, w.POLITE)
    other_codes = [code for code, p in w.OTHER_SENTENCES if p.search(without_polite)]
    if carried and w.ANOTHER.search(sentence):
        # "Another batch comes on 1/20": of which line is not said.
        code = other_codes[0] if other_codes else "DATE" if dates else "NOT_UNDERSTOOD"
        result.other_sentences.append(OtherSentence(quote=quote, code=code))
        result.loose.append(quote)
        return
    used_price = False
    asked_generally = False
    for targets, piece_start, piece_end in pieces:
        piece = work[piece_start:piece_end]
        quote_here = original[piece_start:piece_end].strip(" \t\r\n，,、;；") or quote
        here = []
        for d in dates:
            if piece_start <= d.start < piece_end:
                day = FoundDate(d.start - piece_start, d.end - piece_start, d.value, d.in_words)
                here.append(day)
        reading = read_facts(
            piece, quote_here, here, question, work, state.heading, known.received_on
        )

        if state.later_orders:
            reading.from_later = True

        # "All prices rise by 3%" is no price of the line that is named beside it.
        if reading.says_price() and w.GENERAL_PRICE.search(piece):
            reading.price = reading.price_percent = reading.price_by = reading.currency = None

        # A confirmation behind the order alone covers the order, a date may not.
        short_all = at.ALL_SHORT.search(piece) is not None
        only_order = len(targets) == 1 and not targets[0].line_no and not targets[0].materials
        if carried:
            has_value = bool(reading.parts or reading.says_price())
            if reading.weak and not any(t.line_no or t.materials for t in targets):
                result.other_sentences.append(
                    OtherSentence(quote=quote, code="CONFIRMATION_WITHOUT_ORDER")
                )
                add_loose(result, work, quote)
                break
            general = re.search(r"全面|所有|全部|各|\ball\b|\bevery", sentence, re.I)
            if reading.says_price() and (
                general or reading.price_percent is not None or not targets
            ):
                # No line is named: shown among the other sentences.
                reading.price = reading.price_percent = reading.price_by = reading.currency = None
            if reading.is_empty():
                about_a_mail = re.search(r"來信|來函|郵件|\be?-?mail\b|\bletter\b", sentence, re.I)
                if dates and not about_a_mail:
                    result.other_sentences.append(OtherSentence(quote=quote, code="DATE"))
                    if not w.NOT_A_DELIVERY.search(sentence):
                        result.loose.append(quote)
                elif not other_codes:
                    add_loose(result, work, quote)
                break
            certain = reading.says_price() or any(p.day or p.quantity for p in reading.parts)
            speaks_of_delivery = (
                w.ARRIVAL.search(work) or w.SHIPMENT.search(work) or w.DELIVERY.search(work)
            )
            only_condition = "CONDITION" in other_codes and not speaks_of_delivery
            if other_codes and (not certain or only_condition):
                break  # shown among the other sentences
            if is_specification and not certain and not reading.same:
                result.loose.append(quote)
                break
            open_context = bool(result.statements) and result.statements[-1].reading.parts
            changes = w.CHANGE.search(work) or w.NEGATION.search(work)
            if not has_value and not reading.same and not (speaks_of_delivery or changes):
                result.loose.append(quote)
                break
            unnamed_day = here and open_context and not state.in_list
            if unnamed_day and not speaks_of_delivery and not reading.says_price():
                result.other_sentences.append(OtherSentence(quote=quote, code="DATE"))
                result.loose.append(quote)
                break
            if not targets:
                if len(known.own_pos) == 1 and not has_value and reading.same:
                    targets = [Target(po_id=known.own_pos[0])]
                elif (
                    reading.same
                    and not has_value
                    and not (reading.unclear or reading.price_unclear)
                ):
                    result.other_sentences.append(
                        OtherSentence(quote=quote, code="CONFIRMATION_WITHOUT_ORDER")
                    )
                    add_loose(result, work, quote)
                    break
                else:
                    result.statements.append(
                        Statement(Scope.OPEN, reading, candidates=known.own_keys)
                    )
                    used_price = True
                    break
        elif question and only_order and not here and not w.CHANGE.search(piece):
            asked_generally = True  # "may we invoice PO-1 earlier?"
            continue
        elif reading.is_empty():
            exact = [t for t in targets if t.line_no or (t.materials and not t.fragment)]
            if is_specification or (other_codes and not exact):
                add_loose(result, piece, quote)
                continue
            if reading.leftover or (excepting and not exact):
                reading.unclear.append(quote_here)  # it is named, and it is not understood
            elif exact:
                targets = exact
            else:
                continue  # "PO-1 received, thank you"
        if is_specification and not here and not reading.says_price() and not reading.same:
            result.loose.append(quote)
            continue

        used_price = used_price or reading.says_price() or "PRICE" in reading.same
        if at.RESPECTIVELY.search(piece) and len(targets) > 1:
            if len(reading.parts) == len(targets):
                for target, said_part in zip(targets, reading.parts, strict=True):
                    single = Reading(
                        quote=quote_here,
                        parts=[said_part],
                        unclear=[u for u in reading.unclear if len(here) != len(targets)],
                        leftover=reading.leftover,
                        may_suggest=reading.may_suggest,
                    )
                    add_statement(
                        result, target, single, known.own_keys, known.material_of, known.own_pos
                    )
                continue
            reading.unclear.append(quote_here)
        for target in targets:
            if only_order and target.scope is None and short_all:
                target.scope = Scope.ALL
            if target.scope is Scope.OTHERS and (target.po_id is None or target.inherited_po):
                # "The others as ordered" behind two orders means the other lines of both: of
                # those named in this line of the text, else of all named so far.
                named_so_far = [s.po_id for s in result.statements if s.po_id]
                for po_id in dict.fromkeys(state.orders_in_line or named_so_far):
                    others = Target(po_id=po_id, scope=Scope.OTHERS)
                    add_statement(
                        result, others, reading, known.own_keys, known.material_of, known.own_pos
                    )
                if state.orders_in_line or named_so_far:
                    continue
            add_statement(result, target, reading, known.own_keys, known.material_of, known.own_pos)

    # 7. What else a person has to see.
    restricts = w.RESTRICTS.search(work) is not None
    if other_codes:
        result.other_sentences.append(OtherSentence(quote=quote, code=other_codes[0]))
        if restricts or "CONDITION" in other_codes:
            result.loose.append(quote)
        return
    percent = w.PERCENT.search(work)
    speaks_of_price = (
        percent
        or w.MONEY.search(work)
        or w.AMOUNT.search(work)
        or w.PRICE_WORD.search(work)
        or w.PRICE_CHANGE.search(work)
    )
    if speaks_of_price and not used_price:
        code = "PERCENT" if percent else "PRICE"
        result.other_sentences.append(OtherSentence(quote=quote, code=code))
        if restricts or not w.GENERAL_PRICE.search(work):
            result.loose.append(quote)
    elif question and (carried or asked_generally):
        result.other_sentences.append(OtherSentence(quote=quote, code="QUESTION"))
        result.loose.append(quote)


def typed_in_old_text(body: str, old: list[tuple[int, int]]) -> list[str]:
    """Lines of the quoted mail that look as if the supplier had written them there."""
    start = next((a for a, _ in old if at.MARKER.match(body, a)), None)
    if start is None:
        return []
    marker = at.MARKER.match(body, start)
    begin = marker.end() if marker else start
    further = at.MARKER.search(body, begin)
    while further and not body[begin : further.start()].strip():
        begin = further.end()  # "--- Original Message ---" and "From:" stand together
        further = at.MARKER.search(body, begin)
    # Behind `further` stands an even older mail; it may be one of the supplier.
    quoted = body[begin : further.start() if further else len(body)]
    typed = []
    signs_seen = False
    for line in quoted.split("\n")[:MOST_LINES]:
        text = w.plain(line[:LONGEST_LINE])
        if not text.strip() or at.HEADER.match(text) or at.CLOSING.match(text):
            continue
        with_sign = re.match(r"\s*>", text) is not None
        signs_seen = signs_seen or with_sign
        marked = at.ANSWER_MARK.search(re.sub(r"^[\s>]+", "", text))
        answers = at.SUPPLIER_WORDS.search(text) and not at.BUYER_WORDS.search(text)
        if (signs_seen and not with_sign) or marked or answers:
            typed.append(line[:300])
    return typed


def marked_in_old_text(body: str, known: Known) -> list[str]:
    """Lines of a quoted mail with a mark that a plain quoted line does not have. The person is
    warned; the lines of the order do not become unclear through it."""
    marker = at.MARKER.search(body)
    quoted_from = marker.start() if marker else len(body)
    marked = []
    position = 0
    for number_of_line, line in enumerate(body.split("\n")):
        start = position
        position += len(line) + 1
        if number_of_line >= MOST_LINES:
            break
        text = w.plain(line[:LONGEST_LINE])
        with_sign = re.match(r"\s*>", text) is not None
        header = at.MARKER.match(line) or at.HEADER.match(text)
        if header or (start < quoted_from and not with_sign):
            continue
        text = re.sub(r"^[\s>]+", "", text)
        behind = text.split("?", 1)[1] if "?" in text else ""
        answered = re.search(r"\w", behind) and not at.THANKS.match(behind)
        if at.TYPED_MARK.search(text) or answered or len(find_names(text, known)[2]) > 1:
            marked.append(line[:300])
    return marked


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
        elif reading.same and not (reading.parts or reading.unclear or reading.price_unclear):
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
