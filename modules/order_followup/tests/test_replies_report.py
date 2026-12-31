# ruff: noqa: RUF001
"""Assigning, correcting, accepting; the report and the draft. SYNTHETIC."""

from __future__ import annotations

import inspect
from datetime import UTC, date, datetime
from decimal import Decimal

from test_replies_example import MONDAY, compare, orders, short

from domain_contracts.provenance import DataOrigin
from followup_contracts import (
    DateBasis,
    Decision,
    Delivery,
    DifferenceField,
    InternalReport,
    LineResult,
    LineStatus,
    MessageKind,
    OpenPoLine,
    ReplyComparison,
    ReportVerdict,
)
from order_followup.replies import (
    Question,
    assign_line,
    build_draft,
    build_report,
    correct_line,
    promises_for,
)

F = DifferenceField


def schedules(po: str, line: int) -> list[OpenPoLine]:
    return [o for o in orders() if (o.po_id, o.line_no) == (po, line)]


def line_of(body: str, po: str, line_no: int) -> LineResult:
    for line in compare(body)[0].lines:
        if (line.po_id, line.line_no) == (po, line_no):
            return line
    raise AssertionError("no such line")


def accepted(line: LineResult, *fields: DifferenceField) -> list[tuple[int, str, str]]:
    entries = promises_for(
        schedules(line.po_id, line.line_no),
        line,
        set(fields),
        MONDAY,
        lambda s: s.due_date,
        "R-0001",
    )
    return [(p.schedule_no, str(p.promised_date), str(p.quantity)) for p in entries]


def report_of(comparison: ReplyComparison) -> InternalReport:
    now = datetime(2027, 3, 8, tzinfo=UTC)
    return build_report("X", now, "Lin", DataOrigin.SYNTHETIC, "Testwerk", comparison)


def decided(comparison: ReplyComparison, decision: Decision) -> ReplyComparison:
    lines = []
    for line in comparison.lines:
        differences = [d.model_copy(update={"decision": decision}) for d in line.differences]
        lines.append(line.model_copy(update={"differences": tuple(differences)}))
    return comparison.model_copy(update={"lines": tuple(lines)})


def test_accepted_dates_and_quantities() -> None:
    both = line_of("PO-4711 第1項 3/19 到貨 800 pcs", "PO-4711", 1)
    assert accepted(both, F.DATE, F.QUANTITY) == [(1, "2027-03-19", "800")]
    assert accepted(both, F.DATE) == [(1, "2027-03-19", "None")]
    assert accepted(both, F.QUANTITY) == [(1, "2027-03-15", "800")]
    assert accepted(both) == []
    price = line_of("PO-4711 第1項單價 13 元", "PO-4711", 1)
    assert accepted(price, F.PRICE) == []


def test_an_accepted_split_fills_the_schedules_one_after_the_other() -> None:
    one = line_of("PO-4711 第1項 3/16 先到 600，其餘 3/23 到", "PO-4711", 1)
    assert accepted(one, F.SPLIT) == [(1, "2027-03-16", "600"), (1, "2027-03-23", "400")]
    two = line_of("PO-4820 第4項 3/30 交 300、4/13 交 100", "PO-4820", 4)
    assert accepted(two, F.SPLIT) == [
        (1, "2027-03-30", "200"),
        (2, "2027-03-30", "100"),
        (2, "2027-04-13", "100"),
    ]
    less = line_of("PO-4820 第4項 200 pcs 4/1 到貨", "PO-4820", 4)
    assert accepted(less, F.SPLIT) == [(1, "2027-04-01", "200"), (2, "2027-04-06", "0")]


def test_a_person_assigns_a_sentence() -> None:
    comparison, _ = compare("導光板 3/19 到貨。導光板單價 13 元。")
    first, second = comparison.not_assigned
    line = assign_line(schedules("PO-4711", 1), comparison.lines[0], first)
    assert short(line) == "DATE 2027-03-19 +4"
    line = assign_line(schedules("PO-4711", 1), line, second)
    assert short(line) == "DATE 2027-03-19 +4 | PRICE 13"
    # A second date for the same line: both are shown, none is chosen.
    line = assign_line(schedules("PO-4711", 1), line, first.model_copy(update={"quote": "again"}))
    assert line.status is LineStatus.UNCLEAR and len(line.deliveries) == 2


