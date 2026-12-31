"""Parse a written requirement or value into canonical numbers for one CTQ.

Handles the forms seen in the dev corpus and in public documents: ``≥ / ≤ / > / <``,
``min. / max.``, ``not less than / not more than``, ``不小于 / 不大于``, ranges with en dash,
tilde, ``to`` or ``between … and``, ``nominal ± tol`` in four spellings, full-width signs,
decimal comma (only when the document uses it), scientific notation (``E``, ``x10^``,
``*10^``) and alternative units (µm for mm, % for ppm, Ω for mΩ, kV for V, N/mm² for MPa).

A text that cannot be read unambiguously returns ``None`` with a reason; the caller reports it
and never guesses.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from spec_compliance.tolerance import one_form

# Written forms of each register unit. ``ALT``: other units and the factor to the register unit.
UNIT_FORMS: dict[str, tuple[str, ...]] = {
    "mm": ("mm",),
    "um": ("µm", "μm", "um", "micron", "microns", "Micron", "Microns"),
    "%": ("%",),
    "ppm": ("ppm",),
    "MPa": ("MPa",),
    "N/cm": ("N/cm",),
    "ohm*cm": (
        *("Ω·cm", "Ω.cm", "Ω cm", "Ω-cm", "Ωcm"),
        *("ohm·cm", "ohm.cm", "ohm*cm", "ohm-cm", "ohm cm"),
    ),
    "1": (),
    "month": ("months", "month", "个月"),
    "degC": ("°C",),
    "deg": ("°",),
    "mm2": ("mm²", "mm2"),
    "mohm": ("mΩ",),
    "Mohm": ("MΩ",),
    "V": ("V", "VDC", "Vdc"),
    "A": ("A",),
    "W": ("W",),
    "%/degC": ("%/°C", "%/K"),
    # Units of other materials (0.7.0, ADR-053)
    "g/m2": ("g/m²", "g/m2", "gsm"),
    "GPa": ("GPa",),
    "g/cm3": ("g/cm³", "g/cm3", "g/cc", "g/ml", "g/mL"),
    "N/mm": ("N/mm", "kN/m"),
    "gf": ("gf",),
    "kV/mm": ("kV/mm", "KV/mm", "MV/m"),
    "mPa*s": ("mPa·s", "mPa.s", "mPa*s", "mPa-s", "mPa s", "mPas", "cP", "cps", "cPs"),
    "kJ/m2": ("kJ/m²", "kJ/m2", "KJ/m²", "KJ/m2"),
    "W/(m*K)": ("W/(m·K)", "W/(m.K)", "W/(m*K)", "W/m·K", "W/m.K", "W/m*K", "W/m-K", "W/mK"),
    "ppm/degC": ("ppm/°C", "ppm/K"),
    "tex": ("tex", "Tex", "g/km", "g/1000m", "g/1000 m", "mg/m"),
    "g/eq": ("g/eq", "g/eq.", "gm/eq", "g/equiv", "g/equiv."),
    "ohm*g/m2": ("Ω·g/m²", "Ω·g/m2", "Ω.g/m²", "Ω.g/m2", "Ω g/m²", "Ω g/m2", "ohm*g/m2"),
    "g/10min": ("g/10min", "g/10 min", "g/10min.", "g/10 min."),
    "g/100g": ("g/100g", "g/100 g"),
    "s/100mL": tuple(
        f"{s}/100{gap}{v}"
        for s in ("s", "sec", "S")
        for gap in ("", " ")
        for v in ("mL", "ml", "cc")
    ),
    "min": ("min", "mins", "minutes", "minute", "分钟", "分鐘"),
}
ALT: dict[str, dict[str, Decimal]] = {
    unit: {f: Decimal(factor) for forms, factor in groups for f in forms}
    for unit, groups in {
        "mm": ((("µm", "μm", "um", "micron", "microns", "Micron", "Microns"), "0.001"),),
        "um": ((("mm",), "1000"), (("nm",), "0.001")),
        "ppm": ((("%",), "10000"), (("mg/kg",), "1")),
        "MPa": (
            (("N/mm²", "N/mm2", "Mpa", "MPA"), "1"),
            (("GPa",), "1000"),
            (("kgf/mm²", "kgf/mm2"), "9.80665"),
            (("kgf/cm²", "kgf/cm2"), "0.0980665"),
        ),
        "GPa": ((("MPa", "N/mm²", "N/mm2"), "0.001"), (("kN/mm²", "kN/mm2"), "1")),
        "N/cm": ((("N/10mm", "N/10 mm"), "1"),),
        "N/mm": (
            (("N/cm", "N/10mm", "N/10 mm"), "0.1"),
            (("kgf/cm",), "0.980665"),
            (("N/m",), "0.001"),
        ),
        "mohm": ((("Ω",), "1000"),),
        "V": ((("kV", "KV", "Kv"), "1000"),),
        "g/m2": ((("kg/m²", "kg/m2"), "1000"),),
        "g/cm3": ((("kg/m³", "kg/m3"), "0.001"), (("kg/L", "kg/l"), "1")),
        "gf": ((("kgf",), "1000"),),
        "kV/mm": ((("kV/cm",), "0.1"),),
        "mPa*s": ((("Pa·s", "Pa.s", "Pa*s", "Pa s"), "1000"),),
        "tex": ((("g/m",), "1000"),),
        "min": ((("h", "hr", "hrs", "hour", "hours"), "60"),),
    }.items()
}
# Read only for an answer of the model, and then a person confirms the reading (0.8.0): units of
# other systems, and spellings that say something else in another place.
ASKED: dict[str, dict[str, Decimal]] = {
    unit: {f: Decimal(factor) for forms, factor in groups for f in forms}
    for unit, groups in {
        "MPa": (
            (("psi", "PSI", "Psi"), "0.006894757"),
            (("ksi", "KSI", "Ksi", "kpsi", "Kpsi"), "6.894757"),
            (("Kgf/cm²", "Kgf/cm2", "kg/cm²", "kg/cm2", "Kg/cm²", "Kg/cm2"), "0.0980665"),
            (("Kgf/mm²", "Kgf/mm2", "kg/mm²", "kg/mm2"), "9.80665"),
            (("bar",), "0.1"),
            (("kPa", "KPa"), "0.001"),
            (("gf/cm²", "gf/cm2", "g/cm²", "g/cm2"), "0.0000980665"),
        ),
        "GPa": ((("Msi", "msi"), "6.894757"), (("ksi",), "0.006894757")),
        "g/cm3": (
            (("lb/in³", "lb/in3", "lbs/in³", "lbs/in3"), "27.67990"),
            (("lb/ft³", "lb/ft3", "lbs/ft³", "lbs/ft3"), "0.01601846"),
        ),
        "N/mm": ((("lb/in", "lbs/in", "lbf/in", "lb/inch", "lbf/inch", "pli"), "0.1751268"),),
        "kV/mm": (
            (("V/µm", "V/μm", "V/um"), "1"),
            (("V/mil", "volts/mil", "Volts/mil"), "0.03937008"),
        ),
        "mm": ((("inch", "inches", "in"), "25.4"), (("mil", "mils", "Mil", "Mils"), "0.0254")),
        "um": ((("mil", "mils", "Mil", "Mils"), "25.4"),),
        "%": (
            (("mm/mm", "in/in", "cm/cm"), "100"),
            (
                ("wt%", "wt.%", "wt %", "wt. %", "%wt", "% w/w", "%w/w", "mass%", "weight%", "w%"),
                "1",
            ),
        ),
        "ohm*cm": (
            (("Ohm·cm", "Ohm.cm", "Ohm*cm", "Ohm-cm", "Ohm cm"), "1"),
            (("Ω·m", "Ω.m", "Ω-m", "Ohm·m", "Ohm.m", "Ohm*m", "Ohm-m", "ohm·m", "ohm-m"), "100"),
        ),
        "kJ/m2": ((("Kj/m²", "Kj/m2", "KJ/m²", "KJ/m2"), "1"),),
        "g/eq": ((("g/equivalent", "g/Eq", "g/EQ", "g/mol"), "1"),),
        "month": ((("mon.", "mon", "mos."), "1"), (("years", "year", "yrs", "yr", "年"), "12")),
        "ppm": ((("wt%", "wt.%"), "10000"),),
    }.items()
}
_NUM = r"(?<![A-Za-z\d.])[-−]?\d+(?:\.\d+)?(?:E[-+]?\d+)?"  # not inside "MC4" or "A50"  # noqa: RUF001
_SIGNS = str.maketrans({"≧": "≥", "≦": "≤", "−": "-", "～": "~", "〜": "~", "—": "–"})  # noqa: RUF001


@dataclass(slots=True)
class Parsed:
    comparator: str  # MIN | MAX | RANGE | NOMINAL_TOL | POINT | CATEGORICAL | TEXT
    lower: Decimal | None = None
    upper: Decimal | None = None
    nominal: Decimal | None = None
    tol_plus: Decimal | None = None
    tol_minus: Decimal | None = None
    lower_inclusive: bool = True
    upper_inclusive: bool = True
    value: Decimal | None = None
    allowed: tuple[str, ...] = ()
    text: str | None = None
    unit_written: str | None = None
    notes: list[str] = field(default_factory=list)


def normalise(text: str, decimal_comma: bool) -> str:
    t = unicodedata.normalize("NFKC", text).translate(_SIGNS)
    t = re.sub(r"\b(mm|cm|m)2\b", r"\1²", t)  # NFKC folds ² into 2; keep area units apart
    t = re.sub(r"([µμ])\s+m\b", r"\1m", t)
    t = re.sub(r"不[得应應可能]?(?:小|低|少)[于於]|≥\s*", "≥ ", t)
    t = re.sub(r"不[得应應可能]?(?:[大高多][于於]|超[过過])|≤\s*", "≤ ", t)
    t = _prose_comparators(t)
    # Scientific notation variants -> E.
    t = re.sub(r"(\d(?:[.,]\d+)?)\s*[x×*]\s*10\s*\^\s*([-+]?\d+)", r"\1E\2", t)  # noqa: RUF001
    t = re.sub(r"(\d(?:[.,]\d+)?)\s*[eE]\s*([-+]?\d+)\b", r"\1E\2", t)
    t = re.sub(r"(?<![\d.,])0,(\d)", r"0.\1", t)  # "0,005" is never a thousands separator
    if decimal_comma:
        t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    else:
        t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t)
        t = re.sub(r"(\d),(\d{1,2})(?!\d)", r"\1.\2", t)  # never a thousands separator
    return " ".join(t.split())


# Prose comparator words (0.2.0), applied only directly before a number so that table forms
# such as "80 MPa min." keep their meaning.
_PROSE = (
    (
        r"\b(?:at least|no[t]? less than|not lower than|no lower than|not below"
        r"|(?:a )?minimum(?: of)?)",
        "≥",
    ),
    (
        r"\b(?:at most|no[t]? more than|not exceeding|(?:shall|must|does|do|should) not exceed"
        r"|not to exceed|not higher than|no higher than|not greater than|no greater than"
        r"|(?:a )?maximum(?: of)?)",
        "≤",
    ),
    (r"\b(?:less than|lower than|below)", "<"),
    (r"\b(?:more than|greater than|higher than|above|exceeding)", ">"),
)


# "does not fall below", "never above": the negation turns the comparison round (0.3.5).
_NEGATION = r"(?:\b(?:not|never|cannot|without|no|nor|neither)\b|n[\'’]t\b)"  # noqa: RUF001
_LINK = (
    r"(?:\s+(?:be|been|being|is|are|ever|to|at|any|time|point|fall(?:s|ing)?|drop(?:s|ping)?"
    r"|dip(?:s|ping)?|sink(?:s|ing)?|go(?:es|ing)?|get(?:s|ting)?|ris(?:e|es|ing)|climb(?:s|ing)?"
    r"|lie(?:s)?|allowed|permitted))*"
)
_LOW = r"(?:(?:less|lower|smaller) than|below|under|<)"
_HIGH = r"(?:(?:more|greater|higher|larger) than|above|over|beyond|exceed(?:s|ed|ing)?|>)"
_NEGATED = tuple(
    (re.compile(rf"{_NEGATION}{_LINK}\s+{side}\s*:?\s*(?=[-−]?\d)", re.I), sign)  # noqa: RUF001
    for side, sign in ((_LOW, "≥ "), (_HIGH, "≤ "))
)
# A comparison in words whose sense is not a plain promise: another negation before it, a
# possibility, or a rejection after it.
_COMPARISON = re.compile(rf"\b(?:{_LOW}|{_HIGH})\s*:?\s*[-−]?\d", re.I)  # noqa: RUF001
_HEDGE = re.compile(
    rf"{_NEGATION}|\b(?:may|might|could|can|sometimes|occasionally|rare(?:ly)?|unless|except"
    r"|reject(?:ed|ion)?|scrapped|unacceptable|refused|fails?)\b",
    re.I,
)


def unclear_comparison(text: str) -> bool:
    """A comparison in words that is negated or hedged in a way this module does not know."""
    t = " ".join(unicodedata.normalize("NFKC", text).split())
    for form, sign in _NEGATED:
        t = form.sub(sign, t)
    for sentence in re.split(r"(?<=[.;])\s+(?=[A-Z])|;", t):
        m = _COMPARISON.search(sentence)
        if m and _HEDGE.search(sentence):
            return True
    return False


def _prose_comparators(t: str) -> str:
    for form, sign in _NEGATED:
        t = form.sub(sign, t)
    for words, sign in _PROSE:
        t = re.sub(rf"{words}\s*:?\s*(?=[-−]?\d)", f"{sign} ", t, flags=re.I)  # noqa: RUF001
    t = re.sub(
        r"(?<![\d.])(\d+(?:\.\d+)?)\s*([^\d\s;,]{0,8})\s+or\s+(?:more|higher|above|greater)\b",
        r"≥ \1 \2",
        t,
        flags=re.I,
    )
    return re.sub(
        r"(?<![\d.])(\d+(?:\.\d+)?)\s*([^\d\s;,]{0,8})\s+or\s+(?:less|lower|below)\b",
        r"≤ \1 \2",
        t,
        flags=re.I,
    )


def _d(s: str) -> Decimal:
    return Decimal(s.replace("−", "-"))  # noqa: RUF001


# Units this register does not use; a number followed by one must not be read as canonical.
_OTHER_UNIT = re.compile(
    r"(?:ksi|psi|kPa|GPa|bar|kgf|lbf?|kN|inch(?:es)?|in|mil|ft|yd|oz|[kK][vV]|mV|mA|kW|K|°F|degF"
    r"|V ?AC|Vac)(?![A-Za-z0-9])"
    # "60 N/1.5cm", "18 kV/mm", "2.5 g/m²": a quotient that no known form covers (0.5.0)
    r"|(?:[kmcM]?N|kgf|[mk]?g|[kmM]?V|[mk]?W|[mkµμ]?A|[kM]?Pa|[kM]?J|[mcµμ]?m|%)[²³\d]?"
    r"/(?:\d[\d.]*\s*)?(?:[mcµμ]?m|inch|in|[mk]?g|min|h|day|d|s|K|°C|roll|year)(?![A-Za-z])"
)


# "1x1015", "1 x 10 15": a power of ten that lost its raised exponent. "2 x 10 A" is not one.
_LOST_POWER = re.compile(r"\d\s*[x×*]\s*10\s?\d{1,2}(?![\d.])", re.I)  # noqa: RUF001


def is_unit(text: str) -> bool:
    """``text`` is a unit this module knows, usable for the register or not."""
    known = {f for table in (UNIT_FORMS, ALT) for forms in table.values() for f in forms}
    text = text.strip()
    if text in known or _OTHER_UNIT.fullmatch(text):
        return True
    return bool(_OTHER_UNIT.match(text) and re.fullmatch(r"[^\s/]+/\S{1,10}", text))


def _unit_factor(
    rest: str, unit: str, hint: str | None, asked: bool = False
) -> tuple[Decimal | None, str | None]:
    """Factor from the unit written after the number (or in a unit column) to ``unit``."""
    candidates = [rest.strip()]
    if hint:
        candidates.append(hint.strip())
    for cand in candidates:
        if not cand:
            continue
        # Longest forms first so "mm²" is not read as "mm" and "mΩ" not as "Ω".
        forms = [(f, Decimal(1)) for f in UNIT_FORMS.get(unit, ())]
        forms += ALT.get(unit, {}).items()
        forms += ASKED.get(unit, {}).items() if asked else ()
        for form, factor in sorted(forms, key=lambda x: -len(x[0])):
            # The whole unit: not the V of "KV", the N/cm of "N/cm²" or the ° of "°C" (0.5.0).
            if re.match(
                rf"(?:[^\d]{{0,12}}(?<![A-Za-zµμ]))?{re.escape(form)}(?![A-Za-z²³]|/[A-Za-zµμ])",
                cand,
            ):
                return factor, form
    return None, None


def _forms_with_a_number(unit: str) -> list[str]:
    """Units such as "g/10min" and "s/100mL", whose own number is not a value. Longest first."""
    forms = [
        unicodedata.normalize("NFKC", f) for f in (*UNIT_FORMS.get(unit, ()), *ALT.get(unit, {}))
    ]
    return sorted((f for f in forms if re.search(r"\d\d", f)), key=len, reverse=True)


_MINUTES = re.compile(r"(?<=\d)\s*min(?:s|utes?)?\b\.?")


def parse_value(
    text: str,
    unit: str,
    comparator: str,
    *,
    decimal_comma: bool = False,
    unit_hint: str | None = None,
    asked: bool = False,
) -> tuple[Parsed | None, str]:
    """Parse ``text`` for a CTQ with canonical ``unit`` and register ``comparator``.

    ``asked`` also reads the units of ``ASKED``; a person has to confirm such a reading.
    Returns ``(parsed, "")`` or ``(None, reason)``.
    """
    if comparator == "CATEGORICAL":
        t = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", unicodedata.normalize("NFKC", text))
        t = re.split(r";\s|,\s*(?=(?:certified|tested|according|as per|per)\b)", t)[0].strip(" .:")
        if not t:
            return None, "EMPTY"
        parts = tuple(p.strip() for p in re.split(r"\s*/\s*|\s+or\s+|,\s*", t) if p.strip())
        return Parsed("CATEGORICAL", allowed=parts), ""
    if comparator == "ATTESTATION":
        t = " ".join(unicodedata.normalize("NFKC", text).split())
        return (Parsed("TEXT", text=t), "") if t else (None, "EMPTY")
    if unclear_comparison(text):
        return None, "COMPARISON_UNCLEAR"
    t = one_form(normalise(text, decimal_comma), unit)
    if unit != "mm" and _LOST_POWER.search(t):
        return None, "UNPARSEABLE"  # reading the "1" of "1x1015" would be wrong by 10^15 (0.6.0)
    hidden = _forms_with_a_number(unit)
    for i, form in enumerate(hidden):
        t = re.sub(rf"{re.escape(form)}(?![A-Za-z\d])", chr(0xE000 + i), t)
    if unit == "min":  # "30 min" is a time, never "at least 30"
        if (unit_hint or "").strip() and _MINUTES.search(t):
            return None, "UNPARSEABLE"  # "10 min" in a column of minutes may be a minimum
        t = _MINUTES.sub(" minutes", t)
    p = _shape(t)
    if p is None:
        return None, "UNPARSEABLE"
    parsed, rest = p
    rest = re.sub(r"[\ue000-\ue0ff]", lambda m: hidden[ord(m[0]) - 0xE000], rest)
    factor, written = _unit_factor(rest, unit, unit_hint, asked)
    if factor is None:
        if UNIT_FORMS.get(unit):
            other = _OTHER_UNIT.match(rest.strip()) or (unit_hint or "").strip(" -—–")  # noqa: RUF001
            if other:
                return None, "UNIT_NOT_KNOWN"  # "29 ksi", or "kN" in the unit column
            parsed.notes.append("UNIT_NOT_WRITTEN")
        factor = Decimal(1)
    parsed.unit_written = written
    if factor != 1:
        for name in ("lower", "upper", "nominal", "tol_plus", "tol_minus", "value"):
            v = getattr(parsed, name)
            if v is not None:
                setattr(parsed, name, (v * factor).normalize())
    return parsed, ""


def _after(t: str, end: int) -> str:
    return t[end:]


def _shape(t: str) -> tuple[Parsed, str] | None:
    """The value form that starts earliest in ``t`` (ties: the order of ``_FORMS``)."""
    best: tuple[int, int, tuple[Parsed, str]] | None = None
    try:
        for rank, form in enumerate(_FORMS):
            got = form(t)
            if got is not None:
                start, result = got
                if best is None or (start, rank) < best[:2]:
                    best = (start, rank, result)
        if best is not None:
            return best[2]
        nums = list(re.finditer(_NUM, t))
        if len(nums) == 1:
            m = nums[0]
            return Parsed("POINT", value=_d(m[0])), _after(t, m.end())
    except InvalidOperation:
        return None
    return None


def _between(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"between\s+({_NUM})\s+and\s+({_NUM})", t)
    return (
        (m.start(), (Parsed("RANGE", lower=_d(m[1]), upper=_d(m[2])), _after(t, m.end())))
        if m
        else None
    )


def _plus_minus(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"({_NUM})\s*\(\s*\+\s*({_NUM})\s*/\s*-\s*({_NUM})\s*\)", t)
    if not m:
        return None
    p = Parsed("NOMINAL_TOL", nominal=_d(m[1]), tol_plus=_d(m[2]), tol_minus=_d(m[3]))
    return m.start(), (p, _after(t, m.end()))


def _nominal_tol(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"({_NUM})\s*([^\d±,]{{0,8}}?)\s*,?\s*(?:tolerance\s*)?±\s*({_NUM})", t)
    if not m:
        return None
    rest = m[2].strip() or _after(t, m.end())
    tol = _d(m[3])
    return m.start(), (Parsed("NOMINAL_TOL", nominal=_d(m[1]), tol_plus=tol, tol_minus=tol), rest)


def _tol_only(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.match(rf"^\s*(?:tolerance\s*)?±\s*({_NUM})", t)
    if not m:
        return None
    tol = _d(m[1])
    return m.start(), (Parsed("TOL_ONLY", tol_plus=tol, tol_minus=tol), _after(t, m.end()))


def _range(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"({_NUM})\s*(?:–|~|\bto\b)\s*({_NUM})", t)  # noqa: RUF001
    return (
        (m.start(), (Parsed("RANGE", lower=_d(m[1]), upper=_d(m[2])), _after(t, m.end())))
        if m
        else None
    )


def _prefix_min(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"(≥|>|\bmin\.?|\bnot less than)\s*({_NUM})", t, re.I)
    if not m:
        return None
    return m.start(), (
        Parsed("MIN", lower=_d(m[2]), lower_inclusive=m[1] != ">"),
        _after(t, m.end()),
    )


def _prefix_max(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"(≤|<|\bmax\.?|\bnot more than)\s*({_NUM})", t, re.I)
    if not m:
        return None
    return m.start(), (
        Parsed("MAX", upper=_d(m[2]), upper_inclusive=m[1] != "<"),
        _after(t, m.end()),
    )


def _postfix_min(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"({_NUM})\s*([^\d;]{{0,12}}?)\s*(?<!/)\bmin\b\.?", t, re.I)
    if m is not None and re.search(r"°C\s*,?\s*$", t[: m.start()]):
        return None  # "120 °C, 3 min" is a test time
    return (
        (m.start(), (Parsed("MIN", lower=_d(m[1])), m[2].strip() or _after(t, m.end())))
        if m
        else None
    )


def _postfix_max(t: str) -> tuple[int, tuple[Parsed, str]] | None:
    m = re.search(rf"({_NUM})\s*([^\d;]{{0,12}}?)\s*\bmax\b\.?", t, re.I)
    return (
        (m.start(), (Parsed("MAX", upper=_d(m[1])), m[2].strip() or _after(t, m.end())))
        if m
        else None
    )


_FORMS = (
    _between,
    _plus_minus,
    _nominal_tol,
    _tol_only,
    _prefix_min,
    _prefix_max,
    _postfix_min,
    _postfix_max,
    _range,
)
