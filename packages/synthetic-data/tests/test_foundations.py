"""RNG, assumptions (P2-WP4) and configuration."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from conftest import SMALL, with_
from domain_contracts.logistics import TransportMode
from domain_contracts.master import MaterialFamily
from synthetic_data.assumptions import (
    DEFAULT_ASSUMPTIONS,
    ORIGIN_LANES,
    AssumptionSet,
    Basis,
    Triangular,
)
from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.rng import derive_seed, rng_for, select_ids
from synthetic_data.world import advance


class TestRng:
    def test_streams_are_deterministic_and_independent(self) -> None:
        assert rng_for(1, "a", "x").random() == rng_for(1, "a", "x").random()
        assert rng_for(1, "a", "x").random() != rng_for(1, "a", "y").random()
        assert derive_seed(1, "a") != derive_seed(2, "a")

    def test_select_exact_count(self) -> None:
        ids = [f"id{i}" for i in range(200)]
        assert len(select_ids(7, "p", ids, 0.1)) == 20
        assert len(select_ids(7, "p", ids[:3], 0.01)) == 1  # at least one when rate > 0
        assert select_ids(7, "p", ids, 0) == frozenset()
        assert select_ids(7, "p", [], 0.5) == frozenset()

    def test_select_is_order_independent(self) -> None:
        ids = [f"id{i}" for i in range(50)]
        assert select_ids(3, "p", ids, 0.2) == select_ids(3, "p", list(reversed(ids)), 0.2)

    def test_select_rejects_bad_rate(self) -> None:
        with pytest.raises(ValueError):
            select_ids(3, "p", ["a"], 1.5)


class TestAssumptions:
    def test_every_parameter_is_labelled(self) -> None:
        for a in DEFAULT_ASSUMPTIONS.items():
            assert a.basis in Basis
            assert a.rationale.strip()
            assert 0 <= a.low <= a.mode <= a.high
            if a.basis is Basis.PUBLIC_PROXY:
                assert a.informed_by

    def test_only_calibrated_parameters_are_public_proxy(self) -> None:
        # TFR §4: no shipment-level public durations, so nothing is observed. Generator 0.2.0
        # (T2b) moves exactly one scenario parameter to PUBLIC_PROXY, citing the MPB report.
        proxy = {a.key for a in DEFAULT_ASSUMPTIONS.items() if a.basis is Basis.PUBLIC_PROXY}
        assert proxy == {"scenario.port_disruption_length"}
        for key in proxy:
            assert any("MPB_99641_CALIBRATION" in s for s in DEFAULT_ASSUMPTIONS[key].informed_by)
        assert {a.basis for a in DEFAULT_ASSUMPTIONS.items()} <= {
            Basis.ASSUMPTION,
            Basis.PUBLIC_PROXY,
        }

    def test_coverage_of_families_modes_and_lanes(self) -> None:
        for family in MaterialFamily:
            DEFAULT_ASSUMPTIONS.mfg(family)
            DEFAULT_ASSUMPTIONS.iqc(family)
        for mode in (TransportMode.OCEAN, TransportMode.AIR):
            for prefix in ("export_customs", "import_customs", "destination_inland"):
                DEFAULT_ASSUMPTIONS.by_mode(prefix, mode)
            for country in ORIGIN_LANES:
                DEFAULT_ASSUMPTIONS.main_carriage(mode, country)

    def test_no_correlation_coefficients(self) -> None:
        assert not [a for a in DEFAULT_ASSUMPTIONS.items() if "corr" in a.key]

    def test_invalid_parameters_rejected(self) -> None:
        with pytest.raises(ValueError):
            Triangular("x", 3, 2, 5, "bad order")
        with pytest.raises(ValueError):
            Triangular("x", 1, 2, 3, "proxy without source", basis=Basis.PUBLIC_PROXY)
        with pytest.raises(ValueError):
            Triangular("x", 1, 2, 3, " ")
        t = Triangular("x", 1, 2, 3, "ok")
        with pytest.raises(ValueError, match="duplicate"):
            AssumptionSet((t, t))

    def test_sampling_stays_in_range(self) -> None:
        t = DEFAULT_ASSUMPTIONS["main_carriage.OCEAN.CN"]
        r = rng_for(1, "range")
        values = [t.sample(r) for _ in range(2000)]
        assert t.low <= min(values) and max(values) <= t.high


class TestClosures:
    T0 = datetime(2026, 2, 10, tzinfo=UTC)
    WINDOW = (datetime(2026, 2, 14, tzinfo=UTC), datetime(2026, 2, 27, tzinfo=UTC))

    def test_work_pauses_inside_closure(self) -> None:
        end = advance(self.T0, timedelta(days=10), [self.WINDOW])
        assert end == self.T0 + timedelta(days=10 + 13)

    def test_start_inside_closure_waits_for_reopening(self) -> None:
        start = datetime(2026, 2, 20, tzinfo=UTC)
        assert advance(start, timedelta(days=1), [self.WINDOW]) == datetime(2026, 2, 28, tzinfo=UTC)

    def test_unaffected_outside_closure(self) -> None:
        start = datetime(2026, 3, 1, tzinfo=UTC)
        assert advance(start, timedelta(days=2), [self.WINDOW]) == start + timedelta(days=2)


class TestConfig:
    def test_presets_valid_and_scaled(self) -> None:
        small, std, ent = PRESETS["small"], PRESETS["standard"], PRESETS["enterprise"]
        assert small.n_plants < std.n_plants < ent.n_plants
        assert small.horizon_days < std.horizon_days < ent.horizon_days

    def test_as_of_must_be_in_horizon(self) -> None:
        with pytest.raises(ValidationError, match="as_of"):
            with_(SMALL, as_of=SMALL.start_datetime - timedelta(days=1))

    def test_unknown_supplier_country_rejected(self) -> None:
        with pytest.raises(ValidationError, match="lane"):
            with_(SMALL, supplier_countries=("CN", "US"))

    def test_extra_fields_rejected(self) -> None:
        with pytest.raises(ValidationError):
            GeneratorConfig.model_validate({**SMALL.model_dump(), "typo_field": 1})

    def test_hash_is_stable_and_sensitive(self) -> None:
        assert SMALL.sha256() == with_(SMALL).sha256()
        assert SMALL.sha256() != with_(SMALL, seed=SMALL.seed + 1).sha256()

    def test_toml_with_preset_base(self, tmp_path: Path) -> None:
        path = tmp_path / "c.toml"
        path.write_text('preset = "small"\nname = "mine"\nseed = 99\nn_plants = 3\n')
        cfg = GeneratorConfig.from_toml(path)
        assert (cfg.name, cfg.seed, cfg.n_plants) == ("mine", 99, 3)
        assert cfg.horizon_days == SMALL.horizon_days

    def test_closures_are_labelled_assumptions(self) -> None:
        assert SMALL.closures
        assert all("ASSUMPTION" in c.note for c in SMALL.closures)
        assert {c.start for c in SMALL.closures if "Lunar" in c.label} >= {date(2026, 2, 14)}
