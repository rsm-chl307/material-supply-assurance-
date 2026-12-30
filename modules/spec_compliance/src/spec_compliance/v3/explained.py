"""The last check on a value (0.4.0, ADR-039): is everything around it understood?

The extractor knows a limited set of layouts. A value is used only if every word of its own
statement is known and no number near it is left unexplained. Otherwise a person decides. The
check therefore also stops wordings nobody thought of.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace

from spec_compliance.v3.names import NAME, Names
from spec_compliance.v3.reader import Document, Row, clean
from spec_compliance.v3.register import CtqSpec
from spec_compliance.v3.values import ALT, UNIT_FORMS
from spec_compliance.v3.vocabulary import KNOWN, KNOWN_CJK, KNOWN_RESULT, NOT_BINDING

STANDARD = re.compile(
    r"\b(?:ISO|IEC|GB/T|GB|JC/T|EN|ASTM|UL|DIN|JIS|SEMI|IEC/TS|T/\w+)\s*(?:[A-Z]{1,3}[- ]?)?"
    r"\d[\d.]*"
    r"(?:[-:]\d+)*(?:\.\d+)?"
)
CODE = re.compile(r"(?<![A-Za-z0-9-])([A-Z]{2,4})-?\d{2,}[A-Z0-9-]*(?![A-Za-z0-9])")
# A value that no longer counts, or never did.
VOID = re.compile(
    r"\b(?:no longer|not)\s+(?:valid|applicable|in force|current)\b|\bwithdrawn\b|\bobsolete\b"
    r"|\breplaced(?!\s+by:)\b|\bsuperseded\b|\bcancell?ed\b|\bvoid\b|\binvalid\b|\bexpired\b"
    r"|\b(?:old|former|previous|earlier)\s+(?:values?|limits?|editions?|issues?|revisions?|versions?)\b"
    r"|\b(?:valid\s+)?until\s+(?:\d|[A-Z][a-z]+\s+\d)|作废|废止|旧值",
    re.I,
)
VALID = re.compile(
    r"\b(?:new|current|valid|in force|replaces|since)\b"
    r"|\bthis (?:edition|issue|revision|version|sheet)\b"
    r"|现行|新值",
    re.I,
)
# Beside a value these words mean that some other number may count, or this one may not.
DOUBT = re.compile(
    r"\bexcept\w*|\bdeviat\w*|\binstead\b|\bdiffer(?:s|ent|ing)?\b|\bunless\b|\boptional\b"
    r"|\b(?:asked|requested|request|wish(?:ed|es)?|desired|enquir\w+|inquir\w+|proposed)\b"
    r"|\b(?:void|withdrawn|obsolete|superseded|invalid|provisional|preliminary|draft|expired)\b"
    r"|\bno longer\b|\bnot\s+(?:\w+\s+)?(?:guaranteed|binding|valid|promised|assessed)\b"
    r"|\b(?:previous|former|earlier|old)\s+(?:values?|limits?|editions?|lots?|revisions?)\b",
    re.I,
)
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
# "The figures under 'Lots of last year' are for information": about one part of the document.
_ONE_PART = re.compile(
    r"[\"“”]|\b(?:under|last|previous|former|annex|appendix|section|column)\b", re.I
)
# "This data does not constitute any guarantee of properties": the document promises nothing.
NO_PROMISE = re.compile(
    r"\b(?:no|not|without|nor)\b[^.。;\d]{0,60}\b(?:warrant\w*|guarantee[sd]?)\b[^.。;\d]{0,40}"
    r"\b(?:propert\w+|values?|data|information|accura\w+|characteristics?|specifications?)\b"
    r"|\b(?:values?|data|information|figures?)\b[^.。;\d]{0,80}"
    r"\b(?:do(?:es)? not|are not|is not|without|no)\b[^.。;\d]{0,40}"
    r"\b(?:warrant\w*|guarantee[sd]?)\b"
    r"|不(?:作为|構成|构成)[^。]{0,12}(?:保证|保證|承诺|承諾)",
    re.I,
)
# "Cette fiche est sans engagement et ne constitue pas un document contractuel": the document binds
# nobody, so its limits are no promise either (0.13.0). A common warranty clause is not meant.
NOT_A_CONTRACT = re.compile(
    r"\bwithout (?:any )?commitment\b|\bsans engagement\b|\bnon[- ]?binding\b|\bunverbindlich\w*"
    r"|\b(?:is|are|be) not (?:be )?(?:legally )?binding\b|\bnot be (?:legally )?binding\b"
    r"|\b(?:not|no|non|pas)\b[^.。;\d]{0,40}\bcontract(?:ual|uelle?)\b"
    r"|不具(?:有)?(?:合同|合約|合约|法律)?(?:上的)?(?:约束|約束)力"
    r"|不(?:构成|構成|作为|作為)[^。]{0,12}(?:合同|合約|合约|契約)",
    re.I,
)
# The document promises this very value, whatever a general remark says.
PROMISED = re.compile(r"(?<!not )\b(?:guarantee[sd]?|warrant(?:s|ed)?)\b|保证|保證", re.I)


# Words before a remark that name nothing in particular: "Note: all values above are ...".
_NO_SUBJECT = re.compile(
    r"\b(?:notes?|remarks?|the|all|any|these|this|those|above|listed|given|shown|stated|values?|data"
    r"|figures?|information|propert(?:y|ies)|parameters?|results?|technical|product|in|of|on|and|are"
    r"|is|data ?sheet|sheet|table|document|here|they|only)\b"
    r"|[注註备備]|以上|上述|上表|表中|本表|本文件|本文|所列|所提供|物性|所有|全部|技术|技術|产品|產品|性能|数值|數值|数据|數據"
    r"|参数|參數|均|皆|为|為|是|的|[\W\d_]",
    re.I,
)


def names_a_subject(row: Row, form: re.Pattern[str]) -> bool:
    """The remark names what it is about: "EVA typical values are for reference" in a POE sheet."""
    return all(
        _NO_SUBJECT.sub("", re.split(r"[.。;；]", row.text[: m.start()])[-1])  # noqa: RUF001
        for m in form.finditer(row.text)
    )


def whole_remark(row: Row, form: re.Pattern[str]) -> str:
    """The remark in ``row``, if it is about the values of the whole document.

    Only running text counts: a column "Typical value" says nothing about the others. "Typical
    values are for information" sets those apart and leaves the limits as they are."""
    if row.kind != "text" or len(row.cells) != 1:
        return ""
    for m in form.finditer(row.text):
        apart = re.search(r"\btypical\s+$", row.text[: m.start()], re.I)
        # A digit: about one value, "not less than 16 μm (average)".
        if not apart and not _ONE_PART.search(m[0]) and not re.search(r"\d", m[0]):
            return m[0][:60]
    return ""


