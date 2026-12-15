"""Writer, manifest, CLI and volume."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import pytest

from conftest import SMALL
from synthetic_data.cli import main
from synthetic_data.config import PRESETS
from synthetic_data.observe import observe
from synthetic_data.truth import ScenarioType
from synthetic_data.validation import validate
from synthetic_data.world import World, build_world
from synthetic_data.writer import DISCLAIMER, MANIFEST, write_dataset


def tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
    }


def test_same_seed_byte_identical_output(tmp_path: Path) -> None:
    write_dataset(build_world(SMALL), tmp_path / "a")
    write_dataset(build_world(SMALL), tmp_path / "b")
    a, b = tree_bytes(tmp_path / "a"), tree_bytes(tmp_path / "b")
    assert a == b
    assert len(a) == 1 + 16 + 6


def test_manifest_contents(tmp_path: Path, world: World) -> None:
    manifest = write_dataset(world, tmp_path / "out")
    on_disk = json.loads((tmp_path / "out" / MANIFEST).read_text())
    assert on_disk == manifest
    assert manifest["data_origin"] == "SYNTHETIC" and manifest["disclaimer"] == DISCLAIMER
    assert manifest["seed"] == SMALL.seed and manifest["config_sha256"] == SMALL.sha256()
    assert all(a["basis"] and a["rationale"] for a in manifest["assumptions"])
    assert set(manifest["scenario_label_counts"]) == {s.value for s in ScenarioType}
    assert "none" in manifest["shared_drivers"]["correlation_coefficients"]
    for rel, meta in manifest["files"].items():
        data = (tmp_path / "out" / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
        assert data.count(b"\n") == meta["records"]


def test_refuses_foreign_directory(tmp_path: Path, world: World) -> None:
    target = tmp_path / "mine"
    target.mkdir()
    (target / "notes.txt").write_text("user data")
    with pytest.raises(FileExistsError):
        write_dataset(world, target)
    with pytest.raises(FileExistsError, match="not created by"):
        write_dataset(world, target, overwrite=True)
    assert (target / "notes.txt").read_text() == "user data"


def test_overwrites_own_output_atomically(tmp_path: Path, world: World) -> None:
    target = tmp_path / "ds"
    write_dataset(world, target)
    with pytest.raises(FileExistsError):
        write_dataset(world, target)
    write_dataset(world, target, overwrite=True)
    assert not (tmp_path / ".ds.partial").exists()


def test_cli_generate_and_presets(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["presets"]) == 0
    assert "enterprise" in capsys.readouterr().out
    out = tmp_path / "cli"
    assert main(["generate", "--preset", "small", "--seed", "5", "--out", str(out)]) == 0
    assert json.loads((out / MANIFEST).read_text())["seed"] == 5
    assert main(["generate", "--preset", "small", "--out", str(out)]) == 1  # exists


@pytest.mark.scale
def test_standard_preset_volume_and_speed() -> None:
    """Near-enterprise volume stays fast and valid (full enterprise run: see README)."""
    started = time.perf_counter()
    world = build_world(PRESETS["standard"])
    observed = observe(world)
    problems = validate(observed)
    elapsed = time.perf_counter() - started
    assert problems == []
    assert sum(observed.counts().values()) > 20_000  # 22,301 observed at seed 20261215
    assert elapsed < 60
