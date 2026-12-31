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
  CANCEL                          a cancellation that belongs to no compared line
  DATE                            a date that belongs to no line, such as a holiday
  QUESTION                        the supplier asks something and names no line
  CONFIRMATION_WITHOUT_ORDER      "OK", and it is not certain for which order
  NOT_READ                        words that are not understood and belong to no line; also a line
                                  of more than 2,000 characters or 20 dates, or line 1,001
PRICE, PERCENT, SURCHARGE and CANCEL need a decision (ASK_BACK or NOTED) before the reply is done.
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
    Topic,
)
from order_followup.replies import words as w
from order_followup.replies.compare import open_quantity, plan, show, topics_of
from order_followup.replies.facts import blank_all

FIELD_NAMES = {
    DifferenceField.DATE: "交期",
    DifferenceField.QUANTITY: "數量",
    DifferenceField.SPLIT: "分批",
    DifferenceField.PRICE: "單價",
    DifferenceField.CURRENCY: "幣別",
}


ON_WHICH_DAY = (DifferenceField.DATE, DifferenceField.SPLIT)
NEED_DECISION = ("PRICE", "PERCENT", "SURCHARGE", "CANCEL")  # among the other sentences


def is_open(line: LineResult) -> bool:
    """The supplier has to say more: not mentioned, or not clear."""
    not_known = line.status is LineStatus.NOT_MENTIONED and line.confirmed_on is None
    return not_known or line.status is LineStatus.UNCLEAR or bool(line.unclear)


def price_open(line: LineResult, comparison: ReplyComparison) -> bool:
    """A price is named for this line, and it is not certain which one holds. A price that stands
    among the other sentences is decided there."""
    if Topic.PRICE not in line.topics:
        return False
    told = {s.quote for s in comparison.other_sentences}
    about_price = [q for q in line.unclear if Topic.PRICE in topics_of([q], False)]
    return any(q not in told for q in about_price or line.unclear)