# Said about the ordered product: it is not like the others.
DIFFERENT = re.compile(
    r"\bexcept\w*|\bdeviat\w*|\binstead\b|\bdiffer(?:s|ent|ing)?\b|\bunless\b"
    r"|\bin place of\b"
    r"|\b(?:lower|higher|softer|harder|weaker|stronger|reduced|lesser|limited|only)\b"
    r"|\bnot (?:for|valid|available|suitable)\b"
    r"|\bon request\b"
    r"|例外|除外|不同",
    re.I,
)
# Said about a whole table or section: none of its numbers is a promise or a result.
# "Typical values, not intended for specification": the same as "for reference only".
_NOT_A_SPECIFICATION = re.compile(
    r"\bnot\s+(?:intended|meant|suitable)\s+(?:for|as)\s+(?:\w+\s+)?specifications?\b", re.I
)
FOR_REFERENCE = re.compile(r"\b(?:reference|information|guidance|orientation) only$", re.I)
WHOLE = re.compile(
    r"\btypical(?:ly)?\b|\b(?:information|reference|guidance|orientation|lab(?:oratory)?) only\b"
    r"|\b(?:request(?:ed|s)?|enquir\w+|inquir\w+|rfq|tender|wish(?:es)?|desired|asked|hoped"
    r"|propos(?:al|ed)|draft|preliminary|provisional|pending|planned|announced|under discussion"
    r"|example|benchmark|(?:market|industry) (?:average|values?)|competitors?|rivals?"
    r"|other (?:makers?|suppliers?|manufacturers?|types?|grades?|lots?|products?|plants?)"
    r"|histor(?:y|ic|ical)|archived?|legacy|statistics|capability|trials?|pilot|prototypes?"
    r"|simulat(?:ed|ion)|calculated|estimate[ds]?|approx(?:\.|imate(?:ly)?)?|roughly|nominally"
    r"|previous|former(?:ly)?|earlier|prior|past|old|retired|expired|rescinded|revoked|annulled"
    r"|cancell?ed|discontinued|outdated|out of date|withdrawn|obsolete|superseded|void|optional"
    r"|corrigend\w+|errat\w+|correction|amend(?:ed|ment)|annex|per order"
    r"|on request|subject to|to be (?:confirmed|agreed|defined)|tb[cd])\b"
    r"|\b(?:until|up to|before|prior to|from|as of)\s+(?:\w+\s+){0,2}[\d./-]*(?:19|20)\d\d\b"
    r"|\bbefore (?:revision|issue|edition|version)\b"
    r"|\bnot\s+(?:\w+\s+)?(?:guaranteed|binding|valid|promised|assessed|for)\b|\bno longer\b"
    r"|典型|参考|历史|作废|旧",
    re.I,
)
# In the row of the value itself: not settled, or not yet in force.
_OPEN = re.compile(
    r"\bto be (?:confirmed|agreed|defined|discussed)\b|\btb[cd]\b"
    r"|\b(?:from|as of|until|up to|before)\s+(?:\w+\s+){0,2}[\d./-]*(?:19|20)\d\d\b",
    re.I,
)
# "Below 2 mm wall thickness: min. 170 MPa": names one item, limits another.
CONDITIONAL = re.compile(
    r"^\W*(?:for|below|above|under|over|if|when|where|up to|from|in case of|with)\b"
    r"|\b(?:softer|harder|weaker|stronger|reduced)\b",
    re.I,
)
# Clauses of a contract or a quality agreement; their numbers limit no property.
OTHER_SUBJECT = re.compile(
    r"\b(?:pack\w*|pallets?|crates?|labels?|desiccant|humidity|storage|stor(?:ed|ing)|stock|stack\w*"
    r"|deliver(?:y|ies)|lead time|transport\w*|payments?|prices?|invoices?|liquidated|penalt\w+"
    r"|audits?|scores?|suppliers?|buyer may|warrant(?:y|ies)|complaints?|claims?|sampling|samples?"
    r"|instruments?|equipment|calibrat\w+|laborator\w+|test conditions|records?|retain\w*|archive"
    r"|remain|substances|order value|homogeneous|gross|retention|revision|change"
    r"|notif\w+|inspection|lots?|order quantit\w+|certif\w+|module power|share)\b",
    re.I,
)
# A line about "the values" beside them: it has to be understood in full.
# Printed on every generated test document.
_NOT_REAL = re.compile(r"SYNTHETIC DOCUMENT\b[^.]*\.?")
_COLUMN = re.compile(r"\bcolumns?\b", re.I)
ABOUT_VALUES = re.compile(r"\b(?:values?|figures|data|limits|results|properties)\b|数值", re.I)
SCOPE = re.compile(r"^\W*(?:\w\)\s*)?(?:valid|applicable|appl(?:y|ies)|only|not)\b", re.I)
_INDEX_HEAD = re.compile(r"\b(?:no|clause|page|date|units?|uom)\b|序号|条款|单位", re.I)
REMARK_HEAD = re.compile(r"\b(?:remarks?|notes?|comments?)\b|备注", re.I)
METHOD_HEAD = re.compile(
    r"\b(?:method|standard|unit|units|uom|clause|no|frequency|sampling|conditions?|remarks?|notes?"
    r"|state|equipment|instrument|date|page)\b|单位|方法|条件|备注|标准|条款|序号",
    re.I,
)
ASIDE_HEAD = re.compile(
    r"\btyp(?:ical)?\b|\baverage\b|\bmean\b|\b(?:was|old|previous|former)\b|\binternal\b"
    r"|\bbuyer\b|\b(?:low|lowest|least|high|highest|most)\b|典型|平均|内控",
    re.I,
)
LIMIT_HEAD = re.compile(
    r"\b(?:limits?|spec\w*|requirements?|required|min|max|guaranteed|permitted|agreed|acceptance"
    r"|ordered|tolerance|nominal)\b|标准|要求|规格|指标",
    re.I,
)
# Comparisons with a negation: here "not" does not deny anything.
COMPARISON = re.compile(
    r"\bno[t]?\s+(?:be\s+|to\s+)?(?:(?:less|lower|smaller|more|greater|higher|larger)\s+than"
    r"|below|under|above|over|exceed(?:ing)?|fall(?:ing)?\s+below)\b"
    r"|\b(?:less|lower|smaller|more|greater|higher|larger)\s+than\b",
    re.I,
)
ONE_OF_SEVERAL = re.compile(r"(?:specimen|sample|piece|point|reading|test|no)\.?\s*\d+", re.I)
BOUND = re.compile(
    r"[≥≤<>≧≦±~]|\b(?:min|max|minimum|maximum|than|least|most|between|to)\b|不[小大低高]于|\d\s*[–-]\s*\d",  # noqa: RUF001
    re.I,
)
# "method: Webster W-20; state: tempered": how something was tested, not what it is.
CONDITION = re.compile(
    r"\b(?:(?:test\s+)?(?:conditions?|methods?|standards?)|state|band|location|area|angle|statistic"
    r"|temperature|speed|storage|drawing|nominal thickness)\s*[:：]\s.*$|\b(?:certified|tested)\s+"  # noqa: RUF001
    r"(?:to|per|according to)\s+(?:IEC|ISO|EN|UL|GB).*$",
    re.I | re.S,
)
MEAN = re.compile(r"\b(?:mean|average)\b|平均", re.I)
_PARENS = re.compile(r"\((?=[^()]*:)(?:[^()]|\([^()]*\))*\)|\[[^\[\]]*\]")
_NUMBER = r"(?<![\w.,-])[-−]?\d+(?:[.,]\d+)*(?:\s*(?:E|[x×*]\s*10\^?)\s*[-+]?\d+)?"  # noqa: RUF001
_NUMBERING = re.compile(
    r"^\W*\d{1,2}(?:\.\d{1,2})*[.):]?\s+(?=[^\W\d])"
)  # "(8) Yellowing", "3.10 Length"
_UNIT_HEAD = re.compile(r"^\W*(?:units?(?: SI)?|uom)\W*$|单位", re.I)
_BARE_VALUE = re.compile(
    r"(?=.*\d)(?:(?:min|max|minimum|maximum|not|less|more|than|at|least|most|between|and|to"
    r"|tolerance)\b\.?|[-−–~±≥≤<>+/(),\s]"  # noqa: RUF001
    r"|\d[\d.,]*(?:E[-+]?\d+)?)*",
    re.I,
)
_UNITS = sorted(
    # Not the forms of "min" and "h": they are words of limits and of test times elsewhere.
    {f for u, fs in UNIT_FORMS.items() if u != "min" for f in fs}
    | {f for u, fs in ALT.items() if u != "min" for f in fs},
    key=len,
    reverse=True,
)
_UNIT = re.compile(rf"(?<![^\W\d_])(?:{'|'.join(re.escape(u) for u in _UNITS)})(?![^\W\d_])")


