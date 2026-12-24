from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from synthetic_data.cli import main
from synthetic_data.spec_library.build import build, validate
from synthetic_data.spec_library.conditions import ITEMS, validate_catalogue
from synthetic_data.spec_library.parts import build_parts


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("lib") / "library"
    return out, build(out)


def load(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines()]


def dump(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), "utf-8")


def test_size_matches_the_approved_scope(built: tuple[Path, dict[str, Any]]) -> None:
    c = built[1]["counts"]
    assert (c["parts"], c["specification_revisions"], c["standards"]) == (100, 200, 40)
    assert c["supplier_documents"] == 120
    assert built[1]["evidence_class"] == "SYNTHETIC"
    assert built[1]["status"] == "DRAFT_SYNTHETIC_NOT_APPROVED"
    assert c["met_but_different"] > 100  # the case the review exists for


def test_same_seed_same_files_other_seed_other_files(
    built: tuple[Path, dict[str, Any]], tmp_path: Path
) -> None:
    assert build(tmp_path / "again")["files"] == built[1]["files"]
    other = build(tmp_path / "other", seed=2)
    assert other["files"] != built[1]["files"]
    assert other["counts"]["parts"] == 100


def test_siblings_differ_in_exactly_one_attribute() -> None:
    parts = build_parts(1)
    for i in range(0, 100, 4):
        base, *others = parts[i : i + 4]
        for p in others:
            diff = [k for k in base.attributes if base.attributes[k] != p.attributes[k]]
            assert diff == [p.differs_in]
            assert p.split == base.split


def test_catalogue_wordings_are_unambiguous() -> None:
    validate_catalogue()
    assert len({i.topic for i in ITEMS}) == 31


def test_every_place_of_a_condition_occurs_in_every_split(
    built: tuple[Path, dict[str, Any]],
) -> None:
    cases = load(built[0] / "truth/clauses.jsonl")
    for split in ("dev", "check", "final"):
        seen = Counter(x for c in cases if c["split"] == split for x in c["source"].split("+"))
        assert set(seen) == {
            "STANDARD", "CHAIN", "STANDARD_EXCEPTION", "SPEC", "SPEC_DEVIATION", "NONE",
        }  # fmt: skip
        assert all((c["source"] == "NONE") == (not c["gold"]) for c in cases)


def test_lookup_questions_cover_unknown_and_withdrawn_numbers(
    built: tuple[Path, dict[str, Any]],
) -> None:
    qs = load(built[0] / "questions/lookup.jsonl")
    reasons = Counter(q["reason"] for q in qs)
    assert reasons["UNKNOWN_PART"] == 40
    assert reasons["NO_REVISION_IN_FORCE"] == 25
    assert all((q["expected"] is None) == (q["reason"] != "IN_FORCE") for q in qs)
    assert any("\uff11" in q["text"] for q in qs if q["form"] == "FULL_WIDTH")


Change = Callable[[list[dict[str, Any]]], None]


def _limit(rs: list[dict[str, Any]]) -> None:
    rs[0]["requirements"][0]["limit_text"] = "at least 999 mm"


def _gap(rs: list[dict[str, Any]]) -> None:
    next(r for r in rs if r["valid_to"])["valid_to"] = "2020-01-01"


def _relation(rs: list[dict[str, Any]]) -> None:
    item = next(i for r in rs for i in r["items"] if i.get("relation") == "DIFFERENT")
    facet = next(f for f in item["conditions"].values() if f["relation"] == "DIFFERENT")
    facet["relation"] = "SAME"


def _clause(rs: list[dict[str, Any]]) -> None:
    f = next(f for r in rs for f in r["conditions"].values())
    f["clause"] = "1.1"


def _gold(rs: list[dict[str, Any]]) -> None:
    rs[0]["gold_parts"] = []


@pytest.mark.parametrize(
    ("file", "change", "message"),
    [
        ("library/specifications.jsonl", _limit, "limit of"),
        ("library/specifications.jsonl", _gap, "gap or overlap"),
        ("truth/supplier.jsonl", _relation, "relation differs"),
        ("truth/clauses.jsonl", _clause, "not written in clause"),
        ("questions/descriptions_dev.jsonl", _gold, "answer differs"),
    ],
)
def test_validation_finds_damaged_answers(
    built: tuple[Path, dict[str, Any]], tmp_path: Path, file: str, change: Change, message: str
) -> None:
    root = tmp_path / "copy"
    shutil.copytree(built[0], root)
    assert validate(root) == []
    records = load(root / file)
    change(records)
    dump(root / file, records)
    assert any(message in p for p in validate(root))


def test_command_refuses_an_existing_directory(tmp_path: Path) -> None:
    out = tmp_path / "x"
    out.mkdir()
    assert main(["spec-library", "--out", str(out)]) == 2
