from __future__ import annotations

from pathlib import Path

import pytest

from spec_compliance.v3 import read_cache
from spec_compliance.v3.reader import read_document


def test_cache_returns_the_same_document_and_follows_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "a.csv"
    file.write_text("Property,Value\nWidth,1134 mm\n", "utf-8")
    monkeypatch.setenv(read_cache.ENV, str(tmp_path / "cache"))
    fresh = read_document(file)
    assert read_cache.read_for_benchmark(file) == fresh
    with monkeypatch.context() as m:
        m.setattr(read_cache, "read_document", lambda _: pytest.fail("not read from the cache"))
        assert read_cache.read_for_benchmark(file) == fresh
    file.write_text("Property,Value\nWidth,1200 mm\n", "utf-8")
    assert "1200 mm" in read_cache.read_for_benchmark(file).rows[1].text


def test_cache_is_off_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(read_cache.ENV, raising=False)
    file = tmp_path / "a.csv"
    file.write_text("Property,Value\n", "utf-8")
    read_cache.read_for_benchmark(file)
    assert list(tmp_path.iterdir()) == [file]
