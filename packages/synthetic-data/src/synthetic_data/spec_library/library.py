"""Internal specification library: shared standards, specification revisions and their truth.

A clause is stored as number, heading and text only: nothing in the searchable text names a CTQ
id or says which clause answers which question. The answer key (``Resolved``) is produced by the
code that decides where a condition is written, together with the clause number it was written to.

Where a test condition can sit (``Resolved.source``):

* ``STANDARD``: in the shared standard the requirement refers to;
* ``CHAIN``: that standard refers to the family's specimen standard;
* ``STANDARD_EXCEPTION``: a special case in the standard applies to this part;
* ``SPEC``: the specification itself states it;
* ``SPEC_DEVIATION``: the specification replaces the value of the standard.

Order of precedence: specification, then special case in the standard, then the standard.
An item may also have no stated condition at all (``NONE``).
"""

# ruff: noqa: E501 - authored document sentences stay on one line
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from synthetic_data.rng import rng_for
from synthetic_data.spec_library.conditions import BY_CTQ, ITEMS, Facet, TestItem
from synthetic_data.spec_library.parts import BY_PREFIX, PREFIXES, Part
from synthetic_data.spec_v3.ctq import Ctq, Family, Register, Requirement

AS_OF = date(2026, 12, 1)

UNIT_TEXT = {
    "um": "µm",
    "ohm*cm": "ohm cm",
    "mohm": "milliohm",
    "degC": "°C",
    "%/degC": "%/°C",
    "mm2": "mm²",
    "month": "months",
    "deg": "degrees",
    "1": "",
}

TOPIC_TITLES = {
    "GL-OPT": "Optical transmittance of module glass",
    "GL-CHM": "Chemical analysis of glass",
    "GL-MEC": "Surface compressive stress of heat-treated glass",
    "GL-GEO": "Flatness of glass panes",
    "GL-FRG": "Fragmentation test of heat-treated glass",
    "GL-AGE": "Damp heat ageing of coated glass",
    "GL-ABR": "Abrasion resistance of coated glass",
    "EN-OPT": "Light transmission of encapsulant laminates",
    "EN-CUR": "Gel content of cured encapsulant",
    "EN-ADH": "Peel test of film on glass",
    "EN-SHR": "Thermal shrinkage of film",
    "EN-ELE": "Electrical volume resistivity of film",
    "EN-UVA": "Ultraviolet ageing and colour change of film",
    "EN-DHA": "Humidity ageing and colour change of film",
    "AF-COA": "Thickness of anodic layers",
    "AF-SEA": "Sealing of anodic layers",
    "AF-MEC": "Hardness of extruded profiles",
    "AF-DIM": "Dimensional check of extruded sections",
    "AF-TEN": "Tensile test of extruded profiles",
    "CE-IVM": "Current-voltage measurement of cells",
    "CE-BIF": "Rear side response of bifacial cells",
    "CE-LID": "Stability of cells under light",
    "CE-GEO": "Geometry of wafers and cells",
    "CE-TCO": "Temperature behaviour of cell power",
    "CE-ELU": "Electroluminescence inspection of cells",
    "JB-INS": "Insulation and withstand voltage of junction boxes",
    "JB-CUR": "Current carrying capacity of junction boxes",
    "JB-DIO": "Thermal test of bypass diodes",
    "JB-IPR": "Protection of junction boxes against water",
    "JB-CON": "Electrical resistance of contacts",
    "JB-FLA": "Burning behaviour of housing material",
    "GL-SPC": "Selection and preparation of glass specimens",
    "EN-SPC": "Preparation of encapsulant specimens",
    "AF-SPC": "Preparation of aluminium specimens",
    "CE-SPC": "Handling and preparation of cell specimens",
    "JB-SPC": "Preparation of junction box specimens",
    "XX-SAM": "Sampling of incoming lots",
    "XX-REC": "Quality records and traceability",
    "XX-PKG": "Packaging, marking and transport",
    "XX-CHG": "Change notification by suppliers",
}