@dataclass(slots=True)
class Around:
    """What the check needs to know about the document."""

    doc: Document
    excluded: Sequence[bool]
    names: Names
    product: str | None
    certificate: bool
    labels: Iterable[str] = ()  # names of the material and of the ordered variant
    variants: Iterable[str] = ()  # the other variants of the material
    lots: frozenset[str] = frozenset()
    lot: str | None = None
    known_parts: dict[int, list[str]] = field(default_factory=dict)

    known_orphans: list[tuple[Row, frozenset[str] | None]] | None = None
    known_beside: dict[int, list[str]] = field(default_factory=dict)
    known_remarks: dict[bool, str] = field(default_factory=dict)

    def remark(self, *, typical: bool) -> str:
        """A remark on all values of the document: they are typical, or nothing is promised."""
        if typical not in self.known_remarks:
            form = TYPICAL_NOTE if typical else NO_PROMISE
            rows = [r for r in self.doc.rows if whole_remark(r, form)]
            if typical:
                rows = [r for r in rows if not names_a_subject(r, form)]
            else:  # a remark on something named is no verdict on the others, but a doubt
                rows += [r for r in self.doc.rows if whole_remark(r, NOT_A_CONTRACT)]
                rows += [r for r in self.doc.rows if whole_remark(r, TYPICAL_NOTE)]
            self.known_remarks[typical] = (
                whole_remark(rows[0], form)
                or whole_remark(rows[0], NOT_A_CONTRACT)
                or whole_remark(rows[0], TYPICAL_NOTE)
                if rows
                else ""
            )
        return self.known_remarks[typical]

    def parts(self, r: Row, c: CtqSpec, split: Callable[[str], list[str]]) -> list[str]:
        """The statements of a row that name an item; for a table row its cells that count."""
        if r.index not in self.known_parts:
            parts = split(r.text) if len(r.cells) == 1 else [r.text]
            self.known_parts[r.index] = [p for p in parts if self.names.mask(p)[1]]
        parts = self.known_parts[r.index]
        if not parts or len(r.cells) == 1:
            return parts
        kept = [
            x
            for h, x in zip(_heads(r), with_units(r, c), strict=True)
            if not (h and (self._set_aside(h) or METHOD_HEAD.search(h)))
        ]
        return [" | ".join(kept)]

    def _set_aside(self, head: str) -> bool:
        return bool(
            ASIDE_HEAD.search(head)
            or NOT_BINDING.search(head)
            or other_code(head, self.product)
            or _names_variant(head, self.variants)
            or (self.certificate and LIMIT_HEAD.search(head))
        )


