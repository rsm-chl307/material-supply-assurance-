# ruff: noqa: RUF001, E501
"""Ordinary messages: a person should not have to read them again. SYNTHETIC, invented here.

They were written before the rules. A few that stay unclear are left out; see the task record."""

from __future__ import annotations

import pytest
from test_replies_example import compare, summary

ALL = {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"}
LATER = {"4711/2": "DATE 2027-03-24 +6"}

MESSAGES: list[tuple[str, dict[str, str]]] = [
    (
        "林小姐您好：\nPO-4711 第1項 3/15、第2項 3/18、第3項 3/22，以上皆可如期到貨。\n晶研材料 陳先生",
        ALL,
    ),
    ("PO-4711\n1. MX-10 3/15\n2. MX-20 3/18\n3. MX-30 3/22\n以上三項皆可如期到貨", ALL),
    ("PO-4711 三項皆可如期到貨，感謝。", ALL),
    ("PO-4711 第2項 交期OK 3/18", {"4711/2": "SAME"}),
    ("PO-4711 第2項 維持 3/18", {"4711/2": "SAME"}),
    ("PO-4711 第2項仍為 3/18，謝謝", {"4711/2": "SAME"}),
    (
        "Dear Amy-san,\nWe confirm delivery of PO-4711 item 2 to your factory on March 18, 2027.\nBest regards,\nKenji Sato",
        {"4711/2": "SAME"},
    ),
    (
        "Dear Ms. Chen,\n\nThank you for your e-mail.\nWe confirm delivery to your factory on March 18, 2027 for PO-4711 item 2.\n\nYours faithfully\nM. Tanaka",
        {"4711/2": "SAME"},
    ),
    ("PO-4711 第2項 交期 2027/3/18 到廠", {"4711/2": "SAME"}),
    ("PO-4711 第2項 116/3/18 到貨", {"4711/2": "SAME"}),
    ("PO-4711 第2項 116.3.24 到貨", LATER),
    ("PO-4711 第1項第2項第3項全部OK", ALL),
    ("PO-4711 我們都會準時交，不用擔心", ALL),
    ("好的，PO-4711 第2項 3/18 到，沒問題", {"4711/2": "SAME"}),
    ("嗨 Amy，PO-4711 第2項 3/18 會到喔！有問題再 call 我 0912-345-678", {"4711/2": "SAME"}),
    ("PO-4711 第2項 3/24 到廠，原因：電鍍排程延誤，造成困擾深感抱歉", LATER),
    ("PO-4711 第2項因颱風停班一天，順延至 3/24 到貨", LATER),
    ("PO-4711 第2項要晚幾天，3/24 會送到，歹勢", LATER),
    ("PO-4711 第2項 3/24 才能到貨，其他兩項照原交期", {**ALL, **LATER}),
    ("抱歉，PO-4711 第2項 3/18 來不及，改 3/24 到貨可以準時", LATER),
    (
        "PO-4711 item 2: new delivery date March 24 (arrival at your plant). Reason: machine maintenance.",
        LATER,
    ),
    ("PO-4711 item 2 will arrive at your warehouse on March 24 instead of March 18.", LATER),
    ("Hi Lin, PO-4711 item 2 - arrival 3/24/2027, sorry for the delay!", LATER),
    (
        "Dear customer, please be informed that PO-4711 item 2 will be delivered on 24 March 2027.",
        LATER,
    ),
    ("We regret that PO-4711 item 2 will arrive six days late, on March 24.", LATER),
    (
        "Our apologies, item 2 of PO-4711 slips to March 24. All other items remain as scheduled.",
        {**ALL, **LATER},
    ),
    ("PO-4711: all items on time.", ALL),
    ("PO-4711 - confirmed, thanks!", ALL),
    ("Confirming PO-4711 item 2 for March 18, 500 pcs.\n\nSent from my iPhone", {"4711/2": "SAME"}),
    ("Yes, PO-4711 item 2 will be at your plant on March 18.", {"4711/2": "SAME"}),
    ("No change on PO-4711.", ALL),
    (
        "PO-4711 item 2: ETA your factory March 18, qty 500, price TWD 14, all per PO.",
        {"4711/2": "SAME"},
    ),
    ("PO-4711 第2項數量 500 片、單價 14 元、交期 3/18，確認無誤。", {"4711/2": "SAME"}),
    (
        "PO-4711 第2項這次只能先給 450 片，3/18 到貨，剩下 50 片 3/24 到貨",
        {"4711/2": "SPLIT 2027-03-18 450; 2027-03-24 50"},
    ),
    (
        "PO-4711 第1項分兩次到：3/15 到 600 片，3/22 到 400 片",
        {"4711/1": "SPLIT 2027-03-15 600; 2027-03-22 400"},
    ),
    ("PO-4711 第2項單價改 15 元，3/18 照樣到貨", {"4711/2": "PRICE 15"}),
    ("PO-4711 第2項單價改為 14.8 元，因銅價上漲，請見諒", {"4711/2": "PRICE 14.8"}),
    ("PO-4711 第2項數量改成 480 片，交期一樣", {"4711/2": "QUANTITY 480"}),
    ("MX-20 導光板 黑色 3/24 到貨 (PO-4711)", LATER),
    ("回覆如下：\nPO-4711-1 3/15 OK\nPO-4711-2 3/24 到貨\nPO-4711-3 3/22 OK", {**ALL, **LATER}),
    ("PO-4711 交期回覆\n項次 料號 到貨日\n1 MX-10 3/15\n2 MX-20 3/18\n3 MX-30 3/22", ALL),
    (
        "您好\n第1項：3/15 可到\n第2項：3/18 可到\n第3項：3/22 可到\n以上回覆 PO-4711\n業務 張雅婷",
        ALL,
    ),
    (
        "早安，\nPO-4711 第3項 3/22(一) 上午到貨。\n謝謝！\n\n張雅婷\n業務助理\n0922-111-222",
        {"4711/3": "SAME"},
    ),
    ("PO-4711 第2項確定可以在 3/18 前送到，請放心～", {"4711/2": "SAME"}),
    ("PO-4711 第2項我們已經和貨運約好，3/18 送達貴廠。", {"4711/2": "SAME"}),
    ("PO-4711 第2項確認 3/18 到貨，發票隨貨附上。", {"4711/2": "SAME"}),
    ("PO-4711 第2項 3/18 到貨，出貨前會再通知您。", {"4711/2": "SAME"}),
    ("PO-4711 第2項如期。順祝週休愉快", {"4711/2": "SAME"}),
    ("Good news: PO-4711 item 2 is finished and will reach you on March 18.", {"4711/2": "SAME"}),
    ("Hello Amy, hope you are well. PO-4711 will be delivered as per your order.", ALL),
    ("Hi,\nas requested, PO-4711 item 2 arrives on March 18.\n\nThx\nBen", {"4711/2": "SAME"}),
    (
        "Dear Lin-san, PO-4711 items 1, 2 and 3 are on schedule. Thank you for your continued support.",
        ALL,
    ),
    ("PO-4711 item 2 / 500 pcs / arrival March 18 / OK", {"4711/2": "SAME"}),
    ("TO: 採購部 林小姐\nFROM: 晶研材料\nPO-4711 第2項 3/18 到貨，請查照。", {"4711/2": "SAME"}),
    ("PO-4711 第2項 3月18日(星期四)可送抵貴公司，請安排收貨。", {"4711/2": "SAME"}),
    ("謝謝提醒，PO-4711 第1、2、3項都會按照訂單日期到貨", ALL),
    ("PO-4711 沒有異動，請依訂單收貨。", ALL),
    ("PO-4711 第2項，工廠回覆 3/18 可到貨。", {"4711/2": "SAME"}),
    (
        "您好，PO-4711 第2項 3/18 會準時到貨。\n--\n晶研材料股份有限公司\nTEL: 03-1234567 FAX: 03-7654321\nE-mail: sales@example.com",
        {"4711/2": "SAME"},
    ),
    ("王小姐您好，\nPO-4711 共三項，都能如期交貨。\n祝 商祺", ALL),
    (
        "PO-4711\n第1項 3/15\n第2項 3/18\n第3項 3/22\n以上交期均無問題，謝謝。\n晶研材料有限公司 業務部 李小姐",
        ALL,
    ),
    ("PO-4711 第2項交期 3/18 OK", {"4711/2": "SAME"}),
    ("PO-4711 第1項 OK、第2項 OK、第3項 OK", ALL),
    ("PO-4711 第1項3/15到貨，第2項3/18到貨，第3項3/22到貨，請放心。", ALL),
    ("PO-4711 第2項依照訂單 3/18 送到，請收貨同仁協助。", {"4711/2": "SAME"}),
    ("PO-4711 第2項預計 3/18 早上到貨，司機會先打電話。", {"4711/2": "SAME"}),
    ("您好！PO-4711 第2項已經排入生產，3/18 可以準時到貨。", {"4711/2": "SAME"}),
    ("PO-4711 第2項已完工，3/18 送達貴廠。", {"4711/2": "SAME"}),
    ("PO-4711 第2項 3/18 如期送達，感謝您的耐心等候。", {"4711/2": "SAME"}),
    ("PO-4711 第3項沒問題，3/22 到。", {"4711/3": "SAME"}),
    ("PO-4711 三個項目都準時。", ALL),
    ("PO-4711 今天跟工廠確認過了，全部可以準時到貨。", ALL),
    ("PO-4711 按原交期，謝謝。陳小明", ALL),
    ("不好意思這麼晚回覆，PO-4711 全部照交期。", ALL),
    ("Hi Amy,\n\nAll three items of PO-4711 will arrive on time.\n\nBR,\nTom", ALL),
    (
        "Dear Ms Lin,\nPO-4711 item 2: March 18 confirmed.\nKind regards,\nTom Baker\nSales Manager\nTestwerk GmbH",
        {"4711/2": "SAME"},
    ),
    (
        "Hello,\n\nPO-4711 item 1 - March 15\nPO-4711 item 2 - March 18\nPO-4711 item 3 - March 22\n\nAll dates are arrival dates at your plant.\n\nBest,\nTom",
        ALL,
    ),
    ("We can confirm that PO-4711 item 2 will arrive on 18 March as planned.", {"4711/2": "SAME"}),
    ("PO-4711 is on track, nothing has changed.", ALL),
    (
        "Item 2 of PO-4711 will be delivered to you on March 18. Have a nice weekend!",
        {"4711/2": "SAME"},
    ),
    ("PO-4711 item 2 will be delivered on Thursday, March 18, 2027.", {"4711/2": "SAME"}),
    ("Sorry for the late answer. PO-4711 item 2 arrives March 18.", {"4711/2": "SAME"}),
    (
        "As discussed on the phone, PO-4711 item 2 arrives at your factory on March 18.",
        {"4711/2": "SAME"},
    ),
    ("PO-4711: we will deliver all items on the dates you requested.", ALL),
    ("Everything is fine with PO-4711, delivery as ordered.", ALL),
    ("Order PO-4711 confirmed as per your purchase order. Thank you for your business.", ALL),
    ("We received your mail. PO-4711 will be delivered on schedule.", ALL),
    (
        "PO-4711 item 2 now arrives on March 24 because of a machine breakdown. We apologize for the inconvenience.",
        LATER,
    ),
    ("Unfortunately PO-4711 item 2 is delayed. New arrival date: March 24.", LATER),
    ("PO-4711 item 2 will be 6 days late and arrive on March 24.", LATER),
    ("Please note that PO-4711 item 2 has been rescheduled to March 24.", LATER),
    ("The delivery date of PO-4711 item 2 changes from March 18 to March 24.", LATER),
    ("PO-4711 第2項交期由 3/18 改為 3/24，造成不便敬請見諒。", LATER),
    ("PO-4711 第2項因原料晚到，改 3/24 到貨。", LATER),
    ("PO-4711 第2項 3/18 改 3/24 到。", LATER),
    ("PO-4711 第2項機台故障，3/24 才會到貨，非常抱歉。", LATER),
    ("PO-4711 第2項交期延後六天，3/24 到貨。", LATER),
    ("PO-4711 第2項需延至 3/24 到廠，其餘不變。", {**ALL, **LATER}),
    ("PO-4711 第1、3項如期，第2項 3/24 到貨。", {**ALL, **LATER}),
    ("PO-4711 第2項可以提早，3/16 就能到貨。", {"4711/2": "DATE 2027-03-16 -2"}),
    (
        "Good news, PO-4711 item 2 can arrive earlier, on March 16.",
        {"4711/2": "DATE 2027-03-16 -2"},
    ),
    ("PO-4711 第2項數量不足，只能交 450 片，3/18 到貨。", {"4711/2": "QUANTITY 450"}),
    ("PO-4711 item 2: we can only deliver 450 pcs on March 18.", {"4711/2": "QUANTITY 450"}),
    (
        "PO-4711 第2項分兩批：3/18 到 300 片，3/24 到 200 片。",
        {"4711/2": "SPLIT 2027-03-18 300; 2027-03-24 200"},
    ),
    (
        "PO-4711 item 2 in two deliveries: 300 pcs arriving March 18 and 200 pcs arriving March 24.",
        {"4711/2": "SPLIT 2027-03-18 300; 2027-03-24 200"},
    ),
    ("PO-4711 第2項單價調整為 15 元，交期 3/18 不變。", {"4711/2": "PRICE 15"}),
    ("PO-4711 item 2: the unit price is now TWD 15. Delivery on time.", {"4711/2": "PRICE 15"}),
    ("PO-4711 第2項單價漲 5%，請確認。", {"4711/2": "PRICE 14.7"}),
    ("Amy 您好\n\nPO-4711 第2項 3/18 到貨沒問題\n\n謝謝\n小陳\n0933-456-789", {"4711/2": "SAME"}),
    ("PO-4711 第2項 3/18 到貨\n祝您有美好的一天\n李大同 敬上", {"4711/2": "SAME"}),
    ("PO-4711 第2項沒問題的，3/18 一定到，請您放心！", {"4711/2": "SAME"}),
    ("PO-4711 第2項 明天會出貨，3/18 到貨。", {"4711/2": "SAME"}),
    ("PO-4711 第2項貨已備妥，3/18 送貨。", {"4711/2": "SAME"}),
    ("PO-4711 第2項 3/18 下午兩點左右送到。", {"4711/2": "SAME"}),
    ("PO-4711 第2項 500 片 3/18 一次到齊。", {"4711/2": "SAME"}),
    ("PO-4711 交期都不變，如有變動會提前通知。", ALL),
    ("PO-4711 三項材料都在倉庫，會按時送過去。", ALL),
    ("已收到您的來信，PO-4711 會依貴司要求日期到貨。", ALL),
    (
        "Dear Lin-san,\nThank you for your inquiry about PO-4711.\nItem 2 will reach your factory on March 18 as requested.\nSincerely yours,\nHiroshi Yamada",
        {"4711/2": "SAME"},
    ),
    ("林小姐早，PO-4711 三項都排進這週的出貨計畫了，交期不會變。", ALL),
    ("PO-4711 第2項：3/18 到貨，請準備收貨空間。", {"4711/2": "SAME"}),
    ("PO-4711 第1項3/15、第2項3/18、第3項3/22到貨。以上，謝謝。", ALL),
    ("PO-4711 第2項 3/18(四) 到貨 OK", {"4711/2": "SAME"}),
    ("PO-4711 第2項，倉庫有現貨，3/18 送到沒問題。", {"4711/2": "SAME"}),
    ("PO-4711 照單交貨。", ALL),
    ("PO-4711 第2項工廠那邊說 3/18 可以到，我會盯。", {"4711/2": "SAME"}),
    ("您好，關於 PO-4711 的交期，我們可以配合，不會延誤。", ALL),
    ("PO-4711 第2項 3/18 中午前到廠。", {"4711/2": "SAME"}),
    ("PO-4711 第2項真的很抱歉，要到 3/24 才能到貨，我們會盡快趕工。", LATER),
    ("PO-4711 第2項交期異動：3/18 → 3/24", LATER),
    ("PO-4711 第2項：3/24 到貨（原 3/18）", LATER),
    ("PO-4711 第2項 3/18 到不了，3/24 會到。", LATER),
    (
        "PO-4711 第2項先到 200 片 (3/18)，剩下 300 片 3/24 到。",
        {"4711/2": "SPLIT 2027-03-18 200; 2027-03-24 300"},
    ),
    ("PO-4711 第3項數量改 1900，3/22 到貨。", {"4711/3": "QUANTITY 1900"}),
    ("PO-4711 第2項單價從 14 元調為 15 元。", {"4711/2": "PRICE 15"}),
    ("Hi Amy, PO-4711 looks good, everything will arrive as planned.", ALL),
    ("PO-4711 item 2 — we'll have it at your dock on March 18.", {"4711/2": "SAME"}),
    ("PO-4711 item 2: in production, arrival March 18 is safe.", {"4711/2": "SAME"}),
    ("PO-4711: item 1 March 15, item 2 March 18, item 3 March 22 (arrival).", ALL),
    (
        "Hi, quick update: PO-4711 item 2 arrives on March 18 as agreed. Talk soon, Ben",
        {"4711/2": "SAME"},
    ),
    ("Please expect PO-4711 item 2 at your factory on March 24, not March 18.", LATER),
    ("Due to a delay at our supplier, PO-4711 item 2 will only arrive on March 24.", LATER),
    ("PO-4711 item 2: price increase to TWD 15 per piece.", {"4711/2": "PRICE 15"}),
    ("For PO-4711 item 2 we can ship 450 pcs only, arriving March 18.", {"4711/2": "QUANTITY 450"}),
    ("To: Purchasing\nRe your question about PO-4711: all items on time.", ALL),
    (
        "Dear Purchasing Team,\nPO-4711 item 2 arrives March 18.\nWith best wishes\nAnna Schmidt",
        {"4711/2": "SAME"},
    ),
    ("PO-4711 第2項 3/18 到貨，數量正確，價格不變。", {"4711/2": "SAME"}),
    ("PO-4711 三項都會在訂單日期前送達。", ALL),
    ("PO-4711 第2項 3月18號會到貴廠。", {"4711/2": "SAME"}),
    ("PO-4711 第2項 27/3/18 到貨。", {"4711/2": "SAME"}),
    ("PO-4711 第2項更正：3/24 到貨才對。", LATER),
    ("PO-4711 OK，謝謝您！", ALL),
    ("辛苦了，PO-4711 都照計畫走。", ALL),
]


@pytest.mark.parametrize(("body", "expected"), MESSAGES)
def test_an_ordinary_message_needs_no_second_look(body: str, expected: dict[str, str]) -> None:
    comparison = compare(body)[0]
    assert summary(comparison) == expected
    assert not comparison.other_sentences and not comparison.not_assigned


@pytest.mark.parametrize(
    "body",
    [
        "PO-4711 三項皆可如期到貨，但第2項少 50 片。",
        "PO-4711 三項都準時，前兩項先出一半。",
        "PO-4711 第1項 3/15、第2項 3/18、第3項 3/22，以上皆可如期到貨，前提是本週付款。",
        "PO-4711 全部OK，除了黑色那款。",
        "PO-4711 第2項不OK",
        "PO-4711 第2項維持 3/24",
        "PO-4711 如期。\n取消 小陳",
        "PO-4711 如期\n業務 停工中",
        "PO-4711 as ordered. Machine breakdown at our plant.",
        "PO-4711 如期。有問題再找我談漲價",
        "PO-4711 第2項 3/18 到貨，出貨前會再通知正確數量。",
        "PO-4711 第2項 3/18 到貨 (原 450 片)",
    ],
)
def test_the_new_words_hide_nothing(body: str) -> None:
    comparison = compare(body)[0]
    seen = [line for line in comparison.lines if line.status.value in ("UNCLEAR", "CHANGED")]
    assert seen or comparison.other_sentences or comparison.not_assigned