# Facets that the topic standard leaves to the specimen standard of the family.
CHAINED = {
    ("GL.TRANSMITTANCE", "state"),
    ("EN.TRANSMITTANCE", "construction"),
    ("AF.TENSILE", "state"),
    ("CE.THICKNESS", "metal"),
    ("JB.IP_RATING", "mating"),
}
# Special cases: topic -> (CTQ, facet, part attribute, attribute value).
SPECIAL_CASES = {
    "GL-MEC": ("GL.SURFACE_STRESS", "points", "thickness", "1.6"),
    "GL-FRG": ("GL.FRAGMENTATION", "window", "thickness", "3.2"),
    "GL-GEO": ("GL.BOW", "support", "holes", "DRILLED"),
    "EN-SHR": ("EN.SHRINK_MD", "temperature", "type", "EPE"),
    "EN-ADH": ("EN.PEEL_GLASS", "width", "side", "REAR"),
    "AF-COA": ("AF.ANODIC_THICKNESS", "statistic", "colour", "BLACK"),
    "AF-DIM": ("AF.WALL_THICKNESS", "location", "height", "35.0"),
    "CE-GEO": ("CE.THICKNESS", "points", "cut", "HALF"),
    "CE-IVM": ("CE.EFFICIENCY", "chuck", "size", "210.0x210.0"),
    "JB-IPR": ("JB.IP_RATING", "immersion", "design", "SPLIT3"),
    "JB-CUR": ("JB.RATED_CURRENT", "ambient", "connector", "MC4-EVO2"),
}
REVISED_STANDARDS = [
    "GL-OPT",
    "GL-AGE",
    "GL-MEC",
    "EN-OPT",
    "EN-ADH",
    "EN-ELE",
    "AF-COA",
    "AF-TEN",
    "CE-LID",
    "CE-IVM",
    "JB-IPR",
    "JB-DIO",
]

NAME_OVERRIDES = {
    "EN.TRANSMITTANCE": "Optical transmittance",
    "EN.UV_TRANSMITTANCE": "UV transmittance",
}


def ctq_name(c: Ctq) -> str:
    return NAME_OVERRIDES.get(c.ctq_id, c.name)


def ctq_name_mid(c: Ctq) -> str:
    """Name inside a sentence: abbreviations such as ``PV`` keep their capitals."""
    name = ctq_name(c)
    return name if name[:2].isupper() else name[0].lower() + name[1:]


@dataclass(slots=True)
class Clause:
    no: str
    heading: str
    text: str

    def as_dict(self) -> dict[str, str]:
        return {"no": self.no, "heading": self.heading, "text": self.text}


@dataclass(slots=True)
class Revision:
    """One revision of a specification or shared standard."""

    doc_id: str
    kind: str  # "SPECIFICATION" | "STANDARD"
    rev: str
    title: str
    effective_from: date
    valid_to: date | None
    part_no: str | None = None
    clauses: list[Clause] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    requirements: list[dict[str, Any]] = field(default_factory=list)
    # Not written to the library files (answer key only):
    stated: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)
    special: dict[tuple[str, str], tuple[str, str, str, str]] = field(default_factory=dict)
    chained: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)
    acceptance: dict[str, str] = field(default_factory=dict)
    modes: dict[str, str] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.doc_id}@{self.rev}"

    def in_force(self, day: date) -> bool:
        return self.effective_from <= day and (self.valid_to is None or day < self.valid_to)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "key": self.key,
            "doc_id": self.doc_id,
            "kind": self.kind,
            "rev": self.rev,
            "title": self.title,
            "effective_from": self.effective_from.isoformat(),
            "valid_to": self.valid_to.isoformat() if self.valid_to else None,
            "references": self.references,
            "clauses": [c.as_dict() for c in self.clauses],
        }
        if self.part_no:
            out["part_no"] = self.part_no
            out["requirements"] = self.requirements
        return out


@dataclass(slots=True)
class Resolved:
    ctq_id: str
    source: str  # "NONE" or the sources of its facets joined by "+"
    facets: dict[str, dict[str, str]]  # facet -> option, source, doc key, clause
    acceptance: tuple[str, str] | None  # (doc key, clause)
    # Clauses that lead to a deciding clause or whose value it replaces.
    supporting: list[tuple[str, str]] = field(default_factory=list)

    def gold(self) -> list[tuple[str, str]]:
        keys = [(f["doc"], f["clause"]) for f in self.facets.values()]
        if self.acceptance:
            keys.append(self.acceptance)
        return sorted(set(keys))


class _Writer:
    """Numbers clauses ``section.n`` in the order they are added."""

    def __init__(self, rev: Revision) -> None:
        self.rev = rev
        self._section = 0
        self._n = 0
        self._title = ""

    def section(self, title: str) -> None:
        self._section += 1
        self._n = 0
        self._title = title

    def add(self, text: str) -> str:
        self._n += 1
        no = f"{self._section}.{self._n}"
        self.rev.clauses.append(Clause(no, self._title, text))
        return no


def _cap(s: str) -> str:
    return s[0].upper() + s[1:]


def _state(facet: Facet, option_id: str, style: int, pick: int = 0) -> str:
    o = facet.option(option_id)
    w = o.buyer[pick % len(o.buyer)]
    return (
        f"{_cap(facet.label)}: {w}.",
        f"The {facet.label} is specified as follows: {w}.",
        f"Unless the specification says otherwise, the {facet.label} for this test is: {w}.",
    )[style % 3]


