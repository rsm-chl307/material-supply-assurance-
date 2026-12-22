from __future__ import annotations

import json
from pathlib import Path

import pytest

from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.layouts import HOLDOUT_LAYOUTS, LAYOUTS
from synthetic_data.spec_v3.layouts_holdout2 import HOLDOUT2_LAYOUTS, LAYOUTS_2


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("h2") / "c"
    build_corpus(out, seed=1, preset="small", split="holdout2")
    return out


def test_new_families_stay_out_of_the_earlier_splits() -> None:
    assert not HOLDOUT2_LAYOUTS & {n for v in LAYOUTS.values() for n in v}
    assert not HOLDOUT2_LAYOUTS & HOLDOUT_LAYOUTS


def test_each_new_family_is_used_and_flagged(corpus: Path) -> None:
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    assert {r["genre"] for r in records} == set(LAYOUTS_2)
    assert {r["layout"] for r in records if r["layout_holdout"]} == HOLDOUT2_LAYOUTS
    for r in records:
        if r["layout_holdout"]:
            assert any(f["status"] == "STATED" for f in r["facts"])
            assert all(f["pages"] for f in r["facts"] if f["status"] == "STATED")
    assert {r["layout_holdout"] for r in records} == {True, False}
