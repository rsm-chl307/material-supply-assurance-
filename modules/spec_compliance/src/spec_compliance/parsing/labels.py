"""Parameter label → canonical parameter id (brief §2 "Labels").

The table is built from the ``catalogue.py`` labels plus the explicit variants below, and
``<family word> <label>`` forms (e.g. ``Glass thickness``). Matching ignores case, whitespace,
punctuation such as ``-`` / ``.`` / ``:``, and a trailing unit suffix (``Thickness (mm)``,
``Thickness [µm]``, ``Thickness, mm``); the suffix must parse as a unit with ``units.parse_unit``.

Resolution is exact on the normalised key. A label that is not in the table is **unmapped**
and a label that names two parameters of the document's family is **ambiguous**: both are
reported by the caller, never guessed (no fuzzy matching).

The variants are ASSUMPTIONS (common English COA / datasheet wording), not taken from any
supplier document.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from domain_contracts.master import MaterialFamily as F
from spec_compliance.catalogue import PARAMETERS
from spec_compliance.units import UnitError, parse_unit

VARIANTS: Mapping[str, tuple[str, ...]] = {
    "glass.thickness": ("Glass thickness", "Nominal thickness"),
    "glass.transmittance": (
        "Light transmittance (380-1100 nm)",
        "Transmittance",
        "Solar transmission",
        "Light transmittance",
        "Transmission",
    ),
    "glass.iron_content": ("Iron content", "Fe2O3 content", "Fe2O3", "Iron (Fe2O3)"),
    "glass.surface_compressive_stress": (
        "Compressive stress (surface)",
        "Surface compression",
        "Surface stress",
        "Compressive stress",
        "Surface compressive strength",
    ),
    "glass.length": (
        "Length (L)",
        "Glass length",
    ),
    "glass.width": ("Glass width",),
    "encapsulant.thickness": ("Average thickness", "Film thickness", "Encapsulant thickness"),
    "encapsulant.density": (
        "Specific density",
        "Film density",
    ),
    "encapsulant.transmittance": (
        "Transmittance (380-1100 nm)",
        "Transmittance",
        "Light transmission",
        "Transmission",
    ),
    "encapsulant.gel_content": (
        "Gel content",
        "Crosslinking degree",
        "Cross-linking degree",
        "Degree of crosslinking",
        "Degree of cross-linking",
        "Crosslinking",
    ),
    "encapsulant.volume_resistivity": (
        "Resistivity (volume)",
        "Volume resistance",
        "Resistivity",
        "Volume resistivity (VR)",
    ),
    "encapsulant.type": ("Film type", "Material type", "Type", "Encapsulant material"),
    "frame.alloy_temper": (
        "Alloy/temper",
        "Alloy & temper",
        "Alloy temper",
        "Alloy",
        "Alloy grade",
        "Temper",
    ),
    "frame.wall_thickness": (
        "Min. wall thickness",
        "Frame wall thickness",
        "Profile wall thickness",
    ),
    "frame.length": ("Length", "Frame length", "Cut length"),
    "frame.anodizing_thickness": (
        "Oxide layer thickness",
        "Anodising thickness",
        "Anodic film thickness",
        "Anodized film thickness",
        "Anodised film thickness",
        "Anodic oxide thickness",
        "Oxide film thickness",
        "Anodizing film thickness",
        "Anodizing layer thickness",
    ),
    "frame.tensile_strength": ("Ultimate tensile strength", "UTS", "Rm"),
    "frame.yield_strength": (
        "Proof strength Rp0.2",
        "Yield strength (0.2%)",
        "0.2% proof strength",
        "Proof strength",
        "Rp0.2",
    ),
    "cell.efficiency": ("Efficiency", "Conversion efficiency", "Eta"),
    "cell.efficiency_bin": ("Bin", "Efficiency class", "Efficiency grade", "Power bin"),
    "cell.side_length": (
        "Wafer size",
        "Cell side length",
        "Edge length",
        "Cell size",
        "Wafer side length",
    ),
    "cell.thickness": ("Cell thickness", "Thickness"),
    "cell.voc": ("Open circuit voltage (Voc)", "Open circuit voltage", "Voc", "Uoc"),
    "cell.bifaciality": (
        "Bifaciality ratio",
        "Bifacial factor",
        "Bifaciality factor",
        "Bifacial ratio",
    ),
    "jbox.ip_rating": (
        "IP rating",
        "Protection rating",
        "Ingress protection",
        "Ingress protection rating",
        "Protection class",
        "Degree of protection",
        "IP code",
    ),
    "jbox.rated_current": (
        "Max. rated current",
        "Current rating",
        "Max current",
        "Maximum current",
        "Rated current Ir",
    ),
    "jbox.rated_voltage": (
        "Rated voltage",
        "System voltage",
        "Max system voltage",
        "Maximum system voltage",
    ),
    "jbox.contact_resistance": (
        "Contact resistance (max)",
        "Connector contact resistance",
    ),
    "jbox.operating_temp_max": (
        "Max. ambient temperature",
        "Maximum operating temperature",
        "Operating temperature (max)",
        "Max operating temp",
        "Upper operating temperature",
        "Operating temperature",
    ),
}

FAMILY_WORDS: Mapping[F, tuple[str, ...]] = {
    F.SOLAR_GLASS: ("Glass", "Solar glass"),
    F.ENCAPSULANT_FILM: ("Film", "Encapsulant"),
    F.ALUMINUM_FRAME: ("Frame", "Profile"),
    F.TOPCON_CELL: ("Cell",),
    F.JUNCTION_BOX: ("Junction box", "J-box", "JBox"),
}

# A parenthesised qualifier that is not a unit even when it parses as one ("min" = minutes).
_QUALIFIERS = frozenset({"min", "min.", "max", "max.", "minimum", "maximum", "typ", "typ."})
_UNIT_SUFFIX = (
    re.compile(r"^(?P<base>.*?\S)\s*\((?P<unit>[^()]+)\)\s*:?\s*$"),
    re.compile(r"^(?P<base>.*?\S)\s*\[(?P<unit>[^\[\]]+)\]\s*:?\s*$"),
    re.compile(r"^(?P<base>.*?\S)\s*,\s*(?P<unit>\S+)\s*:?\s*$"),
    re.compile(r"^(?P<base>.*?\S)\s+in\s+(?P<unit>\S+)\s*:?\s*$"),
)


def split_unit_suffix(label: str) -> tuple[str, str | None]:
    """``"Thickness (mm)"`` → ``("Thickness", "mm")``; a non-unit suffix is kept."""
    text = label.strip()  # the unit is returned as written (NFKC would turn µ into μ)
    for pattern in _UNIT_SUFFIX:
        m = pattern.match(text)
        if m is None:
            continue
        unit = m["unit"].strip()
        if unit.lower() in _QUALIFIERS:
            continue
        try:
            parse_unit(unit)
        except UnitError:
            continue
        return m["base"].strip(), unit
    return text, None


def normalise_label(label: str) -> str:
    """The matching key: unit suffix removed, case / punctuation / whitespace folded."""
    base, _ = split_unit_suffix(label)
    t = unicodedata.normalize("NFKC", base).lower().replace("&", " and ")
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)  # keep decimal points ("rp0.2")
    t = re.sub(r"[-_/:;()\[\],]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


@dataclass(frozen=True, slots=True)
class Resolution:
    parameter: str | None  # set only when exactly one candidate
    candidates: tuple[str, ...]  # canonical ids the label can mean in scope (sorted)
    label_unit: str | None  # unit written in the label, e.g. "mm" for "Thickness (mm)"

    @property
    def unmapped(self) -> bool:
        return not self.candidates

    @property
    def ambiguous(self) -> bool:
        return len(self.candidates) > 1


class SynonymTable:
    """Normalised label → parameter ids, restricted per family at lookup time."""

    def __init__(self, entries: Iterable[tuple[str, str]]) -> None:
        family_of = {p.parameter: p.family for p in PARAMETERS}
        self._keys: dict[str, set[str]] = {}
        for label, parameter in entries:
            if parameter not in family_of:
                raise ValueError(f"unknown parameter id {parameter!r}")
            key = normalise_label(label)
            if not key:
                raise ValueError(f"label {label!r} normalises to nothing")
            self._keys.setdefault(key, set()).add(parameter)
        self._family_of = family_of

    @classmethod
    def default(cls) -> SynonymTable:
        return cls(default_entries())

    def resolve(self, label: str, family: F | None) -> Resolution:
        """Candidates within ``family`` (all families when it is not known)."""
        _, unit = split_unit_suffix(label)
        hits = self._keys.get(normalise_label(label), set())
        if family is not None:
            hits = {p for p in hits if self._family_of[p] is family}
        cands = tuple(sorted(hits))
        return Resolution(cands[0] if len(cands) == 1 else None, cands, unit)

    def families(self, label: str) -> frozenset[F]:
        return frozenset(self._family_of[p] for p in self._keys.get(normalise_label(label), ()))

    def keys(self) -> Mapping[str, frozenset[str]]:
        return {k: frozenset(v) for k, v in self._keys.items()}


def default_entries() -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for p in PARAMETERS:
        labels = (p.label, *VARIANTS.get(p.parameter, ()))
        for label in labels:
            entries.append((label, p.parameter))
            for word in FAMILY_WORDS[p.family]:
                if not normalise_label(label).startswith(normalise_label(word)):
                    entries.append((f"{word} {label}", p.parameter))
    return entries
