"""Deterministic unit normalization (PROJECT_SCOPE.md §5.1 step 5).

* Every ``MeasureUnit`` has a dimension and an exact Decimal factor (plus offset for
  temperature) to the dimension's base unit. Conversion is exact Decimal arithmetic.
* Free text is mapped to a ``MeasureUnit`` through an explicit alias table. Anything not in the
  table is **unrecognised** — never guessed. Prefix case matters where it changes meaning
  (``mΩ`` milliohm vs ``MΩ`` megaohm); those aliases are matched case-sensitively only.
* Ratio (``%``, ``ppm``) and plain dimensionless numbers are deliberately different dimensions:
  ``0.915`` is never silently turned into ``91.5 %``.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum

from domain_contracts.spec import MeasureUnit as U


class Dimension(StrEnum):
    LENGTH = "LENGTH"
    RATIO = "RATIO"
    PRESSURE = "PRESSURE"
    FORCE = "FORCE"
    DENSITY = "DENSITY"
    AREAL_DENSITY = "AREAL_DENSITY"
    RESISTANCE = "RESISTANCE"
    RESISTIVITY = "RESISTIVITY"
    VOLTAGE = "VOLTAGE"
    CURRENT = "CURRENT"
    CURRENT_DENSITY = "CURRENT_DENSITY"
    POWER = "POWER"
    TEMPERATURE = "TEMPERATURE"
    TIME = "TIME"
    LINEAR_FORCE = "LINEAR_FORCE"
    ANGLE = "ANGLE"
    AREA = "AREA"
    CALENDAR_TIME = "CALENDAR_TIME"  # a month has no fixed number of hours
    TEMPERATURE_COEFFICIENT = "TEMPERATURE_COEFFICIENT"
    GRAM_FORCE = "GRAM_FORCE"  # not FORCE: N -> gf has no exact decimal value
    FIELD_STRENGTH = "FIELD_STRENGTH"
    VISCOSITY = "VISCOSITY"
    IMPACT_STRENGTH = "IMPACT_STRENGTH"
    THERMAL_CONDUCTIVITY = "THERMAL_CONDUCTIVITY"
    EXPANSION = "EXPANSION"
    LINEAR_DENSITY = "LINEAR_DENSITY"
    EQUIVALENT_WEIGHT = "EQUIVALENT_WEIGHT"
    MASS_RESISTIVITY = "MASS_RESISTIVITY"
    MELT_FLOW = "MELT_FLOW"
    ABSORPTION = "ABSORPTION"
    AIR_RESISTANCE = "AIR_RESISTANCE"
    DIMENSIONLESS = "DIMENSIONLESS"


@dataclass(frozen=True, slots=True)
class UnitDef:
    dimension: Dimension
    factor: Decimal  # base = value * factor + offset
    offset: Decimal = Decimal(0)


def _d(text: str) -> Decimal:
    return Decimal(text)


UNITS: dict[U, UnitDef] = {
    U.MILLIMETER: UnitDef(Dimension.LENGTH, _d("0.001")),
    U.MICROMETER: UnitDef(Dimension.LENGTH, _d("0.000001")),
    U.CENTIMETER: UnitDef(Dimension.LENGTH, _d("0.01")),
    U.METER: UnitDef(Dimension.LENGTH, _d("1")),
    U.PERCENT: UnitDef(Dimension.RATIO, _d("0.01")),
    U.PPM: UnitDef(Dimension.RATIO, _d("0.000001")),
    U.PASCAL: UnitDef(Dimension.PRESSURE, _d("1")),
    U.KILOPASCAL: UnitDef(Dimension.PRESSURE, _d("1E3")),
    U.MEGAPASCAL: UnitDef(Dimension.PRESSURE, _d("1E6")),
    U.GIGAPASCAL: UnitDef(Dimension.PRESSURE, _d("1E9")),
    U.NEWTON: UnitDef(Dimension.FORCE, _d("1")),
    U.KILONEWTON: UnitDef(Dimension.FORCE, _d("1E3")),
    U.GRAM_PER_CM3: UnitDef(Dimension.DENSITY, _d("1000")),
    U.KILOGRAM_PER_M3: UnitDef(Dimension.DENSITY, _d("1")),
    U.KILOGRAM_PER_M2: UnitDef(Dimension.AREAL_DENSITY, _d("1")),
    U.GRAM_PER_M2: UnitDef(Dimension.AREAL_DENSITY, _d("0.001")),
    U.OHM: UnitDef(Dimension.RESISTANCE, _d("1")),
    U.MILLIOHM: UnitDef(Dimension.RESISTANCE, _d("0.001")),
    U.KILOOHM: UnitDef(Dimension.RESISTANCE, _d("1E3")),
    U.MEGAOHM: UnitDef(Dimension.RESISTANCE, _d("1E6")),
    U.OHM_CM: UnitDef(Dimension.RESISTIVITY, _d("1")),
    U.VOLT: UnitDef(Dimension.VOLTAGE, _d("1")),
    U.KILOVOLT: UnitDef(Dimension.VOLTAGE, _d("1E3")),
    U.MILLIVOLT: UnitDef(Dimension.VOLTAGE, _d("0.001")),
    U.AMPERE: UnitDef(Dimension.CURRENT, _d("1")),
    U.MILLIAMPERE: UnitDef(Dimension.CURRENT, _d("0.001")),
    U.MILLIAMPERE_PER_CM2: UnitDef(Dimension.CURRENT_DENSITY, _d("1")),
    U.WATT: UnitDef(Dimension.POWER, _d("1")),
    U.DEGREE_CELSIUS: UnitDef(Dimension.TEMPERATURE, _d("1"), _d("273.15")),
    U.KELVIN: UnitDef(Dimension.TEMPERATURE, _d("1")),
    U.HOUR: UnitDef(Dimension.TIME, _d("3600")),
    U.MINUTE: UnitDef(Dimension.TIME, _d("60")),
    U.SECOND: UnitDef(Dimension.TIME, _d("1")),
    U.NEWTON_PER_CM: UnitDef(Dimension.LINEAR_FORCE, _d("100")),  # base N/m
    U.DEGREE: UnitDef(Dimension.ANGLE, _d("1")),
    U.MONTH: UnitDef(Dimension.CALENDAR_TIME, _d("1")),
    U.PERCENT_PER_DEGC: UnitDef(Dimension.TEMPERATURE_COEFFICIENT, _d("1")),
    U.SQUARE_MILLIMETER: UnitDef(Dimension.AREA, _d("0.000001")),  # base m2
    U.NEWTON_PER_MM: UnitDef(Dimension.LINEAR_FORCE, _d("1000")),
    U.GRAM_FORCE: UnitDef(Dimension.GRAM_FORCE, _d("1")),
    U.KILOVOLT_PER_MM: UnitDef(Dimension.FIELD_STRENGTH, _d("1")),
    U.MILLIPASCAL_SECOND: UnitDef(Dimension.VISCOSITY, _d("0.001")),
    U.KILOJOULE_PER_M2: UnitDef(Dimension.IMPACT_STRENGTH, _d("1")),
    U.WATT_PER_METER_KELVIN: UnitDef(Dimension.THERMAL_CONDUCTIVITY, _d("1")),
    U.PPM_PER_DEGC: UnitDef(Dimension.EXPANSION, _d("1")),
    U.TEX: UnitDef(Dimension.LINEAR_DENSITY, _d("1")),
    U.GRAM_PER_EQUIVALENT: UnitDef(Dimension.EQUIVALENT_WEIGHT, _d("1")),
    U.OHM_GRAM_PER_M2: UnitDef(Dimension.MASS_RESISTIVITY, _d("1")),
    U.GRAM_PER_10MIN: UnitDef(Dimension.MELT_FLOW, _d("1")),
    U.GRAM_PER_100G: UnitDef(Dimension.ABSORPTION, _d("1")),
    U.SECOND_PER_100ML: UnitDef(Dimension.AIR_RESISTANCE, _d("1")),
    U.DIMENSIONLESS: UnitDef(Dimension.DIMENSIONLESS, _d("1")),
}

# Matched after canonicalisation (see _canon), case-sensitively: here the prefix case changes
# the meaning (m = milli, M = mega), so a mis-cased spelling is refused rather than guessed.
_CASE_SENSITIVE: dict[str, U] = {
    "mohm": U.MILLIOHM,
    "Mohm": U.MEGAOHM,
    "MPa": U.MEGAPASCAL,
    "mV": U.MILLIVOLT,
    "mA": U.MILLIAMPERE,
    "mPa*s": U.MILLIPASCAL_SECOND,
}

# Case-insensitive aliases (keys lower-case); only spellings whose meaning cannot depend on case.
_ALIASES: dict[str, U] = {
    "mm": U.MILLIMETER,
    "millimeter": U.MILLIMETER,
    "millimetre": U.MILLIMETER,
    "um": U.MICROMETER,
    "micron": U.MICROMETER,
    "microns": U.MICROMETER,
    "micrometer": U.MICROMETER,
    "micrometre": U.MICROMETER,
    "cm": U.CENTIMETER,
    "m": U.METER,
    "meter": U.METER,
    "metre": U.METER,
    "%": U.PERCENT,
    "percent": U.PERCENT,
    "pct": U.PERCENT,
    "ppm": U.PPM,
    "pa": U.PASCAL,
    "kpa": U.KILOPASCAL,
    "gpa": U.GIGAPASCAL,
    "n/mm2": U.MEGAPASCAL,
    "n/mm^2": U.MEGAPASCAL,
    "n": U.NEWTON,
    "kn": U.KILONEWTON,
    "g/cm3": U.GRAM_PER_CM3,
    "g/cm^3": U.GRAM_PER_CM3,
    "g/cc": U.GRAM_PER_CM3,
    "kg/m3": U.KILOGRAM_PER_M3,
    "kg/m^3": U.KILOGRAM_PER_M3,
    "kg/m2": U.KILOGRAM_PER_M2,
    "kg/m^2": U.KILOGRAM_PER_M2,
    "g/m2": U.GRAM_PER_M2,
    "g/m^2": U.GRAM_PER_M2,
    "gsm": U.GRAM_PER_M2,
    "ohm": U.OHM,
    "ohms": U.OHM,
    "kohm": U.KILOOHM,
    "ohm*cm": U.OHM_CM,
    "ohmcm": U.OHM_CM,
    "ohm-cm": U.OHM_CM,
    "v": U.VOLT,
    "kv": U.KILOVOLT,
    "a": U.AMPERE,
    "ma/cm2": U.MILLIAMPERE_PER_CM2,
    "ma/cm^2": U.MILLIAMPERE_PER_CM2,
    "w": U.WATT,
    "wp": U.WATT,
    "degc": U.DEGREE_CELSIUS,
    "c": U.DEGREE_CELSIUS,
    "celsius": U.DEGREE_CELSIUS,
    "k": U.KELVIN,
    "kelvin": U.KELVIN,
    "h": U.HOUR,
    "hr": U.HOUR,
    "hrs": U.HOUR,
    "hour": U.HOUR,
    "hours": U.HOUR,
    "min": U.MINUTE,
    "mins": U.MINUTE,
    "minute": U.MINUTE,
    "minutes": U.MINUTE,
    "s": U.SECOND,
    "sec": U.SECOND,
    "second": U.SECOND,
    "seconds": U.SECOND,
    "n/cm": U.NEWTON_PER_CM,
    "month": U.MONTH,
    "months": U.MONTH,
    "%/degc": U.PERCENT_PER_DEGC,
    "%/k": U.PERCENT_PER_DEGC,
    "deg": U.DEGREE,
    "degree": U.DEGREE,
    "degrees": U.DEGREE,
    "mm2": U.SQUARE_MILLIMETER,
    "mm^2": U.SQUARE_MILLIMETER,
    "sqmm": U.SQUARE_MILLIMETER,
    "n/mm": U.NEWTON_PER_MM,
    "gf": U.GRAM_FORCE,
    "kv/mm": U.KILOVOLT_PER_MM,
    "cp": U.MILLIPASCAL_SECOND,
    "kj/m2": U.KILOJOULE_PER_M2,
    "kj/m^2": U.KILOJOULE_PER_M2,
    "w/(m*k)": U.WATT_PER_METER_KELVIN,
    "w/m*k": U.WATT_PER_METER_KELVIN,
    "ppm/degc": U.PPM_PER_DEGC,
    "ppm/k": U.PPM_PER_DEGC,
    "tex": U.TEX,
    "g/eq": U.GRAM_PER_EQUIVALENT,
    "ohm*g/m2": U.OHM_GRAM_PER_M2,
    "g/10min": U.GRAM_PER_10MIN,
    "g/100g": U.GRAM_PER_100G,
    "s/100ml": U.SECOND_PER_100ML,
    "1": U.DIMENSIONLESS,
    "-": U.DIMENSIONLESS,
}
# Lower-case forms of the case-sensitive aliases (e.g. "mpa", "MOHM") are refused.
_AMBIGUOUS_LOWER = frozenset(k.lower() for k in _CASE_SENSITIVE)


class UnitError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code  # "UNRECOGNISED" | "INCOMPATIBLE"


def _canon(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).strip()
    for a, b in (
        ("Ω", "ohm"),
        ("Ω", "ohm"),
        ("µ", "u"),
        ("μ", "u"),
        ("°C", "degC"),
        ("℃", "degC"),
        ("°", "deg"),
        ("²", "2"),
        ("³", "3"),
        ("·", "*"),
        ("⋅", "*"),
        ("×", "*"),
    ):
        t = t.replace(a, b)
    t = t.replace(" ", "")
    if t.lower() in ("ohm*cm", "ohmcm", "ohm-cm", "ohm.cm"):
        return "ohm*cm"
    return t


def parse_unit(text: str) -> U:
    """Map a written unit to a ``MeasureUnit``; raises ``UnitError("UNRECOGNISED")``."""
    t = _canon(text)
    if not t:
        raise UnitError("UNRECOGNISED", "empty unit")
    if t in _CASE_SENSITIVE:
        return _CASE_SENSITIVE[t]
    low = t.lower()
    if low in _AMBIGUOUS_LOWER:
        raise UnitError("UNRECOGNISED", f"'{text}' is case-ambiguous")
    if low in _ALIASES:
        return _ALIASES[low]
    try:
        return U(t)
    except ValueError:
        raise UnitError("UNRECOGNISED", f"'{text}'") from None


def dimension(unit: U) -> Dimension:
    return UNITS[unit].dimension


def convert(value: Decimal, source: U, target: U) -> Decimal:
    """Exact conversion; raises ``UnitError("INCOMPATIBLE")`` across dimensions."""
    a, b = UNITS[source], UNITS[target]
    if a.dimension is not b.dimension:
        raise UnitError("INCOMPATIBLE", f"{source} ({a.dimension}) -> {target} ({b.dimension})")
    if source is target:
        return value
    with localcontext() as ctx:
        ctx.prec = 50
        base = value * a.factor + a.offset
        out = (base - b.offset) / b.factor
    return tidy(out)


def tidy(value: Decimal) -> Decimal:
    """Drop trailing zeros without switching to exponent notation for integers."""
    n = value.normalize()
    exp = n.as_tuple().exponent
    return n.quantize(Decimal(1)) if isinstance(exp, int) and exp > 0 else n


def convert_delta(value: Decimal, source: U, target: U) -> Decimal:
    """Convert a difference (e.g. a tolerance): offsets do not apply."""
    a, b = UNITS[source], UNITS[target]
    if a.dimension is not b.dimension:
        raise UnitError("INCOMPATIBLE", f"{source} -> {target}")
    with localcontext() as ctx:
        ctx.prec = 50
        return tidy(value * a.factor / b.factor)
