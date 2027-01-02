"""The production trial on the simulated ERP: without a change it must equal the meeting mode."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_followup_erp import BASE, MART, client_for, pipeline  # noqa: F401  (a fixture)

from msa_backend.followup.trial_routes import LineStop, calculate, read_plan


def key(row: dict[str, Any]) -> tuple[str, int]:
    return row["so_no"], row["line_no"]


def example(tmp_path: Path, day: str = "2027-01-14") -> TestClient:
    client = client_for(tmp_path, erp=True)
    client.post(f"{BASE}/demo")
    if day != "2027-01-14":
        client.post(f"{BASE}/demo/day", json={"day": day})
    return client


def post(client: TestClient, **change: Any) -> dict[str, Any]:
    answer = client.post(f"{BASE}/trial", json=change)
    assert answer.status_code == 200, answer.text
    return cast(dict[str, Any], answer.json())


def test_without_a_change_it_equals_the_meeting_on_every_morning(
    tmp_path: Path,
    pipeline: None,  # noqa: F811
) -> None:
    client = client_for(tmp_path, erp=True)
    days = client.post(f"{BASE}/demo").json()["demo_days"]
    client.post(f"{BASE}/demo/day", json={"day": days[-1]})
    store = cast(FastAPI, client.app).state.followup_store
    at_risk = 0
    for day in days:
        meeting = client.get(f"{BASE}/meeting", params={"day": day}).json()
        in_meeting = {key(r): r["reason"] for r in meeting["customers"]["rows"] if r["reason"]}
        morning = date.fromisoformat(day)
        trial = calculate(store, morning, read_plan(MART, morning), None)
        assert {key(r): r["reason"] for r in trial["late"]} == in_meeting, day
        assert trial["newly_late"] == 0 and trial["materials"] == [] and trial["orders"] > 0
        at_risk += len(in_meeting)
    assert at_risk > 0
    assert len(days) == 30


def test_a_longer_stop_never_lets_orders_leave_sooner(
    tmp_path: Path,
    pipeline: None,  # noqa: F811
) -> None:
    store = cast(FastAPI, example(tmp_path).app).state.followup_store
    morning = date(2027, 1, 14)
    plan = read_plan(MART, morning)
    for line in ("WC-A", "WC-B", "WC-T"):
        late_days = 0
        for last in (14, 16, 18, 21, 25):
            change = LineStop(
                kind="STOP", line=line, first_day=morning, last_day=date(2027, 1, last)
            )
            result = calculate(store, morning, plan, change)
            total = sum(r["days_late"] for r in result["late"])
            assert total >= late_days
            late_days = total
        assert late_days > 0


def test_the_three_changes(tmp_path: Path, pipeline: None) -> None:  # noqa: F811
    client = example(tmp_path)
    options = client.get(f"{BASE}/trial/options").json()
    assert {line["line"] for line in options["lines"]} == {"WC-A", "WC-B", "WC-T"}

    # SO-00084: its last work order is planned for Sunday 1/17, so it can leave on Monday 1/18.
    order = {"so_no": "SO-00084", "line_no": 1}
    assert post(client, kind="EARLIER", new_date="2027-01-18", **order)["newly_late"] == 0
    sooner = post(client, kind="EARLIER", new_date="2027-01-15", **order)
    (late,) = [r for r in sooner["late"] if r["new"]]
    assert key(late) == ("SO-00084", 1) and late["reason"] == "PLANNED_TOO_LATE"
    assert late["ready"] == "2027-01-18" and late["days_late"] == 3

    more = post(client, kind="MORE", pieces=2000, **order)
    (late,) = [r for r in more["late"] if key(r) == ("SO-00084", 1)]
    assert late["new"] and late["days_late"] > 0
    assert more["added"]["line"] == "組裝一線" and more["moved_work_orders"] == 0

    stop = {"kind": "STOP", "line": "WC-A", "first_day": "2027-01-14", "last_day": "2027-01-20"}
    stopped = post(client, **stop)
    assert stopped["moved_work_orders"] > 0 and stopped["newly_late"] > 0
    assert all("組裝一線" in r["lines"] for r in stopped["late"] if r["new"] and not r["materials"])

    # Kept for the meeting only when asked, and taken out again.
    assert client.get(f"{BASE}/trial/meeting").json() == {"kept": None}
    client.post(f"{BASE}/trial/meeting", json=stop)
    assert client.get(f"{BASE}/trial/meeting").json() == {"kept": stopped}
    client.delete(f"{BASE}/trial/meeting")
    assert client.get(f"{BASE}/trial/meeting").json() == {"kept": None}


def test_what_cannot_be_calculated_is_refused(tmp_path: Path, pipeline: None) -> None:  # noqa: F811
    client = example(tmp_path)
    order = {"so_no": "SO-00084", "line_no": 1}
    cases: list[tuple[dict[str, Any], int, str]] = [
        (
            {"kind": "MORE", "so_no": "SO-X", "line_no": 1, "pieces": 1},
            404,
            "customer_order_unknown",
        ),
        ({"kind": "MORE", "pieces": 90_000, **order}, 409, "calendar_too_short"),
        ({"kind": "EARLIER", "new_date": "2027-03-01", **order}, 422, "date_not_earlier"),
        (
            {"kind": "STOP", "line": "WC-A", "first_day": "2027-01-20", "last_day": "2027-01-18"},
            422,
            "days_not_possible",
        ),
    ]
    for change, status, code in cases:
        answer = client.post(f"{BASE}/trial", json=change)
        assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)
