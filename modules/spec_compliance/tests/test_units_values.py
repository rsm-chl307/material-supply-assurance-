from __future__ import annotations

import itertools
from decimal import Decimal

import pytest

from domain_contracts.spec import MeasureUnit as U
from spec_compliance.catalogue import BY_ID, PARAMETERS, for_family
from spec_compliance.units import (
    UNITS,
    Dimension,
    UnitError,
    convert,
    convert_delta,
    dimension,
    parse_unit,
)
from spec_compliance.values import Shape, ValueParseError, normalise_text, parse_value

D = Decimal


class TestUnits:
    def test_every_unit_defined(self) -> None:
        assert set(UNITS) == set(U)

    @pytest.mark.parametrize(
        ("text", "unit"),
        [
            ("mm", U.MILLIMETER),
            (" MM ", U.MILLIMETER),
            ("µm", U.MICROMETER),
            ("μm", U.MICROMETER),
            ("um", U.MICROMETER),
            ("%", U.PERCENT),
            ("ppm", U.PPM),
            ("MPa", U.MEGAPASCAL),
            ("N/mm²", U.MEGAPASCAL),
            ("N/mm^2", U.MEGAPASCAL),
            ("GPa", U.GIGAPASCAL),
            ("g/cm³", U.GRAM_PER_CM3),
            ("kg/m3", U.KILOGRAM_PER_M3),
            ("mΩ", U.MILLIOHM),
            ("MΩ", U.MEGAOHM),
            ("kΩ", U.KILOOHM),
            ("Ω", U.OHM),
            ("Ω·cm", U.OHM_CM),
            ("ohm.cm", U.OHM_CM),
            ("Ohm cm", U.OHM_CM),
            ("°C", U.DEGREE_CELSIUS),
            ("℃", U.DEGREE_CELSIUS),
            ("K", U.KELVIN),
            ("h", U.HOUR),
            ("hrs", U.HOUR),
            ("min", U.MINUTE),
            ("mV", U.MILLIVOLT),
            ("mA", U.MILLIAMPERE),
            ("V", U.VOLT),
            ("A", U.AMPERE),
            ("mA/cm²", U.MILLIAMPERE_PER_CM2),
            ("W", U.WATT),
        ],
    )
    def test_aliases(self, text: str, unit: U) -> None:
        assert parse_unit(text) is unit

    @pytest.mark.parametrize("text", ["mpa", "MOHM", "mv", "MA", "furlong", "", "  ", "mm2x"])
    def test_refuses_unknown_and_case_ambiguous(self, text: str) -> None:
        with pytest.raises(UnitError) as e:
            parse_unit(text)
        assert e.value.code == "UNRECOGNISED"

    @pytest.mark.parametrize(
        ("v", "a", "b", "out"),
        [
            ("3.2", U.MILLIMETER, U.MICROMETER, "3200"),
            ("450", U.MICROMETER, U.MILLIMETER, "0.45"),
            ("1", U.GRAM_PER_CM3, U.KILOGRAM_PER_M3, "1000"),
            ("91.5", U.PERCENT, U.PPM, "915000"),
            ("85", U.DEGREE_CELSIUS, U.KELVIN, "358.15"),
            ("358.15", U.KELVIN, U.DEGREE_CELSIUS, "85"),
            ("-40", U.DEGREE_CELSIUS, U.KELVIN, "233.15"),
            ("1.5", U.HOUR, U.MINUTE, "90"),
            ("0.003", U.OHM, U.MILLIOHM, "3"),
            ("45", U.MEGAPASCAL, U.KILOPASCAL, "45000"),
        ],
    )
    def test_exact_conversion(self, v: str, a: U, b: U, out: str) -> None:
        assert convert(D(v), a, b) == D(out)

    def test_round_trip_is_exact_for_every_pair(self) -> None:
        values = [D("0"), D("1"), D("3.2"), D("-40"), D("0.000123"), D("123456.789")]
        for a, b in itertools.permutations(U, 2):
            if dimension(a) is not dimension(b):
                continue
            for v in values:
                assert convert(convert(v, a, b), b, a) == v, (a, b, v)

    @pytest.mark.parametrize(
        ("a", "b"),
        [
            (U.PERCENT, U.DIMENSIONLESS),
            (U.MILLIMETER, U.PERCENT),
            (U.OHM, U.OHM_CM),
            (U.KELVIN, U.HOUR),
        ],
    )
    def test_incompatible(self, a: U, b: U) -> None:
        with pytest.raises(UnitError) as e:
            convert(D(1), a, b)
        assert e.value.code == "INCOMPATIBLE"

    def test_ratio_is_not_dimensionless(self) -> None:
        assert dimension(U.PERCENT) is Dimension.RATIO
        assert dimension(U.DIMENSIONLESS) is Dimension.DIMENSIONLESS

    def test_delta_ignores_offset(self) -> None:
        assert convert_delta(D("5"), U.DEGREE_CELSIUS, U.KELVIN) == D("5")
        assert convert_delta(D("0.2"), U.MILLIMETER, U.MICROMETER) == D("200")


