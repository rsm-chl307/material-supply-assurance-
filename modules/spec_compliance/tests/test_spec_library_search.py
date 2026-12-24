from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from spec_compliance.cli import main
from spec_compliance.retrieval.embedding import HashingEmbedder
from spec_compliance.retrieval.spec_library import SpecLibrary, chunks, normalize_part_no, rank
from spec_compliance.retrieval.spec_library_eval import (
    SplitLocked,
    VectorCache,
    bootstrap,
    context_precision,
    evaluate_lookup,
    ndcg,
    open_library,
    recall,
    search_clauses,
    search_specifications,
    texts_to_embed,
)
from synthetic_data.spec_library.build import build

DAY = date(2026, 12, 1)


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("lib") / "library"
    build(out)
    return out


@pytest.fixture(scope="module")
def lib(root: Path) -> SpecLibrary:
    return SpecLibrary.load(root)


def test_every_part_number_question_is_answered_exactly(root: Path) -> None:
    report = evaluate_lookup(open_library(root))
    assert report["accuracy"] == 1.0
    assert report["by_form"]["UNKNOWN"] == "40/40"


def test_lookup_depends_on_the_day(lib: SpecLibrary) -> None:
    revs = [r for r in lib.revisions.values() if r.part_no]
    old = next(r for r in revs if r.valid_to is not None and r.valid_to <= DAY)
    assert lib.lookup(str(old.part_no), old.effective_from).revision == old.key
    assert lib.lookup(str(old.part_no), DAY).revision != old.key
    assert lib.lookup(str(old.part_no), date(2000, 1, 1)).status == "NO_REVISION_IN_FORCE"
    assert lib.lookup("GL-0000-00", DAY).status == "UNKNOWN_PART"


def test_part_numbers_that_differ_in_a_digit_stay_apart() -> None:
    assert normalize_part_no(" gl 1016 02 ") == normalize_part_no("GL-1016-02")
    assert normalize_part_no("GL-1016-02") != normalize_part_no("GL-1016-03")


def test_scope_holds_only_revisions_in_force_of_reachable_documents(lib: SpecLibrary) -> None:
    for spec in lib.specifications(DAY):
        docs = {c.doc for c in lib.scope(spec, DAY)}
        assert {lib.revisions[d].part_no for d in docs} == {spec.part_no, None}
        assert all(lib.revisions[d].in_force(DAY) for d in docs)
        for q in spec.requirements:
            narrow = {c.doc for c in lib.scope(spec, DAY, q["clause"])}
            assert spec.key in narrow and narrow <= docs


def test_the_scope_of_an_item_never_loses_a_deciding_clause(root: Path) -> None:
    ctx = open_library(root)
    for line in (root / "truth/clauses.jsonl").read_text("utf-8").splitlines():
        case = json.loads(line)
        spec = ctx.lib.revisions[case["spec_key"]]
        clause = next(q["clause"] for q in spec.requirements if q["ctq_id"] == case["ctq_id"])
        have = {c.key for c in ctx.lib.scope(spec, ctx.day, clause)}
        assert {f"{d}#{n}" for d, n in (*case["gold"], *case["supporting"])} <= have


def test_chunks_keep_every_clause_once(lib: SpecLibrary) -> None:
    clauses = lib.specifications(DAY)[0].clauses
    for kind in ("CLAUSE", "CLAUSE_WITH_TITLE", "SECTION"):
        kept = [c.key for x in chunks(clauses, kind) for c in x.clauses]
        assert kept == [c.key for c in clauses]
    with pytest.raises(ValueError, match="unknown chunk kind"):
        chunks(clauses, "PAGE")


def test_context_precision_rewards_relevant_clauses_at_the_top() -> None:
    assert context_precision(["a", "b", "x", "y", "z"], {"a", "b"}) == 1.0
    assert context_precision(["x", "a", "y", "b", "z"], {"a", "b"}) == 0.5
    assert context_precision(["x", "y", "z", "u", "v", "a"], {"a"}) == 0.0
    assert recall(["a", "x"], {"a", "b"}) == 0.5


def test_bootstrap_draws_whole_groups() -> None:
    assert bootstrap([1.0, 1.0, 0.0, 0.0], ["a", "a", "b", "b"]) == [0.0, 1.0]
    assert bootstrap([0.5] * 4, ["a", "a", "b", "b"]) == [0.5, 0.5]


def test_final_questions_are_locked(root: Path, tmp_path: Path) -> None:
    ctx = open_library(root)
    for call in (search_specifications, search_clauses):
        with pytest.raises(SplitLocked):
            call(ctx, "final", None)
    with pytest.raises(SplitLocked):
        texts_to_embed(ctx, "final")
    args = ["library-eval", "--library", str(root), "--split", "final"]
    assert main([*args, "--json", str(tmp_path / "x.json")]) == 3
    assert not (tmp_path / "x.json").exists()


