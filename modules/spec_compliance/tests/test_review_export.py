"""Local review page export (SYNTHETIC corpus built for the test)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spec_compliance.assessment.benchmark import run
from spec_compliance.assessment.review_export import export
from spec_compliance.assessment.view import locate
from synthetic_data.spec_v3.build import build_corpus

WORDS = [
    {"text": t, "x0": x, "x1": x + 20.0, "top": y, "bottom": y + 8.0}
    for y, line in ((10.0, "Thickness mm 2.0"), (30.0, "Bow % 0.19"), (50.0, "Iron ppm 113"))
    for x, t in zip((10.0, 60.0, 90.0), line.split(), strict=True)
]


def test_locate_finds_the_quoted_line() -> None:
    assert locate(WORDS, "Bow % 0.19") == [10.0, 30.0, 110.0, 38.0]
    assert locate(WORDS, "nothing here") is None
    assert locate(WORDS, "") is None


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("review") / "corpus"
    build_corpus(out, seed=7, genres=("SUPPLIER_DATASHEET", "BUYER_IQC_STANDARD"))
    return out


def test_export_and_benchmark(corpus: Path, tmp_path: Path) -> None:
    register = corpus / "truth/ctq_register.json"
    records = [json.loads(x) for x in (corpus / "truth/documents.jsonl").open(encoding="utf-8")]
    supplier = next(r["doc_id"] for r in records if r["genre"] == "SUPPLIER_DATASHEET")
    buyer = next(r["doc_id"] for r in records if r["genre"] == "BUYER_IQC_STANDARD")
    export(corpus, register, [supplier], tmp_path)
    text = (tmp_path / "data.js").read_text("utf-8")
    assert "<" not in text  # cannot close a script element
    data = json.loads(text.removeprefix("window.SPEC_REVIEW=").rstrip().removesuffix(";"))
    (doc,) = data["documents"]
    assert data["evidence_class"] == "SYNTHETIC"
    assert all((tmp_path / i["src"]).is_file() for i in doc["images"].values())
    cited = [f for f in doc["findings"] if (f["extraction"] or {}).get("citation")]
    assert cited
    assert all(f["extraction"]["citation"]["section"] is not None for f in cited)
    with pytest.raises(ValueError, match="not a supplier document"):
        export(corpus, register, [buyer], tmp_path)
    with pytest.raises(ValueError, match="unknown documents"):
        export(corpus, register, ["NOPE"], tmp_path)
    report = run(corpus, register, workers=2)
    total = report["results"]["overall"]["all"]
    assert report["documents"] == sum(r["genre"] == "SUPPLIER_DATASHEET" for r in records)
    assert total["false_pass"] == 0
    assert total["decided_correctly"] > 0


def test_locate_tells_repeated_sentences_apart_by_their_number() -> None:
    def line(top: float, text: str) -> list[dict[str, object]]:
        return [
            {"text": w, "x0": 10.0 * i, "x1": 10.0 * i + 8, "top": top, "bottom": top + 8}
            for i, w in enumerate(text.split())
        ]

    rows = line(10, "We ship goods with 9 min.; goods with only min. 7 are put aside.")
    rows += line(40, "We ship goods with 7% min.; goods with only min. 5% are put aside.")
    for quote, top in (("We ship goods with 9 min.", 10), ("We ship goods with 7% min.", 40)):
        box = locate(rows, quote)
        assert box is not None and box[1] == top