def void(row: Row) -> bool | None:
    """True: the row says its value does not count. None: it says both, so it is unclear."""
    text = " | ".join(row.cells)
    if not VOID.search(text):
        return False
    return None if VALID.search(VOID.sub(" ", text)) else True


def unknown_words(text: str, around: Around) -> list[str]:
    if any(text.strip().lower() == v.lower() for v in (*around.variants, *around.labels)):
        return []  # the material type in its own column
    text = around.names.mask(_PARENS.sub(" ", text))[0]
    text = CONDITION.sub(" ", text)  # after the names: "Cut angle: 45°" is not a condition
    text = STANDARD.sub(" ", text)
    for known in (around.product, around.lot, *around.labels):
        if known:
            text = re.sub(re.escape(known), " ", text, flags=re.I)
    text = COMPARISON.sub(" ", _UNIT.sub(" ", text))
    for term in KNOWN_CJK:
        text = text.replace(term, " ")
    text = re.sub(r"\S*\d\S*", " ", text)
    words = KNOWN_RESULT if around.certificate else KNOWN
    return [w for w in re.findall(r"[^\W\d_]+(?:['’][a-z]+)?", text) if w.lower() not in words]  # noqa: RUF001


def numbers(text: str, c: CtqSpec) -> set[str]:
    """Numbers in the unit of the item."""
    text = STANDARD.sub(" ", _PARENS.sub(" ", text))
    forms = [*UNIT_FORMS.get(c.unit, ()), *ALT.get(c.unit, ())]
    if not forms:  # a count or an index: any number without a unit
        text = _NUMBERING.sub(" ", text)
        return {_norm(n) for n in re.findall(rf"({_NUMBER})(?!\s*-?\s*[A-Za-z%°µμΩ℃\d])", text)}
    unit = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    out = re.findall(rf"({_NUMBER})\s*(?:{unit})(?![^\W\d_])", text)
    return {_norm(n) for n in out}


