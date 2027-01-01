"""The ERP pipeline as source: the same shortage list as from the three files (ADR-072)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from msa_backend.followup.app import create_app, create_local_app

BASE = "/api/followup"
MART = os.environ.get("MSA_ERP_DEMO_MART_URL", "")  # before conftest clears the variables
SYNTHETIC = Path(__file__).parents[3] / "data/synthetic"
DEMO = SYNTHETIC / "followup-month"  # the realistic month; only the ERP has its data
CASES = SYNTHETIC / "followup-cases"  # ten mornings of March 2026 with planted cases, also as files


def client_for(root: Path, erp: bool, demo: Path = DEMO) -> TestClient:
    # The address holds a password, so it is no argument: pytest prints those of a failed test.
    mart = MART if erp else None
    return TestClient(create_app(root, demo=demo, mart=mart), headers={"X-Followup": "1"})


@pytest.fixture
def pipeline() -> None:
    folders = [folder / "manifest.json" for folder in (DEMO, CASES)]
    if not MART or not all(path.exists() for path in folders):
        pytest.skip("MSA_ERP_DEMO_MART_URL is not set or an example folder is missing")
    days = [day for path in folders for day in json.loads(path.read_text("utf-8"))["days"]]
    try:
        with psycopg.connect(MART, connect_timeout=3) as conn:
            loaded = {str(row[0]) for row in conn.execute("SELECT as_of FROM mart.day")}
    except psycopg.OperationalError:
        pytest.skip("msa_erp_demo does not answer")
    if not set(days) <= loaded:
        pytest.skip("not every morning is in msa_erp_demo (msa-erp days)")


def comparable(chase: dict[str, Any]) -> dict[str, Any]:
    """Without what must differ: file names, row numbers and how a problem is worded."""
    chase = {**chase, "files": None, "generated_at": None}
    for key in ("import_problems", "problems"):
        chase.pop(key, None)
    chase["undetermined"] = [
        {**u, "problems": sorted({p["code"] for p in u["problems"]})} for u in chase["undetermined"]
    ]
    return chase


def test_the_same_list_from_both_sources(tmp_path: Path, pipeline: None) -> None:
    from_files = client_for(tmp_path / "files", erp=False, demo=CASES)
    from_erp = client_for(tmp_path / "erp", erp=True, demo=CASES)
    days = from_files.post(f"{BASE}/demo").json()["demo_days"]
    assert from_erp.post(f"{BASE}/demo").json()["as_of"] == "2026-03-05"
    for client in (from_files, from_erp):
        last = client.post(f"{BASE}/demo/day", json={"day": days[-1]})
        assert last.json()["as_of"] == days[-1]
    stops = 0
    for day in days:
        lists = [
            client.get(f"{BASE}/chase", params={"day": day}).json()
            for client in (from_files, from_erp)
        ]
        assert comparable(lists[0]) == comparable(lists[1]), day
        stops += len(lists[1]["items"])
    assert stops > 50


def test_the_source_says_how_fresh_it_is(tmp_path: Path, pipeline: None) -> None:
    client = client_for(tmp_path, erp=True)
    client.post(f"{BASE}/demo")
    source = client.get(f"{BASE}/source").json()
    assert source["kind"] == "ERP" and source["reachable"]
    assert source["last_run"]["last_attempt_status"] == "SUCCEEDED"
    # Of the morning that is shown, although the database has later ones.
    assert source["last_run"]["as_of"] == "2027-01-14"
    assert source["runs"][0]["as_of"] == "2027-01-14"
    # The first read of 12 January failed and was repeated.
    assert [r["status"] for r in source["runs"]][:4] == [
        "SUCCEEDED",
        "SUCCEEDED",
        "SUCCEEDED",
        "FAILED",
    ]


def test_the_realistic_month(tmp_path: Path, pipeline: None) -> None:
    client = client_for(tmp_path, erp=True)
    assert client.post(f"{BASE}/demo").json()["as_of"] == "2027-01-14"
    last = client.post(f"{BASE}/demo/day", json={"day": "2027-02-02"}).json()
    assert last["demo_days_left"] == 0
    assert "2027-02-04" in client.get(f"{BASE}/settings").json()["holidays"]
    counts = []
    for day in last["demo_days"]:
        chase = client.get(f"{BASE}/chase", params={"day": day}).json()
        stops = [i for i in chase["items"] if i["stop_date"]]
        assert all(i["stop_date"] > day for i in stops)
        for item in stops:
            advice = item["recommendation"]
            assert 1 <= len(advice["options"]) <= 3
            assert float(advice["buy_qty"]) > float(advice["safety_stock"])
        counts.append((len([i for i in stops if i["stop_date"] <= chase["near_end"]]), len(stops)))
    assert [week for week, _ in counts].count(0) >= 13
    assert max(month for _, month in counts) <= 6


def test_a_database_that_does_not_answer(tmp_path: Path) -> None:
    nowhere = "postgresql://nobody:secret-word@127.0.0.1:1/msa_erp_demo"
    app = create_app(tmp_path, demo=DEMO, mart=nowhere)
    client = TestClient(app, headers={"X-Followup": "1"})
    assert client.get(f"{BASE}/source").json() == {"kind": "ERP", "reachable": False}
    if (DEMO / "manifest.json").exists():
        answer = client.post(f"{BASE}/demo")
        assert answer.status_code == 503 and answer.json()["error"]["code"] == "erp_unreachable"
        assert "secret-word" not in answer.text


def test_the_data_are_there_at_the_start(
    tmp_path: Path, pipeline: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MSA_FOLLOWUP_ROOT", str(tmp_path))
    monkeypatch.setenv("MSA_FOLLOWUP_DEMO", str(DEMO))
    monkeypatch.setenv("MSA_ERP_DEMO_MART_URL", MART)
    headers = {"X-Followup": "1"}
    client = TestClient(create_local_app(), headers=headers)
    assert client.get(f"{BASE}/state").json()["as_of"] == "2027-01-14"
    client.post(f"{BASE}/demo/day", json={"day": "2027-01-16"})

    # A later start keeps the work, and an unreachable database deletes nothing.
    monkeypatch.setenv("MSA_ERP_DEMO_MART_URL", "postgresql://x:y@127.0.0.1:1/msa_erp_demo")
    client = TestClient(create_local_app(), headers=headers)
    assert client.post(f"{BASE}/demo").status_code == 503
    assert client.get(f"{BASE}/state").json()["as_of"] == "2027-01-16"


def test_without_the_pipeline_files_are_the_source(tmp_path: Path) -> None:
    assert client_for(tmp_path, erp=False).get(f"{BASE}/source").json() == {"kind": "FILES"}