def says_difficult(line: LineResult) -> bool:
    """The words refuse the ordered day without naming another one."""
    text = blank_all(blank_all(w.plain(" ".join(line.unclear)), w.POLITE), w.NO_CHANGE)
    return not line.differences and w.DIFFICULT.search(text) is not None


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
    unread = [s for s in comparison.other_sentences if s.decision is None]
    if unread:
        steps.append(NextStep(code="READ_OTHER_SENTENCES"))
    waiting: list[NextStep] = []
    internal: list[NextStep] = []
    if any(s.decision == "ASK_BACK" for s in comparison.other_sentences):
        waiting.append(NextStep(code="WAIT_FOR_SUPPLIER"))
    if comparison.missing_attachments:
        waiting.append(NextStep(code="ASK_FOR_ATTACHMENT"))
    for line in comparison.lines:
        decisions = {d.decision for d in line.differences}
        if Decision.ACCEPT in decisions:
            steps.append(NextStep(code="UPDATE_ERP", po_id=line.po_id, line_no=line.line_no))
        if Decision.ASK_INTERNAL in decisions:
            internal.append(NextStep(code="ASK_INTERNAL", po_id=line.po_id, line_no=line.line_no))
        if is_open(line) or decisions & {Decision.ASK_BACK, Decision.REFUSE}:
            waiting.append(
                NextStep(code="WAIT_FOR_SUPPLIER", po_id=line.po_id, line_no=line.line_no)
            )
        if Decision.REFUSE in decisions:
            waiting.append(NextStep(code="SEND_REFUSAL", po_id=line.po_id, line_no=line.line_no))
    if steps:
        verdict = ReportVerdict.ACTION_NEEDED
    elif internal:
        verdict = ReportVerdict.WAITING_INTERNAL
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
            sentences.append(
                f"{supplier_name}：{count[LineStatus.SAME]} 項與採購單相同，無需處理。"
            )
        else:
            sentences.append(f"{supplier_name}：這封訊息沒有確認任何項次，也沒有變更。")
        if count[LineStatus.NOT_MENTIONED] and count[LineStatus.SAME]:
            sentences.append(f"未提及 {count[LineStatus.NOT_MENTIONED]} 項。")
        for line in comparison.lines:
            for d in line.differences:  # here only "not this order"
                name = f"{line.po_id} 第 {line.line_no} 項{FIELD_NAMES[d.field]}"
                sentences.append(
                    f"{name}：{d.ordered} → {d.replied}，不適用本採購單，採購單維持不變。"
                )
    else:
        sentences.append(
            f"{supplier_name}：變更 {count[LineStatus.CHANGED]} 項，待釐清 {count[LineStatus.UNCLEAR]} 項，"
            f"相同 {count[LineStatus.SAME]} 項，未提及 {count[LineStatus.NOT_MENTIONED]} 項。"
        )
        words = {
            Decision.ACCEPT: "接受",
            Decision.REFUSE: "不接受",
            Decision.ASK_BACK: "請供應商確認",
            Decision.ASK_INTERNAL: "請物控確認，尚未同意",
            Decision.NOT_THIS_ORDER: "不適用本採購單，採購單維持不變",
        }
        stops_told = set()
        for line in comparison.lines:
            for d in line.differences:
                text = f"{line.po_id} 第 {line.line_no} 項{FIELD_NAMES[d.field]}：{d.ordered} → {d.replied}"
                if d.days is not None:
                    text += f"（{'延後' if d.days > 0 else '提前'} {abs(d.days)} 天）"
                if d.decision is not None:
                    text += f"，{words[d.decision]}"
                if d.corrected_by is not None:
                    text += f"（{d.corrected_by} 更正）"
                if d.internal_answer is not None:
                    opinion = "可以接受" if d.internal_answer.acceptable else "不能接受"
                    text += f"（物控 {d.internal_answer.answered_by}：{opinion}"
                    text += f"，{d.internal_answer.note}）" if d.internal_answer.note else "）"
                sentences.append(text + "。")
            if price_open(line, comparison):
                about_price = [q for q in line.unclear if Topic.PRICE in topics_of([q], False)]
                words_said = " / ".join(about_price or line.unclear)
                name = f"{line.po_id} 第 {line.line_no} 項單價"
                sentences.append(f"{name}：價格待釐清，尚未同意，請供應商確認「{words_said}」。")
            if line.stop_date is not None and (line.material_id, line.stop_date) not in stops_told:
                stops_told.add((line.material_id, line.stop_date))
                basis = "回覆" if line.differences else "目前"
                sentences.append(
                    f"{line.material_id} 依{basis}的日期，{line.stop_date.isoformat()} 預計停線。"
                )
        if "BANK_ACCOUNT_CHANGED" in codes:
            sentences.append("訊息提到匯款帳號變更，請以原有的聯絡電話向供應商查證，系統不處理。")
        if "INSTRUCTION_IN_MESSAGE" in codes:
            sentences.append("訊息中有對程式下指令的文字，系統沒有執行。")
        if "SPECIFICATION_MESSAGE" in codes:
            sentences.append("訊息提到規格文件，請品保確認。")
        for s in comparison.other_sentences:
            if s.decision is not None:
                done = "請供應商確認" if s.decision == "ASK_BACK" else "已知悉"
                sentences.append(f"「{s.quote}」：{done}。")
        if unread:
            sentences.append(f"另有 {len(unread)} 句未對應到任何項次，請閱讀原文。")
        if comparison.missing_attachments:
            sentences.append("訊息提到附件，但未收到。")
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
        next_steps=(*steps, *internal, *waiting),
        summary="\n".join(sentences),
        summary_author=SummaryAuthor.PROGRAM,
    )


@dataclass(frozen=True)
class Question:
    """What the letter says about one order line. It has no field for internal data: only the order
    as the supplier knows it, and the values that the supplier named."""

    schedules: tuple[OpenPoLine, ...]
    fields: tuple[DifferenceField, ...]
    refused: bool = False  # the values of the order shall stay
    agreed: bool = False
    checking: bool = False  # we have not agreed yet
    cancel: bool = False  # does the supplier really want to cancel?
    not_this_order: bool = False  # a price for later orders only
    difficult: bool = False  # the supplier says that the ordered day does not work
    certain: bool = False  # the values stand clearly in the message, so they are not asked again
    later: bool = False  # the new day is later than the ordered one
    named: tuple[tuple[DifferenceField, str], ...] = ()  # values of the supplier