def _heads(row: Row) -> list[str]:
    ok = row.header is not None and len(row.header) == len(row.cells)
    return list(row.header or []) if ok else [""] * len(row.cells)


def with_units(row: Row, c: CtqSpec) -> list[str]:
    """The cells, bare values completed with the unit of their column, row or item.

    "min. 200" beside a unit column holds the same kind of number as "min. 200 MPa"."""
    heads = _heads(row)
    column = next((x for h, x in zip(heads, row.cells, strict=True) if _UNIT_HEAD.search(h)), "")
    forms = UNIT_FORMS.get(c.unit, ())
    out = []
    for h, cell in zip(heads, row.cells, strict=True):
        unit = re.search(r"[\[(]([^\[\]()]{1,12})[\])]\s*$", h)
        own = unit[1].strip() if unit and _UNIT.fullmatch(unit[1].strip()) else column.strip(" -")
        if _BARE_VALUE.fullmatch(cell) and forms and not METHOD_HEAD.search(h):
            cell = f"{cell} {own or forms[0]}"
        out.append(cell)
    return out


def all_numbers(text: str) -> set[str]:
    return {_norm(n) for n in re.findall(_NUMBER, STANDARD.sub(" ", text))}


def _norm(n: str) -> str:
    n = n.replace(",", ".").replace("−", "-")  # noqa: RUF001
    return n.rstrip("0").rstrip(".") if "." in n else n


def _size(number: str) -> float | None:
    try:
        return abs(float(re.split(r"[\sx×*E]", number)[0]))  # noqa: RUF001
    except ValueError:  # "2.1.1": a clause number
        return None


def close(text: str, c: CtqSpec, mine: set[str]) -> set[str]:
    """Other numbers in the unit of the item that could be mistaken for its value.

    A number of another size ("Scratch: length ≤ 30 mm" beside a length of 2382 mm) could not."""
    sizes = [size for m in mine if (size := _size(m)) is not None]
    out = set()
    for n in numbers(text, c) - mine:
        size = _size(n)
        if size is not None and any(m == 0 or m / 2 <= size <= m * 2 for m in sizes):
            out.add(n)
    return out


def other_code(text: str, product: str | None) -> bool:
    """The text names a product of the same series, but not the ordered one."""
    want = CODE.match((product or "").upper())
    if want is None:
        return False
    codes = [m for m in CODE.finditer(text.upper()) if m[1] == want[1]]
    return bool(codes) and all(m[0] != want[0] for m in codes)


# Iron given as its oxide: 1 % Fe2O3 is only 0.70 % Fe (0.13.0). "FeO 2 3", "Fe O wt% 2 3": the
# small digits were read apart from their letters.
_IRON_OXIDE = re.compile(
    r"\bFe ?2 ?O ?3\b|\bFe ?O\b(?=.*\b2 3\b)|\bferric oxide\b|\biron ?(?:\(?III\)? ?)?oxide\b"
    r"|氧化二?[铁鐵]",
    re.I,
)
_IRON = re.compile(r"\bFe\b(?! ?2? ?O\b)")


def other_form_of_iron(c: CtqSpec, texts: Iterable[str]) -> str:
    """The item asks for iron and the document gives its oxide, or the other way round.

    The text that says so, or "". An item is about the oxide if its name says so, or if its other
    names do and none of them is plain "Fe". "Iron content" alone fits both."""
    names = [clean(x) for x in (c.name, *c.aliases)]
    if not any(_IRON.search(x) or _IRON_OXIDE.search(x) for x in names):
        return ""
    oxide = bool(_IRON_OXIDE.search(names[0]))
    if not oxide and "Fe" not in names:
        oxide = any(_IRON_OXIDE.search(x) for x in names)
    texts = [clean(x) for x in texts]
    given_as_oxide = [x for x in texts if _IRON_OXIDE.search(x)]
    if not oxide:
        return given_as_oxide[0] if given_as_oxide else ""
    given_as_iron = [x for x in texts if _IRON.search(x)]
    return given_as_iron[0] if given_as_iron and not given_as_oxide else ""


