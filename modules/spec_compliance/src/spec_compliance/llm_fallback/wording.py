"""Words and signs the program checks know.

The checks accept a statement only if *every* word in it is known here. An unknown word may
change what the number means ("reflectance", "rear glass", "target"), so it sends the item to a
person. The rejected word is reported: widen the list only with evidence from stored replies.
"""

from __future__ import annotations

import re

from spec_compliance.v3.extract import _NOT_A_PROMISE, OVERRIDE
from spec_compliance.v3.reader import clean
from spec_compliance.v3.values import ALT, UNIT_FORMS, normalise

_COMMON = """
a an the of for in on at as by with and or we our you your this that these it its is are be been
will shall must has have every each all any whole entire delivered supplied produced finished
product products goods item items tolerance tolerances sheet sheets pane panes piece pieces roll
rolls module modules unit property properties parameter characteristic characteristics value
values figure kept keep keeps held hold holds stays stay remains remain lies lie amounts
mechanical optical electrical chemical thermal physical dimensional performance dimensions
according per standard method tested measured accordance
"""
_PROMISE = """
guarantee guarantees guaranteed guaranteeing warrant warrants warranted promise promises promised
commit commits committed assure assures assured ensure ensures ensured specify specifies specified
specification spec limit limits requirement required acceptance criterion criteria supplier
manufacturer seller
"""
_RESULT = """
found actual result results test was were determined obtained lab laboratory lot batch sample
samples inspection pass passed ok
"""
_IN_PARENTHESES = """
min max nm m h hours rh c k stc am uv cycles condition conditions state band after under to test
mated wavelength range humidity temperature
"""
_CJK_COMMON = (
    "每个",
    "每片",
    "我们",
    "产品",
    "玻璃",
    "保证值",
    "保证",
    "承诺",
    "技术",
    "指标",
    "要求",
    "标准",
    "规格",
)
_CJK_RESULT = ("实测值", "实测", "检测结果", "检测", "结果", "合格")

WORDS_GUARANTEE = frozenset((_COMMON + _PROMISE).split())
WORDS_RESULT = frozenset((_COMMON + _PROMISE + _RESULT).split())
WORDS_PARENTHESES = frozenset(_IN_PARENTHESES.split())

PARENTHESES = re.compile(r"\([^()\[\]]*\)|\[[^()\[\]]*\]")
TYPICAL = re.compile(
    r"\btyp(?:ical(?:ly)?)?\b|\baverage\b|\bnominal\b|\breference values?\b|典型|平均|参考|參考",
    re.I,
)
# A remark about all values of the document: "The values above are typical test results ...".
_VALUES = (
    r"(?:\b(?:values?|data|figures|results|properties|parameters|specifications?)\b"
    r"|数值|數值|数据|數據|参数|參數)"
)
_ONLY_TYPICAL = (
    r"(?:\btypical\b|\baverages?\b|\bfor (?:your )?(?:reference|information|guidance)\b"
    r"|\b(?:reference|information|guidance) (?:values?|only)\b|典型|平均|参考|參考)"
)
TYPICAL_NOTE = re.compile(
    rf"{_VALUES}[^.。]{{0,80}}?(?<!not )(?<!no ){_ONLY_TYPICAL}"
    rf"|\b(?:these|above|listed|given|stated)\b[^.。]{{0,40}}?(?<!not )(?<!no ){_ONLY_TYPICAL}"
    rf"[^.。]{{0,30}}?{_VALUES}"
    r"|\ball (?:the )?typical (?:values|data)\b|(?:仅|僅)供参考|(?:仅|僅)供參考",
    re.I,
)
_HEDGE = re.compile(
    r"\b(?:target(?:s|ed)?|goal|expected|estimated|preliminary|draft|example|e\.g\.|optional"
    r"|(?:for|as) (?:reference|information|guidance)|competitor|obsolete|withdrawn|if|unless)\b"
    r"|目标|预计|参考|示例",
    re.I,
)
_NEGATION = re.compile(
    r"\b(?:not|no|never|none|cannot|without|neither|nor|except|excluding|non)\b|n['’]t\b"  # noqa: RUF001
    r"|[不未无非没]",
    re.I,
)
_NUMBERED = re.compile(r"\b(?:No|NO|no)\.\s*(?=[A-Z]{0,4}-?\d)")  # "Lot No. 12"

