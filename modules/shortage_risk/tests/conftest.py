"""A synthetic dataset + ETA predictions built once per session (offline, a few seconds).

ETA predictions are produced through ``msa-eta``'s public CLI, i.e. as the contract records a
production pipeline would hand to this module.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from eta_prediction.cli import main as eta_main
from shortage_risk.inputs import Inputs, load_dataset
from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.world import build_world
from synthetic_data.writer import write_dataset

BASE = PRESETS["small"]
CONFIG = GeneratorConfig.model_validate(
    {
        **BASE.model_dump(),
        "name": "shortage-tests",
        "horizon_days": 240,
        "suppliers_per_family": 3,
        "as_of": BASE.start_datetime + timedelta(days=200, hours=8),
    }
)


@pytest.fixture(scope="session")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    root = tmp_path_factory.mktemp("shortage")
    ds, preds = root / "ds", root / "eta.jsonl"
    write_dataset(build_world(CONFIG), ds)
    assert (
        eta_main(["predict", "--dataset", str(ds), "--simulations", "500", "--out", str(preds)])
        == 0
    )
    return ds, preds


@pytest.fixture(scope="session")
def inputs(built: tuple[Path, Path]) -> Inputs:
    return load_dataset(*built)
