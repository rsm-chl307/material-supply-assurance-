# ruff: noqa: RUF001
"""The test mailbox over HTTP: from a mail to SpecGuard and to the draft. All SYNTHETIC."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from email.message import EmailMessage
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from followup_contracts import ErpSnapshot, OpenPoLine, Part

from domain_contracts.provenance import DataOrigin
from msa_backend.followup.app import create_app

BASE = "/api/followup"
CERTIFICATE = """Certificate of Analysis
Product,EF-221P
Item,Unit,Specification,Result
Volume resistivity,ohm*cm,min. 1.0E15,5.8E14
Thickness,mm,0.50 ± 0.05,0.51
Degree of crosslinking,%,75 - 95,85
"""


def write_mail(
    folder: Path,
    name: str,
    sender: str,
    subject: str,
    text: str,
    files: dict[str, str] | None = None,
    day: int = 8,
) -> None:
    m = EmailMessage()
    m["From"] = sender
    m["To"] = "purchasing@factory.example"
    m["Subject"] = subject
    m["Date"] = f"Mon, {day:02d} Mar 2027 08:05:00 +0800"
    m.set_content(text)
    for file, content in (files or {}).items():
        data = content.encode()
        m.add_attachment(data, maintype="application", subtype="octet-stream", filename=file)
    (folder / "inbox" / f"{name}.eml").write_bytes(m.as_bytes())


@pytest.fixture
def box(tmp_path: Path) -> Path:
    folder = tmp_path / "mail"
    (folder / "inbox").mkdir(parents=True)
    people = (("q", None, "QUALITY"), ("s1", "S-1", None), ("s2", "S-2", None))
    contacts = []
    for contact_id, supplier_id, role in people:
        contacts.append(
            {
                "contact_id": contact_id,
                "name": {"q": "陳", "s1": "甲", "s2": "乙"}[contact_id],
                "email": f"a@{contact_id}.example",
                "kind": "SUPPLIER" if supplier_id else "INTERNAL",
                "supplier_id": supplier_id,
                "role": role,
            }
        )
    (folder / "contacts.json").write_text(json.dumps(contacts), "utf-8")
    return folder


@pytest.fixture
def client(tmp_path: Path, box: Path) -> Iterator[TestClient]:
    with resources.as_file(resources.files("synthetic_data.spec_v3") / "ctq_register.json") as p:
        app = create_app(tmp_path / "data", mail=box, register=p)
        order = OpenPoLine(
            po_id="PO-6001",
            line_no=1,
            material_id="RM-1036",
            supplier_id="S-1",
            supplier_name="甲公司",
            ordered_qty=100,
            unit="M2",
            due_date=date(2027, 3, 15),
            buyer="王小姐",
        )
        snapshot = ErpSnapshot(
            as_of=date(2027, 3, 8),
            data_origin=DataOrigin.SYNTHETIC,
            needs=(),
            orders=(order,),
            stock=(),
            parts=(
                Part(material_id="RM-1036", name="EPE 膠膜", unit="M2"),
                Part(material_id="RM-9", name="束帶", unit="PCS"),
            ),
        )
        app.state.followup_store.save_snapshot(snapshot, [])
        yield TestClient(app, headers={"X-Followup": "1"})


def fetch_all(client: TestClient) -> dict[str, Any]:
    for _ in range(20):
        answer = client.post(f"{BASE}/mail/fetch")
        assert answer.status_code == 200, answer.text
        if answer.json()["read"] is None:
            break
    mails = client.get(f"{BASE}/mail").json()["mails"]
    return {m["mail_id"]: m for m in mails}


def test_from_the_mail_to_the_result_and_both_drafts(client: TestClient, box: Path) -> None:
    text = "附件是 EPE 膠膜 EF-221P 的檢驗報告。\nPO-6001 第 1 項到貨日改為 3/20。"
    write_mail(box, "m1", "a@s1.example", "檢驗報告", text, {"EF-221P.csv": CERTIFICATE})
    mail = fetch_all(client)["m1"]
    assert mail["record"]["kind"] == "BOTH" and mail["next"] == "SPEC_DIFFERS"
    assert mail["record"]["reply_status"] == "OPEN"
    (spec,) = mail["record"]["specs"]
    assert spec["material_id"] == "RM-1036" and spec["choice"]["variant"] == "EPE_REAR"
    assert spec["counts"]["FAIL"] == 1 and spec["signed_by"] is None

    answer = client.get(f"{BASE}/mail/m1/drafts").json()
    supplier, internal = answer["drafts"]
    assert supplier["to"] == ["s1"] and "5.8 × 10¹⁴ Ω·cm" in supplier["body"]
    assert internal["to"] == ["q"]
    # What the program did not find is offered, not asked for by itself.
    assert answer["not_found"] and "沒有寫明" not in supplier["body"]
    chosen = answer["not_found"][0]
    again = client.get(f"{BASE}/mail/m1/drafts", params={"ask": chosen["id"]}).json()
    assert chosen["name"] in again["drafts"][0]["body"]

    # A second look does not read the mail again.
    assert client.post(f"{BASE}/mail/fetch").json() == {"read": None, "left": 0}


def test_a_draft_goes_only_to_the_right_side(client: TestClient, box: Path) -> None:
    write_mail(box, "m1", "a@s1.example", "規格書", "規格書如附件。")
    mail = fetch_all(client)["m1"]
    assert mail["next"] == "ATTACHMENT_MISSING"
    (draft,) = client.get(f"{BASE}/mail/m1/drafts").json()["drafts"]
    body = {k: draft[k] for k in ("key", "audience", "subject", "body")} | {"by": "王小姐"}
    for audience, to in (
        ("SUPPLIER", "s2"),
        ("SUPPLIER", "q"),
        ("INTERNAL", "s1"),
        ("SUPPLIER", "x"),
    ):
        refused = client.post(
            f"{BASE}/mail/m1/send", json=body | {"audience": audience, "to": [to]}
        )
        assert refused.json()["error"]["code"] == "recipient_not_allowed"
    assert client.get(f"{BASE}/mail/outbox").json() == []
    sent = client.post(f"{BASE}/mail/m1/send", json=body | {"to": ["s1"]})
    assert sent.status_code == 200
    (entry,) = client.get(f"{BASE}/mail/outbox").json()
    assert entry["to"] == ["甲"]


def test_an_unknown_address_gets_no_supplier_and_no_draft(client: TestClient, box: Path) -> None:
    text = "PO-6001 的貨款請匯入新帳戶。"
    write_mail(box, "m1", "pay@s1-bank.example", "匯款帳號變更", text)
    write_mail(box, "m2", "new@s1.example", "規格書", "規格書如附件。")
    mails = fetch_all(client)
    assert mails["m1"]["record"]["sender"] == "UNKNOWN"
    assert "BANK_ACCOUNT_CHANGED" in mails["m1"]["record"]["warnings"]
    assert mails["m2"]["record"]["sender"] == "NEW_ADDRESS"
    for name in ("m1", "m2"):
        assert mails[name]["next"] == "CHECK_SENDER"
        assert mails[name]["record"]["supplier_id"] is None
        assert client.get(f"{BASE}/mail/{name}/drafts").json()["drafts"] == []


def test_what_cannot_be_read_or_has_no_limits_goes_to_a_person(
    client: TestClient, box: Path
) -> None:
    write_mail(box, "m1", "a@s1.example", "圖面", "請參考", {"a.dwg": "x", "b.pdf": "no pdf"})
    write_mail(box, "m2", "a@s1.example", "束帶 RM-9 規格", "如附件", {"c.csv": "Length,100 mm\n"})
    write_mail(box, "m3", "a@s1.example", "之後的信", "你好", day=9)
    mails = fetch_all(client)
    assert [s["problem"] for s in mails["m1"]["record"]["specs"]] == [
        "NOT_READABLE",
        "content_mismatch",
    ]
    assert mails["m2"]["next"] == "NO_LIMITS"
    assert client.get(f"{BASE}/mail/m2/drafts").json()["drafts"][0]["audience"] == "INTERNAL"
    assert "m3" not in mails  # it has not arrived on the day that is shown


def test_a_document_that_a_colleague_passes_on_is_read_too(client: TestClient, box: Path) -> None:
    write_mail(
        box, "m1", "a@q.example", "EPE 膠膜", "供應商給的，請看附件", {"coa.csv": CERTIFICATE}
    )
    mail = fetch_all(client)["m1"]
    assert mail["record"]["kind"] == "INTERNAL" and mail["record"]["reply_id"] is None
    (spec,) = mail["record"]["specs"]
    assert spec["case_id"] and mail["next"] != "READ"
    # Nobody knows the supplier, so no draft is addressed to one.
    drafts = client.get(f"{BASE}/mail/m1/drafts").json()["drafts"]
    assert all(d["to"] == [] for d in drafts if d["audience"] == "SUPPLIER")


def test_several_products_are_offered_to_a_person(client: TestClient, box: Path) -> None:
    two = CERTIFICATE.replace("Product,EF-221P", "Product,EF-221P,EF-300P")
    write_mail(box, "m1", "a@s1.example", "EPE 膠膜規格", "如附件", {"coa.csv": two})
    mail = fetch_all(client)["m1"]
    (spec,) = mail["record"]["specs"]
    assert mail["next"] == "CHOOSE_MATERIAL" and spec["problem"] == "CHOOSE_PRODUCT"
    assert spec["products"] == ["EF-221P", "EF-300P"] and spec["choice"] is None


def test_a_person_adds_the_order_and_closes_the_mail(client: TestClient, box: Path) -> None:
    write_mail(box, "m1", "a@s1.example", "你好", "請看 PO-6001，謝謝。")
    fetch_all(client)
    added = client.post(f"{BASE}/mail/m1/order").json()
    assert added["record"]["reply_id"] is not None
    assert (
        client.post(f"{BASE}/mail/m1/order").json()["record"]["reply_id"]
        == added["record"]["reply_id"]
    )
    assert client.post(f"{BASE}/mail/m1/done", json={"by": "王小姐"}).json()["next"] == "DONE"
    assert client.get(f"{BASE}/mail/../x").status_code == 404


def test_without_a_mailbox_the_rest_works(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "d"), headers={"X-Followup": "1"})
    assert client.get(f"{BASE}/mail").json() == {"connected": False, "mails": []}
    assert client.post(f"{BASE}/mail/fetch").json()["error"]["code"] == "mailbox_missing"
    assert client.get(f"{BASE}/spec/cases").json()["error"]["code"] == "spec_review_disabled"
