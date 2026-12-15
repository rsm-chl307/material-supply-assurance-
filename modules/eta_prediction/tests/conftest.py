"""A synthetic dataset generated once per session (offline, ~1 s)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from eta_prediction.history import Snapshot, _Dataset, build_snapshot, open_dataset
from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.world import build_world
from synthetic_data.writer import write_dataset

BASE = PRESETS["small"]
CONFIG = GeneratorConfig.model_validate(
    {
        **BASE.model_dump(),
        "name": "eta-tests",
        "horizon_days": 240,
        "suppliers_per_family": 3,
        "as_of": BASE.start_datetime + timedelta(days=200, hours=8),
    }
)


@pytest.fixture(scope="session")
def dataset_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("eta") / "ds"
    write_dataset(build_world(CONFIG), out)
    return out


@pytest.fixture(scope="session")
def dataset(dataset_dir: Path) -> _Dataset:
    return open_dataset(dataset_dir)


@pytest.fixture(scope="session")
def snapshot(dataset: _Dataset) -> Snapshot:
    return build_snapshot(dataset)