_LOTS = (
    ("Three specimens per lot are tested. The lot is accepted when every result meets the limit."),
    (
        "Five specimens per lot are tested. One result outside the limit leads to a second sample of ten; no further failure is allowed."
    ),
    (
        "Eight pieces per lot are tested. The lot is rejected when two or more results are outside the limit."
    ),
    (
        "One specimen per production day is tested. A failed result blocks the output of that day until two retests pass."
    ),
)

_STD_GENERAL = {
    "equipment": (
        "Instruments are calibrated at least once a year against a traceable reference.",
        "The instrument is checked with a reference piece before each series.",
        "Calibration certificates are kept with the test records.",
    ),
    "room": (
        "Specimens rest in the laboratory at 23 °C and 50 % relative humidity before the test starts.",
        "The laboratory climate is recorded together with the results.",
        "Specimens are kept clean and touched with gloves only.",
    ),
    "terms": (
        "A lot is the quantity delivered under one lot number.",
        "A specimen is a piece taken from the lot and prepared for this test.",
        "A result is the value obtained from one specimen.",
    ),
    "report": (
        "The report names the laboratory, the date, the lot number, the instrument and every single result.",
        "Any departure from this standard is written in the report.",
        "Results are rounded only once, after the last calculation step.",
    ),
    "calc": (
        "Outliers are not removed without a written reason.",
        "The result is given with the same number of decimals as the limit.",
        "Results of different instruments are not combined.",
    ),
}

_GENERIC_STANDARDS = {
    "XX-SAM": (
        "Samples are taken at random from at least three packages of the lot.",
        "Where a specification gives no sample size, two pieces per lot are inspected.",
        "A lot that fails is blocked and marked until quality assurance decides.",
        "Samples are kept for twelve months after the decision.",
        "Reduced inspection is allowed after ten accepted lots in a row.",
        "Tightened inspection starts after two rejected lots within five deliveries.",
    ),
    "XX-REC": (
        "The certificate names the lot number, the specification with its revision and the inspector.",
        "Records are kept for at least ten years.",
        "Raw data are supplied within two working days on request.",
        "Lot numbers allow tracing back to the raw material batch.",
        "Corrections in a record stay readable and carry a date.",
        "Electronic records are protected against later changes.",
    ),
    "XX-PKG": (
        "Each package carries the part number, the lot number, the quantity and the packing date.",
        "Packages withstand stacking of two pallets during sea transport.",
        "Desiccant and humidity indicators are used for moisture-sensitive goods.",
        "Wooden packaging is heat-treated for export.",
        "Tilt and shock indicators are placed on two sides of each crate.",
        "Mixed lots on one pallet are separated and marked.",
    ),
    "XX-CHG": (
        "Changes of material, process, equipment or site are announced six months in advance.",
        "The buyer approves a change in writing before the first changed delivery.",
        "Samples and test reports of the changed product are supplied free of charge.",
        "Emergency changes are reported within one working day.",
        "The supplier keeps a list of all changes for each part number.",
        "Deliveries of the old and the new version are not mixed.",
    ),
}


def standard_ids() -> dict[str, str]:
    """Opaque document numbers: the number must not reveal the topic."""
    return {t: f"CS-{2100 + 13 * i}" for i, t in enumerate(TOPIC_TITLES)}


def _std_options(
    seed: int, topic: str, items: list[TestItem], rev: int
) -> dict[tuple[str, str], str]:
    out = {}
    for it in items:
        for f in it.facets:
            out[(it.ctq_id, f.name)] = (
                rng_for(seed, "std-option", topic, it.ctq_id, f.name).choice(f.options).option_id
            )
    if rev == 0 and topic in REVISED_STANDARDS:  # the superseded revision differs in one facet
        rng = rng_for(seed, "std-old", topic)
        key = rng.choice(sorted(k for k in out if k not in CHAINED))
        facet = next(f for f in BY_CTQ[key[0]].facets if f.name == key[1])
        out[key] = rng.choice([o.option_id for o in facet.options if o.option_id != out[key]])
    return out


def build_standards(seed: int, register: Register) -> list[Revision]:
    ids = standard_ids()
    out: list[Revision] = []
    for topic, title in TOPIC_TITLES.items():
        rng = rng_for(seed, "standard", topic)
        first = date(2021, 1, 15) + timedelta(days=rng.randint(0, 700))
        second = date(2025, 2, 1) + timedelta(days=rng.randint(0, 400))
        revised = topic in REVISED_STANDARDS
        for r in range(2 if revised else 1):
            rev = Revision(
                doc_id=ids[topic],
                kind="STANDARD",
                rev="AB"[r],
                title=title,
                effective_from=second if r else first,
                valid_to=second if revised and not r else None,
            )
            current = (not revised) or r == 1
            _write_standard(seed, topic, rev, register, ids, 0 if not current else 1)
            out.append(rev)
    return out


