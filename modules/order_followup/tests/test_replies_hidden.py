# ruff: noqa: RUF001, E501
"""Nothing is passed over in silence. Invented messages, received on Monday 2027-03-08."""

from __future__ import annotations

import re
import time
from datetime import date

import pytest
from test_replies_example import MONDAY, NAMES, ROWS, compare, summary
from test_replies_read import CASES, NOT_ASSIGNED, OTHER, WARNINGS

from followup_contracts import LineStatus, ReplyComparison
from order_followup.replies import places as at
from order_followup.replies import words as w
from order_followup.replies.dates import find_dates
from order_followup.replies.facts import unexplained
from order_followup.replies.read import split_old_text

# A confirmation, and something that limits it, takes it back or changes the goods.
HIDDEN = [
    "PO-4711 第2項如期，不過外箱這次沒有貼標",
    "PO-4711 第2項 3/18 到貨沒問題，顏色會有一點色差",
    "PO-4711 第2項照訂單，惟尾數三十片下回補齊",
    "PO-4711 第2項沒問題，包裝改用紙箱",
    "PO-4711 第2項準時交貨，但卸貨請貴司自理",
    "PO-4711 第2項確認。\n剛剛寫錯了，請以下一封為主",
    "PO-4711 第2項確認無誤\n上面那段作廢",
    "PO-4711 第2項照舊\nPS 只有九成",
    "PO-4711 第2項 3/18 交貨，厚度會薄 0.1mm",
    "PO-4711 第2項 3/18 交貨，由越南廠製造",
    "PO-4711 第2項如期，惟須貴司先提供模仁",
    "PO-4711 第2項如期交貨，保固縮短為半年",
    "PO-4711 第2項 OK，產地換了",
    "PO-4711 第2項 OK 才怪",
    "PO-4711 第2項照訂單數量打對折",
    "PO-4711 第2項維持原交期，前提是貴司本週確認樣品",
    "PO-4711 第2項 3/18 到貨。數量少一成。",
    "PO-4711 第2項 3/18 到貨。以前一封信的內容才對。",
    "PO-4711 第2項 3/18 到貨 5OO片",
    "PO-4711 第2項 3/18 到貨，其中 60 片是回收料",
    "PO-4711 第2項 3/18 到貨，每片加 0.5 元",
    "PO-4711 第2項沒問題，等我們老闆點頭",
    "PO-4711 第2項沒問題\n老闆說不接",
    "PO-4711 第2項如期，價格另議",
    "PO-4711 第2項如期，僅送達碼頭",
    "PO-4711 第2項如期；檢驗報告隨後補",
    "PO-4711 第2項照訂單交貨，用舊版的料",
    "PO-4711 item 2 as ordered, but in a different colour.",
    "PO-4711 item 2 confirmed. Scrap that, I mixed up two customers.",
    "PO-4711 item 2 confirmed, minus the damaged ones.",
    "PO-4711 item 2 on time, however without certificates.",
    "PO-4711 item 2 is on schedule. Packaging will be bulk instead of trays.",
    "PO-4711 item 2 OK for 18 March, EXW only.",
    "PO-4711 item 2 on time. We ship a substitute grade.",
    "PO-4711 item 2 as ordered, two weeks after the order date.",
    "PO-4711 item 2 as ordered\nUpdate: add ten days",
    "PO-4711 item 2 confirmed (400 good + 100 seconds)",
    "PO-4711 item 2 confirmed, 40 pcs per tray",
    "PO-4711 item 2 on time, unless the strike goes on",
    "PO-4711 item 2 no problem. My colleague disagrees.",
    "PO-4711 item 2 confirmed. Unit price in EUR from now on.",
    "PO-4711 item 2 confirmed. Sorry, typo above.",
    "PO-4711 第2項 3/18 到貨，數量 500 KG",
    "PO-4711 第2項數量 500 沒問題，單價 14 元不含運",
    # Only harmless words, and still not harmless
    "PO-4711 第2項如期，目前沒有任何材料",
    "PO-4711 第2項如期，等待材料",
    "PO-4711 第2項如期，請貴司通知交貨日期",
    "PO-4711 第2項 OK 如有變更數量減半通知",
    "PO-4711 item 2 on time, please confirm the new quantity",
    "PO-4711 item 2 on time, if there is a strike we ship half",
    "PO-4711 第2項 3/18 到貨。能否改空運由貴司付費？",
]