def test_a_person_corrects_a_line() -> None:
    unclear = line_of("PO-4711 第1項月底到貨", "PO-4711", 1)
    one = [Delivery(promised_date=date(2027, 3, 30))]
    fixed = correct_line(schedules("PO-4711", 1), unclear, one, None)
    assert short(fixed) == "DATE 2027-03-30 +15"
    as_ordered = [Delivery(promised_date=date(2027, 3, 15))]
    assert short(correct_line(schedules("PO-4711", 1), unclear, as_ordered, None)) == "SAME"
    shipped = [Delivery(promised_date=date(2027, 3, 15), basis=DateBasis.SHIPMENT)]
    assert short(correct_line(schedules("PO-4711", 1), unclear, shipped, None)) == "UNCLEAR"
    # A price difference that was not touched stays, and a typed price keeps the open date.
    priced = line_of("PO-4711 第1項單價改為 13 元", "PO-4711", 1)
    assert short(correct_line(schedules("PO-4711", 1), priced, one, None)) == (
        "DATE 2027-03-30 +15 | PRICE 13"
    )
    typed = correct_line(schedules("PO-4711", 1), unclear, [], Decimal(14))
    assert short(typed) == "PRICE 14 | unclear"


def test_the_report() -> None:
    accepted_date = decided(compare("PO-4711 第1項 3/19 到貨")[0], Decision.ACCEPT)
    result = report_of(accepted_date)
    assert result.verdict is ReportVerdict.ACTION_NEEDED
    assert result.kind is MessageKind.ORDER_REPLY
    assert "UPDATE_ERP" in [step.code for step in result.next_steps]
    assert "PO-4711 第 1 項交期：2027-03-15 → 2027-03-19（延後 4 天），接受。" in result.summary

    nothing = report_of(compare("所有訂單準時交貨")[0])
    assert nothing.verdict is ReportVerdict.NOTHING_TO_DO
    assert len(nothing.summary.splitlines()) == 1 and not nothing.next_steps

    thanks = report_of(compare("收到，謝謝")[0])
    assert thanks.verdict is ReportVerdict.WAITING_FOR_SUPPLIER
    assert thanks.kind is MessageKind.OTHER
    assert report_of(compare("附件是新版圖面")[0]).kind is MessageKind.SPECIFICATION


def test_the_draft_can_hold_nothing_internal() -> None:
    allowed = {"draft_id", "supplier_id", "supplier_name", "language", "questions"}
    # Round 3: `about` holds order numbers and `sentence_codes` codes of the program. `named` holds
    # values of the supplier; agreed, checking and cancel are yes or no.
    allowed |= {"ask_for_attachment", "about", "sentence_codes"}
    assert set(inspect.signature(build_draft).parameters) == allowed
    fields = {"schedules", "fields", "refused", "agreed", "checking", "cancel", "named"}
    # Round 4: four more yes or no.
    fields |= {"not_this_order", "difficult", "certain", "later"}
    assert set(Question.__dataclass_fields__) == fields

    refused = Question(tuple(schedules("PO-4711", 1)), (F.PRICE,), refused=True)
    asked = Question(tuple(schedules("PO-4820", 4)), (F.DATE, F.QUANTITY))
    chinese = build_draft("D", "S-A", "Testwerk", "zh-TW", [refused, asked], True)
    assert "PO-4711 第 1 項" in chinese.body and "12.5 TWD" in chinese.body
    assert "無法接受" in chinese.body and "附件" in chinese.body
    english = build_draft("D", "S-A", "Testwerk", "en", [refused, asked], False)
    assert "PO-4820 item 4" in english.body and "2027-03-30 200; 2027-04-06 200" in english.body
    assert english.body.isascii()
    for word in ("庫存", "停線", "stock", "work order"):
        assert word not in chinese.body + english.body


def test_the_letter_says_what_was_agreed_and_what_is_open() -> None:
    first, second, third = (tuple(schedules("PO-4711", n)) for n in (1, 2, 3))
    questions = [
        Question(first, (F.DATE,), agreed=True, named=((F.DATE, "2027-03-19"),)),
        Question(second, (F.DATE,), checking=True, named=((F.DATE, "2027-03-24"),)),
        Question(third, (F.PRICE,), named=((F.PRICE, "4"),)),
        Question(third, (F.DATE,), cancel=True),
    ]
    about = ("PO-4711",)
    chinese = build_draft("D", "S-A", "T", "zh-TW", questions, False, about, ("SURCHARGE",))
    for words in (
        "我們同意到貨日「2027-03-19」",
        "到貨日「2027-03-24」仍在內部確認中，我們尚未同意",
        "您提到 4，請確認這是否為單價",
        "確認之前訂單照舊",
        "您提到額外費用",
    ):
        assert words in chinese.body
    assert "PO-4711" in chinese.subject
    english = build_draft("D", "S-A", "T", "en", questions, False, about, ("CANCEL",))
    assert "we agree to the arrival date at our plant 2027-03-19" in english.body
    assert "have not agreed yet" in english.body and english.body.isascii()


def test_the_report_of_the_new_decisions() -> None:
    later = decided(compare("PO-4711 第2項下一批起單價 15 元")[0], Decision.NOT_THIS_ORDER)
    assert "不適用本採購單，採購單維持不變" in report_of(later).summary
    asked = decided(compare("所有訂單準時交貨，PO-4711 第2項 3/24 到貨")[0], Decision.ASK_INTERNAL)
    assert "請物控確認，尚未同意" in report_of(asked).summary