def doubts(around: Around, c: CtqSpec, row: Row, raw: str, clauses: list[str]) -> list[str]:
    """Everything about this value that is not understood; empty if it may be used."""
    out: list[str] = []
    mine = all_numbers(row.text if raw not in row.text else raw)
    head = row.header if row.header and len(row.header) == len(row.cells) else None
    if row.kind == "table" or len(row.cells) > 1:
        if c.kind != "NUMERIC":  # the wording of the value itself is judged elsewhere
            row = replace(row, cells=[x.replace(raw, " ") if raw else x for x in row.cells])
            raw = ""
        named = next(
            (
                i
                for i, x in enumerate(row.cells)
                if any(c.ctq_id in s for s in around.names.mask(x)[1])
            ),
            -1,
        )
        col = next(
            (i for i, x in enumerate(row.cells) if x and i != named and raw and raw in x), named
        )
        out += _table_doubts(around, c, row, head, named, col, mine)
    else:
        out += _prose_doubts(around, c, row, raw, clauses, mine)
    for text in (*row.section, row.caption or ""):
        if m := (WHOLE.search(text) or VOID.search(text) or DOUBT.search(text)):
            out.append(f"SECTION: {m[0]}")
    if row.kind == "table":
        heads = " | ".join(head or ()).lower()
        for text in _beside(around, row):
            m = WHOLE.search(text)
            # A note about a column or about withdrawn rows explains what is handled already.
            if m and not _has_void_rows(around, row):
                first = m[0].lower() not in heads
                out += [f"TABLE: {m[0]}"] if first else []
                if not first or FOR_REFERENCE.search(m[0]):  # it may be allowed: look for more
                    rest = f"{text[: m.start()]} {text[m.end() :]}"
                    rest = _NOT_A_SPECIFICATION.sub(" ", rest)
                    more = [x for form in (WHOLE, VOID) for x in form.finditer(rest)]
                    out += [
                        f"TABLE: {x[0]}"
                        for x in more
                        if x[0].lower() not in heads and not FOR_REFERENCE.search(x[0])
                    ]
            elif m is None and not _has_void_rows(around, row):
                out += [f"NOTE: {w}" for w in _about_values(text, around)]
    if m := (_OPEN.search(" | ".join((row.text, *(head or ()))))):
        out.append(f"DOUBT: {m[0]}")
    if other := other_form_of_iron(c, row.cells):
        out.append(f"OTHER_CHEMICAL_FORM: {other[:60]}")
    out += [f"NEXT: {w}" for w in _continued(around, c, row)]
    own = " ".join(clauses[k] for k, x in enumerate(clauses) if raw and raw in x)
    if m := DOUBT.search(own if len(row.cells) == 1 else row.text):
        out.append(f"DOUBT: {m[0]}")
    state = void(row)
    if state is None or state:
        out.append("VOID")
    return out


def _beside(around: Around, row: Row) -> list[str]:
    """The lines directly above and below the table of this row."""
    key = row.table if row.table is not None else -1
    if key not in around.known_beside:
        rows = around.doc.rows
        inside = [i for i, r in enumerate(rows) if r.kind == "table" and r.table == row.table]
        near = [i for i in (inside[0] - 1, inside[-1] + 1) if 0 <= i < len(rows)] if inside else []
        around.known_beside[key] = [rows[i].text for i in near if rows[i].kind == "text"]
    return around.known_beside[key]


def _has_void_rows(around: Around, row: Row) -> bool:
    return any(r.table == row.table and r.kind == "table" and void(r) for r in around.doc.rows)


def _remark(text: str, around: Around) -> list[str]:
    """What is not understood in a remark about a value; a number in it is never understood."""
    bare = STANDARD.sub(" ", CONDITION.sub(" ", _PARENS.sub(" ", text)))
    return unknown_words(text, around) + (["number"] if re.search(r"\d", bare) else [])


def _about_values(text: str, around: Around) -> list[str]:
    """The same for a line beside the value, if it speaks about the values."""
    text = _NOT_REAL.sub(" ", text)
    if _COLUMN.search(text):
        return []  # which column is binding: the extractor has read it
    if m := SCOPE.search(COMPARISON.sub(" ", text)):
        return [m[0].strip()]
    return _remark(text, around) if ABOUT_VALUES.search(text) else []


def _singled_out(text: str, product: str | None) -> str | None:
    """The ordered product is said to be different, or has a number of its own."""
    if not product or product.upper() not in text.upper():
        return None
    if m := DIFFERENT.search(text):
        return m[0]
    own = re.search(rf"{re.escape(product)}\W{{0,2}}:\s*\d\S*", text, re.I)
    return own[0] if own and not re.search(r"\bappl\w+\s+to\b", text, re.I) else None


def _continued(around: Around, c: CtqSpec, row: Row) -> list[str]:
    """What is not understood in the rows without a name directly below: they go on about it."""
    out: list[str] = []
    if row.kind != "table" or len(row.cells) < 2:
        return out
    for r in around.doc.rows[row.index + 1 :]:
        if r.table != row.table or r.kind != "table" or r.is_header or len(r.cells) < 2:
            break
        first, rest = r.cells[0].strip(), " ".join(r.cells[1:])
        if first and first != row.cells[0].strip():
            break  # (the extractor has filled in the name of the row above)
        scope = SCOPE.search(COMPARISON.sub(" ", rest))
        named = around.names.mask(rest)[1]
        if named and not scope and not any(c.ctq_id in ids for ids in named):
            break  # another item in the same group
        if void(r):
            if numbers(" ".join(with_units(r, c)[1:]), c):
                break  # another value, which is the withdrawn one
            return [r.text]
        if m := _OPEN.search(rest):
            return [m[0]]
        if why := _singled_out(rest, around.product):
            return [why]
        if scope or not numbers(" ".join(with_units(r, c)[1:]), c):
            out += _about_values(rest, around)
        out += [w for x in r.cells for w in unknown_words(x, around)]
    return out


