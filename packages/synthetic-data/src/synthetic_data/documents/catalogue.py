"""Parameters, written-label variants and synthetic specification templates.

Interface: ``docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`` §2 (parameter ids and canonical units).

**Every limit below is a generator-defined ASSUMPTION** (evidence class SYNTHETIC). The values
are chosen to look plausible for the material family; they are not any supplier's or customer's
specification and must never be presented as one (AGENTS.md §4). Each template carries a
rationale so that the manifest can disclose it.

Unit spellings, alternative units, wrong-dimension units and unknown units are chosen so that
the *construction* of each COA row has an unambiguous expected outcome (brief §6). Nothing here
is imported from ``modules/``: expected outcomes are an independent oracle.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from domain_contracts.master import MaterialFamily as F
from domain_contracts.spec import MeasureUnit as U
from domain_contracts.spec import ValueKind as K

TEMPLATE_BASIS = "ASSUMPTION"
TEMPLATE_NOTE = (
    "Synthetic specification limits defined by the generator for pipeline and parser testing. "
    "Plausible for the family, not taken from any real supplier or customer specification."
)


@dataclass(frozen=True, slots=True)
class AltUnit:
    """Same dimension, different unit: ``value_in_alt = value_in_canonical * factor``."""

    text: str
    factor: Decimal


@dataclass(frozen=True, slots=True)
class ParamDef:
    parameter: str
    family: F
    unit: U | None  # None: categorical / bin label
    labels: tuple[str, ...]  # written label variants (no unit hint), >= 3
    spellings: tuple[str, ...] = ()  # recognised spellings of the canonical unit (unit column)
    inline: tuple[str, ...] = ()  # spellings safe to write inline after the value ("3.21 mm")
    alt: AltUnit | None = None  # ALT_UNIT construction
    wrong_unit: str | None = None  # a recognised unit of another dimension
    unknown_unit: str | None = None  # a unit string that no alias table should know
    decimals: int = 0  # written decimals of declared values
    sci: bool = False  # written in scientific notation (e.g. volume resistivity)
    method: str = ""

    @property
    def numeric(self) -> bool:
        return self.unit is not None


_MM = ("mm",)
_PCT = ("%",)
_MPA = ("MPa", "N/mm²")
_UM = ("µm", "um")


def _p(
    parameter: str,
    family: F,
    unit: U | None,
    labels: tuple[str, ...],
    *,
    spellings: tuple[str, ...] = (),
    inline: tuple[str, ...] = (),
    alt: tuple[str, str] | None = None,
    wrong: str | None = None,
    unknown: str | None = None,
    decimals: int = 0,
    sci: bool = False,
    method: str = "",
) -> ParamDef:
    return ParamDef(
        parameter=parameter,
        family=family,
        unit=unit,
        labels=labels,
        spellings=spellings,
        inline=inline,
        alt=None if alt is None else AltUnit(alt[0], Decimal(alt[1])),
        wrong_unit=wrong,
        unknown_unit=unknown,
        decimals=decimals,
        sci=sci,
        method=method,
    )


# fmt: off
PARAMS: tuple[ParamDef, ...] = (
    # ---------------------------------------------------------------- solar glass
    _p(
        "glass.thickness", F.SOLAR_GLASS, U.MILLIMETER,
        ("Thickness", "Glass thickness", "Nominal thickness"),
        spellings=_MM, inline=_MM, alt=("µm", "1000"), wrong="%", unknown="mils",
        decimals=2, method="TM-GL-01 micrometer",
    ),
    _p(
        "glass.transmittance", F.SOLAR_GLASS, U.PERCENT,
        ("Solar transmittance", "Transmittance", "Light transmittance (380-1100 nm)"),
        spellings=_PCT, inline=_PCT, wrong="mm", unknown="pph",
        decimals=1, method="TM-GL-02 spectrophotometer",
    ),
    _p(
        "glass.iron_content", F.SOLAR_GLASS, U.PPM,
        ("Iron content", "Fe2O3 content", "Iron content (Fe2O3)"),
        spellings=("ppm",), inline=("ppm",), alt=("%", "0.0001"), wrong="mm", unknown="pph",
        decimals=0, method="TM-GL-03 XRF",
    ),
    _p(
        "glass.surface_compressive_stress", F.SOLAR_GLASS, U.MEGAPASCAL,
        ("Surface compressive stress", "Surface stress", "Compressive stress (surface)"),
        spellings=_MPA, inline=("MPa",), alt=("kPa", "1000"), wrong="mm", unknown="ksi",
        decimals=0, method="TM-GL-04 polariscope",
    ),
    _p(
        "glass.length", F.SOLAR_GLASS, U.MILLIMETER,
        ("Length", "Glass length", "Length (L)"),
        spellings=_MM, inline=_MM, alt=("m", "0.001"), wrong="%", unknown="mils",
        decimals=1, method="TM-GL-05 tape",
    ),
    _p(
        "glass.width", F.SOLAR_GLASS, U.MILLIMETER,
        ("Width", "Glass width", "Width (W)"),
        spellings=_MM, inline=_MM, alt=("m", "0.001"), wrong="%", unknown="mils",
        decimals=1, method="TM-GL-05 tape",
    ),
    # ---------------------------------------------------------------- encapsulant film
    _p(
        "encapsulant.thickness", F.ENCAPSULANT_FILM, U.MILLIMETER,
        ("Thickness", "Film thickness", "Average thickness"),
        spellings=_MM, inline=_MM, alt=("µm", "1000"), wrong="%", unknown="mils",
        decimals=2, method="TM-EN-01 thickness gauge",
    ),
    _p(
        "encapsulant.density", F.ENCAPSULANT_FILM, U.GRAM_PER_CM3,
        ("Density", "Film density", "Specific density"),
        spellings=("g/cm3", "g/cm³"), inline=("g/cm3",), alt=("kg/m3", "1000"), wrong="%",
        unknown="lb/ft3", decimals=3, method="TM-EN-02 immersion",
    ),
    _p(
        "encapsulant.transmittance", F.ENCAPSULANT_FILM, U.PERCENT,
        ("Light transmittance", "Transmittance", "Transmittance (380-1100 nm)"),
        spellings=_PCT, inline=_PCT, wrong="mm", unknown="pph",
        decimals=1, method="TM-EN-03 spectrophotometer",
    ),
    _p(
        "encapsulant.gel_content", F.ENCAPSULANT_FILM, U.PERCENT,
        ("Gel content", "Crosslinking degree", "Gel content (crosslinking)"),
        spellings=_PCT, inline=_PCT, wrong="mm", unknown="pph",
        decimals=1, method="TM-EN-04 xylene extraction",
    ),
    _p(
        "encapsulant.volume_resistivity", F.ENCAPSULANT_FILM, U.OHM_CM,
        ("Volume resistivity", "Volume resistance", "Resistivity (volume)"),
        spellings=("Ω·cm", "ohm·cm", "ohm*cm"), inline=("Ω·cm", "ohm*cm"), wrong="V",
        unknown="ohm·in", decimals=1, sci=True, method="TM-EN-05 electrometer",
    ),
    _p(
        "encapsulant.type", F.ENCAPSULANT_FILM, None,
        ("Encapsulant type", "Film type", "Material type"),
        method="TM-EN-06 FTIR",
    ),
    # ---------------------------------------------------------------- aluminum frame
    _p(
        "frame.alloy_temper", F.ALUMINUM_FRAME, None,
        ("Alloy and temper", "Alloy / temper", "Alloy grade"),
        method="TM-FR-01 OES",
    ),
    _p(
        "frame.wall_thickness", F.ALUMINUM_FRAME, U.MILLIMETER,
        ("Wall thickness", "Profile wall thickness", "Min. wall thickness"),
        spellings=_MM, inline=_MM, alt=("µm", "1000"), wrong="%", unknown="mils",
        decimals=2, method="TM-FR-02 caliper",
    ),
    _p(
        "frame.length", F.ALUMINUM_FRAME, U.MILLIMETER,
        ("Profile length", "Cut length", "Frame length"),
        spellings=_MM, inline=_MM, alt=("m", "0.001"), wrong="%", unknown="mils",
        decimals=1, method="TM-FR-03 tape",
    ),
    _p(
        "frame.anodizing_thickness", F.ALUMINUM_FRAME, U.MICROMETER,
        ("Anodizing thickness", "Anodic film thickness", "Oxide layer thickness"),
        spellings=_UM, inline=_UM, alt=("mm", "0.001"), wrong="%", unknown="mils",
        decimals=1, method="TM-FR-04 eddy current",
    ),
    _p(
        "frame.tensile_strength", F.ALUMINUM_FRAME, U.MEGAPASCAL,
        ("Tensile strength", "Ultimate tensile strength", "UTS"),
        spellings=_MPA, inline=("MPa",), alt=("kPa", "1000"), wrong="mm", unknown="ksi",
        decimals=0, method="TM-FR-05 tensile test",
    ),
    _p(
        "frame.yield_strength", F.ALUMINUM_FRAME, U.MEGAPASCAL,
        ("Yield strength", "Proof strength Rp0.2", "Yield strength (0.2%)"),
        spellings=_MPA, inline=("MPa",), alt=("kPa", "1000"), wrong="mm", unknown="ksi",
        decimals=0, method="TM-FR-05 tensile test",
    ),
    # ---------------------------------------------------------------- TOPCon cell
    _p(
        "cell.efficiency", F.TOPCON_CELL, U.PERCENT,
        ("Cell efficiency", "Efficiency", "Conversion efficiency"),
        spellings=_PCT, inline=_PCT, wrong="mm", unknown="pph",
        decimals=2, method="TM-CE-01 IV tester",
    ),
    _p(
        "cell.efficiency_bin", F.TOPCON_CELL, None,
        ("Efficiency bin", "Efficiency class", "Bin"),
        method="TM-CE-01 IV tester",
    ),
    _p(
        "cell.side_length", F.TOPCON_CELL, U.MILLIMETER,
        ("Side length", "Wafer size", "Edge length"),
        spellings=_MM, inline=_MM, alt=("µm", "1000"), wrong="%", unknown="mils",
        decimals=2, method="TM-CE-02 vision",
    ),
    _p(
        "cell.thickness", F.TOPCON_CELL, U.MICROMETER,
        ("Wafer thickness", "Thickness", "Cell thickness"),
        spellings=_UM, inline=_UM, alt=("mm", "0.001"), wrong="%", unknown="mils",
        decimals=1, method="TM-CE-03 capacitive gauge",
    ),
    _p(
        "cell.voc", F.TOPCON_CELL, U.MILLIVOLT,
        ("Open-circuit voltage", "Voc", "Open circuit voltage (Voc)"),
        spellings=("mV",), inline=("mV",), alt=("V", "0.001"), wrong="A", unknown="statV",
        decimals=1, method="TM-CE-01 IV tester",
    ),
    _p(
        "cell.bifaciality", F.TOPCON_CELL, U.PERCENT,
        ("Bifaciality", "Bifacial factor", "Bifaciality ratio"),
        spellings=_PCT, inline=_PCT, wrong="mm", unknown="pph",
        decimals=1, method="TM-CE-04 double-side IV",
    ),
    # ---------------------------------------------------------------- junction box
    _p(
        "jbox.ip_rating", F.JUNCTION_BOX, None,
        ("IP protection rating", "IP rating", "Degree of protection"),
        method="TM-JB-01 ingress test",
    ),
    _p(
        "jbox.rated_current", F.JUNCTION_BOX, U.AMPERE,
        ("Rated current", "Max. rated current", "Current rating"),
        spellings=("A",), inline=("A",), alt=("mA", "1000"), wrong="V", unknown="abA",
        decimals=1, method="TM-JB-02 rating",
    ),
    _p(
        "jbox.rated_voltage", F.JUNCTION_BOX, U.VOLT,
        ("Rated system voltage", "Rated voltage", "System voltage"),
        spellings=("V",), inline=("V",), alt=("kV", "0.001"), wrong="A", unknown="statV",
        decimals=0, method="TM-JB-02 rating",
    ),
    _p(
        "jbox.contact_resistance", F.JUNCTION_BOX, U.MILLIOHM,
        ("Contact resistance", "Connector contact resistance", "Contact resistance (max)"),
        spellings=("mΩ", "mohm"), inline=("mΩ", "mohm"), alt=("ohm", "0.001"), wrong="V",
        unknown="abohm", decimals=2, method="TM-JB-03 four-wire",
    ),
    _p(
        "jbox.operating_temp_max", F.JUNCTION_BOX, U.DEGREE_CELSIUS,
        ("Max operating temperature", "Operating temperature (max)", "Max. ambient temperature"),
        spellings=("°C", "degC"), inline=("°C", "degC"), wrong="mm", unknown="degR",
        decimals=0, method="TM-JB-04 thermal",
    ),
)
# fmt: on

BY_ID: dict[str, ParamDef] = {p.parameter: p for p in PARAMS}

FAMILY_CODE: dict[F, str] = {
    F.SOLAR_GLASS: "GL",
    F.ENCAPSULANT_FILM: "EN",
    F.ALUMINUM_FRAME: "FR",
    F.TOPCON_CELL: "CE",
    F.JUNCTION_BOX: "JB",
}


@dataclass(frozen=True, slots=True)
class ReqTemplate:
    """One requirement of a synthetic specification grade.

    ``band`` is the generator's range for clean declared values; it lies strictly inside the
    acceptance limits. ``step`` is the generator's unit of deviation for out-of-spec, censored
    and boundary-adjacent constructions. ``wrong_values`` are not-allowed categorical values.
    """

    parameter: str
    kind: K
    lower: str | None = None
    upper: str | None = None
    nominal: str | None = None
    tol_minus: str | None = None
    tol_plus: str | None = None
    allowed: tuple[str, ...] = ()
    wrong_values: tuple[str, ...] = ()
    band: tuple[str, str] | None = None
    step: str | None = None
    critical: bool = False

    def limits(self) -> tuple[Decimal | None, Decimal | None]:
        """Inclusive acceptance bounds (all synthetic limits are inclusive)."""
        if self.kind is K.NOMINAL_TOL:
            assert self.nominal and self.tol_minus and self.tol_plus
            n = Decimal(self.nominal)
            return n - Decimal(self.tol_minus), n + Decimal(self.tol_plus)
        lo = None if self.lower is None else Decimal(self.lower)
        hi = None if self.upper is None else Decimal(self.upper)
        return lo, hi


@dataclass(frozen=True, slots=True)
class Grade:
    code: str
    family: F
    title: str
    rationale: str
    requirements: tuple[ReqTemplate, ...]


def _r(parameter: str, kind: K, **kw: object) -> ReqTemplate:
    return ReqTemplate(parameter, kind, **kw)  # type: ignore[arg-type]


# fmt: off
GRADES: tuple[Grade, ...] = (
    Grade(
        "GL-A", F.SOLAR_GLASS, "Synthetic 3.2 mm tempered AR-coated solar glass",
        "Assumed limits for a 3.2 mm fully tempered front glass.",
        (
            _r("glass.thickness", K.NOMINAL_TOL, nominal="3.2", tol_plus="0.2", tol_minus="0.1",
               band=("3.13", "3.37"), step="0.05", critical=True),
            _r("glass.transmittance", K.MIN, lower="91.5", band=("91.7", "94.0"), step="0.2",
               critical=True),
            _r("glass.iron_content", K.MAX, upper="120", band=("60", "110"), step="10"),
            _r("glass.surface_compressive_stress", K.MIN, lower="90", band=("95", "140"),
               step="5", critical=True),
            _r("glass.length", K.NOMINAL_TOL, nominal="2382", tol_plus="1.0", tol_minus="1.0",
               band=("2381.2", "2382.8"), step="0.4"),
            _r("glass.width", K.TYPICAL, nominal="1134", band=("1133.5", "1134.5")),
        ),
    ),
    Grade(
        "GL-B", F.SOLAR_GLASS, "Synthetic 2.0 mm heat-strengthened rear glass",
        "Assumed limits for a 2.0 mm heat-strengthened glass for glass-glass modules.",
        (
            _r("glass.thickness", K.NOMINAL_TOL, nominal="2.0", tol_plus="0.1", tol_minus="0.1",
               band=("1.93", "2.07"), step="0.04", critical=True),
            _r("glass.transmittance", K.MIN, lower="91.0", band=("91.2", "93.5"), step="0.2",
               critical=True),
            _r("glass.iron_content", K.MAX, upper="150", band=("70", "140"), step="10"),
            _r("glass.surface_compressive_stress", K.RANGE, lower="40", upper="69",
               band=("45", "64"), step="4", critical=True),
            _r("glass.length", K.NOMINAL_TOL, nominal="2278", tol_plus="1.0", tol_minus="1.0",
               band=("2277.2", "2278.8"), step="0.4"),
            _r("glass.width", K.TYPICAL, nominal="1134", band=("1133.5", "1134.5")),
        ),
    ),
    Grade(
        "EN-A", F.ENCAPSULANT_FILM, "Synthetic POE encapsulant film",
        "Assumed limits for a 0.50 mm POE film; type must be POE (EPE is never POE).",
        (
            _r("encapsulant.thickness", K.NOMINAL_TOL, nominal="0.50", tol_plus="0.03",
               tol_minus="0.03", band=("0.48", "0.52"), step="0.02", critical=True),
            _r("encapsulant.density", K.TYPICAL, nominal="0.875", band=("0.870", "0.880")),
            _r("encapsulant.transmittance", K.MIN, lower="91.0", band=("91.3", "93.0"),
               step="0.3", critical=True),
            _r("encapsulant.gel_content", K.RANGE, lower="70", upper="95", band=("75", "90"),
               step="2", critical=True),
            _r("encapsulant.volume_resistivity", K.MIN, lower="1.0E15",
               band=("1.5E15", "9.0E15"), step="1E14", critical=True),
            _r("encapsulant.type", K.CATEGORICAL, allowed=("POE",), wrong_values=("EVA", "EPE"),
               critical=True),
        ),
    ),
    Grade(
        "EN-B", F.ENCAPSULANT_FILM, "Synthetic EPE co-extruded encapsulant film",
        "Assumed limits for a 0.55 mm EPE film; type must be EPE (never treated as EVA/POE).",
        (
            _r("encapsulant.thickness", K.NOMINAL_TOL, nominal="0.55", tol_plus="0.04",
               tol_minus="0.04", band=("0.52", "0.58"), step="0.02", critical=True),
            _r("encapsulant.density", K.TYPICAL, nominal="0.920", band=("0.915", "0.925")),
            _r("encapsulant.transmittance", K.MIN, lower="90.5", band=("90.8", "92.5"),
               step="0.3", critical=True),
            _r("encapsulant.gel_content", K.MIN, lower="75", band=("78", "92"), step="2",
               critical=True),
            _r("encapsulant.volume_resistivity", K.MIN, lower="5.0E14",
               band=("6.0E14", "9.0E14"), step="5E13", critical=True),
            _r("encapsulant.type", K.CATEGORICAL, allowed=("EPE",), wrong_values=("EVA", "POE"),
               critical=True),
        ),
    ),
    Grade(
        "FR-A", F.ALUMINUM_FRAME, "Synthetic 6063 anodized frame profile",
        "Assumed limits for a 6063 anodized module frame profile.",
        (
            _r("frame.alloy_temper", K.CATEGORICAL, allowed=("6063-T5", "6063-T6"),
               wrong_values=("6061-T4", "6005-T5"), critical=True),
            _r("frame.wall_thickness", K.MIN, lower="1.40", band=("1.45", "1.75"), step="0.05",
               critical=True),
            _r("frame.length", K.NOMINAL_TOL, nominal="2382", tol_plus="0.5", tol_minus="0.5",
               band=("2381.7", "2382.3"), step="0.3"),
            _r("frame.anodizing_thickness", K.RANGE, lower="10", upper="25", band=("12", "22"),
               step="1.5"),
            _r("frame.tensile_strength", K.MIN, lower="160", band=("175", "230"), step="8",
               critical=True),
            _r("frame.yield_strength", K.TYPICAL, nominal="150", band=("140", "170")),
        ),
    ),
    Grade(
        "FR-B", F.ALUMINUM_FRAME, "Synthetic 6005 high-strength frame profile",
        "Assumed limits for a 6005-T6 frame profile for large-format modules.",
        (
            _r("frame.alloy_temper", K.CATEGORICAL, allowed=("6005-T6",),
               wrong_values=("6063-T5", "6061-T6"), critical=True),
            _r("frame.wall_thickness", K.RANGE, lower="1.6", upper="2.0", band=("1.65", "1.95"),
               step="0.05", critical=True),
            _r("frame.length", K.NOMINAL_TOL, nominal="2278", tol_plus="0.5", tol_minus="0.5",
               band=("2277.7", "2278.3"), step="0.3"),
            _r("frame.anodizing_thickness", K.MIN, lower="15", band=("16", "24"), step="1.5"),
            _r("frame.tensile_strength", K.MIN, lower="260", band=("265", "300"), step="8",
               critical=True),
            _r("frame.yield_strength", K.TYPICAL, nominal="240", band=("230", "260")),
        ),
    ),
    Grade(
        "CE-A", F.TOPCON_CELL, "Synthetic 182 mm TOPCon cell, 25.0-25.4 % bins",
        "Assumed limits for an M10-size TOPCon cell; bins are synthetic labels.",
        (
            _r("cell.efficiency", K.MIN, lower="25.0", band=("25.05", "25.38"), step="0.10",
               critical=True),
            _r("cell.efficiency_bin", K.BIN, allowed=("25.0-25.2", "25.2-25.4"),
               wrong_values=("24.8-25.0", "25.4-25.6"), critical=True),
            _r("cell.side_length", K.NOMINAL_TOL, nominal="182.2", tol_plus="0.25",
               tol_minus="0.25", band=("182.00", "182.40"), step="0.10"),
            _r("cell.thickness", K.RANGE, lower="120", upper="150", band=("125", "145"),
               step="4"),
            _r("cell.voc", K.MIN, lower="715", band=("718", "735"), step="3"),
            _r("cell.bifaciality", K.TYPICAL, nominal="80", band=("78", "84")),
        ),
    ),
    Grade(
        "CE-B", F.TOPCON_CELL, "Synthetic 210 mm TOPCon cell, 25.4-25.8 % bins",
        "Assumed limits for a G12-size TOPCon cell; bins are synthetic labels.",
        (
            _r("cell.efficiency", K.MIN, lower="25.4", band=("25.45", "25.78"), step="0.10",
               critical=True),
            _r("cell.efficiency_bin", K.BIN, allowed=("25.4-25.6", "25.6-25.8"),
               wrong_values=("25.2-25.4", "25.8-26.0"), critical=True),
            _r("cell.side_length", K.NOMINAL_TOL, nominal="210.0", tol_plus="0.25",
               tol_minus="0.25", band=("209.80", "210.20"), step="0.10"),
            _r("cell.thickness", K.RANGE, lower="110", upper="140", band=("115", "135"),
               step="4"),
            _r("cell.voc", K.MIN, lower="720", band=("722", "740"), step="3"),
            _r("cell.bifaciality", K.TYPICAL, nominal="85", band=("82", "88")),
        ),
    ),
    Grade(
        "JB-A", F.JUNCTION_BOX, "Synthetic 3-part junction box, IP68",
        "Assumed limits for a split junction box rated for 1500 V systems.",
        (
            _r("jbox.ip_rating", K.CATEGORICAL, allowed=("IP68",), wrong_values=("IP67", "IP65"),
               critical=True),
            _r("jbox.rated_current", K.MIN, lower="25", band=("25.5", "35.0"), step="1.5",
               critical=True),
            _r("jbox.rated_voltage", K.MIN, lower="1500", band=("1550", "1800"), step="50",
               critical=True),
            _r("jbox.contact_resistance", K.MAX, upper="0.50", band=("0.15", "0.40"),
               step="0.05", critical=True),
            _r("jbox.operating_temp_max", K.TYPICAL, nominal="85", band=("85", "105")),
        ),
    ),
    Grade(
        "JB-B", F.JUNCTION_BOX, "Synthetic high-current junction box, IP68",
        "Assumed limits for a high-current junction box for large-format modules.",
        (
            _r("jbox.ip_rating", K.CATEGORICAL, allowed=("IP68",), wrong_values=("IP67", "IP66"),
               critical=True),
            _r("jbox.rated_current", K.MIN, lower="30", band=("30.5", "40.0"), step="1.5",
               critical=True),
            _r("jbox.rated_voltage", K.RANGE, lower="1000", upper="1500", band=("1100", "1450"),
               step="50", critical=True),
            _r("jbox.contact_resistance", K.MAX, upper="0.35", band=("0.10", "0.30"),
               step="0.05", critical=True),
            _r("jbox.operating_temp_max", K.TYPICAL, nominal="90", band=("85", "105")),
        ),
    ),
)
# fmt: on


def grades_for(family: F) -> tuple[Grade, ...]:
    return tuple(g for g in GRADES if g.family is family)
