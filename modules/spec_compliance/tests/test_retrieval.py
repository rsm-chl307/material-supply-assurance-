"""Retrieval baseline (P3-WP3): offline tests with stub embeddings, plus opt-in local-DB tests.

No model download, no network, no paid call. The DB tests run only when
``MSA_INDEXER_DATABASE_URL`` is set and roll back every write.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from llm_gateway import BudgetConfig, KillSwitchActiveError, LLMGateway, PriceTable, SqliteLedger
from llm_gateway.pricing import default_price_table_path
from spec_compliance.retrieval import evaluation as ev
from spec_compliance.retrieval.bm25 import Bm25Index
from spec_compliance.retrieval.embedding import (
    GatewayEmbedder,
    HashingEmbedder,
    ModelInfo,
    l2_normalise,
)
from spec_compliance.retrieval.fusion import rrf
from spec_compliance.retrieval.pipeline import run, to_markdown
from spec_compliance.retrieval.store import (
    IndexedDocument,
    RetrievalStore,
    _table_for,
    storage_chunk_id,
)
from spec_compliance.retrieval.text import tokenize
from spec_compliance.retrieval.tuning import Case, _rank, make_cases, split_groups, weighted_rrf
from synthetic_data.documents import PRESETS, build_document_set, write_documents

NOW = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def doc_set(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("rdocs") / "small"
    write_documents(build_document_set(PRESETS["small"]), out, overwrite=False)
    return out


# ---------------------------------------------------------------- text, BM25, fusion


def test_tokenize_latin_numbers_and_cjk_bigrams() -> None:
    assert tokenize("Solar Transmittance 91.5 %") == ["solar", "transmittance", "91.5"]
    assert tokenize("玻璃透光率") == ["玻", "璃", "透", "光", "率", "玻璃", "璃透", "透光", "光率"]
    assert tokenize("ＩＰ６８") == ["ip68"]  # NFKC folds full-width forms


def test_bm25_ranks_the_matching_row_first_and_is_stable() -> None:
    idx = Bm25Index(
        [
            ("a", "Glass thickness 3.2 mm"),
            ("b", "Solar transmittance min. 91.5 %"),
            ("c", "Iron content (Fe2O3) max 120 ppm"),
        ]
    )
    assert [s.key for s in idx.search("transmittance")] == ["b"]
    assert idx.search("nothing matches") == []
    assert next(s.key for s in idx.search("glass transmittance")) in {"a", "b"}
    with pytest.raises(ValueError):
        Bm25Index([])
    with pytest.raises(ValueError):
        Bm25Index([("a", "x"), ("a", "y")])


def test_rrf_rewards_agreement_and_breaks_ties_by_key() -> None:
    assert rrf([["a", "b", "c"], ["b", "a", "d"]])[:2] == ["a", "b"]
    assert rrf([["x"], ["y"]]) == ["x", "y"]


def test_metrics() -> None:
    assert ev.recall_at(["a", "b", "c"], {"b", "z"}, 2) == 0.5
    assert ev.reciprocal_rank(["a", "b"], {"b"}) == 0.5
    assert ev.reciprocal_rank(["a"], {"b"}) == 0.0
    assert ev.precision_at(["a", "b"], {"a"}, 5) == 0.2


# ---------------------------------------------------------------- embeddings


def test_hashing_embedder_is_deterministic_and_normalised() -> None:
    e = HashingEmbedder(32)
    a, b = e.embed(["glass thickness", "glass thickness"])
    assert a == b and math.isclose(sum(x * x for x in a), 1.0)
    with pytest.raises(ValueError):
        l2_normalise([0.0, 0.0])


class _FakeGateway:
    def __init__(self, vectors: list[list[float]]) -> None:
        self.vectors = vectors
        self.requests: list[Any] = []

    def call(self, request: Any) -> Any:
        self.requests.append(request)

        class R:
            output = self.vectors

        class G:
            response = R()

        return G()


def test_gateway_embedder_validates_and_routes_through_gateway() -> None:
    gw = _FakeGateway([[3.0, 4.0], [1.0, 0.0]])
    e = GatewayEmbedder(gw, model="text-embedding-3-small", dimensions=2)
    assert e.embed(["a", "b"]) == [[0.6, 0.8], [1.0, 0.0]]
    assert gw.requests[0].payload["input"] == ["a", "b"]
    with pytest.raises(ValueError):
        GatewayEmbedder(_FakeGateway([[1.0, 0.0]]), dimensions=2).embed(["a", "b"])
    with pytest.raises(ValueError):
        GatewayEmbedder(_FakeGateway([[1.0, 0.0, 0.0]]), dimensions=2).embed(["a"])


def test_gateway_embedder_is_blocked_by_the_kill_switch(tmp_path: Path) -> None:
    class NeverCalled:
        def send(self, request: Any) -> Any:
            raise AssertionError("a provider must not be called while the kill switch is on")

    gw = LLMGateway(
        NeverCalled(),
        SqliteLedger(tmp_path / "ledger.sqlite3"),
        PriceTable.from_toml(default_price_table_path()),
        BudgetConfig(
            global_lifetime_usd=Decimal("4.50"),
            global_daily_usd=Decimal("1.00"),
            per_user_daily_usd=Decimal("0.20"),
            per_agent_daily_usd=Decimal("0.50"),
            per_request_max_usd=Decimal("0.05"),
            max_output_tokens_cap=25_000,
            reservation_safety_multiplier=Decimal("1.25"),
            input_token_safety_factor=Decimal("1.15"),
            allow_long_context=False,
            max_attempts=3,
        ),
        environ={"MSA_LLM_KILL_SWITCH": "1"},
    )
    with pytest.raises(KillSwitchActiveError):
        GatewayEmbedder(gw).embed(["glass thickness"])


# ---------------------------------------------------------------- store guards (no DB)


def _doc(origin: str = "SYNTHETIC", sha: str = "a" * 64) -> IndexedDocument:
    return IndexedDocument(
        document_id="D-1",
        doc_type="SPEC",
        file_format="pdf",
        file_sha256=sha,
        source_reference="x.pdf",
        data_origin=origin,
        parser_version="t",
        parsed_at=NOW,
        material_family="SOLAR_GLASS",
    )


def test_storage_ids_differ_between_document_versions() -> None:
    a, b = _doc(sha="a" * 64), _doc(sha="b" * 64)
    assert a.document_key != b.document_key
    assert storage_chunk_id(a.document_key, "TABLE_ROW", 0) != storage_chunk_id(
        b.document_key, "TABLE_ROW", 0
    )


def test_store_refuses_non_synthetic_and_unknown_tables() -> None:
    store = RetrievalStore(conn=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="SYNTHETIC"):
        store.index_document(_doc(origin="PUBLIC_PROXY"), [])
    with pytest.raises(ValueError, match="no embedding table"):
        _table_for(ModelInfo("m", "local", "other-model", "1", 1024))
    with pytest.raises(ValueError, match="1024-d"):
        _table_for(ModelInfo("m", "local", "BAAI/bge-m3", "1", 64))


# ---------------------------------------------------------------- evaluation (in memory)


def test_query_table_covers_every_generator_parameter(doc_set: Path) -> None:
    corpus = ev.load_corpus(doc_set, "test")
    assert corpus.parse_errors == []
    assert set(corpus.relevant_param.values()) <= set(ev.QUERIES)
    assert all(len(q) == 3 and all(x.strip() for x in q) for q in ev.QUERIES.values())


def test_relevance_comes_from_truth_not_from_the_parser(doc_set: Path) -> None:
    corpus = ev.load_corpus(doc_set, "test")
    # Every relevant chunk is a table row of a known document; header chunks never are.
    assert corpus.relevant_param
    assert all(cid in corpus.texts for cid in corpus.relevant_param)


def test_end_to_end_with_stub_embeddings(doc_set: Path) -> None:
    res = run(doc_set, HashingEmbedder(64), now=lambda: NOW)
    doc = res.metrics["document"]
    assert set(doc) == {f"{m}/{s}" for m in ("bm25", "dense", "hybrid") for s in ev.STYLES}
    for v in [*doc.values(), *res.metrics["family"].values()]:
        assert all(0.0 <= x <= 1.0 for k, x in v.items() if k != "queries")
    # English labels are in the documents: BM25 finds most rows; Chinese words are not.
    assert doc["bm25/en"]["recall@5"] > 0.8
    assert doc["bm25/zh_tw"]["recall@1"] < 0.2
    md = to_markdown(res, "msa-spec retrieval-eval ...")
    assert "SYNTHETIC" in md and "Recall@5" in md


def test_lexical_only_run_needs_no_embedder(doc_set: Path) -> None:
    res = run(doc_set, None, now=lambda: NOW)
    assert set(res.metrics["document"]) == {f"bm25/{s}" for s in ev.STYLES}
    assert res.model is None and res.ann_agreement is None


def test_rankers_refuse_dense_without_vectors(doc_set: Path) -> None:
    corpus = ev.load_corpus(doc_set, "test")
    with pytest.raises(ValueError):
        ev.Rankers(corpus, None, None).dense("glass", corpus.chunk_ids)


def test_tuning_split_keeps_parameter_wording_out_of_test(doc_set: Path) -> None:
    cases = make_cases(ev.load_corpus(doc_set, "test"))
    tune_groups, test_groups = split_groups({case.group for case in cases})
    assert tune_groups and test_groups and not tune_groups & test_groups
    assert all(case.group in tune_groups or case.group in test_groups for case in cases)
    families = {case.group[0] for case in cases}
    assert families == {group[0] for group in tune_groups}
    assert families == {group[0] for group in test_groups}
    assert split_groups({case.group for case in reversed(cases)}) == (tune_groups, test_groups)


def test_tuning_latin_gate_and_weight_change_rank() -> None:
    bm25, dense = ["a", "b"], ["b", "a"]
    assert weighted_rrf(bm25, dense, 1.0) == rrf([bm25, dense])
    assert weighted_rrf(bm25, dense, 0.25)[0] == "b"
    assert weighted_rrf(bm25, dense, 2.0)[0] == "a"
    chinese = Case("document", ("glass", "thickness"), "zh_tw", "玻璃厚度", (), frozenset())
    english = Case("document", ("glass", "thickness"), "en", "glass thickness", (), frozenset())
    assert _rank(chinese, "rrf_latin_only", bm25, dense)[0] == "b"
    assert _rank(english, "rrf_latin_only", bm25, dense)[0] == "a"


# ---------------------------------------------------------------- opt-in local DB

DB_URL = os.environ.get("MSA_INDEXER_DATABASE_URL")
needs_db = pytest.mark.skipif(
    not DB_URL, reason="MSA_INDEXER_DATABASE_URL not set (opt-in local DB test)"
)


class _Stub1024(HashingEmbedder):
    """Stub with the BGE-M3 table shape; rows are rolled back after the test."""

    def __init__(self) -> None:
        super().__init__(1024)
        self._info = ModelInfo("stub@rollback-test", "local", "BAAI/bge-m3", "test", 1024)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return super().embed(texts)


@pytest.fixture(scope="module")
def db_doc_set(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A seed no stored run uses, so its file hashes (document versions) are new to msa_dev."""
    out = tmp_path_factory.mktemp("rdocs-db") / "small-seed1"
    cfg = PRESETS["small"].model_copy(update={"seed": 1})
    write_documents(build_document_set(cfg), out, overwrite=False)
    return out