class TestValues:
    @pytest.mark.parametrize(
        ("text", "shape", "lo", "hi", "lo_inc", "hi_inc", "unit"),
        [
            ("3.2 ± 0.2 mm", Shape.NOMINAL_TOL, "3.0", "3.4", True, True, "mm"),
            ("3.2±0.2mm", Shape.NOMINAL_TOL, "3.0", "3.4", True, True, "mm"),
            ("3.2 mm ± 0.2 mm", Shape.NOMINAL_TOL, "3.0", "3.4", True, True, "mm"),
            ("3.2 +/- 0.2 mm", Shape.NOMINAL_TOL, "3.0", "3.4", True, True, "mm"),
            ("3.2 +0.2/-0.1 mm", Shape.NOMINAL_TOL, "3.1", "3.4", True, True, "mm"),
            ("3.2 (+0.2/-0.1) mm", Shape.NOMINAL_TOL, "3.1", "3.4", True, True, "mm"),
            ("≥ 91.5 %", Shape.MIN, "91.5", None, True, True, "%"),
            (">= 91.5%", Shape.MIN, "91.5", None, True, True, "%"),
            ("min. 91.5%", Shape.MIN, "91.5", None, True, True, "%"),
            ("91.5 % min", Shape.MIN, "91.5", None, True, True, "%"),
            ("Not less than 120 MPa", Shape.MIN, "120", None, True, True, "MPa"),
            ("> 1000 h", Shape.MIN, "1000", None, False, True, "h"),
            ("0.5 mm max", Shape.MAX, None, "0.5", True, True, "mm"),
            ("≤ 3 mΩ", Shape.MAX, None, "3", True, True, "mΩ"),
            ("<0.5 ppm", Shape.MAX, None, "0.5", True, False, "ppm"),
            ("1.5 ~ 2.0 mm", Shape.RANGE, "1.5", "2.0", True, True, "mm"),
            ("1.5-2.0mm", Shape.RANGE, "1.5", "2.0", True, True, "mm"),
            ("1.5 to 2.0 mm", Shape.RANGE, "1.5", "2.0", True, True, "mm"),
            ("-40 ~ +85 °C", Shape.RANGE, "-40", "85", True, True, "°C"),
            ("−40 – 85 °C", Shape.RANGE, "-40", "85", True, True, "°C"),
            ("3.21", Shape.POINT, "3.21", "3.21", True, True, None),
            ("30 min", Shape.POINT, "30", "30", True, True, "min"),
            ("1,000 h", Shape.POINT, "1000", "1000", True, True, "h"),
            ("1.2×10¹⁵ Ω·cm", Shape.POINT, "1.2E15", "1.2E15", True, True, "Ω·cm"),
            ("1.2E+15 ohm*cm", Shape.POINT, "1.2E15", "1.2E15", True, True, "ohm*cm"),
            ("5×10⁻³ %", Shape.POINT, "0.005", "0.005", True, True, "%"),
            ("45 N/mm²", Shape.POINT, "45", "45", True, True, "N/mm^2"),
        ],
    )
    def test_forms(
        self,
        text: str,
        shape: Shape,
        lo: str | None,
        hi: str | None,
        lo_inc: bool,
        hi_inc: bool,
        unit: str | None,
    ) -> None:
        p = parse_value(text)
        assert p.shape is shape and p.unit_text == unit
        iv = p.interval()
        assert iv is not None
        assert iv.lower == (None if lo is None else D(lo))
        assert iv.upper == (None if hi is None else D(hi))
        assert (iv.lower_inclusive, iv.upper_inclusive) == (lo_inc, hi_inc)

    @pytest.mark.parametrize(
        "text",
        [
            "typ. 93.5%",
            "typical 93.5 %",
            "93.5 % typ",
            "approx. 3.2 mm",
            "nominal 3.2 mm",
            "~3.2 mm",
        ],
    )
    def test_typical_never_an_interval(self, text: str) -> None:
        p = parse_value(text)
        assert p.shape is Shape.TYPICAL and p.interval() is None

    @pytest.mark.parametrize(
        ("text", "code"),
        [
            ("3,2 mm", "AMBIGUOUS_NUMBER"),
            ("1,23 mm", "AMBIGUOUS_NUMBER"),
            ("IP68", "NON_NUMERIC_VALUE"),
            ("Pass", "NON_NUMERIC_VALUE"),
            ("", "NON_NUMERIC_VALUE"),
            ("2 x 100 mm", "NON_NUMERIC_VALUE"),
            ("1 mm ~ 2 cm", "NON_NUMERIC_VALUE"),
            ("2.0 ~ 1.5 mm", "NON_NUMERIC_VALUE"),
            ("max 1-2 mm", "NON_NUMERIC_VALUE"),
        ],
    )
    def test_refusals(self, text: str, code: str) -> None:
        with pytest.raises(ValueParseError) as e:
            parse_value(text)
        assert e.value.code == code

    def test_normalise_text(self) -> None:
        assert normalise_text(" ip68 ") == normalise_text("IP68") == "IP68"
        assert normalise_text("6063-T5") == normalise_text("６０６３－Ｔ５".replace("－", "-"))


class TestCatalogue:
    def test_five_families_unique_ids(self) -> None:
        from domain_contracts.master import MaterialFamily

        assert len(BY_ID) == len(PARAMETERS)
        for fam in MaterialFamily:
            params = for_family(fam)
            assert params and any(p.critical for p in params)
            assert all(p.parameter.split(".")[0] for p in params)


def test_month_and_temperature_coefficient() -> None:
    assert parse_unit("months") is U.MONTH
    assert parse_unit("%/°C") is parse_unit("%/K") is U.PERCENT_PER_DEGC
    for unit, other in ((U.MONTH, U.HOUR), (U.PERCENT_PER_DEGC, U.PERCENT)):
        with pytest.raises(UnitError):
            convert(D("1"), unit, other)
