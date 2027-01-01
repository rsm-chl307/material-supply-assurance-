# ruff: noqa: RUF001
"""Mails: reading the file, sorting, and who gets which draft. Everything is SYNTHETIC."""

from datetime import date
from email.message import EmailMessage
from typing import Any

from followup_contracts import Contact, Part
from order_followup.mail import (
    SpecItem,
    genre_of,
    materials_named,
    products_named,
    read_mail,
    spec_drafts,
)

PARTS = [
    Part(material_id="RM-1", name="鋁框長邊", unit="PCS"),
    Part(material_id="RM-10", name="鋁框長邊 B款", unit="PCS"),
    Part(material_id="RM-2", name="接線盒", unit="PCS"),
]
CONTACTS = [
    Contact(contact_id="q", name="陳小姐", email="q@f.example", kind="INTERNAL", role="QUALITY"),
    Contact(
        contact_id="b1", name="王小姐", email="b1@f.example", kind="INTERNAL", role="PURCHASING"
    ),
    Contact(
        contact_id="b2", name="張先生", email="b2@f.example", kind="INTERNAL", role="PURCHASING"
    ),
    Contact(
        contact_id="m", name="林先生", email="m@f.example", kind="INTERNAL", role="MATERIAL_CONTROL"
    ),
    Contact(contact_id="s1", name="甲", email="a@s1.example", kind="SUPPLIER", supplier_id="S-1"),
    Contact(contact_id="s2", name="乙", email="a@s2.example", kind="SUPPLIER", supplier_id="S-2"),
]


def drafts(items: list[SpecItem], **more: Any) -> list[Any]:
    values: dict[str, Any] = {
        "key": "k",
        "subject": "規格",
        "supplier_id": "S-1",
        "supplier_name": "甲公司",
        "buyer": "張先生",
        "contacts": CONTACTS,
        "english": False,
        "file": "a.pdf",
        "product": "AB-100",
        "material": "接線盒",
        "items": items,
        "attachment_missing": False,
        "limits_missing": False,
        "stop_date": None,
    }
    return spec_drafts(**(values | more))


def test_a_mail_with_html_only_and_an_attachment_with_a_path() -> None:
    m = EmailMessage()
    m["From"] = "Ann <SALES@S1.example>"
    m["Subject"] = "規格書"
    m["Date"] = "Thu, 14 Jan 2027 08:05:00 +0800"
    m.set_content("<style>p{}</style><p>第一行</p><p>A &amp; B<br>第三行</p>", subtype="html")
    m.add_attachment(b"%PDF-", maintype="application", subtype="pdf", filename="..\\x/a.pdf")
    mail = read_mail(m.as_bytes())
    assert mail.sender == "sales@s1.example"
    assert [line.strip() for line in mail.body.splitlines()] == ["第一行", "A & B", "第三行"]
    assert mail.attachments[0].name == "a.pdf"
    assert mail.received_at is not None and mail.received_at.day == 14


def test_a_broken_mail_is_still_shown() -> None:
    mail = read_mail(b"Subject: x\nDate: yesterday\n\nhello")
    assert (mail.sender, mail.received_at, mail.body) == ("", None, "hello")


def test_the_longer_name_and_the_number_win() -> None:
    assert materials_named("鋁框長邊B款 的規格", PARTS) == ["RM-10"]
    assert materials_named("鋁框長邊 與 接線盒", PARTS) == ["RM-1", "RM-2"]
    assert materials_named("RM-10 接線盒", PARTS) == ["RM-10"]


def test_kind_and_product_of_a_document() -> None:
    assert genre_of("x.pdf", ["Certificate of Analysis", "Specification"]) == "COA_OR_CERT"
    assert genre_of("AB-100_規格書.pdf", ["ACME"]) == "SUPPLIER_DATASHEET"
    assert genre_of("x.pdf", ["ACME"]) is None
    rows = ["Product AB-100", "AB-200 is another type"]
    assert products_named("型號 AB-200", "x.pdf", rows, []) == ["AB-200"]
    assert products_named("", "x.pdf", rows, []) == ["AB-100"]
    assert products_named("", "x.pdf", ["AB-100 | AB-200"], []) == ["AB-100", "AB-200"]
    assert products_named("PO-2701", "x.pdf", ["PO-2701", "AB-100"], ["PO-2701"]) == ["AB-100"]


def test_a_difference_goes_to_the_supplier_and_to_quality() -> None:
    item = SpecItem("防護等級", "IP68", "IP67", "DIFFERS")
    supplier, internal = drafts([item], stop_date=date(2027, 1, 26))
    assert supplier.to == ["s1"] and "IP68" in supplier.body and "IP67" in supplier.body
    assert internal.to == ["q"] and internal.cc == ["b2", "m"]
    assert "1/26（二）" in internal.body
    # The shortage is nobody's business outside.
    for word in ("1/26", "缺料", "停線"):
        assert word not in supplier.body + supplier.subject


def test_a_reference_value_is_only_asked_back() -> None:
    (only,) = drafts([SpecItem("Shelf life", "≥ 3 month", "6 month", "GUARANTEE")], english=True)
    assert only.audience == "SUPPLIER" and "guaranteed value" in only.body


def test_nothing_to_say_and_nobody_to_say_it_to() -> None:
    assert drafts([]) == []
    missing = SpecItem("厚度", "2.0 mm", None, "MISSING")
    assert drafts([missing], supplier_id=None) == []


def test_a_material_without_limits_is_a_question_to_colleagues() -> None:
    (only,) = drafts([], limits_missing=True)
    assert only.audience == "INTERNAL" and only.to == ["q"] and only.cc == ["b2"]
