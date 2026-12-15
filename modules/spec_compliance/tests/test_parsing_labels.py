"""Label synonym table and header-line splitting (P3-WP2). SYNTHETIC inputs only."""

from __future__ import annotations

import pytest

from domain_contracts.master import MaterialFamily as F
from spec_compliance.catalogue import PARAMETERS
from spec_compliance.parsing import SynonymTable, normalise_label
from spec_compliance.parsing.labels import default_entries, split_unit_suffix
from spec_compliance.parsing.layout import column_role, split_header_line
from spec_compliance.parsing.model import Role

TABLE = SynonymTable.default()


def test_every_catalogue_parameter_has_its_label_and_at_least_three_variants() -> None:
    by_param: dict[str, set[str]] = {}
    for label, parameter in default_entries():
        by_param.setdefault(parameter, set()).add(normalise_label(label))
    assert set(by_param) == {p.parameter for p in PARAMETERS}
    for p in PARAMETERS:
        assert TABLE.resolve(p.label, p.family).parameter == p.parameter
        assert len(by_param[p.parameter]) >= 3, p.parameter


def test_no_label_names_two_parameters_of_one_family() -> None:
    family_of = {p.parameter: p.family for p in PARAMETERS}
    for key, params in TABLE.keys().items():
        families = [family_of[p] for p in params]
        assert len(families) == len(set(families)), (key, sorted(params))


@pytest.mark.parametrize(
    ("label", "family", "parameter", "unit"),
    [
        ("Thickness", F.SOLAR_GLASS, "glass.thickness", None),
        ("Thickness (mm)", F.SOLAR_GLASS, "glass.thickness", "mm"),
        ("  THICKNESS  [mm] ", F.SOLAR_GLASS, "glass.thickness", "mm"),
        ("Glass thickness, mm", F.SOLAR_GLASS, "glass.thickness", "mm"),
        ("Thickness (mm)", F.ENCAPSULANT_FILM, "encapsulant.thickness", "mm"),
        ("Thickness (µm)", F.TOPCON_CELL, "cell.thickness", "µm"),
        ("Iron content (Fe2O3)", F.SOLAR_GLASS, "glass.iron_content", None),
        ("Iron content (Fe2O3) (ppm)", F.SOLAR_GLASS, "glass.iron_content", "ppm"),
        ("Volume resistivity (Ω·cm)", F.ENCAPSULANT_FILM, "encapsulant.volume_resistivity", "Ω·cm"),
        ("Open-circuit voltage (mV)", F.TOPCON_CELL, "cell.voc", "mV"),
        ("open circuit voltage", F.TOPCON_CELL, "cell.voc", None),
        ("Alloy & Temper", F.ALUMINUM_FRAME, "frame.alloy_temper", None),
        ("Alloy/temper:", F.ALUMINUM_FRAME, "frame.alloy_temper", None),
        ("Contact resistance (mΩ)", F.JUNCTION_BOX, "jbox.contact_resistance", "mΩ"),
        ("Max. operating temperature (°C)", F.JUNCTION_BOX, "jbox.operating_temp_max", "°C"),
        ("Operating temperature (max)", F.JUNCTION_BOX, "jbox.operating_temp_max", None),
        ("0.2% proof strength (MPa)", F.ALUMINUM_FRAME, "frame.yield_strength", "MPa"),
        ("Efficiency bin", F.TOPCON_CELL, "cell.efficiency_bin", None),
        ("Efficiency (%)", F.TOPCON_CELL, "cell.efficiency", "%"),
    ],
)
def test_resolves_variants(label: str, family: F, parameter: str, unit: str | None) -> None:
    r = TABLE.resolve(label, family)
    assert (r.parameter, r.label_unit) == (parameter, unit)
    assert not r.unmapped and not r.ambiguous


@pytest.mark.parametrize(
    ("label", "family"),
    [
        ("Colour", F.SOLAR_GLASS),
        ("Thicknes", F.SOLAR_GLASS),  # a typo is not fuzzy-matched
        ("Wall thickness", F.SOLAR_GLASS),  # a frame label in a glass document
        ("Thickness (mils)", F.TOPCON_CELL),  # not a known unit: suffix kept, label unmapped
        ("Gel content (crosslinking) ratio", F.ENCAPSULANT_FILM),
    ],
)
def test_unmapped_labels_are_not_guessed(label: str, family: F) -> None:
    r = TABLE.resolve(label, family)
    assert r.unmapped and r.parameter is None


def test_qualifier_in_parentheses_is_not_taken_as_a_unit() -> None:
    assert split_unit_suffix("Wall thickness (min)") == ("Wall thickness (min)", None)
    assert split_unit_suffix("Thickness (mm)") == ("Thickness", "mm")
    assert split_unit_suffix("Duration (h)") == ("Duration", "h")


def test_without_family_a_shared_label_is_ambiguous() -> None:
    r = TABLE.resolve("Thickness", None)
    assert r.ambiguous and r.parameter is None
    assert r.candidates == ("cell.thickness", "encapsulant.thickness", "glass.thickness")
    assert TABLE.resolve("Iron content", None).parameter == "glass.iron_content"


def test_label_matching_two_parameters_of_the_family_is_ambiguous() -> None:
    table = SynonymTable([*default_entries(), ("Thickness", "glass.width")])
    r = table.resolve("Thickness (mm)", F.SOLAR_GLASS)
    assert r.ambiguous and r.candidates == ("glass.thickness", "glass.width")


def test_synonym_table_rejects_unknown_parameter_ids() -> None:
    with pytest.raises(ValueError, match="unknown parameter"):
        SynonymTable([("Colour", "glass.colour")])


@pytest.mark.parametrize(
    ("header", "role"),
    [
        ("Test Item", Role.PARAMETER),
        ("ITEM", Role.PARAMETER),
        ("Measured  Value", Role.RESULT),
        ("Standard", Role.REQUIREMENT),
        ("Limit", Role.REQUIREMENT),
        ("Units:", Role.UNIT),
        ("Conclusion", Role.JUDGEMENT),
        ("Section", Role.CLAUSE),
        ("Remarks", None),
    ],
)
def test_column_synonyms(header: str, role: Role | None) -> None:
    assert column_role(header) is role


def test_header_line_splitting() -> None:
    assert split_header_line("Document No.: COA-1") == [("Document No.", "COA-1")]
    assert split_header_line("Document No. COA-1") == [("Document No.", "COA-1")]
    assert split_header_line("Lot No.: L-1   Issue Date: 2026-11-22") == [
        ("Lot No.", "L-1"),
        ("Issue Date", "2026-11-22"),
    ]
    assert split_header_line("Material Family: SOLAR_GLASS") == [("Material Family", "SOLAR_GLASS")]
    # a key word inside a value without ":" does not split the line
    assert split_header_line("Document Type: Specification") == [("Document Type", "Specification")]
    assert split_header_line("Remarks: none") == []
    assert split_header_line("Materials list") == []