def build_draft(
    draft_id: str,
    supplier_id: str,
    supplier_name: str,
    language: Literal["zh-TW", "en"],
    questions: list[Question],
    ask_for_attachment: bool,
    about: tuple[str, ...] = (),
    sentence_codes: tuple[str, ...] = (),
) -> SupplierDraft:
    """Only order data, the supplier's own values and open questions. No stock, stop date, work
    order or target price can come in: there is no argument for them. The words of the supplier
    are not repeated.

    `about`: the orders the supplier wrote about. `sentence_codes`: a price, a surcharge or a
    cancellation without an order line that needs an explanation."""
    chinese = language == "zh-TW"
    names = {
        DifferenceField.DATE: ("到貨日", "the arrival date at our plant"),
        DifferenceField.QUANTITY: ("數量", "the quantity"),
        DifferenceField.SPLIT: ("各批的到貨日與數量", "arrival date and quantity of each delivery"),
        DifferenceField.PRICE: ("單價", "the unit price"),
        DifferenceField.CURRENCY: ("幣別", "the currency"),
    }
    general = {
        "PRICE": (
            "您提到價格，請說明適用的訂單、項次、新單價與生效日",
            "You mention a price. Which orders and items does it concern, what is the new unit "
            "price, and from which day?",
        ),
        "PERCENT": (
            "您提到價格的調整比例，請說明適用的訂單、項次與生效日",
            "You mention a percentage. Which orders and items does it concern, and from which day?",
        ),
        "SURCHARGE": (
            "您提到額外費用，請說明適用的訂單、金額與原因",
            "You mention an extra cost. Which order does it concern, how much is it, and why?",
        ),
        "CANCEL": (
            "您提到取消，請說明是哪一張訂單的哪一項；在確認之前訂單照舊",
            "You mention a cancellation. Which order and item do you mean? Until this is clear, "
            "the order stays as it is.",
        ),
    }
    other = (
        "您的訊息有一句我們不清楚，請說明適用的訂單與項次",
        "One sentence of your message is not clear to us. Which order and item does it concern?",
    )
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
        values = dict(q.named)
        if chinese:
            head = f"- {first.po_id} 第 {first.line_no} 項（{first.material_id}；訂單：{quantity}{price}）"
            wanted = "、".join(names[f][0] for f in q.fields)
            said = "、".join(f"{names[f][0]}「{value}」" for f, value in q.named)
            if q.cancel:
                rows.append(f"{head}：您提到取消或無法供貨，請確認是否如此；確認之前訂單照舊。")
            elif q.refused:
                rows.append(
                    f"{head}：您提出的{said or wanted}我們無法接受，請依訂單執行並回覆確認。"
                )
            elif q.not_this_order:
                rows.append(f"{head}：您提出的{said or wanted}不適用本訂單，本訂單維持原{wanted}。")
            elif q.agreed:
                rows.append(f"{head}：我們同意{said}。")
            elif q.checking:
                rows.append(f"{head}：您提出的{said}仍在內部確認中，我們尚未同意。")
            else:
                asked = []
                if q.difficult:
                    asked.append(
                        "您表示訂單的日期有困難，請告知最早可到貨的日期，以及能否先交一部分"
                    )
                for f in q.fields:
                    if q.difficult and f in ON_WHICH_DAY:
                        continue
                    if q.certain and f in values:
                        asked.append(f"您提出的{names[f][0]}「{values[f]}」我們已收到，尚未同意")
                    elif f in values:
                        asked.append(f"您提到 {values[f]}，請確認這是否為{names[f][0]}")
                    else:
                        asked.append(f"請確認{names[f][0]}")
                if q.certain and q.later:
                    asked.append("請問能否提早到貨，或先交一部分")
                elif q.certain and DifferenceField.QUANTITY in q.fields:
                    asked.append("請說明與訂單數量的差異如何處理")
                elif q.certain and set(q.fields) & set(ON_WHICH_DAY):
                    asked.append("請問能否依訂單的日期與數量到貨")
                if DifferenceField.PRICE in q.fields:
                    asked.append("請說明單價是否含稅，以及從哪一張訂單開始")
                rows.append(f"{head}：{'；'.join(asked)}。")
        else:
            head = f"- {first.po_id} item {first.line_no} ({first.material_id}; order: {quantity}{price})"
            wanted = " and ".join(names[f][1] for f in q.fields)
            said = " and ".join(f"{names[f][1]} {value}" for f, value in q.named)
            if q.cancel:
                rows.append(
                    f"{head}: you mention that you cancel or cannot supply. Please confirm whether "
                    "this is so. Until then the order stays as it is."
                )
            elif q.refused:
                rows.append(
                    f"{head}: we cannot accept {said or wanted}. Please keep to the order and confirm."
                )
            elif q.not_this_order:
                rows.append(
                    f"{head}: {said or wanted} does not apply to this order. {wanted.capitalize()} of this "
                    "order stays as it is."
                )
            elif q.agreed:
                rows.append(f"{head}: we agree to {said}.")
            elif q.checking:
                rows.append(f"{head}: we are still checking {said} and have not agreed yet.")
            else:
                asked = []
                if q.difficult:
                    asked.append(
                        "you say that the ordered day is difficult; please tell us the earliest "
                        "possible day of arrival, and whether a part can come first"
                    )
                for f in q.fields:
                    if q.difficult and f in ON_WHICH_DAY:
                        continue
                    if q.certain and f in values:
                        asked.append(
                            f"we have noted {names[f][1]} {values[f]} and have not agreed yet"
                        )
                    elif f in values:
                        asked.append(
                            f"you wrote {values[f]}; please confirm that this is {names[f][1]}"
                        )
                    else:
                        asked.append(f"please confirm {names[f][1]}")
                if q.certain and q.later:
                    asked.append("is an earlier day possible, or can a part come first?")
                elif q.certain and DifferenceField.QUANTITY in q.fields:
                    asked.append("what happens with the difference to the ordered quantity?")
                elif q.certain and set(q.fields) & set(ON_WHICH_DAY):
                    asked.append("can you deliver on the day and with the quantity of the order?")
                if DifferenceField.PRICE in q.fields:
                    asked.append("does the price include tax, and from which order is it valid?")
                rows.append(f"{head}: {'; '.join(asked)}.".replace("?.", "?"))
    for code in dict.fromkeys(sentence_codes):
        text = general.get(code, other)
        rows.append(f"- {text[0]}。" if chinese else f"- {text[1]}")
    if ask_for_attachment:
        rows.append(
            "- 我們沒有收到附件，請再寄一次。"
            if chinese
            else "- We did not receive the attachment. Please send it again."
        )

    orders = ", ".join(about or dict.fromkeys(q.schedules[0].po_id for q in questions))
    asks_date = any(
        not (q.refused or q.agreed or q.checking or q.cancel or q.not_this_order)
        and {DifferenceField.DATE, DifferenceField.SPLIT} & set(q.fields)
        for q in questions
    )
    if chinese:
        subject = f"關於訂單 {orders} 的回覆" if orders else "您的回覆"
        lines = [f"{supplier_name} 您好：", ""]
        lines += (
            ["謝謝您的回覆。我們的答覆與問題如下：", *rows] if rows else ["您的回覆已收到，謝謝。"]
        )
        if asks_date:
            lines.append("日期請以到達我廠的日期為準。")
        lines += ["", "謝謝。"]
    else:
        subject = f"Your reply about order {orders}" if orders else "Your reply"
        lines = [f"Dear {supplier_name},", ""]
        if rows:
            lines += ["Thank you for your reply. Our answers and questions:", *rows]
        else:
            lines.append("Thank you, we have received your reply.")
        if asks_date:
            lines.append("Please state each date as the day of arrival at our plant.")
        lines += ["", "Best regards"]
    return SupplierDraft(
        draft_id=draft_id,
        supplier_id=supplier_id,
        language=language,
        subject=subject,
        body="\n".join(lines),
    )
