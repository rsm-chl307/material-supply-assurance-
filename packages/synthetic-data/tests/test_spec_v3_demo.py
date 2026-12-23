from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from synthetic_data.spec_v3.build import build_corpus


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("demo") / "c"
    return out, build_corpus(out, seed=1, preset="small", split="demo")


def test_every_document_states_half_in_the_table_and_half_in_answers(
    built: tuple[Path, dict[str, Any]],
) -> None:
    out, manifest = built
    assert manifest["evidence_class"] == "SYNTHETIC"
    assert set(manifest["by_layout"]) == {"CAT-TABLEFAQ"}
    records = [json.loads(x) for x in (out / "truth/documents.jsonl").read_text().splitlines()]
    assert len(records) == 15
    for r in records:
        stated = [f for f in r["facts"] if f["status"] == "STATED"]
        answers = sum("QUESTION_ANSWER" in f["nuisances"] for f in stated)
        assert len(stated) >= 6
        assert 6 <= r["pages"] <= 10
        assert {p for f in stated for p in f["pages"]} == {3}
        assert 0 <= len(stated) - 2 * answers <= 1
        assert all(f["pages"] for f in stated)


def test_same_seed_gives_the_same_files(built: tuple[Path, dict[str, Any]], tmp_path: Path) -> None:
    again = build_corpus(tmp_path / "again", seed=1, preset="small", split="demo")
    assert again["files"] == built[1]["files"]