def _write_standard(
    seed: int, topic: str, rev: Revision, register: Register, ids: dict[str, str], stage: int
) -> None:
    rng = rng_for(seed, "standard-text", topic)
    style = rng.randrange(3)
    w = _Writer(rev)
    if topic in _GENERIC_STANDARDS:
        w.section("Scope")
        w.add(
            f"This company standard covers the subject: {rev.title.lower()}. It applies to all purchased materials."
        )
        w.section("Rules")
        for line in _GENERIC_STANDARDS[topic]:
            w.add(line)
        return
    prefix = topic[:2]
    specimen_std = f"{prefix}-SPC"
    if topic == specimen_std:
        w.section("Scope")
        w.add(
            f"This company standard describes how {BY_PREFIX[prefix].noun} specimens are selected and prepared."
        )
        w.section("General")
        for line in _STD_GENERAL["room"]:
            w.add(line)
        w.section("Specimens for particular tests")
        for it in ITEMS:
            for f in it.facets:
                if (it.ctq_id, f.name) in CHAINED and it.ctq_id.startswith(prefix):
                    opt = _std_options(seed, topic, [it], 1)[(it.ctq_id, f.name)]
                    name = ctq_name_mid(register.ctq(it.ctq_id))
                    no = w.add(f"Specimens for the {name} test. " + _state(f, opt, style))
                    rev.stated[(it.ctq_id, f.name)] = (opt, no)
        w.add("Specimens for appearance checks are taken from finished goods as packed.")
        w.add("Specimens for dimensional checks are measured before any other test.")
        w.section("Report")
        for line in _STD_GENERAL["report"]:
            w.add(line)
        return

    items = [i for i in ITEMS if i.topic == topic]
    names = {i.ctq_id: ctq_name_mid(register.ctq(i.ctq_id)) for i in items}
    options = _std_options(seed, topic, items, stage)
    many = len(items) > 1
    w.section("Scope")
    w.add(
        f"This company standard describes the test for {' and '.join(names.values())} of "
        f"{BY_PREFIX[prefix].noun}. It is used by the supplier and by incoming inspection."
    )
    w.section("Terms")
    for line in rng.sample(_STD_GENERAL["terms"], 2):
        w.add(line)
    w.section("Equipment")
    for line in rng.sample(_STD_GENERAL["equipment"], 2):
        w.add(line)
    w.section("Test conditions")
    w.add(rng.choice(_STD_GENERAL["room"]))
    for it in items:
        for k, f in enumerate(it.facets):
            key = (it.ctq_id, f.name)
            lead = f"For {names[it.ctq_id]}: " if many else ""
            if key in CHAINED:
                target = ids[specimen_std]
                no = w.add(f"{lead}Specimens are prepared as laid down in {target}.")
                rev.chained[key] = (target, no)
                if target not in rev.references:
                    rev.references.append(target)
                continue
            no = w.add(lead + _state(f, options[key], style, pick=k))
            rev.stated[key] = (options[key], no)
    w.section("Evaluation")
    for line in rng.sample(_STD_GENERAL["calc"], 2):
        w.add(line)
    w.section("Sampling and acceptance")
    for it in items:
        lot = rng_for(seed, "std-lot", it.ctq_id).choice(_LOTS)
        rev.acceptance[it.ctq_id] = w.add((f"For {names[it.ctq_id]}: " if many else "") + lot)
    w.section("Special cases")
    if topic in SPECIAL_CASES:
        ctq_id, facet_name, attr, value = SPECIAL_CASES[topic]
        facet = next(f for f in BY_CTQ[ctq_id].facets if f.name == facet_name)
        others = [
            o.option_id for o in facet.options if o.option_id != options[(ctq_id, facet_name)]
        ]
        opt = rng_for(seed, "special", topic).choice(others)
        a = BY_PREFIX[prefix].attribute(attr)
        no = w.add(
            f"Parts with this feature are treated differently: {a.label.lower()}, "
            f"{a.value(value).doc}. For them the {facet.label} is: {facet.option(opt).buyer[0]}."
        )
        rev.special[(ctq_id, facet_name)] = (attr, value, opt, no)
    w.add("Development samples may be tested with other settings when the report says so.")
    w.section("Report")
    for line in rng.sample(_STD_GENERAL["report"], 2):
        w.add(line)


# --- specifications ------------------------------------------------------------------------

