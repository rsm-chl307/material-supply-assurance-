"""The example for supplier follow-up is reproducible and keeps its answers apart. SYNTHETIC."""

from __future__ import annotations

import io
import json
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from synthetic_data.followup import DAYS, build, write_followup

FIRST = date(2027, 1, 4)


def test_the_same_seed_gives_the_same_bytes() -> None:
    assert build(1, FIRST) == build(1, FIRST)
    assert build(1, FIRST)[0] != build(2, FIRST)[0]


@pytest.mark.parametrize("seed", range(1, 7))
def test_every_planted_shortage_is_in_the_answers_and_no_other(seed: int) -> None:
    files, truth = build(seed, FIRST)
    planted = truth["planted"]
    assert len(truth["days"]) == DAYS
    stopped = {s["material_id"] for d in truth["days"].values() for s in d["stops"]}
    unknown = {m for d in truth["days"].values() for m in d["undetermined"]}
    assert unknown == {planted["unit"], planted["bad_date"], planted["no_stock_row"]}
    assert stopped == set(planted.values()) - unknown
    for d in truth["days"].values():
        assert all(s["missing_qty"] > 0 for s in d["stops"])
    book = load_workbook(io.BytesIO(files["days/2027-01-07/orders.xlsx"]))
    assert book.active is not None and book.active["A3"].value == "採購單號"
    for day, d in truth["days"].items():
        messages = json.loads(files[f"messages/{day}.json"])
        assert [m["id"] for m in messages] == [a["id"] for a in d["messages"]]


def test_the_answers_are_not_among_the_files(tmp_path: Path) -> None:
    write_followup(tmp_path / "demo", tmp_path / "answers", 1, FIRST)
    manifest = json.loads((tmp_path / "demo/manifest.json").read_text("utf-8"))
    assert manifest["data_origin"] == "SYNTHETIC"
    assert not any("answer" in p.name for p in (tmp_path / "demo").rglob("*"))
    with pytest.raises(FileExistsError):
        write_followup(tmp_path / "demo", tmp_path / "other", 1, FIRST)
