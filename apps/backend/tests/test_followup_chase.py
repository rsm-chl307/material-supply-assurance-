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
from msa_backend.followup.store import FollowupStore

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


def import_day(
    client: TestClient,
    day: str,
    orders: str = ORDERS,
    stock: str = STOCK,
    needs: str = NEEDS,
    confirm_empty: bool = False,
) -> Any:
    files: dict[str, Any] = {}
    for kind, text in (("needs", needs), ("orders", orders), ("stock", stock)):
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
    files["orders"]["confirm_empty"] = confirm_empty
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
    assert [(p["file"], p["code"], p["used"]) for p in result["problems"]] == [
        ("needs", "SAME_FILE_AS_BEFORE", True),
        ("orders", "ROWS_VERY_DIFFERENT", True),
        ("stock", "SAME_FILE_AS_BEFORE", True),
    ]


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

    # The next export disagrees with the count: the smaller one counts until somebody decides.
    client.put(f"{BASE}/counts", json=counted)
    result = import_day(client, "2027-03-02").json()
    states = {i["material_id"]: (i["counted"], i["state"]) for i in result["items"]}
    assert states == {"M-1": (False, "UNCHANGED"), "M-2": (True, "UNCHANGED")}
    conflicts = [
        (c["material_id"], c["counted_qty"], c["erp_qty"]) for c in result["count_conflicts"]
    ]
    assert conflicts == [("M-2", "0", "5")]
    assert [p["code"] for p in result["problems"]] == ["SAME_FILE_AS_BEFORE"] * 3


def conflicts_of(chase: Any) -> list[str]:
    return [c["material_id"] for c in chase["count_conflicts"]]


def test_a_count_conflict_ends_by_a_decision_or_by_an_equal_export(client: TestClient) -> None:
    counted = {"material_id": "M-2", "counted_qty": "0", "counted_by": "王"}
    import_day(client, "2027-03-01")
    client.put(f"{BASE}/counts", json=counted)
    assert conflicts_of(import_day(client, "2027-03-02").json()) == ["M-2"]
    assert [c["material_id"] for c in client.get(f"{BASE}/counts").json()] == ["M-2"]
    # It lasts over the next import too; the list of the day before still knows its count.
    assert conflicts_of(import_day(client, "2027-03-03").json()) == ["M-2"]
    old = client.get(f"{BASE}/chase", params={"day": "2027-03-02"}).json()
    assert conflicts_of(old) == ["M-2"]
    # The ERP is right. Importing the day again does not bring the question back.
    assert conflicts_of(client.delete(f"{BASE}/counts/M-2").json()) == []
    assert conflicts_of(import_day(client, "2027-03-03").json()) == []
    # Counted again: the person is right today, and the export of tomorrow agrees.
    chase = client.put(f"{BASE}/counts", json=counted).json()
    assert conflicts_of(chase) == []
    same = import_day(client, "2027-03-04", stock=STOCK.replace("M-2,A03,5", "M-2,A03,0")).json()
    assert conflicts_of(same) == [] and client.get(f"{BASE}/counts").json() == []


def test_a_date_for_a_part_says_what_happens_to_the_rest(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    told = {"po_id": "PO-1", "line_no": 1, "promised_date": "2027-03-02", "quantity": "4"}
    told["by"] = "王"
    refused = client.post(f"{BASE}/promises", json=told)
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "rest_missing")
    assert refused.json()["error"]["details"] == [{"remaining_qty": "6"}]

    item = client.post(f"{BASE}/promises", json={**told, "rest": "UNKNOWN"}).json()["items"][0]
    assert (item["missing_qty"], item["undated_qty"]) == ("6", "6")
    # The next call replaces the one before as a whole.
    later = {**told, "rest": {"promised_date": "2027-03-09"}}
    item = client.post(f"{BASE}/promises", json=later).json()["items"][0]
    parts = [(r["quantity"], r["promised_date"]) for r in item["receipts"]]
    assert parts == [("4", "2027-03-02"), ("6", "2027-03-09")]
    assert item["undated_qty"] == "0"
    ids = [p["reply_id"] for p in item["promises"] if p["source"] == "MANUAL"]
    assert ids == ["T-0001", "T-0002", "T-0002"]
    # The ERP still shows its old date the next day: the split of the call stays.
    item = import_day(client, "2027-03-02").json()["items"][0]
    assert [r["quantity"] for r in item["receipts"]] == ["4", "6"]
    # With the ERP date for the rest everything comes on the 2nd here.
    assert (
        client.post(f"{BASE}/promises", json={**told, "rest": "ERP_DATE"}).json()["items"][0][
            "state"
        ]
        == "SOLVED"
    )
    past = {**told, "rest": {"promised_date": "2027-02-01"}}
    assert client.post(f"{BASE}/promises", json=past).status_code == 422