_USE = (
    "The part is used in glass-glass modules for ground-mounted power plants.",
    "The part is used in modules for roof and ground installation.",
    "The part is used in series production; use in other products needs a new release.",
)
_DRAWING = (
    "The drawing of the part number shows all dimensions; where drawing and text differ, the buyer is asked.",
    "Dimensions without tolerance on the drawing are for information only.",
)
_PLAIN_EXCEPTIONS = (
    "Lots made during trial production are delivered separately and marked as trial goods.",
    "Marks from handling tools outside the visible area are not a reason for rejection.",
    "A shorter delivery quantity is accepted for the last lot of a contract.",
    "Colour differences between lots are accepted when agreed samples exist.",
)
_DELIVERY = (
    "Goods are packed according to {pkg}.",
    "The label shows the part number, the lot number and the quantity.",
    "Goods are stored dry and protected from sunlight until use.",
    "Opened packages are used within the time printed on the label.",
)
_RECORDS = (
    "Each delivery comes with a certificate that lists the results for every item of section 3.",
    "Records follow {rec}.",
    "Changes are announced according to {chg}.",
    "A lot outside the limits is not shipped without written acceptance of a deviation.",
)


def _step(value: str, k: int) -> str:
    d = Decimal(value)
    exp = d.as_tuple().exponent
    assert isinstance(exp, int)
    return str(d + k * Decimal(1).scaleb(exp))


def _part_requirement(c: Ctq, part: Part, variant: str) -> Requirement | None:
    """Register requirement with the values that follow from the attributes of the part."""
    a = part.attributes
    if not c.applies_to(variant):
        return None
    if c.ctq_id == "EN.UV_TRANSMITTANCE" and a["uv"] == "CUT":
        return None
    r = c.requirement_for(variant)
    nominal: dict[str, str] = {}
    allowed: dict[str, str] = {}
    lower: dict[str, str] = {}
    if part.prefix == "GL":
        nominal = {"GL.THICKNESS": a["thickness"], "GL.LENGTH": a["size"].split("x")[0]}
    elif part.prefix == "EN":
        nominal = {"EN.THICKNESS": a["thickness"]}
        allowed = {"EN.TYPE": a["type"]}
    elif part.prefix == "AF":
        nominal = {"AF.PROFILE_HEIGHT": a["height"], "AF.CUT_LENGTH": a["length"]}
        allowed = {"AF.ALLOY_TEMPER": a["temper"]}
    elif part.prefix == "CE":
        width, length = a["size"].split("x")
        nominal = {"CE.LENGTH": length, "CE.WIDTH": width, "CE.THICKNESS": a["thickness"]}
        allowed = {"CE.BUSBARS": a["busbars"]}
        lower = {"CE.EFFICIENCY": a["bin"]}
    else:
        nominal = {"JB.CABLE_LENGTH": a["cable"]}
        allowed = {"JB.CONNECTOR": a["connector"]}
        lower = {"JB.RATED_CURRENT": a["current"]}
    if c.ctq_id in nominal:
        return Requirement(nominal=nominal[c.ctq_id], tol=r.tol)
    if c.ctq_id in allowed:
        return Requirement(allowed=(allowed[c.ctq_id],))
    if c.ctq_id in lower:
        return Requirement(lower=lower[c.ctq_id])
    return r


# Limits that a revision may move by a few units of the last digit.
MOVABLE = [
    "GL.TRANSMITTANCE",
    "GL.IRON",
    "GL.SURFACE_STRESS",
    "EN.TRANSMITTANCE",
    "EN.CROSSLINK",
    "EN.PEEL_GLASS",
    "EN.DYI_UV",
    "EN.DYI_DH",
    "AF.TENSILE",
    "AF.YIELD",
    "CE.BIFACIALITY",
    "JB.DIODE_IFAV",
]


def _moved(c: Ctq, r: Requirement, k: int) -> Requirement:
    if c.ctq_id not in MOVABLE or k == 0:
        return r
    if r.lower:
        return Requirement(lower=_step(r.lower, k), upper=r.upper)
    assert r.upper is not None
    return Requirement(upper=_step(r.upper, k))


def limit_text(c: Ctq, r: Requirement) -> str:
    unit = UNIT_TEXT.get(c.unit, c.unit)
    u = f" {unit}" if unit else ""
    if c.comparator == "MIN":
        return f"at least {r.lower}{u}"
    if c.comparator == "MAX":
        return f"not more than {r.upper}{u}"
    if c.comparator == "RANGE":
        return f"from {r.lower} to {r.upper}{u}"
    if c.comparator == "NOMINAL_TOL":
        return f"{r.nominal} ± {r.tol}{u}"
    if c.comparator == "CATEGORICAL":
        return " or ".join(r.allowed)
    return str(r.text)


def _variant(part: Part) -> str:
    a = part.attributes
    return {
        "GL": "FRONT_AR" if a.get("side") == "FRONT" else "REAR",
        "EN": "POE_FRONT" if a.get("type") == "POE" else "EPE_REAR",
        "AF": "LONG_SIDE" if a.get("side") == "LONG" else "SHORT_SIDE",
        "CE": "G12R_16BB",
        "JB": "SPLIT_3BOX",
    }[part.prefix]