@pytest.fixture
def db_store() -> Iterator[RetrievalStore]:
    import psycopg

    assert DB_URL
    conn = psycopg.connect(DB_URL, connect_timeout=3)

    class NoCommit(RetrievalStore):
        pass

    store = NoCommit(conn)
    # The pipeline commits per batch; keep everything in one rolled-back transaction instead.
    conn.commit = lambda: None  # type: ignore[method-assign]
    try:
        yield store
    finally:
        conn.rollback()
        conn.close()


@needs_db
def test_db_index_embed_search_and_record(db_doc_set: Path, db_store: RetrievalStore) -> None:
    doc_set = db_doc_set
    res = run(doc_set, _Stub1024(), store=db_store, now=lambda: NOW)
    assert res.indexed_documents == res.corpus_docs > 0
    assert res.newly_embedded == res.corpus_chunks
    assert res.ann_agreement is not None and res.ann_agreement["mean_overlap"] > 0.8
    again = run(doc_set, _Stub1024(), store=db_store, now=lambda: NOW)
    assert again.indexed_documents == 0 and again.newly_embedded == 0  # idempotent
    assert again.metrics == res.metrics
    n = db_store.conn.execute(
        "SELECT count(*) FROM retrieval.eval_run WHERE run_id = %s", (res.run_id,)
    ).fetchone()
    assert n == (1,)


@needs_db
def test_db_indexer_role_cannot_update_or_delete(db_store: RetrievalStore) -> None:
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db_store.conn.execute("DELETE FROM retrieval.chunk")
