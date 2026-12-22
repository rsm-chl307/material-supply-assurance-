from __future__ import annotations

import json
from pathlib import Path

import pytest

from synthetic_data.spec_v3.build import build_corpus
from synthetic_data.spec_v3.layouts import LAYOUTS
from synthetic_data.spec_v3.layouts_holdout2 import LAYOUTS_2
from synthetic_data.spec_v3.layouts_holdout3 import HOLDOUT3_LAYOUTS, LAYOUTS_3


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("h3") / "c"
    build_corpus(out, seed=1, preset="small", split="holdout3")
    return out


def test_new_families_stay_out_of_the_earlier_splits() -> None:
    earlier = {n for reg in (LAYOUTS, LAYOUTS_2) for v in reg.values() for n in v}
    assert not HOLDOUT3_LAYOUTS & earlier


def test_each_new_family_is_used_and_flagged(corpus: Path) -> None:
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    assert {r["genre"] for r in records} == set(LAYOUTS_3)
    assert {r["layout"] for r in records if r["layout_holdout"]} == HOLDOUT3_LAYOUTS
    for r in records:
        if r["layout_holdout"]:
            assert any(f["status"] == "STATED" for f in r["facts"])
            assert all(f["pages"] for f in r["facts"] if f["status"] == "STATED")