# Text next to the value that belongs to it: the model cut the value short.
LEFT_CUT = re.compile(
    r"(?:[≥≤<>≧≦±~/^×*+]|\d[\s.,]*|\b(?:min|max|minimum|maximum|not|no|never|than|least|most|to"  # noqa: RUF001
    r"|between|or|below|above|exceed(?:s|ing)?|over|up|approx|about|circa|ca)\b\.?(?:\s+of)?\s*:?"
    r"|[不小大低高]于|[不约])\s*$",
    re.I,
)
# "We keep to min. 25.4 %" is not a range. "10 mm to", "up to" and a bare number stay cut.
_TO = re.compile(r"\bto\s*$", re.I)
_TO_OF_RANGE = re.compile(r"(?:\bup|\d\S*(?:\s+\S+){0,3})\s+to\s*$", re.I)
_BARE_NUMBER = re.compile(r"[-+−]?\d[\d.,]*(?:\s*E[-+]?\d+)?\s*\S*", re.I)  # noqa: RUF001


def plain_to(left: str, value: str) -> bool:
    """The word before the value is a "to" that is not part of a range or a limit."""
    return bool(
        _TO.search(left) and not _TO_OF_RANGE.search(left) and not _BARE_NUMBER.fullmatch(value)
    )


LEFT_CUT_NUMBER = re.compile(r"[–—−-]\s*$")  # a sign or range dash before a bare number  # noqa: RUF001
RIGHT_CUT = re.compile(
    r"^(?:[\w²³^/·]|\s*(?:[≥≤<>±~–—−^×*+%°℃Ωμ]|-\s*\d|/\s*[-+\d]|x\s*10|E[-+]?\d"  # noqa: RUF001
    r"|[.,]\d|,?\s*tol|\(\s*(?:[+±-]|min|max)|\b(?:min|max|minimum|maximum|to|or)\b|以上|以下))",
    re.I,
)
CATEGORY_CUT = re.compile(r"^\s*(?:[-/,&+]|or\b|and\b)", re.I)  # "POE / EVA", "MC4 or H4"
CONDITION_BEFORE = re.compile(r"(?:\b(?:at|after|under|during|within|with|for)|@)\s*$", re.I)

# Test conditions in a unit that no other result of the item can have.
CONDITION_NUMBER = re.compile(r"\d[\d.,]*\s*(?:(?P<degc>°C)|nm\b|h\b|hours?\b|cycles?\b|kWh\b)")
_BOUND_WORDS = re.compile(r"\b(?:min|max)\b\.?|\b(?:between|and|to|tolerance)\b", re.I)
_NUMBER = re.compile(r"\d+(?:\.\d+)?(?:E[-+]?\d+)?")
_COUNT_UNITS = ("pcs", "pieces", "particles", "fragments", "HW")


def negated(text: str, decimal_comma: bool) -> bool:
    """A negation other than a written limit such as "not less than 80"."""
    return bool(_NEGATION.search(normalise(_NUMBERED.sub(" ", text), decimal_comma)))


def not_a_promise(text: str) -> str | None:
    for pattern in (_NOT_A_PROMISE, OVERRIDE, _HEDGE):
        if m := pattern.search(text):
            return m[0]
    return None


def unknown_word(text: str, known: frozenset[str], result: bool) -> str | None:
    """The first word that is not known. ``text`` has names, units and the value removed."""
    cjk = _CJK_COMMON + (_CJK_RESULT if result else ())
    for term in sorted(cjk, key=len, reverse=True):
        text = text.replace(term, " ")
    for word in re.findall(r"[^\W\d_]+", text):
        if word.lower() not in known:
            return str(word)
    return None


def unit_forms(unit: str) -> tuple[str, ...]:
    """Accepted spellings, as they look after ``reader.clean``."""
    if unit == "1":
        return _COUNT_UNITS
    alt = ALT[unit][0] if unit in ALT else ()
    return tuple(dict.fromkeys(clean(f) for f in (*UNIT_FORMS.get(unit, ()), *alt)))


def written_units(text: str, unit: str, *, keep: bool = False) -> tuple[set[str], str]:
    """(spellings of the item's unit in ``text``, the rest of the text).

    Without ``keep`` numbers and limit signs are removed as well: a clean value leaves ""."""
    found: set[str] = set()

    def take(m: re.Match[str]) -> str:
        found.add(m[0])
        return " "

    forms = "|".join(re.escape(f) for f in sorted(unit_forms(unit), key=len, reverse=True))
    if forms:
        text = re.sub(rf"(?<![^\W\d_])(?:{forms})(?![\w/·²³°%])", take, text)
    if keep:
        return found, text
    text = _BOUND_WORDS.sub(" ", normalise(text, False))
    text = _NUMBER.sub(" ", text)
    return found, re.sub(r"[\s≥≤<>±~–—−+/():.,-]", "", text)  # noqa: RUF001


def number_count(value_text: str, decimal_comma: bool) -> int:
    text = normalise(value_text, decimal_comma)
    return len(_NUMBER.findall(re.sub(r"(?:mm|cm|m)²", " ", text)))