@pytest.mark.parametrize("body", HIDDEN)
def test_a_confirmation_with_something_behind_it(body: str) -> None:
    comparison, _ = compare(body)
    assert "SAME" not in summary(comparison).values()
    assert summary(comparison)["4711/2"].endswith(("UNCLEAR", "unclear"))


S2 = {"4711/2": "SAME"}
ALL = {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"}
PLAIN: list[tuple[str, dict[str, str]]] = [
    ("王小姐早安：\nPO-4711 第2項會準時交貨，請放心。\n謝謝", S2),
    ("陳經理您好，\n感謝貴司長期支持，PO-4711 全部如期交貨。\n祝 商祺", ALL),
    ("您好，PO-4711 第2項 3/18 到貨沒問題，如有任何問題請隨時與我們聯絡，謝謝！", S2),
    ("收到，PO-4711 照訂單交貨，感謝。", ALL),
    ("抱歉晚回覆，PO-4711 第2項照原訂交期交貨", S2),
    ("不好意思回覆晚了。PO-4711 第2項不會延遲。", S2),
    ("PO-4711 第2項已排入生產，3/18 準時到貨", S2),
    ("PO-4711 第2項正在生產中，交期不變", S2),
    ("PO-4711 第2項 3/18 送達貴廠，數量 500 PCS，單價 14 元", S2),
    ("PO-4711 第2項數量、交期、單價均無誤", S2),
    ("PO-4711 三個項次交期都沒問題，辛苦了", ALL),
    ("關於貴司來信詢問 PO-4711 的交期，全部依訂單日期交貨。", ALL),
    ("Lily 您好，PO-4711 第2項確認 3/18 到貨。祝您有美好的一天", S2),
    ("PO-4711 第2項 OK\n謝謝\n小陳", S2),
    ("PO-4711 第2項的貨會在 3/18 上午送到貴廠倉庫", S2),
    ("PO-4711 第2項 3/18(四) 到貨，屆時再麻煩收貨，謝謝", S2),
    (
        "PO-4711 第2項維持原交期。\n\n敬祝 商祺\n業務部 林大明\n電話 02-2345-6789 分機 12\n新北市中和區中正路 100 號 3 樓",
        S2,
    ),
    ("我們剛跟工廠確認過，PO-4711 第2項 3/18 可以準時交貨", S2),
    ("PO-4711 第2項原料已到，3/18 如期交貨", S2),
    ("PO-4711 第2項因連假影響，延到 3/24 到貨，造成不便敬請見諒", {"4711/2": "DATE 2027-03-24 +6"}),
    ("PO-4711 第2項因為原料晚到，要 3/24 才能到貨，非常抱歉", {"4711/2": "DATE 2027-03-24 +6"}),
    (
        "PO-4711 第2項 3/24 到貨\n其他項次照舊\n以上，謝謝",
        {"4711/1": "SAME", "4711/2": "DATE 2027-03-24 +6", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項機台故障，延至 3/24 交貨，其餘不受影響。",
        {"4711/1": "SAME", "4711/2": "DATE 2027-03-24 +6", "4711/3": "SAME"},
    ),
    ("PO-4711 第2項數量只能交 450 片，日期不變", {"4711/2": "QUANTITY 450"}),
    (
        "PO-4711 第2項單價調整為 14.5 元，其他不變",
        {"4711/1": "SAME", "4711/2": "PRICE 14.5", "4711/3": "SAME"},
    ),
    ("Dear Ms. Lin,\nPO-4711 item 2 will be delivered on time.\nBest regards,\nTom", S2),
    (
        "Hi Amy,\n\nThanks for your message. PO-4711 item 2 is on schedule for March 18.\n\nHave a nice weekend!\nTom",
        S2,
    ),
    ("Good morning, we confirm PO-4711 as ordered. Thank you for your business.", ALL),
    ("Sorry for the late reply. PO-4711 item 2 will arrive on March 18 as planned.", S2),
    ("PO-4711 item 2: 500 pcs, delivery March 18, all fine.", S2),
    ("We are pleased to confirm that all items of PO-4711 will be delivered as scheduled.", ALL),
    (
        "PO-4711 item 2 is in production and will be delivered on time. Let me know if you have any questions.",
        S2,
    ),
    (
        "Hello,\nPO-4711 is confirmed.\nKind regards\nJane Miller\nSales Manager\nTestwerk GmbH, Hauptstr. 5, 10115 Berlin\nPhone +49 30 1234567\nwww.testwerk.example",
        ALL,
    ),
    ("Thank you for your order PO-4711. We confirm the delivery dates.", ALL),
    (
        "PO-4711 item 2 arrives March 24 due to a machine breakdown. We apologize for the inconvenience.",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 item 2 will be delayed to March 24. Everything else is on schedule.",
        {"4711/1": "SAME", "4711/2": "DATE 2027-03-24 +6", "4711/3": "SAME"},
    ),
    ("Noted with thanks. PO-4711 item 2 as per order.", S2),
    ("As discussed on the phone, PO-4711 item 2 will arrive on March 18.", S2),
    ("PO-4711 item 2: goods are ready and will reach your plant on March 18.", S2),
    ("您好\n項次2 3/18 可到貨\nPO-4711\n感謝您", S2),
    ("4711 第二項沒問題喔，會準時到～", S2),
    ("PO-4711 第2項 3/18 會到，請安心", S2),
    ("PO-4711 第2項同意貴司要求的 3/18 交貨", S2),
    ("PO-4711 的貨都有備好，會照交期送過去", ALL),
    ("PO-4711 第2項會如期交貨，若有變動會提前告知您", S2),
    ("張課長好，PO-4711 第2項如期到貨", S2),
    ("PO-4711 第2項沒有問題，我們會盯緊進度", S2),
    ("PO-4711 item 2 is on track, no changes to report.", S2),
    ("PO-4711 item 2 on time. If any questions arise, please do not hesitate to contact us.", S2),
    ("新年快樂！PO-4711 第2項如期交貨，今年也請多多指教", S2),
]


@pytest.mark.parametrize(("body", "expected"), PLAIN)
def test_a_plain_message_stays_quiet(body: str, expected: dict[str, str]) -> None:
    comparison, _ = compare(body)
    assert summary(comparison) == expected
    assert not comparison.other_sentences and not comparison.warnings


# More sentences of which each must reach the person.
SHOWN = [
    "PO-4711 NG",
    "PO-4711 交期往後推",
    "PO-4711 W12 出",
    "PO-4711 跟 PO-4820 的交期互換",
    "PO-4711 as ordered\nPO-4820 ditto, minus 5 days",
    "PO-4711 第2項 3/24 到貨，外箱改小",
    "PO-4711 第2項 3/24 到貨\n樣品另寄",
    "PO-4711 第2項 3/18 到貨。\n第1項不含在內。",
    "PO-4711 except item 2\nBlue ones instead",
    "PO-4711 所有項次 3/26 到貨，第2項也是，但第3項不出了",
    "貴司款項已入帳，PO-4711 第2項取消",
    "其他 PO 都照舊，只有這張不行 PO-4711",
    "PO-4711 第2項如期\n謝謝\n取消第1項",
    "PO-4711 第2項如期\nBest regards\nTom\n第1項只有一半",
    "4711-2 ok 3/18, 4711-9 no",
    "PO-4711 第2項：請看圖",
    "Item 2 is on time, item 77 is not.",
    "PO-4711 項次 2 3/18 到 499.5",
]


def everything_shown(comparison: ReplyComparison) -> str:
    quotes = [s.quote for s in comparison.other_sentences]
    quotes += [warning.quote for warning in comparison.warnings]
    quotes += [reply.quote for reply in comparison.not_assigned]
    quotes += comparison.missing_attachments
    for line in comparison.lines:
        quotes += line.unclear
        quotes += [d.quote for d in line.differences]
        if line.status is not LineStatus.SAME:
            quotes.append(line.quote or "")
    return "\n".join(quotes)


ALL_MESSAGES = [
    *HIDDEN,
    *SHOWN,
    *(c[0] for c in [*PLAIN, *CASES, *NOT_ASSIGNED, *OTHER, *WARNINGS]),
]


@pytest.mark.parametrize("body", ALL_MESSAGES, ids=range(len(ALL_MESSAGES)))
def test_every_word_is_explained_or_shown(body: str) -> None:
    comparison, _ = compare(body)
    new_text, _ = split_old_text(body)
    if len(new_text) > 2000:
        return  # shown as NOT_READ with its beginning
    text = w.plain(new_text)
    shown = everything_shown(comparison)
    values = {w.plain(str(value)) for row in ROWS for value in row}
    values |= {"2000", "4711"}
    orders_and_names = "|".join([*(r[0] for r in ROWS), *(r[3] for r in ROWS), *NAMES.values()])
    known = [
        re.compile(orders_and_names, re.IGNORECASE),
        re.compile(r"PO[-\s]?\d{4}(?:-\d)?|第.{1,4}項次?|(?:項次|items?|lines?|#)\s?\d", re.I),
        re.compile("新交期"),
        w.GREETING,
        w.DATES_ARE,
        w.PRICE_BASE,
        at.EXCEPT,
        at.HEADING,
        at.RESPECTIVELY,
    ]
    known += [pattern for _, pattern in at.SCOPES]
    for day in find_dates(text, MONDAY, "MD"):
        text = text[: day.start] + " " * (day.end - day.start) + text[day.end :]
    for clause in re.split(r",(?!\d)|[，。;:|\t\n]", text):
        if any(heading.search(clause.strip()) for _, heading in at.COLUMNS):
            continue
        rest = re.sub(r"[\d-]{8,}", " ", clause) if w.BANK.search(shown) else clause
        for pattern in known:
            rest = pattern.sub(" ", rest)
        rest = re.sub(r"(?<=\d),(?=\d{3})", "", rest)
        for word in unexplained(rest).split():
            if word in values:
                continue
            assert word in w.plain(shown).replace(",", ""), (word, clause, summary(comparison))


# Words that name a value, and whose role is not certain, or that can now be read.
ROLES: list[tuple[str, dict[str, str]]] = [
    ("PO-4711 第2項 3/18 到貨，一片貴 3 塊", {"4711/2": "UNCLEAR"}),
    ("PO-4711 第2項 3/18 到貨，80 片裝一箱", {"4711/2": "UNCLEAR"}),
    ("PO-4711 第2項 3/18 到貨，其中 40 片有刮傷要換", {"4711/2": "UNCLEAR"}),
    ("PO-4711 第2項 3/18 到貨，價格 +2", {"4711/2": "UNCLEAR"}),
    ("PO-4711 第2項單價 15 元(未稅)", {"4711/2": "UNCLEAR"}),
    ("PO-4711 item 2 unit price 15.2 incl. VAT", {"4711/2": "UNCLEAR"}),
    ("PO-4820 第2項單價改 0.06 元", {"4820/2": "UNCLEAR"}),  # ordered per 1000
    ("PO-4711 第2項數量改 40，3/18 到貨", {"4711/2": "UNCLEAR"}),  # below a tenth
    ("PO-4711 第2項數量改 60，3/18 到貨", {"4711/2": "QUANTITY 60"}),
    ("PO-4711 第2項單價改 22 元，3/18 到貨", {"4711/2": "UNCLEAR"}),  # more than half
    ("PO-4711 第2項 3/19 到貨\nPO-4820 第1項 3/12 到貨，價格漲 3%", {"4711/2": "DATE 2027-03-19 +1", "4820/1": "UNCLEAR"}),
    ("PO-4711 第2項順延到下禮拜四", {"4711/2": "UNCLEAR"}),  # that is the old date
    ("PO-4711 第2項提前到 3/25 交貨", {"4711/2": "UNCLEAR"}),
    ("PO-4711 第2項 3/18 沒辦法，最快 3/22 送到貴廠", {"4711/2": "DATE 2027-03-22 +4"}),
    ("PO-4711 第1項人力不夠，分兩批到貨：\n3/16 480\n3/21 520", {"4711/1": "UNCLEAR"}),
    ("PO-4711 第1項分兩批到貨：\n3/16 480\n3/21 520", {"4711/1": "SPLIT 2027-03-16 480; 2027-03-21 520"}),
    ("PO-4711 第2項機台還沒修好，3/22 才能到", {"4711/2": "DATE 2027-03-22 +4"}),
    ("PO-4711 第2項數量改 450，日期照舊，不足的部分無法補", {"4711/2": "QUANTITY 450"}),
    ("PO-4820 第1項 3/12 ok", {"4820/1": "SAME"}),
]  # fmt: skip


@pytest.mark.parametrize(("body", "expected"), ROLES)
def test_a_value_is_offered_only_if_its_role_is_certain(
    body: str, expected: dict[str, str]
) -> None:
    assert summary(compare(body)[0]) == expected


def test_a_question_shows_the_day_it_means() -> None:
    line = compare("PO-4711 第2項 下禮拜三到貨可以嗎")[0].lines[1]
    assert line.unclear == ("PO-4711 第2項 下禮拜三到貨可以嗎 (2027-03-17)",)


def test_another_batch_belongs_to_no_line() -> None:
    for words in ("還有一批要 3/20 才到貨", "The next lot will arrive on March 20."):
        comparison, _ = compare(f"PO-4711 第2項 3/12 出貨\n{words}")
        line = comparison.lines[1]
        assert summary(comparison) == {"4711/2": "UNCLEAR"}
        assert [d.promised_date for d in line.deliveries] == [date(2027, 3, 12)]
        assert [(s.code, s.quote) for s in comparison.other_sentences] == [("DATE", words)]
    split = compare("PO-4711 第1項第一批 600 片 3/16 到，另一批 400 片 3/23 到")[0]
    assert summary(split) == {"4711/1": "SPLIT 2027-03-16 600; 2027-03-23 400"}


def test_every_value_stands_in_the_quote_of_the_line() -> None:
    line = compare("PO-4711 第2項 3/24 到貨。數量改 450 片。")[0].lines[1]
    assert line.quote == "PO-4711 第2項 3/24 到貨。 / 數量改 450 片。"


@pytest.mark.parametrize(
    ("words", "code"),
    [
        ("想請教貴司連假休到幾號？", "QUESTION"),
        ("四月起會酌收趕工費", "SURCHARGE"),
        ("如果 3/12 前沒收到回信，這張單就作廢", "CONDITION"),
        ("If we get no answer by March 12 we will cancel.", "CONDITION"),
    ],
)
def test_sentences_about_no_line_have_their_code(words: str, code: str) -> None:
    for body in (words, f"PO-4711 第2項 3/24 到貨。\n{words}"):
        comparison, _ = compare(body)
        assert [s.code for s in comparison.other_sentences] == [code]
        assert comparison.not_assigned == ()


def test_one_warning_for_all_sentences_about_the_specification() -> None:
    comparison, _ = compare("附上規格書。\n圖面也改版了，請承認。")
    [warning] = comparison.warnings
    assert warning.quote == "附上規格書。 / 圖面也改版了，請承認。"


def test_words_typed_into_the_quoted_mail_are_noticed() -> None:
    header = "PO-4711 如期。\n\n-----原始郵件-----\nFrom: b@x.example\nSent: Friday, March 5, 2027\nTo: Tom\n\n"
    quiet = header + "若無法如期請告知最快交期。第2項請於 3/18 送達。\n謝謝"
    assert summary(compare(quiet)[0]) == ALL and not compare(quiet)[0].warnings
    for old in (
        "第2項請於 3/18 送達 ==> 3/22 可以",
        "> 請確認\n第2項少一百片\n> 謝謝",
        "第2項 3/22 才能到",
    ):
        comparison, _ = compare(header + old)
        assert [x.code for x in comparison.warnings] == ["TEXT_IN_QUOTED_MAIL"]
        assert "SAME" not in summary(comparison).values()


def test_many_short_lines_are_read_quickly() -> None:
    for piece in ("PO-4700\n", "PO-4711\n", "From: a\n", "1\n"):
        started = time.monotonic()
        comparison, _ = compare((piece * 50_000)[:100_000])
        assert time.monotonic() - started < 2  # about 0.3 s; slow computers get some room
        assert piece == "From: a\n" or "NOT_READ" in {s.code for s in comparison.other_sentences}