def _dates(seed: int, part: Part) -> list[tuple[date, date | None]]:
    rng = rng_for(seed, "dates", part.part_no)
    a = date(2022, 3, 1) + timedelta(days=rng.randint(0, 500))
    b = date(2024, 3, 1) + timedelta(days=rng.randint(0, 500))
    c = date(2026, 1, 10) + timedelta(days=rng.randint(0, 280))
    if part.lifecycle == "SINGLE":
        return [(b, None)]
    if part.lifecycle == "TWO":
        return [(b, c), (c, None)]
    if part.lifecycle == "THREE":
        return [(a, b), (b, c), (c, None)]
    if part.lifecycle == "FUTURE":  # released, but not in force before the evaluation date
        later = AS_OF + timedelta(days=rng.randint(40, 120))
        return [(b, later), (later, None)]
    return [(a, b), (b, c)]  # OBSOLETE: withdrawn without a successor


def build_specifications(
    seed: int, parts: list[Part], register: Register, standards: list[Revision]
) -> list[Revision]:
    out: list[Revision] = []
    ids = standard_ids()
    by_prefix = {f.prefix: f for f in register.families.values()}
    for n, part in enumerate(parts):
        fam = by_prefix[part.prefix]
        dates = _dates(seed, part)
        plan = _condition_plan(seed, part, fam)
        doc_id = f"PS-{40000 + 37 * n + rng_for(seed, 'docno', part.part_no).randint(0, 30)}"
        history: list[str] = []
        for r, (start, end) in enumerate(dates):
            rev = Revision(
                doc_id=doc_id,
                kind="SPECIFICATION",
                rev="ABC"[r],
                title=part.title,
                effective_from=start,
                valid_to=end,
                part_no=part.part_no,
            )
            _write_spec(seed, rev, part, fam, ids, plan, len(dates) - 1 - r, history)
            part.revisions.append(rev.key)
            out.append(rev)
    return out


def _condition_plan(seed: int, part: Part, fam: Family) -> dict[str, str]:
    """Where the conditions of each test item are written for this part."""
    plan = {}
    shared = {t for t in TOPIC_TITLES if sum(i.topic == t for i in ITEMS) > 1}
    variant = _variant(part)
    for c in fam.ctqs:
        it = BY_CTQ.get(c.ctq_id)
        if it is None or _part_requirement(c, part, variant) is None:
            continue
        x = rng_for(seed, "mode", part.part_no, c.ctq_id).random()
        mode = (
            "STANDARD" if x < 0.55 else "SPEC" if x < 0.75 else "DEVIATION" if x < 0.9 else "NONE"
        )
        # A standard shared by two items would still seem to apply to the second one.
        plan[c.ctq_id] = "STANDARD" if mode == "NONE" and it.topic in shared else mode
    return plan


def _local_option(seed: int, part: Part, it: TestItem, f: Facet, age: int) -> str:
    """Option written in the specification; one facet of an older revision differs."""
    rng = rng_for(seed, "local", part.part_no, it.ctq_id, f.name)
    now = rng.choice(f.options).option_id
    if age and it.facets[0].name == f.name:
        return rng.choice([o.option_id for o in f.options if o.option_id != now])
    return now


def _deviating_facet(seed: int, part: Part, it: TestItem) -> Facet:
    return rng_for(seed, "deviation", part.part_no, it.ctq_id).choice(it.facets)


