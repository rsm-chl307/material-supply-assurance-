"""Test-condition catalogue: which conditions matter for a CTQ and how they are written.

A condition *facet* (wavelength range, sample state, soak time ...) has a small set of canonical
options. Each option carries the wordings used in company documents and the wordings used by
suppliers. Two statements agree if and only if they stand for the same option, so the answer key
is computed from option ids and never from text. ``validate_catalogue`` checks that no wording
stands for two options of one facet.

Everything here is invented (SYNTHETIC). Public standards inspired the *kind* of condition only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Option:
    option_id: str
    buyer: tuple[str, ...]
    supplier: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Facet:
    name: str
    label: str
    options: tuple[Option, ...]

    def option(self, option_id: str) -> Option:
        return next(o for o in self.options if o.option_id == option_id)


@dataclass(frozen=True, slots=True)
class TestItem:
    """One CTQ with test conditions. ``topic`` names the shared standard that covers it."""

    ctq_id: str
    topic: str
    facets: tuple[Facet, ...]


def _f(name: str, label: str, *options: tuple[str, str, str]) -> Facet:
    """Option = (id, buyer wordings, supplier wordings), wordings separated by `` | ``."""
    return Facet(
        name,
        label,
        tuple(Option(i, tuple(b.split(" | ")), tuple(s.split(" | "))) for i, b, s in options),
    )


def _damp_heat(name_prefix: str = "") -> tuple[Facet, Facet]:
    return (
        _f(
            name_prefix + "climate",
            "chamber climate",
            ("85C85RH", "85 °C and 85 % relative humidity", "85 °C / 85 % RH | 85/85 damp heat"),
            ("60C90RH", "60 °C and 90 % relative humidity", "60 °C / 90 % RH | 60/90 damp heat"),
        ),
        _f(
            name_prefix + "duration",
            "exposure time",
            ("1000h", "1000 h | one thousand hours", "1000 h | 1,000 hours"),
            ("2000h", "2000 h | two thousand hours", "2000 h | 2,000 hours"),
            ("500h", "500 h | five hundred hours", "500 h | 500 hours"),
        ),
    )


ITEMS: tuple[TestItem, ...] = (
    # --- solar glass ------------------------------------------------------------------------
    TestItem(
        "GL.TRANSMITTANCE",
        "GL-OPT",
        (
            _f(
                "band",
                "wavelength range",
                ("380-1100", "380 nm to 1100 nm", "380-1100 nm | 0.38 to 1.10 µm"),
                ("300-1200", "300 nm to 1200 nm", "300-1200 nm | 0.30 to 1.20 µm"),
                ("300-2500", "300 nm to 2500 nm", "300-2500 nm | 0.30 to 2.50 µm"),
            ),
            _f(
                "state",
                "specimen state",
                (
                    "TEMPERED_UNCOATED",
                    "after tempering and before the coating is applied",
                    "tempered glass, uncoated | heat-treated pane before AR coating",
                ),
                (
                    "TEMPERED_COATED",
                    "in the finished state, coated and tempered",
                    "finished pane with AR coating | coated and tempered product",
                ),
                (
                    "ANNEALED",
                    "on annealed raw glass before tempering",
                    "raw annealed glass | float line sample, not tempered",
                ),
            ),
            _f(
                "weighting",
                "spectral weighting",
                (
                    "AM15G",
                    "weighted with the AM1.5G reference spectrum",
                    "AM1.5G weighted average | solar-weighted (AM1.5G)",
                ),
                (
                    "UNWEIGHTED",
                    "calculated as the arithmetic mean without spectral weighting",
                    "simple average over wavelength | unweighted mean",
                ),
            ),
        ),
    ),
    TestItem(
        "GL.IRON",
        "GL-CHM",
        (
            _f(
                "method",
                "analysis method",
                ("XRF", "X-ray fluorescence on fused beads", "XRF | X-ray fluorescence analysis"),
                (
                    "ICP",
                    "inductively coupled plasma emission after acid digestion",
                    "ICP-OES | wet digestion and ICP",
                ),
            ),
        ),
    ),
    TestItem(
        "GL.SURFACE_STRESS",
        "GL-MEC",
        (
            _f(
                "method",
                "measuring method",
                (
                    "GASP",
                    "grazing angle surface polarimetry",
                    "GASP polarimeter | grazing-angle polarimetry",
                ),
                (
                    "BEND4",
                    "a four-point bending test",
                    "4-point bending | bend test on four supports",
                ),
            ),
            _f(
                "points",
                "number of measuring points",
                ("5", "five points per pane", "5 points per pane | centre and 4 corners"),
                ("9", "nine points per pane", "9 points per pane | 3 x 3 grid per pane"),
            ),
        ),
    ),
    TestItem(
        "GL.BOW",
        "GL-GEO",
        (
            _f(
                "support",
                "position of the pane",
                (
                    "VERTICAL",
                    "with the pane standing upright on two supports",
                    "pane held vertically | upright pane",
                ),
                (
                    "HORIZONTAL",
                    "with the pane lying on a flat reference table",
                    "pane laid flat on granite table | horizontal position",
                ),
            ),
        ),
    ),
    TestItem(
        "GL.FRAGMENTATION",
        "GL-FRG",
        (
            _f(
                "window",
                "counting window",
                ("50x50", "a square of 50 mm by 50 mm", "50 x 50 mm field | 5 cm x 5 cm square"),
                (
                    "100x100",
                    "a square of 100 mm by 100 mm",
                    "100 x 100 mm field | 10 cm x 10 cm square",
                ),
            ),
            _f(
                "time",
                "time of counting",
                (
                    "5MIN",
                    "within 5 minutes after impact",
                    "counted within 5 min | no later than 300 s after break",
                ),
                (
                    "30MIN",
                    "within 30 minutes after impact",
                    "counted within 30 min | no later than half an hour after break",
                ),
            ),
        ),
    ),
    TestItem("GL.AR_DH_LOSS", "GL-AGE", _damp_heat()),
    TestItem(
        "GL.AR_ABRASION_LOSS",
        "GL-ABR",
        (
            _f(
                "cycles",
                "number of abrasion cycles",
                ("500", "500 double strokes", "500 cycles | 500 back-and-forth strokes"),
                ("1000", "1000 double strokes", "1000 cycles | 1,000 back-and-forth strokes"),
            ),
            _f(
                "load",
                "load on the abrader",
                ("4N", "a load of 4 N", "4 N load | 4.0 N contact force"),
                ("10N", "a load of 10 N", "10 N load | 10.0 N contact force"),
            ),
        ),
    ),
    # --- encapsulant film -------------------------------------------------------------------
    TestItem(
        "EN.TRANSMITTANCE",
        "EN-OPT",
        (
            _f(
                "band",
                "wavelength range",
                ("380-1100", "380 nm to 1100 nm", "380-1100 nm | 0.38 to 1.10 µm"),
                ("400-1100", "400 nm to 1100 nm", "400-1100 nm | 0.40 to 1.10 µm"),
                ("300-1200", "300 nm to 1200 nm", "300-1200 nm | 0.30 to 1.20 µm"),
            ),
            _f(
                "construction",
                "specimen construction",
                (
                    "GLASS_FILM_GLASS",
                    "on a laminate of glass, cured film and glass",
                    "glass/film/glass laminate | film laminated between two panes",
                ),
                (
                    "FREE_FILM",
                    "on the cured film alone without glass",
                    "free-standing cured film | film only, no glass",
                ),
            ),
        ),
    ),
    TestItem(
        "EN.UV_TRANSMITTANCE",
        "EN-OPT",
        (
            _f(
                "uv_band",
                "ultraviolet range",
                ("280-380", "280 nm to 380 nm", "280-380 nm | 0.28 to 0.38 µm"),
                ("300-400", "300 nm to 400 nm", "300-400 nm | 0.30 to 0.40 µm"),
            ),
        ),
    ),
    TestItem(
        "EN.CROSSLINK",
        "EN-CUR",
        (
            _f(
                "method",
                "gel content method",
                (
                    "XYLENE",
                    "extraction in boiling xylene",
                    "xylene extraction | hot xylene solvent method",
                ),
                (
                    "DSC",
                    "residual peroxide enthalpy by differential scanning calorimetry",
                    "DSC method | calorimetric (DSC) evaluation",
                ),
            ),
            _f(
                "time",
                "extraction or evaluation time",
                ("5H", "5 h", "5 h | 300 min"),
                ("24H", "24 h", "24 h | one full day"),
            ),
        ),
    ),
    TestItem(
        "EN.PEEL_GLASS",
        "EN-ADH",
        (
            _f(
                "angle",
                "peel angle",
                ("180", "an angle of 180 degrees", "180° peel | T = 180 deg"),
                ("90", "an angle of 90 degrees", "90° peel | T = 90 deg"),
            ),
            _f(
                "speed",
                "pulling speed",
                ("100", "100 mm per minute", "100 mm/min | 10 cm/min"),
                ("50", "50 mm per minute", "50 mm/min | 5 cm/min"),
                ("300", "300 mm per minute", "300 mm/min | 30 cm/min"),
            ),
            _f(
                "width",
                "strip width",
                ("10", "strips 10 mm wide", "10 mm strip | 1 cm wide strip"),
                ("25", "strips 25 mm wide", "25 mm strip | 2.5 cm wide strip"),
            ),
        ),
    ),
    TestItem(
        "EN.SHRINK_MD",
        "EN-SHR",
        (
            _f(
                "temperature",
                "oven or bath temperature",
                ("120", "at 120 °C", "120 °C | 393 K"),
                ("140", "at 140 °C", "140 °C | 413 K"),
                ("150", "at 150 °C", "150 °C | 423 K"),
            ),
            _f(
                "time",
                "heating time",
                ("3MIN", "for 3 minutes", "3 min | 180 s"),
                ("15MIN", "for 15 minutes", "15 min | 900 s"),
            ),
        ),
    ),
    TestItem(
        "EN.VOLUME_RESISTIVITY",
        "EN-ELE",
        (
            _f(
                "temperature",
                "measuring temperature",
                ("25", "at 25 °C", "25 °C | 298 K"),
                ("60", "at 60 °C", "60 °C | 333 K"),
                ("85", "at 85 °C", "85 °C | 358 K"),
            ),
            _f(
                "voltage",
                "test voltage",
                ("500", "500 V direct voltage", "500 V DC | 0.5 kV DC"),
                ("1000", "1000 V direct voltage", "1000 V DC | 1 kV DC"),
            ),
        ),
    ),
    TestItem(
        "EN.DYI_UV",
        "EN-UVA",
        (
            _f(
                "dose",
                "ultraviolet dose",
                ("60", "60 kWh/m2", "60 kWh/m2 | 216 MJ/m2"),
                ("120", "120 kWh/m2", "120 kWh/m2 | 432 MJ/m2"),
                ("200", "200 kWh/m2", "200 kWh/m2 | 720 MJ/m2"),
            ),
        ),
    ),
    TestItem("EN.DYI_DH", "EN-DHA", _damp_heat()),
    # --- aluminium frame --------------------------------------------------------------------
    TestItem(
        "AF.ANODIC_THICKNESS",
        "AF-COA",
        (
            _f(
                "statistic",
                "reported statistic",
                (
                    "AVERAGE",
                    "the average of all readings",
                    "average film thickness | mean of readings",
                ),
                (
                    "MIN_LOCAL",
                    "the smallest local reading",
                    "minimum local thickness | lowest single reading",
                ),
            ),
            _f(
                "method",
                "measuring method",
                ("EDDY", "the eddy current method", "eddy current gauge | eddy-current instrument"),
                (
                    "MICROSECTION",
                    "microscopic examination of a cross-section",
                    "microsection | polished cross-section under microscope",
                ),
            ),
        ),
    ),
    TestItem(
        "AF.SEALING",
        "AF-SEA",
        (
            _f(
                "method",
                "sealing test method",
                ("DYE", "the dye spot test", "dye spot | colour spot test"),
                (
                    "ADMITTANCE",
                    "the admittance measurement",
                    "admittance at 1 kHz | electrical admittance",
                ),
                (
                    "MASSLOSS",
                    "the mass loss in phosphoric acid",
                    "acid dissolution mass loss | weight loss in phosphoric acid",
                ),
            ),
        ),
    ),
    TestItem(
        "AF.HARDNESS",
        "AF-MEC",
        (
            _f(
                "instrument",
                "hardness instrument",
                ("W20", "a Webster W-20 pincer", "Webster W-20 | W-20 pincer tester"),
                (
                    "WB75",
                    "a Webster W-B75 pincer",
                    "Webster W-B75 | W-B75 pincer tester",
                ),
            ),
            _f(
                "readings",
                "number of readings",
                ("3", "three readings per profile", "3 readings per profile | n = 3"),
                ("5", "five readings per profile", "5 readings per profile | n = 5"),
            ),
        ),
    ),
    TestItem(
        "AF.WALL_THICKNESS",
        "AF-DIM",
        (
            _f(
                "location",
                "measuring location",
                (
                    "CONTROL",
                    "at the control points marked on the drawing",
                    "drawing control points | positions marked on drawing",
                ),
                (
                    "THINNEST",
                    "at the thinnest point of the section",
                    "thinnest point found | minimum over the whole section",
                ),
            ),
        ),
    ),
    TestItem(
        "AF.TENSILE",
        "AF-TEN",
        (
            _f(
                "direction",
                "specimen direction",
                ("LONG", "parallel to the extrusion direction", "longitudinal | along extrusion"),
                (
                    "TRANS",
                    "perpendicular to the extrusion direction",
                    "transverse | across extrusion",
                ),
            ),
            _f(
                "state",
                "specimen state",
                (
                    "BEFORE_ANOD",
                    "before anodising",
                    "mill finish, not anodised | taken prior to anodising",
                ),
                (
                    "AFTER_ANOD",
                    "after anodising",
                    "anodised profile | taken from finished anodised bars",
                ),
            ),
        ),
    ),
    # --- TOPCon cell ------------------------------------------------------------------------
    TestItem(
        "CE.EFFICIENCY",
        "CE-IVM",
        (
            _f(
                "chuck",
                "rear side cover",
                (
                    "BLACK",
                    "on a non-reflective black chuck",
                    "black chuck | non-reflecting stage",
                ),
                (
                    "REFLECTIVE",
                    "on a reflective gold-plated chuck",
                    "gold-plated chuck | reflecting stage",
                ),
            ),
            _f(
                "area",
                "reference area",
                ("TOTAL", "the total cell area", "total area | full wafer area"),
                (
                    "APERTURE",
                    "the aperture area without the edge zone",
                    "aperture area | designated area, edges masked",
                ),
            ),
        ),
    ),
    TestItem(
        "CE.BIFACIALITY",
        "CE-BIF",
        (
            _f(
                "basis",
                "calculation basis",
                (
                    "PMPP",
                    "the ratio of rear to front maximum power",
                    "Pmpp rear / Pmpp front | power ratio",
                ),
                (
                    "ISC",
                    "the ratio of rear to front short-circuit current",
                    "Isc rear / Isc front | current ratio",
                ),
            ),
        ),
    ),
    TestItem(
        "CE.LID",
        "CE-LID",
        (
            _f(
                "dose",
                "light dose",
                ("5", "5 kWh/m2", "5 kWh/m2 | 18 MJ/m2"),
                ("60", "60 kWh/m2", "60 kWh/m2 | 216 MJ/m2"),
            ),
            _f(
                "temperature",
                "cell temperature",
                ("25", "at 25 °C", "25 °C | 298 K"),
                ("60", "at 60 °C", "60 °C | 333 K"),
            ),
        ),
    ),
    TestItem(
        "CE.THICKNESS",
        "CE-GEO",
        (
            _f(
                "points",
                "number of measuring points",
                ("5", "five points per cell", "5 points | centre plus 4 corners"),
                ("9", "nine points per cell", "9 points | 3 x 3 grid"),
            ),
            _f(
                "metal",
                "metallisation",
                (
                    "EXCLUDED",
                    "between the fingers so that the metallisation is excluded",
                    "without metallisation | measured on bare silicon",
                ),
                (
                    "INCLUDED",
                    "over the fingers so that the metallisation is included",
                    "including metallisation | measured over fingers",
                ),
            ),
        ),
    ),
    TestItem(
        "CE.TC_PMAX",
        "CE-TCO",
        (
            _f(
                "range",
                "temperature range",
                ("15-75", "from 15 °C to 75 °C", "15-75 °C | 288 K to 348 K"),
                ("25-65", "from 25 °C to 65 °C", "25-65 °C | 298 K to 338 K"),
            ),
        ),
    ),
    TestItem(
        "CE.EL",
        "CE-ELU",
        (
            _f(
                "current",
                "forward current",
                (
                    "1.0ISC",
                    "a current equal to the short-circuit current",
                    "1.0 x Isc | full Isc",
                ),
                (
                    "0.1ISC",
                    "a current of one tenth of the short-circuit current",
                    "0.1 x Isc | 10 % of Isc",
                ),
            ),
        ),
    ),
    # --- junction box -----------------------------------------------------------------------
    TestItem(
        "JB.RATED_VOLTAGE",
        "JB-INS",
        (
            _f(
                "withstand",
                "withstand voltage",
                ("6000", "6000 V alternating voltage", "6 kV AC | 6,000 V AC"),
                ("8000", "8000 V alternating voltage", "8 kV AC | 8,000 V AC"),
            ),
            _f(
                "time",
                "application time",
                ("1MIN", "for 1 minute", "60 s | 1 min"),
                ("5MIN", "for 5 minutes", "300 s | 5 min"),
            ),
        ),
    ),
    TestItem(
        "JB.RATED_CURRENT",
        "JB-CUR",
        (
            _f(
                "ambient",
                "ambient temperature",
                ("85", "at an ambient temperature of 85 °C", "85 °C ambient | Ta = 85 °C"),
                ("70", "at an ambient temperature of 70 °C", "70 °C ambient | Ta = 70 °C"),
                ("40", "at an ambient temperature of 40 °C", "40 °C ambient | Ta = 40 °C"),
            ),
        ),
    ),
    TestItem(
        "JB.DIODE_TJ",
        "JB-DIO",
        (
            _f(
                "case",
                "module temperature",
                ("75", "at a module temperature of 75 °C", "module at 75 °C | 348 K module"),
                ("90", "at a module temperature of 90 °C", "module at 90 °C | 363 K module"),
            ),
            _f(
                "current",
                "test current",
                (
                    "1.0ISC",
                    "the short-circuit current for one hour",
                    "1.0 x Isc for 1 h | Isc, 60 min",
                ),
                (
                    "1.25ISC",
                    "1.25 times the short-circuit current for one hour",
                    "1.25 x Isc for 1 h | 125 % of Isc, 60 min",
                ),
            ),
        ),
    ),
    TestItem(
        "JB.IP_RATING",
        "JB-IPR",
        (
            _f(
                "immersion",
                "immersion",
                ("1M1H", "1 m under water for 1 h", "1 m, 1 h | 100 cm for 60 min"),
                ("1M24H", "1 m under water for 24 h", "1 m, 24 h | 100 cm for one day"),
                ("2M24H", "2 m under water for 24 h", "2 m, 24 h | 200 cm for one day"),
            ),
            _f(
                "mating",
                "connector state",
                ("MATED", "with mated connectors", "connectors mated | plugged pair"),
                (
                    "CAPPED",
                    "with unmated connectors closed by caps",
                    "unmated with sealing caps | open connectors capped",
                ),
            ),
        ),
    ),
    TestItem(
        "JB.CONTACT_RESISTANCE",
        "JB-CON",
        (
            _f(
                "state",
                "state of the contact",
                (
                    "INITIAL",
                    "in the new state",
                    "initial value | as delivered, no ageing",
                ),
                (
                    "AFTER_TC200",
                    "after 200 thermal cycles",
                    "after TC200 | following 200 temperature cycles",
                ),
            ),
        ),
    ),
    TestItem(
        "JB.FLAMMABILITY",
        "JB-FLA",
        (
            _f(
                "thickness",
                "bar thickness",
                ("1.5", "bars 1.5 mm thick", "1.5 mm bar | at 1.5 mm"),
                ("3.0", "bars 3.0 mm thick", "3.0 mm bar | at 3.0 mm"),
            ),
        ),
    ),
)

BY_CTQ = {i.ctq_id: i for i in ITEMS}


def items_for(prefix: str) -> tuple[TestItem, ...]:
    return tuple(i for i in ITEMS if i.ctq_id.startswith(prefix + "."))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def validate_catalogue() -> None:
    """Fail closed: a wording must identify exactly one option of its facet."""
    for item in ITEMS:
        for facet in item.facets:
            seen: dict[str, str] = {}
            for o in facet.options:
                for w in {_norm(x) for x in (*o.buyer, *o.supplier)}:
                    if not w or seen.setdefault(w, o.option_id) != o.option_id:
                        raise ValueError(f"{item.ctq_id}.{facet.name}: ambiguous wording {w!r}")
            if len(facet.options) < 2:
                raise ValueError(f"{item.ctq_id}.{facet.name}: needs two options")
