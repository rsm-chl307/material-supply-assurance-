# ruff: noqa: RUF001
"""Who should hear about a specification, and the draft for each. The program never sends one.

The text for the supplier is built without the shortage: `spec_drafts` puts the stop date only into
the internal text. Limits are our requirements for this material, which the supplier may know.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from followup_contracts import Contact, ContactKind, ContactRole

WEEKDAYS = "一二三四五六日"


@dataclass
class SpecItem:
    """One item that is not settled. `said`: the words of the document, if there are any."""

    name: str
    requirement: str
    said: str | None
    need: Literal["DIFFERS", "GUARANTEE", "MISSING"]


@dataclass
class Draft:
    key: str
    audience: Literal["SUPPLIER", "INTERNAL"]
    to: list[str]  # contact ids
    cc: list[str]
    subject: str
    body: str


def spec_drafts(
    *,
    key: str,
    subject: str,
    supplier_id: str | None,
    supplier_name: str,
    buyer: str | None,
    contacts: list[Contact],
    english: bool,
    file: str | None,
    product: str | None,
    material: str | None,
    items: list[SpecItem],
    attachment_missing: bool,
    limits_missing: bool,
    stop_date: date | None,
) -> list[Draft]:
    """Nothing when nothing has to be said."""
    suppliers = [c for c in contacts if c.kind is ContactKind.SUPPLIER]
    suppliers = [c for c in suppliers if c.supplier_id == supplier_id]
    of_role = {
        role: [c for c in contacts if c.kind is ContactKind.INTERNAL and c.role is role]
        for role in ContactRole
    }
    buyers = of_role[ContactRole.PURCHASING]
    own_buyer = [c for c in buyers if buyer and c.name.startswith(buyer)]
    buyers = own_buyer or buyers
    re_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    # The product stands often in the name of the file already.
    extra = product if product and file and product not in file else None
    about = f"「{file}」" + (f"（{extra}）" if extra else "")
    out: list[Draft] = []

    # To the supplier: what differs, what needs a guarantee, what is missing.
    lines: list[str] = []
    if attachment_missing:
        lines.append(
            "Your message mentions an attachment, but none arrived. Please send it again."
            if english
            else "信中提到的附件我們沒有收到，麻煩再寄一次。"
        )
    headings = {
        "DIFFERS": (
            "以下項目與我們的規格要求不同，請確認數值是否正確；若無法符合，請告知可以保證的數值：",
            "These items differ from our requirement. Please check the value, or tell us which "
            "value you can guarantee:",
        ),
        "GUARANTEE": (
            "以下項目文件寫的是參考值，請提供保證值：",
            "For these items the document gives a reference value only. Please state a guaranteed "
            "value:",
        ),
        "MISSING": (
            "以下項目在文件中沒有寫明，請補充：",
            "These items are not stated in the document. Please add them:",
        ),
    }
    for need, heading in headings.items():
        chosen = [i for i in items if i.need == need]
        if not chosen:
            continue
        block = [heading[1] if english else heading[0]]
        for i in chosen:
            if english:
                said = f"; the document says {i.said}" if i.said else ""
                block.append(f"- {i.name}: required {i.requirement}{said}")
            else:
                said = f"，文件寫 {i.said}" if i.said else ""
                block.append(f"- {i.name}：要求 {i.requirement}{said}")
        lines.append("\n".join(block))
    if lines and suppliers:
        if english:
            first = f"Thank you for {file}" + (f" ({extra})." if extra else ".") if file else ""
            body = [f"Dear {supplier_name} team,", first, *lines, "Thank you and best regards"]
        else:
            first = f"謝謝您提供{about}。" if file else ""
            body = [f"{supplier_name} 您好：", first, *lines, "再麻煩您回覆，謝謝。"]
        text = "\n\n".join(b for b in body if b) + (f"\n{buyer}" if buyer else "")
        to = [suppliers[0].contact_id]
        out.append(Draft(f"{key}-supplier", "SUPPLIER", to, [], re_subject, text))

    # To colleagues: quality decides about a difference; purchasing and quality set the limits.
    quality = of_role[ContactRole.QUALITY]
    differs = [i for i in items if i.need == "DIFFERS"]
    what = material or product or file or ""
    if differs and quality:
        block = [f"- {i.name}：要求 {i.requirement}，文件寫 {i.said or '—'}" for i in differs]
        body = [
            "您好：",
            f"{supplier_name} 提供的{about}，有 {len(differs)} 個項目與「{what}」的規格要求不同：",
            "\n".join(block),
            "請協助判斷是否可以接受，或需要供應商改善。",
        ]
        cc = [c.contact_id for c in buyers]
        if stop_date is not None:
            day = f"{stop_date.month}/{stop_date.day}（{WEEKDAYS[stop_date.weekday()]}）"
            body.append(f"這項物料預計 {day} 因缺料停線，請優先處理。")
            cc += [c.contact_id for c in of_role[ContactRole.MATERIAL_CONTROL]]
        to = [c.contact_id for c in quality]
        title = f"規格不符，請協助判斷：{supplier_name} {what}"
        out.append(Draft(f"{key}-internal", "INTERNAL", to, cc, title, "\n\n".join(body)))
    if limits_missing and quality:
        body = [
            "您好：",
            f"{supplier_name} 寄來{about}，但「{what}」還沒有建立規格要求，系統無法比對。",
            "請確認這項物料是否要建立規格，以及各項目的要求值。",
        ]
        to = [c.contact_id for c in quality]
        cc = [c.contact_id for c in buyers]
        title = f"請確認是否建立規格：{what}"
        out.append(Draft(f"{key}-internal", "INTERNAL", to, cc, title, "\n\n".join(body)))
    return out