def test_what_came_does_not_give_the_rest_a_date(client: TestClient) -> None:
    orders = "採購單號,項次,交期序,料號,廠商代號,訂購量,已交量,單位,預交日\n"
    import_day(client, "2027-03-01", orders + "PO-1,1,1,M-1,S-1,10,0,PCS,2027/3/2\n")
    told = {"po_id": "PO-1", "line_no": 1, "promised_date": "2027-03-02", "quantity": "4"}
    client.post(f"{BASE}/promises", json={**told, "rest": "UNKNOWN", "by": "王"})
    came = orders + "PO-1,1,1,M-1,S-1,10,4,PCS,2027/3/2\n"
    stock = STOCK.replace("M-1,A03,0", "M-1,A03,4")
    item = import_day(client, "2027-03-02", came, stock).json()["items"][0]
    assert (item["missing_qty"], item["undated_qty"], item["receipts"]) == ("6", "6", [])


def test_a_file_that_is_cut_off(client: TestClient) -> None:
    more = "".join(f"WO-9,M-2,2027/3/{n},0,0,PCS\n" for n in range(10, 15))
    import_day(client, "2027-03-01", ORDERS.replace("3/2", "3/9"), needs=NEEDS + more)
    short = NEEDS.splitlines()[0] + "\nWO-1,M-2,2027/3/4,1,0,PCS\n"
    preview = client.post(f"{BASE}/imports/needs", content=short.encode()).json()
    assert [(p["code"], p["detail"]) for p in preview["problems"]] == [
        ("FILE_INCOMPLETE", "7 -> 1")
    ]
    result = import_day(client, "2027-03-02", needs=short).json()
    assert "FILE_INCOMPLETE" in [p["code"] for p in result["problems"]]
    assert [(i["state"], i["solved_reason"]) for i in result["items"]] == [
        ("SOLVED", "FILE_INCOMPLETE")
    ]


def test_an_older_day_leaves_the_present_list(client: TestClient) -> None:
    import_day(client, "2027-03-03")
    answer = import_day(client, "2027-03-01").json()
    state = client.get(f"{BASE}/state").json()
    assert answer["as_of"] == state["as_of"] == "2027-03-03"
    assert answer["previous_as_of"] == "2027-03-01" and answer == client.get(f"{BASE}/chase").json()
    assert state["days"] == ["2027-03-01", "2027-03-03"]


def test_a_file_can_be_taken_back_and_the_export_time_typed(client: TestClient) -> None:
    client.post(f"{BASE}/imports/stock", content=STOCK.encode())
    client.post(f"{BASE}/imports/needs", content=NEEDS.encode())
    assert client.delete(f"{BASE}/imports/stock").json() == {"kinds": ["needs"]}
    assert client.delete(f"{BASE}/imports/stock").status_code == 200
    files = import_day(client, "2027-03-01").json()["files"]
    assert {f["exported_at"] for f in files} == {"2027-03-01T07:30:00+08:00"}


