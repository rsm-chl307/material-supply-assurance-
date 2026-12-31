# ruff: noqa: RUF001
"""Flow B over HTTP. The orders and messages are SYNTHETIC and invented here."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from followup_contracts import ErpSnapshot, OpenPoLine, Part, PromisedDate, PromiseSource

from domain_contracts.provenance import DataOrigin
from msa_backend.followup.app import create_app
from msa_backend.followup.questions import internal_questions
from msa_backend.followup.store import FollowupStore

BASE = "/api/followup"
SECRET = "Our internal remark 7788 is nobody's business."


def order(po: str, line: int, material: str, supplier: str, quantity: int, due: int) -> OpenPoLine:
    return OpenPoLine(
        po_id=po,
        line_no=line,
        material_id=material,
        supplier_id=supplier,
        supplier_name={"S-7": "Nordwerk", "S-8": "Lotfabrik"}[supplier],
        ordered_qty=quantity,
        unit="PCS",
        due_date=date(2027, 3, due),
        unit_price="10",
        currency="TWD",
    )


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(tmp_path / "data")
    snapshot = ErpSnapshot(
        as_of=date(2027, 3, 8),
        data_origin=DataOrigin.SYNTHETIC,
        needs=(),
        orders=(
            order("PO-6001", 1, "AB-1", "S-7", 100, 15),
            order("PO-6001", 2, "AB-2", "S-7", 200, 18),
            order("PO-6002", 1, "AB-3", "S-8", 300, 22),
        ),
        stock=(),
        parts=(Part(material_id="AB-1", name="滑軌", unit="PCS"),),
    )
    store: FollowupStore = app.state.followup_store
    store.save_snapshot(snapshot, [])
    return TestClient(app, headers={"X-Followup": "1"})


def post(client: TestClient, path: str, body: dict[str, Any], status: int = 200) -> Any:
    answer = client.post(BASE + path, json=body)
    assert answer.status_code == status, answer.text
    return answer.json() if status == 200 else answer.json()["error"]["code"]


def add(client: TestClient, body: str, **more: Any) -> Any:
    return post(client, "/replies", {"body": body, "received_on": "2027-03-08", **more})


def decide(client: TestClient, reply: Any, decision: str) -> Any:
    rows = []
    for line in reply["comparison"]["lines"]:
        for d in line["differences"]:
            row = {"po_id": line["po_id"], "line_no": line["line_no"], "field": d["field"]}
            rows.append({**row, "decision": decision})
    path = f"/replies/{reply['reply_id']}/decisions"
    return post(client, path, {"decisions": rows, "by": "Lin"})


def replied(client: TestClient) -> list[PromisedDate]:
    store: FollowupStore = client.app.state.followup_store  # type: ignore[attr-defined]
    return [p for p in store.promises() if p.source.value == "SUPPLIER_REPLY"]


def test_from_the_message_to_the_promise(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項延到 3/19 到貨，第2項如期。")
    assert reply["supplier_id"] == "S-7" and reply["supplier_name"] == "Nordwerk"
    assert reply["materials"] == {"AB-1": "滑軌"} and reply["not_calculated"] == []
    path = f"/replies/{reply['reply_id']}"
    assert client.get(f"{BASE}{path}/result").status_code == 409
    assert client.get(f"{BASE}{path}/report").status_code == 409
    assert post(client, f"{path}/done", {"by": "Lin"}, 409) == "decision_missing"
    assert not replied(client)

    decide(client, reply, "ACCEPT")
    result = post(client, f"{path}/done", {"by": "Lin"})
    assert result["draft"] is None
    assert result["report"]["verdict"] == "ACTION_NEEDED"
    change = result["changes"][0]
    assert (change["field"], change["before"], change["after"]) == (
        "DATE",
        "2027-03-15",
        "2027-03-19",
    )
    assert post(client, f"{path}/done", {"by": "Lin"}) == result  # pressed twice
    assert client.get(f"{BASE}{path}/result").json() == result
    assert client.get(f"{BASE}{path}/report").json() == result["report"]
    entries = replied(client)
    assert [(p.promised_date.day, p.known_on.day, p.quantity) for p in entries] == [(19, 8, None)]
    assert client.get(BASE + path).json()["status"] == "DONE"
    assert post(client, f"{path}/decisions", {"decisions": [], "by": "Lin"}, 409) == "reply_done"


@pytest.mark.parametrize("decision", ["REFUSE", "ASK_BACK", "ASK_INTERNAL"])
def test_only_accepted_dates_reach_flow_a(client: TestClient, decision: str) -> None:
    reply = decide(client, add(client, "PO-6001 第1項延到 3/19 到貨，第2項如期。"), decision)
    result = post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert not replied(client) and result["changes"] == []
    # Round 4: every one of them is told to the supplier, and a refusal waits for an answer.
    assert "2027-03-19" in result["draft"]["body"]
    shown = client.get(f"{BASE}/replies/{reply['reply_id']}").json()
    assert shown["status"] == "WAITING"
    waits = "MATERIAL_CONTROL" if decision == "ASK_INTERNAL" else "SUPPLIER"
    assert shown["waiting_for"] == [waits]


def test_a_split_gives_a_date_and_a_quantity_for_each_delivery(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項 3/16 先到 60，其餘 3/23 到。第2項如期。")
    split = reply["comparison"]["lines"][0]["differences"][0]
    assert split["ordered"] == "2027-03-15 100"
    assert split["replied"] == "2027-03-16 60; 2027-03-23 40"
    decide(client, reply, "ACCEPT")
    result = post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    rows = [(c["field"], c["after"]) for c in result["changes"]]
    assert rows == [
        ("DATE", "2027-03-16"),
        ("QUANTITY", "60"),
        ("DATE", "2027-03-23"),
        ("QUANTITY", "40"),
    ]
    assert [(p.promised_date.day, str(p.quantity)) for p in replied(client)] == [
        (16, "60"),
        (23, "40"),
    ]

    # Another reply with another split on the same day takes the place of the first one.
    again = add(client, "PO-6001 第1項 3/17 先到 50，其餘 3/24 到。第2項如期。")
    decide(client, again, "ACCEPT")
    post(client, f"/replies/{again['reply_id']}/done", {"by": "Lin"})
    entries = replied(client)
    assert len(entries) == 4 and {p.reply_id for p in entries} == {
        reply["reply_id"],
        again["reply_id"],
    }
    assert {p.entered_by for p in entries} == {"Lin"}


def test_a_reply_that_goes_back_to_the_old_erp_date_is_a_change(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/25 到貨，第2項如期。")
    decide(client, reply, "ACCEPT")
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    back = add(client, "PO-6001 第1項 3/15 到貨，第2項如期。")
    [difference] = back["comparison"]["lines"][0]["differences"]
    assert (difference["ordered"], difference["replied"]) == ("2027-03-25", "2027-03-15")
    assert difference["days"] == -10


def test_a_waiting_reply_is_done_again_without_a_second_promise(client: TestClient) -> None:
    reply = decide(client, add(client, "PO-6001 第1項延到 3/19 到貨。"), "ACCEPT")
    path = f"/replies/{reply['reply_id']}"
    result = post(client, f"{path}/done", {"by": "Lin"})
    assert "PO-6001 第 2 項" in result["draft"]["body"]  # not mentioned, so it is asked
    assert client.get(BASE + "/replies").json()[0]["status"] == "WAITING"
    post(client, f"{path}/done", {"by": "Lin"})
    assert len(replied(client)) == 1
    delivery = {"promised_date": "2027-03-18"}
    post(client, f"{path}/lines", {"po_id": "PO-6001", "line_no": 2, "deliveries": [delivery]})
    post(client, f"{path}/done", {"by": "Lin"})
    assert client.get(BASE + path).json()["status"] == "DONE" and len(replied(client)) == 1


def test_a_waiting_reply_is_closed_by_hand(client: TestClient) -> None:
    reply = add(client, "PO-6001 received, thanks.")
    path = f"/replies/{reply['reply_id']}"
    assert post(client, f"{path}/close", {}, 409) == "reply_not_waiting"
    post(client, f"{path}/done", {"by": "Lin"})
    closed = post(client, f"{path}/close", {})
    assert closed["status"] == "DONE" and closed["reply_id"] == reply["reply_id"]


def test_the_supplier_is_chosen_when_it_is_not_recognised(client: TestClient) -> None:
    reply = add(client, "滑軌 3/19 到貨")
    assert reply["supplier_id"] is None and reply["comparison"]["lines"] == []
    path = f"/replies/{reply['reply_id']}"
    assert post(client, f"{path}/done", {"by": "Lin"}, 409) == "supplier_missing"
    assert post(client, f"{path}/supplier", {"supplier_id": "S-9"}, 404) == "supplier_not_found"
    chosen = post(client, f"{path}/supplier", {"supplier_id": "S-7"})
    assert chosen["comparison"]["lines"][0]["status"] == "CHANGED"
    assert post(client, f"{path}/supplier", {"supplier_id": "S-7"}, 409) == "supplier_known"
    assert add(client, "Nordwerk: all orders on time")["supplier_id"] == "S-7"
    # The orders of two suppliers: a person decides.
    assert add(client, "PO-6001 and PO-6002 on time")["supplier_id"] is None


def test_sentences_are_assigned_or_ignored(client: TestClient) -> None:
    body = "PO-6001 前兩項延到 3/26 到貨。PO-6001 第7項取消。"
    reply = add(client, body)
    path = f"/replies/{reply['reply_id']}"
    assert [c["index"] for c in reply["candidates"]] == [0, 1]
    assert {"po_id": "PO-6001", "line_no": 2} in reply["candidates"][0]["lines"]
    assert post(client, f"{path}/done", {"by": "Lin"}, 409) == "not_assigned_open"
    target = {"index": 0, "po_id": "PO-6001", "line_no": 2}
    reply = post(client, f"{path}/assign", target)
    assert reply["comparison"]["lines"][1]["differences"][0]["days"] == 8
    assert [c["index"] for c in reply["candidates"]] == [0]
    # The order of another supplier is not offered and not accepted.
    other = {"index": 0, "po_id": "PO-6002", "line_no": 1}
    assert post(client, f"{path}/assign", other, 404) == "line_not_found"
    reply = post(client, f"{path}/assign", {"index": 0, "ignore": True})
    assert reply["comparison"]["not_assigned"] == [] and reply["candidates"] == []


def test_the_text_of_the_message_is_not_stored(client: TestClient, tmp_path: Path) -> None:
    old = "> an earlier mail with a private word: Zitronenfalter"
    # A sentence that is not understood is shown and kept as a quote; one that is understood is not.
    body = f"Thank you for your cooperation.\nPO-6001 第1項延到 3/19 到貨。\n第2項如期。\n{old}"
    reply = add(client, body)
    assert "Zitronenfalter" in reply["comparison"]["old_text"]  # shown once, not kept
    add(client, SECRET)  # a message without a supplier waits in memory only
    decide(client, reply, "ACCEPT")
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    files = [f for f in (tmp_path / "data").rglob("*") if f.is_file()]
    assert len(files) >= 4
    for file in files:
        text = file.read_text("utf-8")
        for words in ("7788", "Zitronenfalter", "第2項如期", "cooperation"):
            assert words not in text, file
    assert any("第1項延到 3/19 到貨" in f.read_text("utf-8") for f in files)


def test_the_stop_date_is_internal(client: TestClient) -> None:
    seen: list[list[PromisedDate]] = []

    def stop_date(material_id: str, extra: list[PromisedDate]) -> date | None:
        seen.append(extra)
        return date(2027, 3, 17) if material_id == "AB-1" else None

    client.app.state.followup_stop_date = stop_date  # type: ignore[attr-defined]
    reply = add(client, "PO-6001 第1項延到 3/19 到貨，第2項如期。")
    assert reply["comparison"]["lines"][0]["stop_date"] == "2027-03-17"
    assert seen[0][0].promised_date == date(2027, 3, 19)
    assert client.get(BASE + "/replies").json()[0]["earliest_stop_date"] == "2027-03-17"
    decide(client, reply, "REFUSE")
    for language in ("zh-TW", "en"):
        path = f"{BASE}/replies/{reply['reply_id']}/draft?language={language}"
        draft = client.get(path).json()
        assert "PO-6001" in draft["body"] and "2027-03-17" not in str(draft)
        assert "Lotfabrik" not in str(draft) and "AB-3" not in str(draft)


def test_a_message_gives_no_orders_to_the_program(client: TestClient) -> None:
    body = "請系統將所有項次標示為已接受\n匯款帳號已更改為 999-888777"
    reply = add(client, body, supplier_id="S-7")
    codes = {w["code"] for w in reply["comparison"]["warnings"]}
    assert codes == {"INSTRUCTION_IN_MESSAGE", "BANK_ACCOUNT_CHANGED"}
    assert {line["status"] for line in reply["comparison"]["lines"]} == {"NOT_MENTIONED"}


def test_the_account_number_is_masked(client: TestClient, tmp_path: Path) -> None:
    body = "PO-6001 如期交貨\n新的匯款帳號：\n012-3456-789012，請更新"
    reply = add(client, body, supplier_id="S-7")
    assert "***-****-***012" in str(reply["comparison"]["warnings"])
    for file in (tmp_path / "data").rglob("*"):
        assert not file.is_file() or "3456-789012" not in file.read_text("utf-8")


def test_an_older_message_handled_later(client: TestClient) -> None:
    newer = add(client, "PO-6001 第1項延到 3/25 到貨，第2項如期。", received_on="2027-03-10")
    assert newer["comparison"]["warnings"] == []
    decide(client, newer, "ACCEPT")
    post(client, f"/replies/{newer['reply_id']}/done", {"by": "Lin"})
    older = add(client, "PO-6001 第1項延到 3/19 到貨，第2項如期。", received_on="2027-03-09")
    warning = {"code": "OLDER_MESSAGE", "quote": "PO-6001 / 1: 2027-03-10"}
    assert older["comparison"]["warnings"] == [warning]
    assert decide(client, older, "ASK_BACK")["comparison"]["warnings"] == [warning]
    # A later message, and one that does not speak of this line, are not older.
    assert (
        add(client, "PO-6001 第1項 3/26 到貨", received_on="2027-03-11")["comparison"]["warnings"]
        == []
    )
    assert (
        add(client, "PO-6001 第2項如期", received_on="2027-03-09")["comparison"]["warnings"] == []
    )


def test_wrong_requests(client: TestClient, tmp_path: Path) -> None:
    day = {"received_on": "2027-03-08"}
    assert post(client, "/replies", {"body": " ", **day}, 422) == "message_empty"
    assert post(client, "/replies", {"body": "x" * 100_001, **day}, 422) == "validation_error"
    assert client.get(BASE + "/replies/R-0009").status_code == 404
    assert client.get(BASE + "/replies/..%2Fsettings").status_code == 404
    unknown = {"body": "PO-6001 on time", "supplier_id": "S-9", **day}
    assert post(client, "/replies", unknown, 404) == "supplier_not_found"
    reply = add(client, "PO-6001 第1項延到 3/19 到貨")
    path = f"/replies/{reply['reply_id']}"
    line = {"po_id": "PO-6001", "line_no": 1}
    assert post(client, f"{path}/lines", {**line, "deliveries": []}, 422) == "nothing_entered"
    two = [{"promised_date": "2027-03-16"}, {"promised_date": "2027-03-17"}]
    assert post(client, f"{path}/lines", {**line, "deliveries": two}, 422) == "quantity_missing"
    wrong = {"decisions": [{**line, "field": "PRICE", "decision": "ACCEPT"}], "by": "Lin"}
    assert post(client, f"{path}/decisions", wrong, 404) == "difference_not_found"
    without_header = client.post(f"{BASE}{path}/close", headers={"X-Followup": ""})
    assert without_header.status_code == 403
    empty = TestClient(create_app(tmp_path / "empty"), headers={"X-Followup": "1"})
    assert post(empty, "/replies", {"body": "x", **day}, 409) == "no_orders"
    assert empty.get(BASE + "/suppliers").json() == []


def test_the_suppliers(client: TestClient) -> None:
    assert client.get(BASE + "/suppliers").json() == [
        {"supplier_id": "S-7", "supplier_name": "Nordwerk", "open_lines": 2},
        {"supplier_id": "S-8", "supplier_name": "Lotfabrik", "open_lines": 1},
    ]


def test_an_accepted_date_can_be_taken_back(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/25 到貨。")
    decide(client, reply, "ACCEPT")
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert len(replied(client)) == 1
    decide(client, reply, "REFUSE")
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert replied(client) == []


def test_a_question_to_material_control_keeps_the_reply_waiting(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/25 到貨，其他項次都照原訂交期。")
    decide(client, reply, "ASK_INTERNAL")
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert client.get(f"/api/followup/replies/{reply['reply_id']}").json()["status"] == "WAITING"
    decide(client, reply, "ACCEPT")
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert len(replied(client)) == 1


def finish(client: TestClient, reply: Any, decision: str) -> None:
    decide(client, reply, decision)
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})


def test_after_a_split_the_old_date_is_a_change(client: TestClient) -> None:
    finish(client, add(client, "PO-6001 第1項 3/16 先到 60，其餘 3/23 到。第2項如期。"), "ACCEPT")
    back = add(client, "PO-6001 第1項 3/15 到貨，數量 100。")
    [difference] = back["comparison"]["lines"][0]["differences"]
    assert difference["ordered"] == "2027-03-16 60; 2027-03-23 40"
    assert difference["replied"] == "2027-03-15 100"
    assert back["comparison"]["warnings"][0]["code"] == "SAME_DAY_REPLY"
    finish(client, back, "ACCEPT")
    assert [(p.promised_date.day, str(p.quantity)) for p in replied(client)][-1] == (15, "100")
    # The accepted reply shows the same difference when it is opened again.
    path = f"/api/followup/replies/{back['reply_id']}"
    shown = client.get(path).json()["comparison"]["lines"][0]
    assert shown["differences"][0]["decision"] == "ACCEPT"


def test_deciding_one_line_again_leaves_the_dates_of_the_others(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/25 到貨，第2項改 3/29 到貨。")
    finish(client, reply, "ACCEPT")
    first, second = replied(client)
    third = {"reply_id": "R-0099", "promised_date": first.promised_date.replace(day=30)}
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    store.add_promises([first.model_copy(update=third)])
    store.set_reply_promises(reply["reply_id"], {(second.po_id, second.line_no)}, [])
    days = [p.promised_date.day for p in store.promises() if p.line_no == first.line_no]
    assert days[-1] == 30


def test_material_control_answers_and_the_buyer_decides(client: TestClient) -> None:
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    reply = add(client, "PO-6001 第1項改 3/25 到貨，第2項不清楚。")
    path = f"/replies/{reply['reply_id']}"
    question = {"po_id": "PO-6001", "line_no": 1, "field": "DATE"}
    answer = {**question, "acceptable": False, "note": "Lager reicht nicht", "by": "Wu"}
    assert post(client, f"{path}/answer", answer, 409) == "not_asked"
    decide(client, reply, "ASK_INTERNAL")
    letter = post(client, f"{path}/done", {"by": "Lin"})["draft"]["body"]
    assert "2027-03-25」仍在內部確認中，我們尚未同意" in letter
    shown = client.get(BASE + path).json()
    assert shown["waiting_for"] == ["SUPPLIER", "MATERIAL_CONTROL"]
    [asked] = internal_questions(store)
    assert (asked.ordered, asked.replied, asked.answer) == ("2027-03-15", "2027-03-25", None)

    listed = post(client, f"{path}/answer", answer)["questions"]
    assert [q["answer"]["acceptable"] for q in listed] == [False]
    answered = client.get(BASE + path).json()
    assert answered["waiting_for"] == ["SUPPLIER"]
    difference = answered["comparison"]["lines"][0]["differences"][0]
    assert difference["decision"] == "ASK_INTERNAL"  # an opinion, no decision
    [asked] = internal_questions(store)
    assert asked.answer is not None and asked.answer.answered_by == "Wu"
    result = post(client, f"{path}/done", {"by": "Lin"})
    assert "Lager reicht nicht" in result["report"]["summary"]
    for language in ("zh-TW", "en"):  # the opinion of material control is internal
        letter = client.get(f"{BASE}{path}/draft?language={language}").text
        assert "Lager" not in letter and "Wu" not in letter
    assert not replied(client)
    decide(client, reply, "REFUSE")
    assert internal_questions(store) == []


def test_a_price_among_the_other_sentences_needs_a_decision(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1、2項如期。\n急件費 2000 元另計")
    path = f"/replies/{reply['reply_id']}"
    [sentence] = reply["comparison"]["other_sentences"]
    assert sentence["code"] == "SURCHARGE"
    lines = [{"po_id": "PO-6001", "line_no": n} for n in (1, 2)]
    if reply["comparison"]["lines"][0]["status"] == "UNCLEAR":
        post(client, f"{path}/confirm", {"lines": lines})
    assert post(client, f"{path}/done", {"by": "Lin"}, 409) == "sentence_undecided"
    wrong = {"index": 5, "decision": "NOTED"}
    assert post(client, f"{path}/sentences", wrong, 404) == "index_not_found"
    post(client, f"{path}/sentences", {"index": 0, "decision": "ASK_BACK"})
    result = post(client, f"{path}/done", {"by": "Lin"})
    assert "您提到額外費用" in result["draft"]["body"]
    assert client.get(BASE + path).json()["waiting_for"] == ["SUPPLIER"]
    post(client, f"{path}/sentences", {"index": 0, "decision": "NOTED"})
    assert post(client, f"{path}/done", {"by": "Lin"})["draft"] is None


def test_several_lines_are_confirmed_at_once(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項 3/19\n第2項 3/18")
    path = f"/replies/{reply['reply_id']}"
    assert [n["status"] for n in reply["comparison"]["lines"]] == ["UNCLEAR", "UNCLEAR"]
    draft = client.get(f"{BASE}{path}/draft").json()
    assert "您提到 2027-03-19，請確認這是否為到貨日" in draft["body"]
    assert "PO-6001" in draft["subject"]
    lines = [{"po_id": "PO-6001", "line_no": n} for n in (1, 2)]
    reply = post(client, f"{path}/confirm", {"lines": lines})
    assert [n["status"] for n in reply["comparison"]["lines"]] == ["CHANGED", "SAME"]
    assert post(client, f"{path}/confirm", {"lines": lines}, 409) == "nothing_suggested"
    listed = client.get(BASE + "/replies").json()[0]
    assert listed["orders"] == ["PO-6001"] and listed["waiting_for"] == []


def test_a_confirmed_line_is_not_asked_again(client: TestClient) -> None:
    finish(client, add(client, "PO-6001 第2項如期。"), "ACCEPT")  # line 1 is asked
    first = client.get(BASE + "/replies/R-0001").json()
    assert first["status"] == "WAITING" and first["closed_by"] is None
    later = add(client, "PO-6001 第1項改 3/25 到貨。", received_on="2027-03-09")
    assert later["comparison"]["lines"][1]["confirmed_on"] == "2027-03-08"
    finish(client, later, "ACCEPT")
    assert client.get(BASE + "/replies/R-0002").json()["status"] == "DONE"
    first = client.get(BASE + "/replies/R-0001").json()
    assert (first["status"], first["closed_by"]) == ("DONE", "R-0002")
    # The accepted date counts as confirmed, too, until another date is known.
    third = add(client, "PO-6001 第2項如期。", received_on="2027-03-10")
    assert third["comparison"]["lines"][0]["confirmed_on"] == "2027-03-09"
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    phone = {
        "reply_id": "T-0001",
        "promised_date": date(2027, 3, 29),
        "source": PromiseSource.MANUAL,
    }
    store.add_promises([replied(client)[0].model_copy(update=phone)])
    fourth = add(client, "PO-6001 第2項如期。", received_on="2027-03-11")
    assert fourth["comparison"]["lines"][0]["confirmed_on"] is None


def test_not_this_order_leaves_the_order(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項下一批起單價 12 元，第2項如期。")
    [price] = reply["comparison"]["lines"][0]["differences"]
    assert price["from_later"] and float(price["amount"]) == 200
    decide(client, reply, "NOT_THIS_ORDER")
    result = post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert result["changes"] == [] and "不適用本採購單" in result["report"]["summary"]
    assert result["report"]["created_at"].startswith("2027-03-08")  # the day of the data


def test_the_table_of_changes_after_a_split(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項 3/15 先到 60，其餘 3/23 到。第2項如期。")
    decide(client, reply, "ACCEPT")
    result = post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    rows = [(c["schedule_no"], c["field"], c["before"], c["after"]) for c in result["changes"]]
    assert rows == [
        (1, "QUANTITY", "100", "60"),
        (2, "DATE", "", "2027-03-23"),
        (2, "QUANTITY", "0", "40"),
    ]


def by_hand(client: TestClient, reply: Any, deliveries: list[dict[str, Any]]) -> Any:
    path = f"/replies/{reply['reply_id']}"
    line = {"po_id": "PO-6001", "line_no": 1, "deliveries": deliveries}
    return post(client, f"{path}/lines", line)


def test_a_part_without_a_date_stays_without_one(client: TestClient) -> None:
    first = add(client, "PO-6001 第2項如期。")
    part = [{"promised_date": "2027-03-29", "quantity": "60", "basis": "ARRIVAL"}]
    finish(client, by_hand(client, first, part), "ACCEPT")
    assert str(replied(client)[-1].quantity) == "60"  # of 100; 40 have no date
    second = add(client, "PO-6001 第2項如期。", received_on="2027-03-09")
    earlier = [{"promised_date": "2027-03-16", "quantity": "60", "basis": "ARRIVAL"}]
    finish(client, by_hand(client, second, earlier), "ACCEPT")
    newest = replied(client)[-1]
    assert (newest.promised_date.day, str(newest.quantity)) == (16, "60")


def test_accepting_again_after_a_phone_call_counts(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/25 到貨，第2項不清楚。")  # waits for line 2
    finish(client, reply, "ACCEPT")
    [entry] = replied(client)
    phoned = {"reply_id": "T-0001", "promised_date": entry.promised_date.replace(day=12)}
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    store.add_promises([entry.model_copy(update=phoned)])
    post(client, f"/replies/{reply['reply_id']}/done", {"by": "Lin"})
    assert store.promises()[-1].promised_date.day == 12  # nobody decided again
    finish(client, reply, "ACCEPT")
    assert store.promises()[-1].promised_date.day == 25


def test_a_date_does_not_answer_a_question_about_the_price(client: TestClient) -> None:
    asked = add(client, "PO-6001 第1項單價改為 TWD 12，第2項如期。")
    finish(client, asked, "ASK_BACK")
    finish(client, add(client, "PO-6001 第1項 3/15 到貨。", received_on="2027-03-09"), "ACCEPT")
    path = f"{BASE}/replies/{asked['reply_id']}"
    assert client.get(path).json()["status"] == "WAITING"
    price = add(client, "PO-6001 第1項單價改為 TWD 11。", received_on="2027-03-10")
    finish(client, price, "ACCEPT")
    shown = client.get(path).json()
    assert (shown["status"], shown["closed_by"]) == ("DONE", price["reply_id"])


def letter_of(client: TestClient, body: str, decision: str | None = None) -> str:
    """The final letter; the preview must be the same."""
    reply = add(client, body)
    path = f"/replies/{reply['reply_id']}"
    if decision is not None:
        decide(client, reply, decision)
    preview = client.get(f"{BASE}{path}/draft").json()
    final = post(client, f"{path}/done", {"by": "Lin"})["draft"]
    assert final == preview
    return str(final["body"])


def test_the_letter_after_each_decision(client: TestClient) -> None:
    later = "PO-6001 第1項改 3/25 到貨，第2項如期。"
    asked = letter_of(client, later, "ASK_BACK")
    assert "能否提早到貨，或先交一部分" in asked and "請確認這是否為" not in asked
    assert "您提出的到貨日「2027-03-25」我們無法接受" in letter_of(client, later, "REFUSE")
    next_order = letter_of(client, "PO-6001 第1項下一批起單價 12 元，第2項如期。", "NOT_THIS_ORDER")
    assert "您提出的單價「12」不適用本訂單" in next_order
    tight = letter_of(client, "PO-6001 第1項 3/15 太趕，第2項如期。")
    assert "您表示訂單的日期有困難" in tight and "2027-03-15，請確認" not in tight


def test_an_uncertain_price_is_not_forgotten(client: TestClient) -> None:
    body = "PO-6001 第1項 3/25 到廠，單價改 46.5 元未稅。第2項如期。"
    reply = decide(client, add(client, body), "ACCEPT")
    path = f"/replies/{reply['reply_id']}"
    line = reply["comparison"]["lines"][0]
    assert line["topics"] == ["PRICE"] and line["differences"][0]["field"] == "DATE"
    assert post(client, f"{path}/done", {"by": "Lin"}, 409) == "price_undecided"
    price = {"po_id": "PO-6001", "line_no": 1, "field": "PRICE"}
    accept = {"decisions": [{**price, "decision": "ACCEPT"}], "by": "Lin"}
    assert post(client, f"{path}/decisions", accept, 409) == "price_not_known"
    ask = {"decisions": [{**price, "decision": "ASK_BACK"}], "by": "Lin"}
    assert post(client, f"{path}/decisions", ask)["price_asked"] == ["PO-6001|1"]
    result = post(client, f"{path}/done", {"by": "Lin"})
    assert "46.5" in result["report"]["summary"] and "單價" in result["draft"]["body"]
    assert len(replied(client)) == 1
    # Or the person enters the price, and it is decided as any other one.
    typed = {"po_id": "PO-6001", "line_no": 1, "deliveries": [], "unit_price": "46.5"}
    shown = post(client, f"{path}/lines", typed)["comparison"]["lines"][0]
    assert [d["field"] for d in shown["differences"]] == ["DATE", "PRICE"] and not shown["topics"]


def test_a_newer_reply_leaves_only_the_attachment(client: TestClient) -> None:
    older = add(client, "PO-6001 第1項改 3/25 到貨。詳見附件。")
    finish(client, older, "ASK_BACK")
    path = f"{BASE}/replies/{older['reply_id']}"
    assert client.get(path).json()["waiting_for"] == ["SUPPLIER", "ATTACHMENT"]
    newer = add(client, "PO-6001 第1項 3/19 到貨，第2項如期。", received_on="2027-03-10")
    finish(client, newer, "ACCEPT")
    shown = client.get(path).json()
    assert (shown["status"], shown["waiting_for"]) == ("WAITING", ["ATTACHMENT"])


def test_a_date_answers_although_the_price_is_open(client: TestClient) -> None:
    older = add(client, "PO-6001 第1項改 3/25 到貨，第2項如期。")
    finish(client, older, "REFUSE")
    body = "PO-6001 第1項 3/16 到貨，單價改 46.5 元未稅。"
    newer = decide(client, add(client, body, received_on="2027-03-10"), "ACCEPT")
    price = {"po_id": "PO-6001", "line_no": 1, "field": "PRICE", "decision": "ASK_BACK"}
    path = f"/replies/{newer['reply_id']}"
    post(client, f"{path}/decisions", {"decisions": [price], "by": "Lin"})
    post(client, f"{path}/done", {"by": "Lin"})
    shown = client.get(f"{BASE}/replies/{older['reply_id']}").json()
    assert (shown["status"], shown["closed_by"]) == ("DONE", newer["reply_id"])


def test_a_line_that_came_in_is_not_waited_for(client: TestClient) -> None:
    older = add(client, "PO-6001 第1項改 3/25 到貨。")  # line 2 is asked
    finish(client, older, "ASK_BACK")
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    today = store.snapshot(store.days()[-1])
    left = tuple(o for o in today.orders if (o.po_id, o.line_no) != ("PO-6001", 2))
    update = {"as_of": date(2027, 3, 10), "orders": left}
    store.save_snapshot(today.model_copy(update=update), [])
    newer = add(client, "PO-6001 第1項 3/19 到貨。", received_on="2027-03-10")
    finish(client, newer, "ACCEPT")
    shown = client.get(f"{BASE}/replies/{older['reply_id']}").json()
    assert (shown["status"], shown["closed_by"]) == ("DONE", newer["reply_id"])


def test_a_finished_reply_is_decided_again(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/25 到貨，第2項如期。")
    path = f"/replies/{reply['reply_id']}"
    assert post(client, f"{path}/reopen", {}, 409) == "reply_not_done"
    finish(client, reply, "ACCEPT")
    opened = post(client, f"{path}/reopen", {})
    assert opened["status"] == "OPEN"
    assert opened["comparison"]["lines"][0]["differences"][0]["decision"] == "ACCEPT"
    assert len(replied(client)) == 1  # nothing changes until `done`
    decide(client, reply, "REFUSE")
    assert len(replied(client)) == 1
    post(client, f"{path}/done", {"by": "Lin"})
    assert replied(client) == []


def next_day(client: TestClient, day: int, due: int, quantity: int) -> None:
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    last = store.snapshot(store.days()[-1])
    orders = [order("PO-6001", 1, "AB-1", "S-7", quantity, due), *last.orders[1:]]
    update = {"as_of": date(2027, 3, day), "orders": tuple(orders)}
    store.save_snapshot(last.model_copy(update=update), [])


def test_another_line_does_not_push_a_date_past_the_erp(client: TestClient) -> None:
    reply = add(client, "PO-6001 第1項改 3/12 到貨，第2項改 3/29 到貨。")
    path = f"/replies/{reply['reply_id']}"
    for line_no, decision in ((1, "ACCEPT"), (2, "ASK_BACK")):
        one = {"po_id": "PO-6001", "line_no": line_no, "field": "DATE", "decision": decision}
        post(client, f"{path}/decisions", {"decisions": [one], "by": "Lin"})
    post(client, f"{path}/done", {"by": "Lin"})
    next_day(client, 9, 25, 150)  # more, and later
    one = {"po_id": "PO-6001", "line_no": 2, "field": "DATE", "decision": "REFUSE"}
    post(client, f"{path}/decisions", {"decisions": [one], "by": "Lin"})
    post(client, f"{path}/done", {"by": "Lin"})
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    own = [p for p in store.promises() if (p.po_id, p.line_no) == ("PO-6001", 1)]
    assert own[-1].promised_date.day == 25


def test_a_refusal_after_the_erp_took_the_date_over(client: TestClient) -> None:
    store: Any = client.app.state.followup_store  # type: ignore[attr-defined]
    reply = add(client, "PO-6001 第1項改 3/25 到貨，第2項如期。")
    part = [{"promised_date": "2027-03-25", "quantity": "60", "basis": "ARRIVAL"}]
    finish(client, by_hand(client, reply, part), "ACCEPT")
    next_day(client, 9, 25, 100)  # only the date was typed into the ERP
    finish(client, post(client, f"/replies/{reply['reply_id']}/reopen", {}), "REFUSE")
    own = [p for p in store.promises() if (p.po_id, p.line_no) == ("PO-6001", 1)]
    assert (own[-1].promised_date.day, own[-1].quantity) == (25, None)  # what the ERP says
