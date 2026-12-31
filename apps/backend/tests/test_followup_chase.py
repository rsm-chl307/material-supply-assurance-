"""The calls of flow A and of the example. All data are SYNTHETIC."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from followup_contracts import PromisedDate, PromiseSource

from msa_backend.followup.app import create_app

BASE = "/api/followup"
DEMO = Path(
    os.environ.get("MSA_FOLLOWUP_DEMO")
    or Path(__file__).parents[3] / "data/synthetic/followup-demo"
)
NEEDS = (
    "工單號,料號,需求日,應發量,已發量,單位\nWO-1,M-1,2027/3/4,10,0,PCS\nWO-1,M-2,2027/3/4,1,0,PCS\n"
)
ORDERS = "採購單號,項次,交期序,料號,廠商代號,訂購量,單位,預交日\nPO-1,1,1,M-1,S-1,10,PCS,2027/3/2\n"
STOCK = "料號,倉別,庫存數量,單位\nM-1,A03,0,PCS\nM-2,A03,5,PCS\n"


def client_for(root: Path, demo: Path | None = None) -> TestClient:
    return TestClient(create_app(root, demo=demo), headers={"X-Followup": "1"})


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return client_for(tmp_path / "data")


def import_day(client: TestClient, day: str, orders: str = ORDERS, stock: str = STOCK) -> Any:
    files: dict[str, Any] = {}
    for kind, text in (("needs", NEEDS), ("orders", orders), ("stock", stock)):
        answer = client.post(
            f"{BASE}/imports/{kind}",
            params={"filename": f"C:\\x\\{kind}.csv"},
            content=text.encode(),
        )
        assert answer.status_code == 200, answer.text
        preview = answer.json()
        assert preview["name"] == f"{kind}.csv"
        files[kind] = {
            "mapping": {f["name"]: f["column"] for f in preview["fields"]},
            "exported_at": f"{day}T07:30:00",
        }
    files["stock"]["warehouses"] = {"A03": "USABLE"}
    return client.post(f"{BASE}/imports/commit", json={"as_of": day, "files": files})


def test_the_preview_uses_nothing_and_asks_for_the_warehouse(client: TestClient) -> None:
    preview = client.post(f"{BASE}/imports/stock", content=STOCK.encode("cp950")).json()
    assert preview["warehouses"] == {"A03": None}
    assert [p["code"] for p in preview["problems"]] == ["WAREHOUSE_UNKNOWN"]
    assert preview["rows"] == 2 and preview["sample"][0] == ["M-1", "A03", "0", "PCS"]
    assert client.get(f"{BASE}/state").json()["as_of"] is None
    assert client.get(f"{BASE}/chase").json()["error"]["code"] == "nothing_imported"


def test_import_list_and_remembered_choices(client: TestClient) -> None:
    answer = import_day(client, "2027-03-01")
    assert answer.status_code == 200, answer.text
    assert answer.json()["items"] == [] and answer.json()["data_origin"] == "UNVERIFIED"
    preview = client.post(f"{BASE}/imports/stock", content=STOCK.encode()).json()
    assert preview["warehouses"] == {"A03": "USABLE"}

    late = import_day(client, "2027-03-02", ORDERS.replace("2027/3/2", "2027/3/5")).json()
    assert [(i["material_id"], i["state"], i["times_later"]) for i in late["items"]] == [
        ("M-1", "NEW", 1)
    ]
    again = import_day(client, "2027-03-02", ORDERS.replace("2027/3/2", "2027/3/5")).json()
    assert again == late  # the same day twice changes nothing
    assert client.get(f"{BASE}/chase", params={"day": "2027-03-01"}).json()["items"] == []
    assert client.get(f"{BASE}/chase/history").json() == [
        {"as_of": "2027-03-01", "stop_count": 0, "undetermined_count": 0},
        {"as_of": "2027-03-02", "stop_count": 1, "undetermined_count": 0},
    ]


def test_a_commit_needs_three_files_and_every_warehouse(client: TestClient) -> None:
    body = {"as_of": "2027-03-01", "files": {}}
    answer = client.post(f"{BASE}/imports/commit", json=body)
    assert (answer.status_code, answer.json()["error"]["code"]) == (409, "file_missing")
    files: dict[str, Any] = {}
    for kind, text in (("needs", NEEDS), ("orders", ORDERS), ("stock", STOCK)):
        fields = client.post(f"{BASE}/imports/{kind}", content=text.encode()).json()["fields"]
        files[kind] = {"mapping": {f["name"]: f["column"] for f in fields}}
    body["files"] = files
    answer = client.post(f"{BASE}/imports/commit", json=body)
    assert answer.json()["error"]["code"] == "warehouses_undecided"
    assert answer.json()["error"]["details"] == [{"file": "stock", "name": "A03"}]
    assert client.get(f"{BASE}/state").json()["days"] == []


def test_doubtful_files_are_reported(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    more = "".join(f"PO-9,{n},1,M-2,S-1,1,PCS,2027/3/9\n" for n in range(1, 9))
    result = import_day(client, "2027-03-02", ORDERS + more).json()
    assert [(p["code"], p["used"]) for p in result["problems"]] == [("ROWS_VERY_DIFFERENT", True)]


def test_a_count_and_a_date_by_phone(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    counted = {"material_id": "M-2", "counted_qty": "0", "counted_by": "王"}
    items = client.put(f"{BASE}/counts", json=counted).json()["items"]
    assert [(i["material_id"], i["counted"]) for i in items] == [("M-2", True)]
    assert client.delete(f"{BASE}/counts/M-2").json()["items"] == []
    assert client.put(f"{BASE}/counts", json={**counted, "material_id": "X"}).status_code == 404

    told = {"po_id": "PO-1", "line_no": 1, "schedule_no": 1, "promised_date": "2027-03-09"}
    item = client.post(f"{BASE}/promises", json={**told, "by": "王"}).json()["items"][0]
    assert (item["material_id"], item["stop_date"]) == ("M-1", "2027-03-04")
    assert item["next_delivery"]["not_yet_in_erp"] is True
    wrong = {**told, "line_no": 7, "by": "王"}
    assert client.post(f"{BASE}/promises", json=wrong).status_code == 404
    past = {**told, "promised_date": "2027-02-01", "by": "王"}
    assert client.post(f"{BASE}/promises", json=past).status_code == 422

    # The count ends with the next export, which still differs; the date by phone stays.
    client.put(f"{BASE}/counts", json=counted)
    result = import_day(client, "2027-03-02").json()
    assert [(i["material_id"], i["counted"], i["solved_reason"]) for i in result["items"]] == [
        ("M-1", False, None),
        ("M-2", False, "STOCK_CORRECTED"),
    ]
    assert [p["code"] for p in result["problems"]] == ["COUNT_DIFFERS"]


def test_settings_and_the_stop_date_for_replies(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data")
    client = TestClient(app, headers={"X-Followup": "1"})
    assert app.state.followup_stop_date("M-1", []) is None
    import_day(client, "2027-03-01")
    extra = PromisedDate(
        po_id="PO-1",
        line_no=1,
        known_on=date(2027, 3, 1),
        promised_date=date(2027, 3, 9),
        source=PromiseSource.SUPPLIER_REPLY,
    )
    assert app.state.followup_stop_date("M-1", []) is None
    assert app.state.followup_stop_date("M-1", [extra]) == date(2027, 3, 4)
    assert client.get(f"{BASE}/chase").json()["items"] == []  # nothing was stored

    settings = client.get(f"{BASE}/settings").json()
    result = client.put(f"{BASE}/settings", json={**settings, "inspection_workdays": 3}).json()
    assert [i["material_id"] for i in result["items"]] == ["M-1"]


def test_export(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    csv_file = client.get(f"{BASE}/chase/export", params={"format": "csv"})
    assert csv_file.content.startswith(b"\xef\xbb\xbf")
    assert "chase-list-2027-03-01.csv" in csv_file.headers["content-disposition"]
    assert client.get(f"{BASE}/chase/export").content.startswith(b"PK")


def test_a_change_needs_the_header_and_a_bounded_file(client: TestClient) -> None:
    answer = client.post(f"{BASE}/imports/stock", content=b"x", headers={"X-Followup": "0"})
    assert answer.status_code == 403
    assert client.post(f"{BASE}/imports/stock", content=b"x" * 10_485_761).status_code == 413
    assert client.delete(f"{BASE}/data", headers={"X-Followup": "0"}).status_code == 403


def test_the_example_loads(tmp_path: Path) -> None:
    if not (DEMO / "manifest.json").exists():
        pytest.skip("the example folder data/synthetic/followup-demo is not on this computer")
    client = client_for(tmp_path / "data", DEMO)
    state = client.post(f"{BASE}/demo").json()
    assert state["demo"] and state["as_of"] == "2027-01-07" and len(state["days"]) == 4
    assert client.get(f"{BASE}/demo/messages").json()
    for left in range(state["demo_days_left"] - 1, -1, -1):
        assert client.post(f"{BASE}/demo/next-day").json()["demo_days_left"] == left
    assert client.get(f"{BASE}/chase").json()["data_origin"] == "SYNTHETIC"
    assert client.post(f"{BASE}/demo/next-day").json()["error"]["code"] == "demo_finished"
    # The user's files do not mix with the example.
    refused = import_day(client, "2027-03-01")
    assert refused.json()["error"]["code"] == "demo_loaded"
    assert client.delete(f"{BASE}/data").json()["days"] == []


def test_without_the_example_folder(client: TestClient) -> None:
    assert client.post(f"{BASE}/demo").json()["error"]["code"] == "demo_missing"
    import_day(client, "2027-03-01")
    assert client.get(f"{BASE}/demo/messages").json() == []