def _write_spec(
    seed: int,
    rev: Revision,
    part: Part,
    fam: Family,
    ids: dict[str, str],
    plan: dict[str, str],
    age: int,
    history: list[str],
) -> None:
    rng = rng_for(seed, "spec-text", part.part_no)
    style = rng.randrange(3)
    pf = BY_PREFIX[part.prefix]
    variant = _variant(part)
    rev.modes = dict(plan)
    topics = [BY_CTQ[c].topic for c, m in plan.items() if m in ("STANDARD", "DEVIATION")]
    general = ["XX-SAM", "XX-REC", "XX-PKG", "XX-CHG"]
    rev.references = [ids[t] for t in dict.fromkeys(topics + general)]
    w = _Writer(rev)
    w.section("Scope")
    w.add(f"This specification covers part number {part.part_no}: {part.title}.")
    listed = "; ".join(f"{ids[t]} {TOPIC_TITLES[t]}" for t in dict.fromkeys(topics + general))
    w.add(f"The following company standards apply in the revision in force: {listed}.")
    w.add("Where this specification differs from a company standard, this specification applies.")
    w.section("Description")
    w.add(
        "Characteristics of the part. "
        + "; ".join(
            f"{pf.attribute(k).label}: {pf.attribute(k).value(v).doc}"
            for k, v in part.attributes.items()
        )
        + "."
    )
    w.add(rng.choice(_USE))
    w.add(rng.choice(_DRAWING))

    # Section numbers are fixed, so requirement clauses can point ahead.
    local = [c for c, m in plan.items() if m == "SPEC"]
    deviating = [c for c, m in plan.items() if m == "DEVIATION"]
    w.section("Requirements")
    moves = []
    for c in fam.ctqs:
        base = _part_requirement(c, part, variant)
        if base is None:
            continue
        shift = rng_for(seed, "limit", part.part_no, c.ctq_id).randint(-2, 2)
        old_shift = rng_for(seed, "limit-old", part.part_no, c.ctq_id, str(age)).choice((-1, 1))
        first_movable = next(x.ctq_id for x in fam.ctqs if x.ctq_id in MOVABLE)
        r = _moved(
            c, base, shift + (old_shift * (2 + age) if age and c.ctq_id == first_movable else 0)
        )
        text = limit_text(c, r)
        if c.ctq_id == first_movable:
            moves.append(f"{ctq_name_mid(c)} {text}")
        sentence = (
            f"{ctq_name(c)}: {text}.",
            f"The value for {ctq_name_mid(c)} is {text}.",
            f"Requirement for {ctq_name_mid(c)}: {text}.",
        )[style]
        mode = plan.get(c.ctq_id)
        if mode in ("STANDARD", "DEVIATION"):
            sentence += f" Test according to {ids[BY_CTQ[c.ctq_id].topic]}."
            if mode == "DEVIATION" and rng_for(seed, "hint", part.part_no, c.ctq_id).random() < 0.5:
                sentence += f" Observe clause 6.{deviating.index(c.ctq_id) + 1}."
        elif mode == "SPEC":
            sentence += f" The test conditions are in clause 4.{local.index(c.ctq_id) + 1}."
        no = w.add(sentence)
        rev.requirements.append(
            {
                "ctq_id": c.ctq_id,
                "item": ctq_name(c),
                "clause": no,
                "comparator": c.comparator,
                "criticality": c.criticality,
                "unit": c.unit,
                "limit": r.as_dict(),
                "limit_text": text,
            }
        )
    names = {c.ctq_id: ctq_name_mid(c) for c in fam.ctqs}
    w.section("Test conditions of this specification")
    for ctq_id in local:
        it = BY_CTQ[ctq_id]
        opts = {f.name: _local_option(seed, part, it, f, age) for f in it.facets}
        body = "; ".join(f"{f.label}: {f.option(opts[f.name]).buyer[0]}" for f in it.facets)
        no = w.add(f"{_cap(names[ctq_id])} is tested as follows. {_cap(body)}.")
        for f in it.facets:
            rev.stated[(ctq_id, f.name)] = (opts[f.name], no)
    w.add("Tests that are not described here follow the practice agreed with the supplier.")
    w.section("Sampling and acceptance")
    w.add(
        f"Samples are taken according to {ids['XX-SAM']} unless a clause below or a test standard says otherwise."
    )
    for ctq_id in plan:
        rs = rng_for(seed, "spec-lot", part.part_no, ctq_id)
        if ctq_id in local or (plan[ctq_id] != "NONE" and rs.random() < 0.15):
            rev.acceptance[ctq_id] = w.add(f"For {names[ctq_id]}: {rs.choice(_LOTS)}")
    w.section("Deviations and exceptions")
    for ctq_id in deviating:
        it = BY_CTQ[ctq_id]
        f = _deviating_facet(seed, part, it)
        used = _standard_value(seed, ctq_id, f, part)
        choices = [o for o in f.options if o.option_id != used]
        now = rng_for(seed, "deviation-option", part.part_no, ctq_id).choice(choices)
        no = w.add(
            f"Differing from {ids[it.topic]}, the {f.label} for {names[ctq_id]} is: {now.buyer[0]}."
        )
        rev.stated[(ctq_id, f.name)] = (now.option_id, no)
    for line in rng.sample(_PLAIN_EXCEPTIONS, 2):
        w.add(line)
    refs = {"pkg": ids["XX-PKG"], "rec": ids["XX-REC"], "chg": ids["XX-CHG"]}
    w.section("Delivery")
    for line in _DELIVERY:
        w.add(line.format(**refs))
    w.section("Records and changes")
    for line in _RECORDS:
        w.add(line.format(**refs))
    w.section("Revision history")
    w.add(f"Revision {rev.rev}, {rev.effective_from.isoformat()}: {'; '.join(moves)}.")
    for line in history:
        w.add(line)
    history.insert(0, f"Earlier revision {rev.rev}: {'; '.join(moves)}. No longer valid.")


