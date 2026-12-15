from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from conftest import budget
from llm_gateway.budget import BudgetConfig
from llm_gateway.estimator import Utf8ByteEstimator
from llm_gateway.pricing import ModelKind, PriceTable, default_price_table_path

CONFIG = Path(__file__).resolve().parents[1] / "config"


def test_example_budget_parses() -> None:
    cfg = BudgetConfig.from_toml(CONFIG / "budget.example.toml")
    assert cfg.global_lifetime_usd == Decimal("4.50")
    assert cfg.global_lifetime_usd < Decimal(5)  # headroom under the US$5 ceiling


@pytest.mark.parametrize(
    "overrides",
    [
        {"global_lifetime_usd": Decimal(0)},
        {"per_request_max_usd": Decimal("2.00")},  # above global daily
        {"global_daily_usd": Decimal("9.00")},  # above lifetime
        {"reservation_safety_multiplier": Decimal("0.9")},
        {"max_attempts": 0},
    ],
)
def test_invalid_budget_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        budget(**overrides)


def test_price_table_contents() -> None:
    table = PriceTable.from_toml(default_price_table_path())
    luna = table.get("gpt-6-luna")
    emb = table.get("text-embedding-3-small")
    assert luna is not None and luna.kind is ModelKind.TEXT
    assert emb is not None and emb.kind is ModelKind.EMBEDDING
    assert table.get("text-embedding-3-large") is None  # not allowed until a decision triggers it


def test_price_table_rejects_duplicates(tmp_path: Path) -> None:
    text = default_price_table_path().read_text(encoding="utf-8")
    luna_block = text[
        text.index("[[models]]") : text.index("[[models]]", text.index("[[models]]") + 1)
    ]
    path = tmp_path / "dup.toml"
    path.write_text(text + "\n" + luna_block, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        PriceTable.from_toml(path)


def test_estimator_is_conservative_for_cjk_and_ascii() -> None:
    est = Utf8ByteEstimator()
    assert est.estimate("") == 0
    assert est.estimate("透光率") >= 3  # at least one token per CJK character
    english = "The transmittance of the tempered glass shall be at least 91.5 percent."
    assert est.estimate(english) >= len(english) // 4  # above the ~4 chars/token average