def test_all_combinations_run_with_a_stub_and_return_nothing_superseded(root: Path) -> None:
    ctx = open_library(root)
    embed = HashingEmbedder().embed
    specs = search_specifications(ctx, "check", embed)
    assert len(specs) == 2 * 3 * 2
    assert all(r["superseded"] == 0 for r in specs)
    assert all(r["superseded_without_filter"] > 0 for r in specs if r["method"] == "bm25")
    clauses = search_clauses(ctx, "check", None)
    ranked = [r for r in clauses["results"] if r["method"] != "none"]
    whole = [r for r in clauses["results"] if r["method"] == "none"]
    assert len(ranked) == 3 * 3 * 3
    assert all(r["superseded"] == r["foreign"] == 0 for r in ranked)
    assert [r["recall"] for r in whole] == [1.0, 1.0]
    assert clauses["scored"] + clauses["without_basis"] == clauses["cases"]


def test_a_changed_library_file_is_refused(root: Path, tmp_path: Path) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(root, copy)
    with (copy / "library/standards.jsonl").open("a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="differs from the manifest"):
        open_library(copy)


def test_vectors_are_computed_once_and_bound_to_the_model(tmp_path: Path) -> None:
    stub = HashingEmbedder()
    calls: list[int] = []

    def compute(texts: object) -> list[list[float]]:
        assert isinstance(texts, list)
        calls.append(len(texts))
        return stub.embed(texts)

    cache = VectorCache(tmp_path / "v", "stub", compute)
    assert cache.prepare(["a", "b", "a"]) == 2
    again = VectorCache(tmp_path / "v", "stub", compute)
    assert again.prepare(["b", "c"]) == 1
    assert calls == [2, 1]
    assert again.embed(["a"]).shape == (1, 64)
    with pytest.raises(ValueError, match="holds vectors of"):
        VectorCache(tmp_path / "v", "other", compute)


def test_rank_needs_a_model_for_dense_search() -> None:
    with pytest.raises(ValueError, match="needs an embedding model"):
        rank("x", [("a", "x")], "dense", None)


def test_command_writes_results_and_lists_every_combination(root: Path, tmp_path: Path) -> None:
    out, report = tmp_path / "r.json", tmp_path / "r.md"
    args = ["library-eval", "--library", str(root), "--split", "check"]
    assert main([*args, "--json", str(out), "--report", str(report)]) == 0
    data = json.loads(out.read_text("utf-8"))
    rows = [x for x in report.read_text("utf-8").splitlines() if x.startswith("| ")]
    assert len(rows) == 2 + len(data["specifications"]) + len(data["clauses"]["results"])


def test_ndcg_prefers_the_deciding_clause_first() -> None:
    grade = {"decides": 2, "supports": 1}
    assert ndcg(["decides", "supports"], grade) == 1.0
    assert 0 < ndcg(["supports", "decides"], grade) < 1.0
    assert ndcg(["x"], grade) == 0.0


def test_quality_gate_on_the_dev_questions(root: Path) -> None:
    """Fails the build when a change makes the free search worse (protocol section 8)."""
    ctx = open_library(root)
    found = {
        r["language"]: r["recall@5"]
        for r in search_specifications(ctx, "dev", None)
        if r["text"] == "CARD"
    }
    assert found["en"] >= 0.95 and found["zh"] >= 0.85
    best = next(
        r
        for r in search_clauses(ctx, "dev", None)["results"]
        if (r["scope"], r["chunk"], r["query"]) == ("REQUIREMENT_GIVEN", "SECTION", "INTENT")
    )
    assert best["recall@5"] >= 0.78 and best["precision@5"] >= 0.70


def test_texts_for_kaggle_never_hold_the_final_questions(root: Path, tmp_path: Path) -> None:
    out = tmp_path / "export"
    args = ["library-eval", "--library", str(root), "--export-texts", str(out)]
    assert main(args) == 0
    assert json.loads((out / "export_manifest.json").read_text())["evidence_class"] == "SYNTHETIC"
    final = (root / "questions/descriptions_final.jsonl").read_text("utf-8").splitlines()
    exported = {
        json.loads(x)["text"] for x in (out / "texts.jsonl").read_text("utf-8").splitlines()
    }
    assert not exported & {json.loads(x)["text"] for x in final}
    assert main([*args[:-1], str(tmp_path / "f"), "--split", "final"]) == 3