def _limit_words(head: str) -> list[str]:
    text = head.lower().replace("lower limit", "min").replace("upper limit", "max")
    return re.findall(r"\b(min|max)(?:imum)?\b", text)


def _names_variant(title: str, variants: Iterable[str]) -> bool:
    return any(re.search(rf"\b{re.escape(v)}\b", title, re.I) for v in variants)


def _table_doubts(
    around: Around,
    c: CtqSpec,
    row: Row,
    head: list[str] | None,
    named: int,
    col: int,
    mine: set[str],
) -> list[str]:
    out = []
    if (
        head is not None
        and head[col]
        and any(c.ctq_id in s for s in around.names.mask(head[col])[1])
    ):
        cells = {0: row.cells[0], col: row.cells[col]}  # the other columns are other items
        out += [f"WORD: {w}" for w in unknown_words(head[col], around)]
    else:
        cells = dict(enumerate(row.cells))
    several = around.certificate and any(
        ONE_OF_SEVERAL.fullmatch(h.strip()) for h in head or ()
    )  # then the mean of the specimens is the result
    full = with_units(row, c)
    bounds = {"min", "max"} & {w for h in head or () for w in _limit_words(h)}
    for i, cell in cells.items():
        title = head[i] if head is not None else ""
        if not cell:
            continue
        if title and i != col and METHOD_HEAD.search(title):
            if REMARK_HEAD.search(title):
                out += [f"REMARK: {w}" for w in _remark(cell, around)]
            if not _INDEX_HEAD.search(title) and close(CONDITION.sub(" ", cell), c, mine):
                out.append(f"REMARK: {cell[:40]}")
            continue
        if title and i != col and i != named and other_code(title, around.product):
            continue
        if i not in (named, col) and around.lots and any(x in title for x in around.lots):
            continue
        single = bool(ONE_OF_SEVERAL.fullmatch(title.strip()))
        aside = ASIDE_HEAD.search(title) or NOT_BINDING.search(title) or single
        if i not in (named, col) and (aside or _names_variant(title, around.variants)):
            continue
        if other_code(cell, around.product):
            out.append("OTHER_PRODUCT")
        out += [f"WORD: {w}" for w in unknown_words(cell, around)]
        mean = i == col and several and MEAN.search(title)
        aim = bounds and re.fullmatch(r"\W*target(?: value)?\W*", title, re.I)
        if i != named and title and not (mean or aim):
            out += [f"HEAD: {w}" for w in unknown_words(title, around)]
        if i in (named, col):
            continue
        limit = around.certificate and (LIMIT_HEAD.search(title) or not title)
        # Without the name of the item in its row, the other columns are other items.
        what = full[i] if named >= 0 else cell
        others = around.names.mask(cell)[1]
        if others and not any(c.ctq_id in s for s in others):
            continue
        if close(what, c, mine) and not limit:
            out.append(f"NUMBER: {title}: {cell}"[:60])
    return out


def _prose_doubts(
    around: Around, c: CtqSpec, row: Row, raw: str, clauses: list[str], mine: set[str]
) -> list[str]:
    out = []
    at = next((k for k, x in enumerate(clauses) if raw and raw in x), None)
    if at is None:
        return ["NOT_LOCATED"]
    own = clauses[at] if c.kind == "NUMERIC" else clauses[at].replace(raw, " ")
    out += [f"WORD: {w}" for w in unknown_words(own, around)]
    if other_code(own, around.product):
        out.append("OTHER_PRODUCT")
    near = [(clauses[k], "CLAUSE") for k in (at - 1, at + 1) if 0 <= k < len(clauses)]
    rows = around.doc.rows
    for step, last in ((-1, at == 0), (1, at == len(clauses) - 1)):
        i = row.index + step
        if last and 0 <= i < len(rows) and rows[i].kind == "text" and len(rows[i].cells) == 1:
            near.append((rows[i].text, "LINE"))
    for text, what in near:
        names = around.names.mask(text)[1]
        if why := _singled_out(text, around.product):
            out.append(f"{what}: {why}")
        if not names or SCOPE.search(text):
            out += [f"NOTE: {w}" for w in _about_values(text, around)]
        if names and not any(c.ctq_id in s for s in names):
            continue
        m = DOUBT.search(text) or VOID.search(text)
        if m is None and not names:  # said about the item without naming it
            m = WHOLE.search(text)
        if m:
            out.append(f"{what}: {m[0]}")
        elif NOT_BINDING.search(text) or (around.certificate and LIMIT_HEAD.search(text)):
            continue  # an internal limit, or the limit printed beside a result
        elif close(text, c, mine):
            out.append(f"{what}: number")
    return out


