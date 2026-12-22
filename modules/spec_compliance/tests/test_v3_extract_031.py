"""Extractor 0.3.1 and 0.3.2: a value written before its name, items on separate lines, and their traps.

The traps matter more than the forms: whenever it is unclear which value belongs to which
name, or whether it is promised at all, nothing may be read (a person decides)."""

from __future__ import annotations

import re

import pytest
from test_v3_extract_030 import run, text

from spec_compliance.v3.extract import _word_at

HEIGHT, ANGLE, TENSILE, YIELD = "AF.PROFILE_HEIGHT", "AF.CUT_ANGLE", "AF.TENSILE", "AF.YIELD"


def read(*lines: str) -> dict[str, str]:
    got = run(text(*lines), "AFP-1")
    return {k: v for k, v in got.items() if not v.startswith("NOT_STATED")}


@pytest.mark.parametrize(
    ("lines", "want"),
    [
        (
            ["We guarantee 30.0 mm ±0.2 mm for Profile height, while Cut angle is 45.0 ± 0.3°."],
            {HEIGHT: "STATED 30", ANGLE: "STATED 45"},
        ),
        (
            ["We guarantee 30.0 (+0.2/-0.2) mm for Profile height; Cut angle is held at 45 ± 1°."],
            {HEIGHT: "STATED 30", ANGLE: "STATED 45"},
        ),
        (
            ["We guarantee min. 200 MPa (method: ISO 6892) for Tensile strength."],
            {TENSILE: "STATED 200"},
        ),
        (
            ["A value of min. 200 MPa is guaranteed for Tensile strength."],
            {TENSILE: "STATED 200"},
        ),
        (
            [
                "The Cut angle of every delivery is 45 ± 1°; Tensile strength is held at ≥",
                "200 MPa.",
            ],
            {ANGLE: "STATED 45", TENSILE: "STATED 200"},
        ),
        (["We guarantee 6063-T5 for Alloy."], {"AF.ALLOY_TEMPER": "STATED 6063-T5"}),
        (
            ["(1) Tensile strength", "Requirement: min. 200 MPa", "Condition: method: ISO 6892"],
            {TENSILE: "STATED 200"},
        ),
        (
            [
                "(1) Tensile strength Requirement: min. 200 MPa (2) Cut angle",
                "Requirement: 45 ± 1°",
            ],
            {TENSILE: "STATED 200", ANGLE: "STATED 45"},
        ),
    ],
)
def test_new_forms_are_read(lines: list[str], want: dict[str, str]) -> None:
    assert read(*lines) == want


def test_a_name_never_takes_the_value_of_the_next_one() -> None:
    # 0.3.0 could give the height the value 45.
    got = read("The drawing governs Profile height, while Cut angle is 45.0 ± 0.3°.")
    assert got == {ANGLE: "STATED 45"}


@pytest.mark.parametrize(
    "sentence",
    [
        "We guarantee 30.0 mm ±0.2 mm for Profile height 35.0 mm ±0.2 mm.",
        "For Tensile strength and Yield strength we guarantee min. 200 MPa and min. 170 MPa.",
        "We guarantee min. 200 MPa and min. 170 MPa for Tensile strength and Yield strength.",
    ],
)
def test_unclear_owner_is_left_to_a_person(sentence: str) -> None:
    assert read(sentence) == {}


@pytest.mark.parametrize(
    "sentence",
    [
        "We do not guarantee min. 200 MPa for Tensile strength.",
        "We cannot guarantee min. 200 MPa for Tensile strength.",
        "We no longer guarantee min. 200 MPa for Tensile strength.",
        "The Tensile strength of every delivery is not guaranteed to be min. 200 MPa.",
        "Other makers guarantee min. 200 MPa for Tensile strength.",
        "On request we guarantee min. 200 MPa for Tensile strength.",
        "Until 2024 we guarantee min. 200 MPa for Tensile strength.",
        "We offer 200 MPa for Tensile strength.",
    ],
)
def test_what_is_not_promised_is_not_read(sentence: str) -> None:
    assert read(sentence) == {}


@pytest.mark.parametrize(
    "lines",
    [
        ["(1) Tensile strength", "Condition: 180 MPa"],
        ["(1) Tensile strength", "(2) Mystery index", "Requirement: min. 200 MPa"],
        ["(1) Tensile strength of the corner key", "Requirement: min. 200 MPa"],
        ["(1) Tensile strength", "Typical value: 210 MPa", "Requirement: see drawing"],
    ],
)
def test_stacked_item_needs_its_own_requirement_line(lines: list[str]) -> None:
    assert not read(*lines).get(TENSILE, "").startswith("STATED")


def test_two_different_requirements_for_one_item_conflict() -> None:
    got = read("(1) Tensile strength", "Requirement: min. 200 MPa", "Requirement: min. 150 MPa")
    assert got[TENSILE].startswith("CONFLICT")


@pytest.mark.parametrize("text_", ["a b c", "ab a b", "xa b", "a bx a b", "", "b a", "a b"])
def test_fast_word_search_equals_the_regular_expression(text_: str) -> None:
    m = re.search(r"(?:^|\s)a b(?=$|\s)", text_)
    want = -1 if m is None else m.end() - 3
    assert _word_at(text_, "a b") == want


@pytest.mark.parametrize(
    "line",
    [
        "min. 200 MPa – Tensile strength min. 170 MPa – Yield strength",
        "200 MPa min. - Tensile strength, 170 MPa min. - Yield strength",
        "min. 200 MPa: Tensile strength min. 170 MPa: Yield strength",
        "min. 200 MPa Tensile strength min. 170 MPa Yield strength",
        "min. 200 MPa (Tensile strength), min. 170 MPa (Yield strength)",
        "min. 200 MPa = Tensile strength, min. 170 MPa = Yield strength",
        "min. 200 MPa / Tensile strength / min. 170 MPa / Yield strength",
        "min. 200 MPa → Tensile strength min. 170 MPa → Yield strength",
        "min. 200 MPa of Tensile strength, min. 170 MPa of Yield strength",
    ],
)
def test_value_first_lists_never_shift_by_one(line: str) -> None:
    # 0.3.2: the holdout showed the tensile strength taking 170, the value of the next item.
    got = read(line)
    assert got.get(TENSILE, "STATED 200") == "STATED 200"
    assert got.get(YIELD, "STATED 170") == "STATED 170"


def test_value_first_bullets_are_read_one_by_one() -> None:
    line = "• min. 200 MPa – Tensile strength (standard: EN 755-2) • min. 170 MPa – Yield strength"
    assert read(line) == {TENSILE: "STATED 200", YIELD: "STATED 170"}
    typical = read("• 200 MPa typ. – Tensile strength")
    assert typical == {TENSILE: "STATED 200 (no limit form)"}  # never enough for a PASS


def test_name_first_lists_still_work() -> None:
    for line in (
        "Tensile strength: min. 200 MPa Yield strength: min. 170 MPa",
        "Tensile strength – min. 200 MPa – Yield strength – min. 170 MPa",
        "4.2 Tensile strength: min. 200 MPa. 4.3 Yield strength: min. 170 MPa.",
    ):
        assert read(line) == {TENSILE: "STATED 200", YIELD: "STATED 170"}
