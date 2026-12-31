# ruff: noqa: E501
"""Dates in a message. A date that is impossible, vague or can be read in two ways has no value."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

DIGITS = "一二三四五六七八九"
WEEKDAYS = "一二三四五六日"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
ENGLISH_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTH = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
DAY_NAME = (
    r"(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?"
    r"|sat(?:urday)?|sun(?:day)?)"
)
YEAR = (
    r"(20[2-4]\d)(?!\d|\s?(?:pcs|pieces|ea\b|units|sets|kg|個|片))"  # "16 March, 2000 pcs" has none
)
WEEK = r"(?:週|星期|禮拜)"

NUMERIC = [
    ("YMD", r"(?<![\d./-])(20\d\d)\s?[-/.年]\s?(\d{1,2})\s?[-/.月]\s?(\d{1,2})(?!\d)\s?日?"),
    ("YMD", r"(?<!\d)(20\d\d)(0[1-9]|1[0-2])([0-3]\d)(?!\d)"),
    (
        "ROC",
        r"(?<![\d./,-])(?:民國\s?)?(1[0-4]\d)\s?[-/.年]\s?(\d{1,2})\s?[-/.月]\s?(\d{1,2})(?!\d)\s?日?",
    ),
    ("THREE", r"(?<![\d./-])(\d{1,2})[-/.](\d{1,2})[-/.](20\d\d|\d\d)(?!\d)"),
    (
        "DAY_MONTH",
        r"(?<![\d/.])(\d{1,2})(?:st|nd|rd|th)?[\s.,-]{0,2}(?:of\s)?"
        + MONTH
        + r"(?![a-z])(?:[\s.,'-]{1,2}"
        + YEAR
        + r")?",
    ),
    (
        "MONTH_DAY",
        r"(?<![a-z])"
        + MONTH
        + r"[\s.-]{0,2}(\d{1,2})(?:st|nd|rd|th)?(?![\d%])(?:[\s,]{1,2}"
        + YEAR
        + r")?",
    ),
    ("CN", r"(?<!\d)(\d{1,2})\s?月\s?(\d{1,2})(?!\d)\s?[日號]?"),
    ("CN", r"([一二三四五六七八九十]{1,2})月([一二三四五六七八九十]{1,3})[日號]"),
    ("SLASH", r"(?<![\d/.a-z])(\d{1,2})/(\d{1,2})(?![\d/])"),
    ("CN", r"(?<![\d/.a-z-])(0[1-9]|1[0-2])-([0-3]\d)(?![\d-])"),
    (
        "CN",
        r"(?<![\d/.,a-z-])(1[0-2]|[1-9])\.(\d{1,2})(?=\s?(?:到貨|到廠|送達|交貨|出貨|前到|可到|會到))",
    ),
]
VAGUE = (
    r"明後天|這兩天|這幾天|過幾天|近日|近期|不日|隔天|隔日|[盡儘](?:快|速)(?!趕工|通知|回覆)|年底|年初|年前|年後|過年|春節|農曆年"
    r"|(?:\d{1,2}\s?月|[一二三四五六七八九十]{1,2}月|本月|這個月|下個月|下月|當月|月)\s?(?:上旬|中旬|下旬|初|中|底|末)"
    r"|(?:上|中|下)旬|(?:下下|下|本|這)(?![週周]的?(?:出貨|生產)計)(?:個)?"
    + WEEK
    + r"(?:初|中|底|末|內)?|下個月|下月|本月|週末|第\s?\d{1,2}\s?週"
    r"|(?<![\d一二三四五六七八九十])(?:\d{1,2}|[一二三四五六七八九十]{1,2})\s?月(?:份)?"
    r"|\basap\b|as soon as possible|\bsoon\b|\bshortly\b"
    r"|(?:\bthe )?(?:end|middle|beginning|start|early|mid|late)[\s-](?:of[\s-])?(?:the[\s-]|this[\s-]|next[\s-])?(?:month|week|year|"
    + MONTH
    + r")(?![a-z])"
    r"|(?:next|this|following) (?:week|month)|\b(?:cw|wk|week)\s?\d{1,2}\b|\bin "
    + MONTH
    + r"(?![a-z])"
    r"|(?:chinese|lunar) new year|\bcny\b(?=\s?(?:holiday|break))"
)
RELATIVE = {
    "今天": 0, "今日": 0, "本日": 0, "明天": 1, "明日": 1, "大後天": 3, "後天": 2, "後日": 2,
    "昨天": -1, "昨日": -1, "前天": -2, "today": 0, "the day after tomorrow": 2, "tomorrow": 1,
    "yesterday": -1,
}  # fmt: skip


@dataclass
class FoundDate:
    start: int
    end: int
    value: date | None  # None: unclear
    in_words: bool = False  # "next Friday"; to be shown together with the day


def chinese_number(text: str) -> int:
    """1 to 99 in digits or Chinese numerals; 0 if it is no number."""
    if text.isdigit():
        return int(text)
    if "十" in text:
        tens, _, ones = text.partition("十")
        return (DIGITS.find(tens) + 1 if tens else 1) * 10 + (DIGITS.find(ones) + 1 if ones else 0)
    return DIGITS.find(text) + 1


def real_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def nearest_year(month: int, day: int, received_on: date) -> date | None:
    """The year is not written: the one that lies nearest to the day of the message."""
    found = []
    for year in (received_on.year - 1, received_on.year, received_on.year + 1):
        value = real_date(year, month, day)
        if value is not None:
            found.append(value)
    if not found:
        return None
    return min(found, key=lambda value: abs((value - received_on).days))


def find_dates(text: str, received_on: date, order: str) -> list[FoundDate]:
    """All dates of `text`. `order`: "MD": 1/8 is January 8th, "DM": August 1st, "": unknown."""
    found: list[FoundDate] = []
    rest = text.lower()

    # 1. Dates in numbers and month names. What is read is blanked out for the next pattern.
    for kind, pattern in NUMERIC:
        for m in list(re.finditer(pattern, rest)):
            value: date | None = None
            if kind == "YMD":
                value = real_date(int(m[1]), int(m[2]), int(m[3]))
            elif kind == "ROC":
                value = real_date(int(m[1]) + 1911, int(m[2]), int(m[3]))
            elif kind == "THREE":
                a, b, c = int(m[1]), int(m[2]), int(m[3])
                if c >= 100:
                    readings = [real_date(c, a, b), real_date(c, b, a)]
                else:
                    readings = [real_date(2000 + c, a, b), real_date(2000 + c, b, a)]
                    readings.append(real_date(2000 + a, b, c))
                    readings = [r for r in readings if r and abs((r - received_on).days) < 550]
                possible = {r for r in readings if r is not None}
                value = possible.pop() if len(possible) == 1 else None
            elif kind in ("DAY_MONTH", "MONTH_DAY"):
                day_text, month_text = (m[1], m[2]) if kind == "DAY_MONTH" else (m[2], m[1])
                if month_text == "may" and text[m.start() : m.end()].find("may") >= 0:
                    continue  # the verb
                month = MONTHS.index(month_text[:3]) + 1
                if m[3]:
                    value = real_date(int(m[3]), month, int(day_text))
                else:
                    value = nearest_year(month, int(day_text), received_on)
            elif kind == "CN":
                value = nearest_year(chinese_number(m[1]), chinese_number(m[2]), received_on)
            else:
                a, b = int(m[1]), int(m[2])
                if order == "MD":
                    value = nearest_year(a, b, received_on)
                elif order == "DM" or a > 12:
                    value = nearest_year(b, a, received_on)
                elif b > 12 or a == b:
                    value = nearest_year(a, b, received_on)
            start, end = m.start(), m.end()

            # A weekday beside the date must agree with it.
            after = re.match(
                r"\s?\(?\s?(?:"
                + WEEK
                + r"([一二三四五六日天])|"
                + DAY_NAME
                + r"(?![a-z]))\s?\)?|\s?\(([一二三四五六日天])\)",
                rest[end : end + 20],
            )
            before = re.search(DAY_NAME + r"[\s,.(]{1,3}$", rest[max(0, start - 14) : start])
            named = None
            if after:
                chinese = after[1] or after[3]
                named = "日" if chinese == "天" else chinese
                index = WEEKDAYS.index(named) if named else ENGLISH_DAYS.index(after[2][:3])
                end += after.end()
            elif before:
                index = ENGLISH_DAYS.index(before[1][:3])
                start -= len(before[0])
            if (after or before) and value is not None and value.weekday() != index:
                value = None
            found.append(FoundDate(start, end, value))
            rest = rest[:start] + "\x00" * (end - start) + rest[end:]

    # 2. Words that count from the day of the message.
    monday = received_on - timedelta(days=received_on.weekday())
    for m in list(
        re.finditer(r"明後天|" + "|".join(sorted(RELATIVE, key=len, reverse=True)), rest)
    ):
        if m[0] in RELATIVE:
            value = received_on + timedelta(days=RELATIVE[m[0]])
            found.append(FoundDate(m.start(), m.end(), value))
            rest = rest[: m.start()] + "\x00" * len(m[0]) + rest[m.end() :]
    for m in list(re.finditer(r"(下下|下|本|這)?(?:個)?" + WEEK + r"([一二三四五六日天])", rest)):
        index = WEEKDAYS.index("日" if m[2] == "天" else m[2])
        if m[1] == "下下":
            value = monday + timedelta(days=14 + index)
        elif m[1] == "下":
            value = monday + timedelta(days=7 + index)
        elif m[1] or index > received_on.weekday():
            value = monday + timedelta(days=index)
        else:
            value = None  # "Monday", said on a Thursday
        found.append(FoundDate(m.start(), m.end(), value))
        rest = rest[: m.start()] + "\x00" * len(m[0]) + rest[m.end() :]
    for m in list(re.finditer(r"\b(next |this |coming )?" + DAY_NAME + r"\b( next week)?", rest)):
        if m[0] in ("sat", "sun", "mon", "wed"):
            continue
        index = ENGLISH_DAYS.index(m[2][:3])
        this_week = index > received_on.weekday()
        if m[3]:
            value = monday + timedelta(days=7 + index)
        elif m[1] == "next ":
            value = None if this_week else monday + timedelta(days=7 + index)
        else:
            value = monday + timedelta(days=index) if this_week else None
        found.append(FoundDate(m.start(), m.end(), value))
        rest = rest[: m.start()] + "\x00" * len(m[0]) + rest[m.end() :]

    # 3. A day without a month: the coming one of this month, otherwise unclear.
    for m in list(
        re.finditer(
            r"(?<![\d第/.,a-z-])(\d{1,2})\s?[號日](?![\d內後間])(?!以[內後])|\bthe (\d{1,2})(?:st|nd|rd|th)\b(?! (?:item|line))",
            rest,
        )
    ):
        day = int(m[1] or m[2])
        value = None
        if day >= received_on.day:
            value = real_date(received_on.year, received_on.month, day)
        found.append(FoundDate(m.start(), m.end(), value))
        rest = rest[: m.start()] + "\x00" * len(m[0]) + rest[m.end() :]

    # 4. Vague words.
    for m in re.finditer(VAGUE, rest):
        found.append(FoundDate(m.start(), m.end(), None))
    found.sort(key=lambda f: f.start)

    for one in found:
        one.in_words = not re.search(r"\d", text[one.start : one.end])

    # 5. "1/18-1/20", "1/18~20", "1/18 or 1/20": two days, so none is certain.
    for i, one in enumerate(found):
        following = found[i + 1] if i + 1 < len(found) else None
        between = text[one.end : following.start].strip().lower() if following else ""
        if following and between in ("-", "~", "至", "或", "或是", "或者", "or", "/"):
            one.value = None
            following.value = None
        tail = re.match(r"\s?[-~]\s?\d{1,2}(?![\d,./])\s?[日號]?", text[one.end : one.end + 8])
        if tail and between not in ("-", "~"):
            one.value = None
            one.end += tail.end()
        head = re.search(r"(?<![\d/])\d{1,2}\s?[-~]\s?$", text[max(0, one.start - 6) : one.start])
        if head and not (i and found[i - 1].end > one.start - len(head[0])):
            one.value = None
    return found