def elsewhere(
    around: Around,
    c: CtqSpec,
    used: set[int],
    mine: set[str],
    split: Callable[[str], list[str]],
    taken: set[int],
) -> list[str]:
    """Another number for the item somewhere in the document that nothing explains."""
    out = []
    want = (around.product or "").upper()
    for r in around.doc.rows:
        if r.index in used or r.is_header or void(r):
            continue
        if around.excluded[r.index] and not (want and want in r.text.upper()):
            continue
        for part in around.parts(r, c, split):
            if other_code(part, around.product):
                continue
            for text in _after_name(around.names, part, c, shared=r.index not in taken):
                if ASIDE_HEAD.search(text) or NOT_BINDING.search(part):
                    continue
                if around.certificate and (LIMIT_HEAD.search(text) or BOUND.search(text)):
                    continue
                if extra := close(text, c, mine):
                    out.append(f"ELSEWHERE: {sorted(extra)[0]}: {part[:50]}")
    return out


def orphans(around: Around, c: CtqSpec, used: set[int], mine: set[str]) -> list[str]:
    """Statements that name no item: do they change the value of this one?

    "AFP-1 is made of a softer alloy", "For T5 temper: min. 170 MPa"."""
    if around.known_orphans is None:
        around.known_orphans = _find_orphans(around)
    want = (around.product or "").upper()
    out = []
    for r, owners in around.known_orphans:
        if r.index in used:
            continue
        text = " | ".join(r.cells)
        ours = bool(want) and want in text.upper()
        if why := _singled_out(text, around.product):
            out.append(f"DEVIATION: {why}")
        if around.excluded[r.index] and not ours:
            continue
        if owners is not None and c.ctq_id not in owners and not ours:
            continue
        if not UNIT_FORMS.get(c.unit) or other_code(text, around.product):
            continue
        if around.certificate and LIMIT_HEAD.search(text):
            continue
        if any(c.ctq_id in ids for ids in around.names.mask(text)[1]):
            continue  # its own statement, which the extractor has read
        for part in re.split(r"(?<=[^nx][.;])\s+", text) if len(r.cells) == 1 else [text]:
            extra = close(CONDITION.sub(" ", part), c, mine)
            if extra and _about_the_item(around, part, ours=ours, table=len(r.cells) > 1):
                out.append(f"NO_ITEM: {sorted(extra)[0]}: {part[:50]}")
    return out


def _about_the_item(around: Around, part: str, *, ours: bool, table: bool) -> bool:
    """A number without an item is of interest if it could limit an item: it stands for the
    ordered product, for a special case, or nothing says that it is about something else
    ("Packaging: humidity below 50 %")."""
    if ours and re.search(r":\s*\d", part):
        return True
    if ours or table:
        return bool(BOUND.search(re.sub(r"\bappl\w+\s+to\b", " ", part, flags=re.I)))
    masked = around.names.mask(_NUMBERING.sub("", part))[0]
    if re.match(rf"\W*for\s+(?:the\s+)?{NAME}", masked, re.I):
        return False  # "For Profile height, the guaranteed value is ..."
    if CONDITIONAL.search(masked):
        return True
    limited = BOUND.search(part) or re.search(r"\b(?:accept|agree|allow)\w*\b", part, re.I)
    return bool(limited) and not OTHER_SUBJECT.search(part)


def _find_orphans(around: Around) -> list[tuple[Row, frozenset[str] | None]]:
    """(row without an item name, items named by the nearest line above in the section)."""
    out: list[tuple[Row, frozenset[str] | None]] = []
    owner: frozenset[str] | None = None
    section: tuple[str, ...] | None = None
    rows = around.doc.rows
    for r, below in zip(rows, [*rows[1:], None], strict=True):
        if r.kind == "heading" or r.section != section:
            owner, section = None, r.section
        text = " | ".join(r.cells)
        named = around.names.mask(text)[1]
        if named:
            owner = frozenset(x for ids in named for x in ids)
        if named and (len(r.cells) > 1 or not CONDITIONAL.search(text)):
            continue
        if not (
            r.is_header
            or (r.kind == "table" and len(r.cells) == 1)  # rest of another product's table
            or r.kind == "heading"
            or void(r)
            or NOT_BINDING.search(r.text)
            or any(around.names.mask(h)[1] for h in r.header or ())
        ):
            who = None if named else owner
            if below is not None and len(r.cells) == 1 and _bare_value(text):
                # The value stands above its name.
                who = frozenset(x for ids in around.names.mask(below.text)[1] for x in ids) or who
            out.append((r, who))
    return out


def _bare_value(text: str) -> bool:
    return bool(_BARE_VALUE.fullmatch(_UNIT.sub(" ", text).strip()))


def _after_name(names: Names, text: str, c: CtqSpec, *, shared: bool) -> list[str]:
    """What stands between each name of the item and the next name of any item.

    A name of several items ("Dimension") counts only if ``shared``: no other item took the row."""
    found = sorted(names.find(text))
    if not found:
        return []
    ends = [s for s, _, _ in found[1:]] + [len(text)]
    return [
        text[e:end]
        for (_, e, ids), end in zip(found, ends, strict=True)
        if c.ctq_id in ids and (shared or len(ids) == 1)
    ]
