"""The figures of the meeting mode, against small examples worked out by hand."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from test_followup_erp import BASE, client_for, pipeline  # noqa: F401  (a fixture)

from msa_backend.followup.meeting_routes import capacity_page, production_page, supplier_page

TODAY = date(2027, 1, 12)  # a Tuesday


def receipt(day: date, late: int | None, supplier: str = "S1") -> dict[str, Any]:
    return {
        "supplier_no": supplier,
        "supplier_name": None,
        "receipt_date": day,
        "days_late_first": late,
    }


def test_suppliers() -> None:
    recent = [receipt(date(2027, 1, 5), late) for late in (0, 4, 2)]
    before = [receipt(date(2026, 11, 10), late) for late in (-1, 0, 0)]
    too_old = [receipt(date(2026, 9, 1), 30)]
    no_date = [receipt(date(2027, 1, 5), None)]
    late_order = {"supplier_id": "S2", "supplier_name": "Two", "first_due_date": date(2027, 1, 4)}
    page = supplier_page(TODAY, recent + before + too_old + no_date, [late_order])
    assert (page["on_time"], page["receipts"]) == (1, 3)
    assert (page["on_time_before"], page["receipts_before"]) == (3, 3)
    assert page["not_judged"] == 1
    first, second = page["rows"]
    assert first["supplier_name"] == "S1"
    assert (first["average_days_late"], first["change"]) == (2.0, -0.667)
    # Nothing received, but something late: listed, and without an invented share.
    assert (second["supplier_name"], second["late_and_open"]) == ("Two", 1)
    assert second["average_days_late"] is None and second["change"] is None


def test_production() -> None:
    def work(day: date, planned: int | None, good: int | None) -> dict[str, Any]:
        numbers = {"planned_qty": planned, "good_qty": good, "scrap_qty": None}
        return {"work_date": day, "work_center": "A", "work_center_name": "One", **numbers}

    days = [
        work(date(2027, 1, 4), 100, 80),
        work(date(2027, 1, 8), None, 10),
        work(date(2027, 1, 11), 50, 50),
        work(TODAY, 70, None),  # today is not over, so it is no shortfall
    ]
    page = production_page(TODAY, days)
    assert page["last_week"]["planned"] == 100 and page["last_week"]["good"] == 90
    assert page["last_week_centers"] == [{"work_center_name": "One", "planned": 100, "good": 90}]
    assert page["weeks"][-1]["planned"] == 50 and not page["weeks"][-1]["complete"]


def test_capacity_does_not_show_unplanned_weeks_as_free() -> None:
    def week(day: int, needed: str, available: str | None) -> dict[str, Any]:
        return {
            "work_center": "A",
            "work_center_name": "One",
            "week_start": date(2027, 1, day),
            "needed_hours": Decimal(needed),
            "overdue_hours": Decimal(0),
            "available_hours": None if available is None else Decimal(available),
        }

    page = capacity_page([week(11, "60", "40"), week(18, "10", None), week(25, "0", "40")])
    assert [w["use"] for w in page["weeks"]] == [1.5, None]


def test_the_meeting_shows_the_figures_of_the_shortage_list(
    tmp_path: Path,
    pipeline: None,  # noqa: F811
) -> None:
    client = client_for(tmp_path, erp=True)
    client.post(f"{BASE}/demo")
    client.post(f"{BASE}/demo/day", json={"day": "2027-01-15"})
    meeting = client.get(f"{BASE}/meeting").json()
    chase = client.get(f"{BASE}/chase").json()
    stops = [i for i in chase["items"] if i["state"] != "SOLVED"]
    material = meeting["material"]
    assert [i["material_id"] for i in material["items"]] == [i["material_id"] for i in stops]
    assert material["soon"] == len([i for i in stops if i["stop_date"] <= chase["near_end"]])
    assert len(material["undetermined"]) == len(chase["undetermined"])
    for point in meeting["points"] + meeting["more_points"]:
        assert point["count"] == len(point["items"]) > 0
    # The present scenario is the list itself.
    present = meeting["scenarios"]["rows"][0]
    listed = {i["material_id"] for i in stops}
    assert {(s["material_id"], s["stop_date"]) for s in present["stops"]} == {
        (i["material_id"], i["stop_date"]) for i in stops
    }
    assert present["work_orders"] == material["work_orders"]
    assert present["soon"] == material["soon"]
    # An order at risk for a missing material names a material of the list.
    for order in meeting["customers"]["rows"]:
        assert {m["material_id"] for m in order["materials"]} <= listed

    earlier = client.get(f"{BASE}/meeting", params={"day": "2027-01-07"}).json()
    assert earlier["as_of"] == "2027-01-07"


def test_without_the_pipeline(tmp_path: Path) -> None:
    answer = client_for(tmp_path, erp=False).get(f"{BASE}/meeting")
    assert answer.status_code == 409
    assert answer.json()["error"]["code"] == "erp_not_connected"
