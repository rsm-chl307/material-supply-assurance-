# ruff: noqa: RUF001, E501
"""The internal report and the draft to the supplier. Both are fixed sentences of the program.

Codes of flow B; the website translates them.

Warnings (`comparison.warnings`):
  BANK_ACCOUNT_CHANGED            the message speaks of another bank account; never processed
  INSTRUCTION_IN_MESSAGE          words that give orders to a program or an AI; not followed
  SPECIFICATION_MESSAGE           the message speaks of a specification, drawing or tolerance
  TEXT_IN_QUOTED_MAIL             words inside the quoted mail that do not look quoted; not read
  OLDER_MESSAGE                   a date of this line was accepted from a later message; the quote
                                  is "order / line: day on which the later message came"
Other sentences (`comparison.other_sentences`):
  MINIMUM_ORDER                   minimum order quantity
  PAYMENT_TERMS                   payment terms, deposit, payment in advance
  SURCHARGE                       freight, tooling, express or other extra cost
  CONDITION                       a condition ("only if", "unless", "valid until")
  PRICE                           a price or amount that belongs to no compared line
  PERCENT                         a percentage that belongs to no compared line
  DATE                            a date that belongs to no line, such as a holiday
  QUESTION                        the supplier asks something and names no line
  CONFIRMATION_WITHOUT_ORDER      "OK", and it is not certain for which order
  NOT_READ                        words that are not understood and belong to no line; also a line
                                  of more than 2,000 characters or 20 dates, or line 1,001
Unclear words (`line.unclear`) are quotes of the message and have no codes. Behind a question with
"next Friday" stands the day in brackets. Account numbers show their last three digits only.
Next steps (`report.next_steps`):
  CHECK_BANK_ACCOUNT              ask the supplier by a known telephone number
  CHECK_SENDER                    the message holds orders to a program
  CHECK_SPECIFICATION             quality looks at the document
  READ_OTHER_SENTENCES            prices or conditions outside the order lines
  UPDATE_ERP                      an accepted change has to be typed into the ERP
  ASK_INTERNAL                    material control or the manager decides
  WAIT_FOR_SUPPLIER               asked back, not mentioned or not clear
  SEND_REFUSAL                    a change was refused; send the draft
  ASK_FOR_ATTACHMENT              an attachment is mentioned and missing
The error codes stand at the top of msa_backend/followup/reply_routes.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from domain_contracts.provenance import DataOrigin
from followup_contracts import (
    Decision,
    DifferenceField,
    InternalReport,
    LineResult,
    LineStatus,
    MessageKind,
    NextStep,
    OpenPoLine,
    ReplyComparison,
    ReportVerdict,
    SummaryAuthor,
    SupplierDraft,
)
from order_followup.replies.compare import open_quantity, plan, show

FIELD_NAMES = {
    DifferenceField.DATE: "交期",
    DifferenceField.QUANTITY: "數量",
    DifferenceField.SPLIT: "分批",
    DifferenceField.PRICE: "單價",
    DifferenceField.CURRENCY: "幣別",
}


def is_open(line: LineResult) -> bool:
    """The supplier has to say more: not mentioned, or not clear."""
    not_known = line.status in (LineStatus.NOT_MENTIONED, LineStatus.UNCLEAR)
    return not_known or bool(line.unclear)


def build_report(
    report_id: str,
    created_at: datetime,
    created_by: str,
    data_origin: DataOrigin,
    supplier_name: str,
    comparison: ReplyComparison,
) -> InternalReport:
    codes = {warning.code for warning in comparison.warnings}
    answered = [line for line in comparison.lines if line.status is not LineStatus.NOT_MENTIONED]
    if "SPECIFICATION_MESSAGE" in codes and not answered:
        kind = MessageKind.SPECIFICATION
    elif answered or comparison.not_assigned:
        kind = MessageKind.ORDER_REPLY
    else:
        kind = MessageKind.OTHER

    # What has to be done now, and what waits for the supplier.
    steps: list[NextStep] = []
    if "BANK_ACCOUNT_CHANGED" in codes:
        steps.append(NextStep(code="CHECK_BANK_ACCOUNT"))
    if "INSTRUCTION_IN_MESSAGE" in codes:
        steps.append(NextStep(code="CHECK_SENDER"))
    if "SPECIFICATION_MESSAGE" in codes:
        steps.append(NextStep(code="CHECK_SPECIFICATION"))
    if comparison.other_sentences:
        steps.append(NextStep(code="READ_OTHER_SENTENCES"))
    waiting: list[NextStep] = []
    if comparison.missing_attachments:
        waiting.append(NextStep(code="ASK_FOR_ATTACHMENT"))
    for line in comparison.lines:
        decisions = {d.decision for d in line.differences}
        if Decision.ACCEPT in decisions:
            steps.append(NextStep(code="UPDATE_ERP", po_id=line.po_id, line_no=line.line_no))
        if Decision.ASK_INTERNAL in decisions:
            steps.append(NextStep(code="ASK_INTERNAL", po_id=line.po_id, line_no=line.line_no))
        if is_open(line) or Decision.ASK_BACK in decisions:
            waiting.append(
                NextStep(code="WAIT_FOR_SUPPLIER", po_id=line.po_id, line_no=line.line_no)
            )
        if Decision.REFUSE in decisions:
            waiting.append(NextStep(code="SEND_REFUSAL", po_id=line.po_id, line_no=line.line_no))
    if steps:
        verdict = ReportVerdict.ACTION_NEEDED
    elif waiting:
        verdict = ReportVerdict.WAITING_FOR_SUPPLIER
    else:
        verdict = ReportVerdict.NOTHING_TO_DO

    # The summary in fixed sentences, short if nothing happened.
    count = {status: 0 for status in LineStatus}
    for line in comparison.lines:
        count[line.status] += 1
    sentences = []
    if verdict is ReportVerdict.NOTHING_TO_DO:
        if count[LineStatus.SAME]:
            sentences.append(f"{supplier_name}：{count[LineStatus.SAME]} 項與訂單相同，無需處理。")
        else:
            sentences.append(f"{supplier_name}：這封訊息沒有確認任何項次，也沒有變更。")
        if count[LineStatus.NOT_MENTIONED] and count[LineStatus.SAME]:
            sentences.append(f"未提到 {count[LineStatus.NOT_MENTIONED]} 項。")
    else:
        sentences.append(
            f"{supplier_name}：變更 {count[LineStatus.CHANGED]} 項，不清楚 {count[LineStatus.UNCLEAR]} 項，"
            f"相同 {count[LineStatus.SAME]} 項，未提到 {count[LineStatus.NOT_MENTIONED]} 項。"
        )
        words = {
            Decision.ACCEPT: "接受",
            Decision.REFUSE: "不接受",
            Decision.ASK_BACK: "再詢問供應商",
            Decision.ASK_INTERNAL: "先問內部",
        }
        for line in comparison.lines:
            for d in line.differences:
                text = f"{line.po_id} 第 {line.line_no} 項{FIELD_NAMES[d.field]}：{d.ordered} → {d.replied}"
                if d.days is not None:
                    text += f"（{'晚' if d.days > 0 else '早'} {abs(d.days)} 天）"
                if d.decision is not None:
                    text += f"，{words[d.decision]}"
                sentences.append(text + "。")
            if line.stop_date is not None:
                sentences.append(
                    f"{line.material_id} 依回覆的日期，{line.stop_date.isoformat()} 會停線。"
                )
        if "BANK_ACCOUNT_CHANGED" in codes:
            sentences.append("訊息提到匯款帳號變更，請用已知的電話向供應商查證，系統不處理。")
        if "INSTRUCTION_IN_MESSAGE" in codes:
            sentences.append("訊息中有對程式下指令的文字，系統沒有執行。")
        if "SPECIFICATION_MESSAGE" in codes:
            sentences.append("訊息提到規格文件，請品保確認。")
        if comparison.other_sentences:
            number = len(comparison.other_sentences)
            sentences.append(f"另有 {number} 句提到價格或條件，請閱讀。")
        if comparison.missing_attachments:
            sentences.append("訊息提到附件，但沒有收到。")
    return InternalReport(
        report_id=report_id,
        created_at=created_at,
        created_by=created_by,
        data_origin=data_origin,
        verdict=verdict,
        kind=kind,
        message_id=comparison.message_id,
        supplier_id=comparison.supplier_id,
        supplier_name=supplier_name,
        lines=comparison.lines,
        other_sentences=comparison.other_sentences,
        missing=comparison.missing_attachments,
        warnings=comparison.warnings,
        next_steps=(*steps, *waiting),
        summary="\n".join(sentences),
        summary_author=SummaryAuthor.PROGRAM,
    )


@dataclass(frozen=True)
class Question:
    """What the supplier is asked about one order line. It has no field for internal data."""

    schedules: tuple[OpenPoLine, ...]  # the order as the supplier knows it
    fields: tuple[DifferenceField, ...]
    refused: bool = False  # True: the values of the order shall stay


def build_draft(
    draft_id: str,
    supplier_id: str,
    supplier_name: str,
    language: Literal["zh-TW", "en"],
    questions: list[Question],
    ask_for_attachment: bool,
) -> SupplierDraft:
    """Only order data and open questions. No stock, stop date, work order or target price can
    come in: there is no argument for them, and the words of the supplier are not repeated."""
    chinese = language == "zh-TW"
    names = {
        DifferenceField.DATE: ("到貨日", "the arrival date at our plant"),
        DifferenceField.QUANTITY: ("數量", "the quantity"),
        DifferenceField.SPLIT: ("各批的到貨日與數量", "arrival date and quantity of each delivery"),
        DifferenceField.PRICE: ("單價", "the unit price"),
        DifferenceField.CURRENCY: ("幣別", "the currency"),
    }
    rows = []
    for q in questions:
        first = q.schedules[0]
        quantity = plan([(s.due_date, open_quantity(s)) for s in q.schedules])
        if len(q.schedules) == 1:
            quantity = f"{first.due_date.isoformat()}, {show(open_quantity(first))} {first.unit}"
        price = ""
        if first.unit_price is not None and {DifferenceField.PRICE, DifferenceField.CURRENCY} & set(
            q.fields
        ):
            per = "" if first.price_per == 1 else f" / {show(first.price_per)}"
            price = f", {show(first.unit_price)} {first.currency or ''}{per}".rstrip()
        if chinese:
            wanted = "、".join(names[f][0] for f in q.fields)
            head = f"- {first.po_id} 第 {first.line_no} 項（{first.material_id}；訂單：{quantity}{price}）"
            if q.refused:
                rows.append(f"{head}：{wanted}的變更我們無法接受，請依訂單執行並回覆確認。")
            else:
                rows.append(f"{head}：請確認{wanted}。")
        else:
            wanted = " and ".join(names[f][1] for f in q.fields)
            head = f"- {first.po_id} item {first.line_no} ({first.material_id}; order: {quantity}{price})"
            if q.refused:
                rows.append(
                    f"{head}: we cannot accept the change of {wanted}. "
                    "Please keep to the order and confirm."
                )
            else:
                rows.append(f"{head}: please confirm {wanted}.")
    if ask_for_attachment:
        rows.append(
            "- 我們沒有收到附件，請再寄一次。"
            if chinese
            else "- We did not receive the attachment. Please send it again."
        )

    orders = ", ".join(dict.fromkeys(q.schedules[0].po_id for q in questions))
    if chinese:
        subject = f"請確認訂單 {orders}" if orders else "您的回覆"
        lines = [f"{supplier_name} 您好：", ""]
        lines += ["謝謝您的回覆。以下事項請您確認：", *rows] if rows else ["您的回覆已收到，謝謝。"]
        if questions:
            lines.append("日期請以到達我廠的日期為準。")
        lines += ["", "謝謝。"]
    else:
        subject = f"Please confirm order {orders}" if orders else "Your reply"
        lines = [f"Dear {supplier_name},", ""]
        if rows:
            lines += ["Thank you for your reply. Please confirm the following:", *rows]
        else:
            lines.append("Thank you, we have received your reply.")
        if questions:
            lines.append("Please state each date as the day of arrival at our plant.")
        lines += ["", "Best regards"]
    return SupplierDraft(
        draft_id=draft_id,
        supplier_id=supplier_id,
        language=language,
        subject=subject,
        body="\n".join(lines),
    )
