"""SPEC v3 retrieval evaluation (MVP step 4): chunking, gold rows, metrics (SYNTHETIC only).

The end-to-end test uses the hashing stub embedder: it checks the pipeline, not retrieval
quality. BGE-M3 runs need the optional extra and the local model and are not part of CI.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from spec_compliance.retrieval.embedding import HashingEmbedder
from spec_compliance.retrieval.spec_v3_eval import (
    METHODS,
    STRATEGIES,
    STYLES,
    WINDOW_OVERLAP,
    WINDOW_TOKENS,
    _metrics,
    chunk_rows,
    evaluate,
    gold_rows,
)
from spec_compliance.v3.reader import Document, Row, _assign_sections
from synthetic_data.spec_v3.build import build_corpus


def _doc() -> Document:
    doc = Document("t", "pdf")
    spec: list[tuple[str, list[str], bool]] = [
        ("heading", ["Purchase specification"], False),
        ("heading", ["3 Optical requirements"], False),
        ("table", ["Characteristic", "Requirement"], True),
        ("table", ["Solar transmittance", "≥ 93.5 %"], False),
        ("table", ["Fe2O3", "≤ 120 ppm"], False),
        ("heading", ["4 Mechanical requirements"], False),
        ("text", ["Surface compressive stress shall be at least 90 MPa."], False),
    ]
    for i, (kind, cells, header) in enumerate(spec):
        level = 1 if i == 0 else 2
        doc.rows.append(
            Row(
                i,
                cells,
                kind,
                page=1 if i < 5 else 2,
                table=1 if kind == "table" else None,
                is_header=header,
                level=level if kind == "heading" else 0,
            )
        )
    _assign_sections(doc)
    return doc


def test_chunking_strategies() -> None:
    doc = _doc()
    a = chunk_rows(doc, "A_ROW")
    assert len(a) == 4  # headings are not chunks; their text is the path prefix
    row = next(c for c in a if "Fe2O3" in c.text)
    assert "3 Optical requirements" in row.text and "Characteristic | Requirement" in row.text
    b = chunk_rows(doc, "B_SECTION")
    assert [sorted(c.rows) for c in b] == [[2, 3, 4], [6]]
    c = chunk_rows(doc, "C_WINDOW")
    assert len(c) == 1 and c[0].rows == frozenset({2, 3, 4, 6})


def test_window_overlap() -> None:
    doc = Document("t", "pdf")
    doc.rows = [Row(i, [f"w{i}a w{i}b w{i}c w{i}d"], "text", page=1) for i in range(300)]
    _assign_sections(doc)
    c = chunk_rows(doc, "C_WINDOW")
    assert len(c) == 4  # 1,200 words, window 400, step 300
    assert len(c[0].rows & c[1].rows) == WINDOW_OVERLAP // 4
    assert all(ch.tokens <= WINDOW_TOKENS for ch in c)


def test_gold_rows_from_truth_locations() -> None:
    doc = _doc()
    table_fact: dict[str, Any] = {
        "pages": [1],
        "upper": "120",
        "locations": [
            {
                "anchor": {"kind": "table_row", "row": "Fe2O3", "table": None},
                "section": ["Purchase specification", "3 Optical requirements"],
            }
        ],
    }
    assert gold_rows(doc, table_fact, ["Fe2O3"]) == frozenset({4})
    prose_fact: dict[str, Any] = {
        "pages": [2],
        "lower": "90",
        "locations": [{"anchor": {"kind": "paragraph"}, "section": ["4 Mechanical requirements"]}],
    }
    assert gold_rows(doc, prose_fact, []) == frozenset({6})  # by the value text
    wrong_page = dict(table_fact, pages=[2])
    assert gold_rows(doc, wrong_page, ["Fe2O3"]) == frozenset()


def test_metrics_rank_and_token_budget() -> None:
    size = {"a": 300, "b": 300, "c": 1500}
    m = _metrics(["a", "b", "c"], {"b"}, size)
    assert m["hit@1"] == 0.0 and m["hit@3"] == 1.0 and m["mrr"] == 0.5
    assert m["tokens_to_hit"] == 600
    assert m["hit@512tok"] == 0.0 and m["hit@1024tok"] == 1.0
    big = _metrics(["c", "a"], {"c"}, size)  # a single chunk larger than the budget
    assert big["hit@1"] == 1.0 and big["hit@1024tok"] == 0.0 and big["hit@2048tok"] == 1.0


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("rag") / "corpus"
    build_corpus(out, seed=11, genres=("SUPPLIER_DATASHEET", "COA_OR_CERT"))
    return out


def test_evaluate_end_to_end_with_stub(corpus: Path) -> None:
    emb = HashingEmbedder(64)
    report = evaluate(
        corpus, corpus / "truth/ctq_register.json", emb.embed, model="hashing@test", workers=2
    )
    assert report["evidence_class"] == "SYNTHETIC"
    assert report["labelled_facts"] > 0
    assert report["labelled_facts"] + report["unlabelled_facts"] == report["located_facts"]
    combos = {(r["strategy"], r["method"], r["query"]) for r in report["results"]}
    assert combos == {(s, m, q) for s in STRATEGIES for m in METHODS for q in STYLES}
    for r in report["results"]:
        g = r["groups"]["overall=all"]
        assert g["queries"] == report["labelled_facts"]
        assert 0.0 <= g["hit@1"] <= g["hit@5"] <= g["hit@10"] <= 1.0
        assert any(k.startswith("format=") for k in r["groups"])
    again = evaluate(
        corpus, corpus / "truth/ctq_register.json", emb.embed, model="hashing@test", workers=1
    )
    assert again["results"] == report["results"]  # deterministic


def test_export_and_precomputed_vectors_round_trip(corpus: Path, tmp_path: Path) -> None:
    import hashlib
    import json

    import numpy as np

    from spec_compliance.retrieval.spec_v3_eval import PrecomputedEmbedder, export_texts

    out = tmp_path / "export"
    meta = export_texts([(corpus, corpus / "truth/ctq_register.json")], out, workers=2)
    data = (out / "texts.jsonl").read_bytes()
    assert meta["texts_sha256"] == hashlib.sha256(data).hexdigest()
    texts = [json.loads(line)["text"] for line in data.decode().splitlines()]
    stub = HashingEmbedder(64)
    np.save(out / "vectors.npy", np.asarray(stub.embed(texts), dtype=np.float32))
    vmeta = {"model": "stub", "revision": "0", "device": "cpu", "dimensions": 64}
    (out / "vectors_meta.json").write_text(json.dumps(vmeta | {"texts_sha256": "x"}))
    with pytest.raises(ValueError, match="different texts"):
        PrecomputedEmbedder(out)
    (out / "vectors_meta.json").write_text(
        json.dumps(vmeta | {"texts_sha256": meta["texts_sha256"]})
    )
    pre = PrecomputedEmbedder(out)
    reg = corpus / "truth/ctq_register.json"
    a = evaluate(corpus, reg, pre.embed, model=pre.model_key, workers=2)

    def stub32(xs: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = np.asarray(stub.embed(xs), dtype=np.float32).tolist()
        return out

    b = evaluate(corpus, reg, stub32, model="stub", workers=2)
    assert a["results"] == b["results"]  # precomputed vectors give the same ranking
    with pytest.raises(KeyError):
        pre.embed(["a text that was never exported"])
    with pytest.raises(FileExistsError):
        export_texts([(corpus, reg)], out)


def test_value_tokens_match_on_number_boundaries() -> None:
    from spec_compliance.retrieval.spec_v3_eval import _value_in

    assert _value_in("2", "Shelf life 2 months")
    assert not _value_in("2", "Material - GB/T 29848 EPE")
    assert not _value_in("valid IEC 62", "valid IEC 62790 and UL certificate")
    assert _value_in("0,50", "thickness 0.50 mm")
    assert _value_in("SYN-PS-AF-001", "as per SYN-PS-AF-001, latest revision")
    assert not _value_in("", "anything")