def test_a_typed_date_can_be_taken_back(client: TestClient) -> None:
    first = import_day(client, "2027-03-01", ORDERS.replace("3/2", "3/9")).json()
    assert first["items"][0]["stop_date"] == "2027-03-04" and first["entered_dates"] == []
    said = {"po_id": "PO-1", "line_no": 1, "by": "王"}
    client.post(f"{BASE}/promises", json={**said, "promised_date": "2027-03-03"})
    chase = client.post(f"{BASE}/promises", json={**said, "promised_date": "2027-03-02"}).json()
    # The material left the list; the date that did it can still be found. Only the newest counts.
    assert chase["items"] == []
    assert [(e["call_id"], e["material_id"]) for e in chase["entered_dates"]] == [("T-0002", "M-1")]
    chase = client.delete(f"{BASE}/promises/T-0002").json()
    assert [e["call_id"] for e in chase["entered_dates"]] == ["T-0001"]
    chase = client.delete(f"{BASE}/promises/T-0001").json()
    assert chase["items"] == first["items"] and chase["entered_dates"] == []
    for unknown in ("T-0001", "R-0001", "x"):
        again = client.delete(f"{BASE}/promises/{unknown}")
        assert (again.status_code, again.json()["error"]["code"]) == (404, "call_not_found")
    # An id is not used twice: a repeated DELETE never hits a newer call.
    chase = client.post(f"{BASE}/promises", json={**said, "promised_date": "2027-03-02"}).json()
    assert chase["entered_dates"][0]["call_id"] == "T-0003"


def test_taking_back_a_date_leaves_what_others_know(tmp_path: Path) -> None:
    client, store = client_for(tmp_path / "data"), FollowupStore(tmp_path / "data")
    import_day(client, "2027-03-01", ORDERS.replace("3/2", "3/9"))
    reply = PromisedDate(
        po_id="PO-1",
        line_no=1,
        known_on=date(2027, 3, 1),
        promised_date=date(2027, 3, 15),
        source=PromiseSource.SUPPLIER_REPLY,
        reply_id="R-0001",
    )
    store.add_promises([reply])
    said = {"po_id": "PO-1", "line_no": 1, "by": "王", "promised_date": "2027-03-10"}
    said |= {"quantity": "4", "rest": "UNKNOWN"}
    client.post(f"{BASE}/promises", json=said)
    item = client.delete(f"{BASE}/promises/T-0001").json()["items"][0]
    assert item["next_delivery"]["promised_date"] == "2027-03-15"  # the accepted reply again

    # Somebody typed the told date into the ERP: without the call, the ERP is newer than the reply.
    client.post(f"{BASE}/promises", json=said)
    chase = import_day(client, "2027-03-02", ORDERS.replace("3/2", "3/10")).json()
    assert [e["call_id"] for e in chase["entered_dates"]] == ["T-0002"]
    item = client.delete(f"{BASE}/promises/T-0002").json()["items"][0]
    assert (item["next_delivery"]["promised_date"], item["undated_qty"]) == ("2027-03-10", "0")