def _standard_value(seed: int, ctq_id: str, f: Facet, part: Part) -> str:
    """Option the standard in force gives for this part, before the specification deviates."""
    it = BY_CTQ[ctq_id]
    if (ctq_id, f.name) in CHAINED:
        return _std_options(seed, f"{ctq_id[:2]}-SPC", [it], 1)[(ctq_id, f.name)]
    base = _std_options(seed, it.topic, [i for i in ITEMS if i.topic == it.topic], 1)[
        (ctq_id, f.name)
    ]
    case = SPECIAL_CASES.get(it.topic)
    if case and case[:2] == (ctq_id, f.name) and part.attributes.get(case[2]) == case[3]:
        others = [o.option_id for o in f.options if o.option_id != base]
        return rng_for(seed, "special", it.topic).choice(others)
    return base


# --- answer key ----------------------------------------------------------------------------


class Library:
    def __init__(self, parts: list[Part], standards: list[Revision], specs: list[Revision]) -> None:
        self.parts = {p.part_no: p for p in parts}
        self.standards = standards
        self.specs = specs
        self.revisions = {r.key: r for r in (*standards, *specs)}

    def standard(self, doc_id: str, day: date = AS_OF) -> Revision:
        found = [r for r in self.standards if r.doc_id == doc_id and r.in_force(day)]
        if len(found) != 1:
            raise ValueError(f"{doc_id}: {len(found)} revisions in force on {day}")
        return found[0]

    def spec_for(self, part_no: str, day: date = AS_OF) -> Revision | None:
        found = [r for r in self.specs if r.part_no == part_no and r.in_force(day)]
        if len(found) > 1:
            raise ValueError(f"{part_no}: more than one revision in force on {day}")
        return found[0] if found else None

    def resolve(self, spec: Revision, ctq_id: str, day: date = AS_OF) -> Resolved:
        """Follow the order of precedence and record which clause decides each facet."""
        mode = spec.modes[ctq_id]
        it = BY_CTQ[ctq_id]
        if mode == "NONE":
            return Resolved(ctq_id, "NONE", {}, None)
        part = self.parts[str(spec.part_no)]
        facets: dict[str, dict[str, str]] = {}
        requirement = next(q["clause"] for q in spec.requirements if q["ctq_id"] == ctq_id)
        support = {(spec.key, str(requirement))}
        std = None
        if mode != "SPEC":
            topic_id = standard_ids()[it.topic]
            if topic_id not in spec.references:
                raise ValueError(f"{spec.key}: {ctq_id} needs {topic_id}")
            std = self.standard(topic_id, day)
        for f in it.facets:
            key = (ctq_id, f.name)
            if key in spec.stated:
                opt, no = spec.stated[key]
                src = "SPEC" if mode == "SPEC" else "SPEC_DEVIATION"
                doc = spec.key
                if std is not None:
                    support |= self._standard_clauses(std, key, part, day)
            else:
                assert std is not None
                doc, src = std.key, "STANDARD"
                case = std.special.get(key)
                if case and part.attributes.get(case[0]) == case[1]:
                    opt, no, src = case[2], case[3], "STANDARD_EXCEPTION"
                    support |= self._standard_clauses(std, key, part, day)
                elif key in std.chained:
                    support |= self._standard_clauses(std, key, part, day)
                    target = self.standard(std.chained[key][0], day)
                    opt, no = target.stated[key]
                    doc, src = target.key, "CHAIN"
                else:
                    opt, no = std.stated[key]
            facets[f.name] = {"option": opt, "source": src, "doc": doc, "clause": no}
        if ctq_id in spec.acceptance:
            acceptance = (spec.key, spec.acceptance[ctq_id])
            if std is not None:
                support.add((std.key, std.acceptance[ctq_id]))
        else:
            assert std is not None
            acceptance = (std.key, std.acceptance[ctq_id])
        sources = "+".join(sorted({f["source"] for f in facets.values()}))
        res = Resolved(ctq_id, sources, facets, acceptance)
        res.supporting = sorted(support - set(res.gold()))
        return res

    def _standard_clauses(
        self, std: Revision, key: tuple[str, str], part: Part, day: date
    ) -> set[tuple[str, str]]:
        """Every clause of the standards that speaks about this condition for this part."""
        out: set[tuple[str, str]] = set()
        if key in std.stated:
            out.add((std.key, std.stated[key][1]))
        if key in std.chained:
            target = self.standard(std.chained[key][0], day)
            out |= {(std.key, std.chained[key][1]), (target.key, target.stated[key][1])}
        case = std.special.get(key)
        if case and part.attributes.get(case[0]) == case[1]:
            out.add((std.key, case[3]))
        return out


def build_library(seed: int, register: Register, parts: list[Part]) -> Library:
    if {p.prefix for p in parts} != set(PREFIXES):
        raise ValueError("every material family needs parts")
    standards = build_standards(seed, register)
    specs = build_specifications(seed, parts, register, standards)
    return Library(parts, standards, specs)
