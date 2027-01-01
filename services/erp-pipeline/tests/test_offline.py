"""What can be checked without a database."""

from __future__ import annotations

import re
import runpy
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from conftest import DAY, Tables, write_day
from erp_pipeline.cli import day_folders, main
from erp_pipeline.database import TABLES, Refused, connect
from erp_pipeline.run import SQL_FOLDER, STEPS
from erp_pipeline.simulate import simulate
from erp_pipeline.status import WORDS

VERSIONS = Path(__file__).parents[1] / "migrations" / "versions"


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://user:secret-word@127.0.0.1/msa_dev",
        "postgresql://user:secret-word@127.0.0.1/msa_erp_demo_copy",
        "postgresql://user:secret-word@127.0.0.1",
        "not an address secret-word",
    ],
)
def test_other_databases_are_refused(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_ERP_DEMO_SIM_URL", url)
    with pytest.raises(Refused) as refused:
        connect("MSA_ERP_DEMO_SIM_URL")
    assert "secret-word" not in str(refused.value)


def test_commands_without_an_address_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MSA_ERP_DEMO_SIM_URL", raising=False)
    monkeypatch.delenv("MSA_ERP_DEMO_PIPELINE_URL", raising=False)
    (tmp_path / "2001-02-05").mkdir()
    assert main(["run"]) == 2
    assert main(["status"]) == 2
    assert main(["simulate", "--source", str(tmp_path), "--day", "2001-02-05"]) == 2
    assert main(["days", "--source", str(tmp_path), "--until", "2001-02-05"]) == 2
    assert main(["days", "--source", str(tmp_path), "--until", "2001-02-04"]) == 2
    assert "is not set" in capsys.readouterr().err


def test_day_folders_in_order_and_only_days(tmp_path: Path) -> None:
    for name in ("2001-02-06", "2001-02-05", "2001-02-07", "notes", "20010204"):
        (tmp_path / name).mkdir()
    (tmp_path / "manifest.json").write_text("{}")
    assert day_folders(tmp_path, date(2001, 2, 6)) == [date(2001, 2, 5), date(2001, 2, 6)]


def test_missing_file_is_refused_before_the_database_is_touched(
    tmp_path: Path, tables: Tables
) -> None:
    write_day(tmp_path, tables)
    (tmp_path / "2001-02-05" / "stock.csv").unlink()
    with pytest.raises(Refused, match="no file for stock"):
        simulate(cast(Any, None), tmp_path, DAY)


def test_every_source_table_is_loaded_checked_and_typed() -> None:
    source = runpy.run_path(str(VERSIONS / "0001_erp_source.py"))["TABLES"]
    later = runpy.run_path(str(VERSIONS / "0006_realistic_month.py"))
    in_source = re.findall(r"CREATE TABLE erp\.(\w+)", source + later["TABLES"])
    typed = [*runpy.run_path(str(VERSIONS / "0002_ops_raw_staging.py"))["TYPED"], *later["TYPED"]]
    assert sorted(later["SOURCE_TABLES"].split()) == sorted(TABLES)  # each has its log
    assert sorted(TABLES) == sorted(in_source) == sorted(typed)

    inserts = re.findall(r"INSERT INTO staging\.(\w+)", (SQL_FOLDER / "03_typed.sql").read_text())
    assert sorted(inserts) == sorted(TABLES)
    keys = re.findall(r"\('(\w+)', +ARRAY", (SQL_FOLDER / "01_clean.sql").read_text())
    assert sorted(keys) == sorted(TABLES)


def test_every_problem_code_has_words() -> None:
    codes: set[str] = set()
    for step in STEPS:
        codes |= set(re.findall(r"'([A-Z]+_[A-Z_]+)'", (SQL_FOLDER / step).read_text()))
    assert codes - {"IN_PROCESS"} == set(WORDS)
