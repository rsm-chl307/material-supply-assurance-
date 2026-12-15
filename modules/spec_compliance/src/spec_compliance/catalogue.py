"""Canonical parameter catalogue for the five material families (P3-WP1).

ASSUMPTION: the parameter set follows the example fields of PROJECT_SCOPE.md §2.2. Exact field
sets are to be confirmed from credible documents and domain review. This catalogue defines
*parameters and canonical units only* — it contains no limits, and nothing here is a supplier's
or customer's specification.
"""

from __future__ import annotations

from dataclasses import dataclass

from domain_contracts.master import MaterialFamily as F
from domain_contracts.spec import MeasureUnit as U

CATALOGUE_STATUS = "ASSUMPTION: PROJECT_SCOPE.md §2.2 example fields; pending domain review"


@dataclass(frozen=True, slots=True)
class ParameterDef:
    parameter: str
    family: F
    label: str
    unit: U | None  # None = categorical
    critical: bool  # default criticality; a specification version may override it


def _p(parameter: str, family: F, label: str, unit: U | None, critical: bool) -> ParameterDef:
    return ParameterDef(parameter, family, label, unit, critical)


PARAMETERS: tuple[ParameterDef, ...] = (
    # Solar glass
    _p("glass.thickness", F.SOLAR_GLASS, "Thickness", U.MILLIMETER, True),
    _p("glass.transmittance", F.SOLAR_GLASS, "Solar transmittance", U.PERCENT, True),
    _p("glass.iron_content", F.SOLAR_GLASS, "Iron content (Fe2O3)", U.PPM, False),
    _p(
        "glass.surface_compressive_stress",
        F.SOLAR_GLASS,
        "Surface compressive stress",
        U.MEGAPASCAL,
        True,
    ),
    _p("glass.length", F.SOLAR_GLASS, "Length", U.MILLIMETER, False),
    _p("glass.width", F.SOLAR_GLASS, "Width", U.MILLIMETER, False),
    # Encapsulant film (POE / EPE; EVA comparison) — EPE is never treated as EVA or POE
    _p("encapsulant.thickness", F.ENCAPSULANT_FILM, "Thickness", U.MILLIMETER, True),
    _p("encapsulant.density", F.ENCAPSULANT_FILM, "Density", U.GRAM_PER_CM3, False),
    _p("encapsulant.transmittance", F.ENCAPSULANT_FILM, "Light transmittance", U.PERCENT, True),
    _p(
        "encapsulant.gel_content", F.ENCAPSULANT_FILM, "Gel content (crosslinking)", U.PERCENT, True
    ),
    _p("encapsulant.volume_resistivity", F.ENCAPSULANT_FILM, "Volume resistivity", U.OHM_CM, True),
    _p("encapsulant.type", F.ENCAPSULANT_FILM, "Encapsulant type", None, True),
    # Aluminum frame
    _p("frame.alloy_temper", F.ALUMINUM_FRAME, "Alloy and temper", None, True),
    _p("frame.wall_thickness", F.ALUMINUM_FRAME, "Wall thickness", U.MILLIMETER, True),
    _p("frame.length", F.ALUMINUM_FRAME, "Profile length", U.MILLIMETER, False),
    _p("frame.anodizing_thickness", F.ALUMINUM_FRAME, "Anodizing thickness", U.MICROMETER, False),
    _p("frame.tensile_strength", F.ALUMINUM_FRAME, "Tensile strength", U.MEGAPASCAL, True),
    _p("frame.yield_strength", F.ALUMINUM_FRAME, "Yield strength", U.MEGAPASCAL, False),
    # TOPCon solar cell
    _p("cell.efficiency", F.TOPCON_CELL, "Cell efficiency", U.PERCENT, True),
    _p("cell.efficiency_bin", F.TOPCON_CELL, "Efficiency bin", None, True),
    _p("cell.side_length", F.TOPCON_CELL, "Side length", U.MILLIMETER, False),
    _p("cell.thickness", F.TOPCON_CELL, "Wafer thickness", U.MICROMETER, False),
    _p("cell.voc", F.TOPCON_CELL, "Open-circuit voltage", U.MILLIVOLT, False),
    _p("cell.bifaciality", F.TOPCON_CELL, "Bifaciality", U.PERCENT, False),
    # Junction box
    _p("jbox.ip_rating", F.JUNCTION_BOX, "IP protection rating", None, True),
    _p("jbox.rated_current", F.JUNCTION_BOX, "Rated current", U.AMPERE, True),
    _p("jbox.rated_voltage", F.JUNCTION_BOX, "Rated system voltage", U.VOLT, True),
    _p("jbox.contact_resistance", F.JUNCTION_BOX, "Contact resistance", U.MILLIOHM, True),
    _p(
        "jbox.operating_temp_max",
        F.JUNCTION_BOX,
        "Max operating temperature",
        U.DEGREE_CELSIUS,
        False,
    ),
)

BY_ID: dict[str, ParameterDef] = {p.parameter: p for p in PARAMETERS}


def for_family(family: F) -> tuple[ParameterDef, ...]:
    return tuple(p for p in PARAMETERS if p.family is family)
