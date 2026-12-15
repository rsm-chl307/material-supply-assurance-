"""Shared fixtures. Worlds are built once per session (generation is deterministic)."""

from __future__ import annotations

from collections import defaultdict

import pytest

from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.observe import ObservedDataset, observe
from synthetic_data.world import World, build_world

SMALL = PRESETS["small"]


def with_(config: GeneratorConfig, **changes: object) -> GeneratorConfig:
    return GeneratorConfig.model_validate({**config.model_dump(), **changes})


@pytest.fixture(scope="session")
def world() -> World:
    return build_world(SMALL)


@pytest.fixture(scope="session")
def observed(world: World) -> ObservedDataset:
    return observe(world)


@pytest.fixture(scope="session")
def complete(world: World) -> ObservedDataset:
    """Observation after every simulated event: nothing censored."""
    return observe(world, world.last_event_at())


def group_sum[K](pairs: list[tuple[K, int]]) -> dict[K, int]:
    out: dict[K, int] = defaultdict(int)
    for key, value in pairs:
        out[key] += value
    return dict(out)