def test_importing_a_day_again_keeps_what_was_typed_since(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    changed = ORDERS.replace("3/2", "3/9")
    import_day(client, "2027-03-02", changed)
    said = {"po_id": "PO-1", "line_no": 1, "by": "王", "promised_date": "2027-03-03"}
    client.post(f"{BASE}/promises", json=said)
    chase = import_day(client, "2027-03-02", changed).json()
    assert [e["call_id"] for e in chase["entered_dates"]] == ["T-0001"]
    # A new date in the corrected file is newer than the call.
    chase = import_day(client, "2027-03-02", ORDERS.replace("3/2", "3/10")).json()
    assert chase["entered_dates"] == []


TWO = "採購單號,項次,料號,廠商代號,訂購量,單位,預交日\nPO-1,1,M-1,S-1,5,PCS,2027/3/2\n"
SECOND = "PO-1,1,M-1,S-1,10,PCS,2027/3/3\n"


def tell(client: TestClient) -> None:
    told = {"po_id": "PO-1", "line_no": 1, "schedule_no": 2, "promised_date": "2027-03-19"}
    assert client.post(f"{BASE}/promises", json={**told, "by": "王"}).status_code == 200


def test_a_phoned_date_stays_with_its_delivery_without_schedule_numbers(
    client: TestClient,
) -> None:
    import_day(client, "2027-03-01", TWO + SECOND)
    tell(client)
    only_second = TWO.splitlines()[0] + "\n" + SECOND
    for _ in range(2):  # importing the day again keeps the number too
        item = import_day(client, "2027-03-02", only_second).json()["items"][0]
        assert item["stop_date"] == "2027-03-04"
        delivery = item["next_delivery"]
        assert (delivery["schedule_no"], delivery["promised_date"]) == (2, "2027-03-19")


def test_a_new_delivery_never_takes_a_number_that_was_used(client: TestClient) -> None:
    import_day(client, "2027-03-01", TWO + SECOND)
    tell(client)
    import_day(client, "2027-03-02", TWO)  # the second is gone
    third = "PO-1,1,M-1,S-1,5,PCS,2027/3/26\n"
    result = import_day(client, "2027-03-03", TWO + third).json()
    receipts = result["items"][0]["receipts"]
    assert [(r["schedule_no"], r["promised_date"]) for r in receipts] == [
        (1, "2027-03-02"),
        (3, "2027-03-26"),
    ]


def test_an_empty_file_is_not_an_empty_list(client: TestClient) -> None:
    needs, orders, stock = (t.splitlines()[0] + "\n" for t in (NEEDS, ORDERS, STOCK))
    preview = client.post(f"{BASE}/imports/needs", content=needs.encode()).json()
    assert [p["code"] for p in preview["problems"]] == ["NO_ROWS"]
    for kind, files in {
        "needs": {"needs": needs},
        "stock": {"stock": stock},
        "orders": {"orders": orders},
    }.items():
        confirmed = kind != "orders"  # a confirmation helps only for the orders
        answer = import_day(client, "2027-03-01", confirm_empty=confirmed, **files)
        assert answer.status_code == 422
        assert answer.json()["error"]["code"] == "no_rows"
        assert answer.json()["error"]["details"] == [{"file": kind}]
    assert client.get(f"{BASE}/state").json()["days"] == []
    result = import_day(client, "2027-03-01", orders=orders, confirm_empty=True).json()
    assert [i["next_party"] for i in result["items"]] == ["PURCHASE_REQUEST"]


def test_the_file_of_yesterday_is_noticed(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    result = import_day(client, "2027-03-02", stock=STOCK.replace("M-2,A03,5", "M-2,A03,4")).json()
    assert [(p["file"], p["code"], p["detail"], p["used"]) for p in result["problems"]] == [
        ("needs", "SAME_FILE_AS_BEFORE", "needs.csv: 2027-03-01", True),
        ("orders", "SAME_FILE_AS_BEFORE", "orders.csv: 2027-03-01", True),
    ]


def test_active_counts(client: TestClient) -> None:
    import_day(client, "2027-03-01")
    assert client.get(f"{BASE}/counts").json() == []
    client.put(
        f"{BASE}/counts", json={"material_id": "M-1", "counted_qty": "50", "counted_by": "王"}
    )
    assert [c["material_id"] for c in client.get(f"{BASE}/counts").json()] == ["M-1"]
    client.delete(f"{BASE}/counts/M-1")
    assert client.get(f"{BASE}/counts").json() == []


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


def test_a_day_of_the_example_can_be_chosen(tmp_path: Path) -> None:
    if not (DEMO / "manifest.json").exists():
        pytest.skip("the example folder data/synthetic/followup-demo is not on this computer")
    client = client_for(tmp_path / "data", DEMO)
    early = client.post(f"{BASE}/demo/day", json={"day": "2027-01-12"})
    assert early.json()["error"]["code"] == "demo_not_loaded"
    state = client.post(f"{BASE}/demo").json()
    assert len(state["demo_days"]) == 10 and state["demo_days"][0] == "2027-01-04"
    first = client.get(f"{BASE}/chase").json()

    state = client.post(f"{BASE}/demo/day", json={"day": "2027-01-12"}).json()
    assert state["as_of"] == "2027-01-12" and state["days"] == state["demo_days"][:7]
    # An earlier day is looked at; the data stay at the latest day.
    assert client.post(f"{BASE}/demo/day", json={"day": "2027-01-07"}).json() == state
    before = client.get(f"{BASE}/chase", params={"day": "2027-01-07"}).json()
    assert before["items"] == first["items"]
    unknown = client.post(f"{BASE}/demo/day", json={"day": "2027-01-09"})
    assert unknown.json()["error"]["code"] == "day_unknown"
