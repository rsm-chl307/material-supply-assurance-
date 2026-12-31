# ruff: noqa: RUF001, E501
"""A signature is no content, and content beside a signature is shown. SYNTHETIC."""

from __future__ import annotations

import pytest
from test_replies_example import compare, summary

A = {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"}
QUIET: list[tuple[str, dict[str, str]]] = [
    (
        "PO-4711 第1項 3/15 到貨\nPO-4711 第2項 3/18 到貨\nPO-4711 第3項 3/22 到貨\n以上皆可如期到貨\n\n林小姐\n測試材料有限公司 業務部\nTEL: 02-2345-6789 分機 123\nFAX: 02-2345-6780",
        A,
    ),
    ("PO-4711 all items on time.\n\nBest regards, Lin", A),
    (
        "PO-4711 三項均如期到貨。\n謝謝\n\n陳志明 Jimmy\n業務經理\n手機 0912-345-678\nLINE ID: jimmy0912",
        A,
    ),
    (
        "PO-4711 第2項 3/24 到貨。\n\n順頌商祺\n測試科技股份有限公司\n王大明 業務副理\n電話：(03) 578-1234 ext 56\n地址：新竹市東區測試路12號3樓",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 item 2 will arrive on March 24.\n\nBest regards,\nAnna Schmidt\nSales Manager\nTestwerk GmbH\nPhone +49 30 1234567\nMobile +49 171 1234567\nwww.testwerk.example",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4820 全部照訂單交期。\n\n敬祝 商祺\n\n業務 李美玲 敬上\n統一編號 12345678",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 依訂單交期交貨。\n\nBest Regards\n張小華 Vivian Chang\n海外業務部 Overseas Sales Dept.\nTel:+886-4-2359-1234#201\nE-mail: vivian@test.example",
        A,
    ),
    (
        "PO-4711 第1項、第3項如期到貨。\n\n--\n吳先生\n0933 222 111",
        {"4711/1": "SAME", "4711/3": "SAME"},
    ),
    (
        "Hi Amy,\nPO-4711 confirmed as ordered.\nThanks,\nKevin\n\nKevin Lee | Account Manager\nTest Metals Co., Ltd.\nNo. 88, Sec. 2, Test Rd., Taichung City 407, Taiwan\nT 04-2359-0000 F 04-2359-0001",
        A,
    ),
    (
        "PO-4711 第2項 500 片，3/18 準時到貨\n感謝您\n\n客服 小陳\n(02)8765-4321 #12",
        {"4711/2": "SAME"},
    ),
    (
        "PO-4711 第2項延到 3/24 到貨\n謝謝！\n黃建國\n測試精密工業\n傳真 04-23591111",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711, PO-4820: all lines on schedule.\n\nKind regards\nMaria Rossi\nExport Department\nVAT No. IT12345678901",
        {
            "4711/1": "SAME",
            "4711/2": "SAME",
            "4711/3": "SAME",
            "4820/1": "SAME",
            "4820/2": "SAME",
            "4820/4": "SAME",
        },
    ),
    (
        "PO-4711 第3項 3/22 到貨 2000 片。\n\n此致\n採購部 林小姐\n\n測試五金行 老闆 阿土\n公司電話 07-3456789\n營業時間 08:00-17:30",
        {"4711/3": "SAME"},
    ),
    (
        "PO-4820 第1項 3/12 到貨。第2項 3/25 到貨。\nBR\nTony Wu / Sales Assistant\nWeChat: tonywu88",
        {"4820/1": "SAME", "4820/2": "SAME"},
    ),
    (
        "PO-4711 第1項 3/15、第2項 3/18、第3項 3/22 到貨。\n\n周雅婷\n業務助理\nDirect line: 02-27001234",
        A,
    ),
    (
        "PO-4711 均可準時交貨。\n\nSincerely yours,\nCHEN, YU-TING (Tina)\nTel 886-2-2700-1234 ext. 88\nFax 886-2-2700-1235\nCell 0988-123-456\n台北市內湖區測試街 5 巷 7 號 8 樓",
        A,
    ),
    (
        "PO-4711 第2項 3/24 送達貴廠。\n\n祝 生意興隆\n許經理\n測試實業有限公司\n郵遞區號 24158",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "Item 2 of PO-4711 arrives March 24.\n\nThanks & Best Regards,\nPeter\n--------------------\nPeter Hsu\nTestwerk\nSkype: peter.hsu\nhttp://testwerk.example/en",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    ("PO-4711 三項交期不變。\n業務 蔡佩珊 上\n行動電話：0921-000-111", A),
    ("PO-4711 如期交貨\n\n測試電子（股）公司\n生管課 郭先生\n分機：315\n傳真：03-4567890", A),
    (
        "林小姐您好，\n最近天氣變化大，請多保重。\nPO-4711 第1、2、3項都如期到貨。\n\n順頌 商祺\n測試材料 陳怡君\nTEL 02-2345-6789",
        A,
    ),
    (
        "Dear Amy,\n\nHope you had a nice weekend.\nAll items of PO-4711 will arrive on time.\n\nBest regards,\nKlaus Weber\nTel. +49 89 123456",
        A,
    ),
    (
        "採購您好：\n感謝貴司長期支持，祝您新年快樂。\nPO-4711 第2項 3/24 到貨。\n\n謝謝\n業務部 小玲\n分機 22",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "Amy 早安，\n昨天電話打擾了。PO-4711 全部如期交貨。\n有空再來喝咖啡！\n\n阿明\n0912-345-678",
        A,
    ),
    (
        "Hi Amy,\nIt was nice to meet you at the fair.\nPO-4711 is on schedule.\n\nCheers,\nTom Baker\nTestwerk Ltd, 12 Test Street, London",
        A,
    ),
    (
        "您好\n辛苦了，PO-4820 依訂單交期交貨，請放心。\n祝您有美好的一天\n\n劉小姐\n測試塑膠 業務\nTel：06-2345678",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "Dear Ms. Lin,\nthank you for your kind reminder.\nPO-4711 item 2 will arrive at your plant on 24 March.\nWe wish you a pleasant week.\n\nYours sincerely\nJulia Klein\nCustomer Service\nTel: +49 (0)30 123 45-67",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "王先生好久不見，近來可好？\nPO-4711 三項均如期到貨。\n\n敬祝 順心\n楊宗翰\n測試金屬 副總經理\nM: 0935-111-222",
        A,
    ),
    (
        "Amy 您好，\n謝謝您上次的招待。\nPO-4711 第1項 3/15 到貨，第2項 3/18 到貨。\n天冷記得多穿衣服。\n\nBest Regards,\n簡小姐 Emily Chien\nemily@test.example",
        {"4711/1": "SAME", "4711/2": "SAME"},
    ),
    (
        "Hello Amy,\nhow are you? We are busy but fine.\nPO-4820 confirmed, all items on time.\n\nBest,\nSophie\nTestwerk · Sales · +33 1 23 45 67 89",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "採購部 您好\n恭喜貴公司得獎！\nPO-4711 第3項 3/22 到貨。\n謝謝您\n\n何經理\n測試光電股份有限公司\n新北市土城區測試路100號\n(02)2268-0000",
        {"4711/3": "SAME"},
    ),
    (
        "張小姐，午安～\nPO-4711 交期沒有問題，都會準時。\n中秋節快樂！\n\n測試包裝 沈小姐\nLINE：testpack",
        A,
    ),
    (
        "Good morning Amy,\nthanks for the quick call.\nPO-4711 items 1 and 3 on time, item 2 arrives March 24.\nEnjoy the holidays!\n\nRegards\nDavid Chen\nTestwerk Taiwan Branch\n+886 2 2700 5555",
        {"4711/1": "SAME", "4711/3": "SAME", "4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "您好，\n週末過得好嗎？\nPO-4711 第2項 3/18 到貨。\n\n感恩\n鄭文傑\n業務專員\n電話 02-29991234 傳真 02-29991235",
        {"4711/2": "SAME"},
    ),
    (
        "Dear Amy,\nSorry for the late reply, I was on a business trip.\nPO-4711 as ordered.\n\nWarm regards\nHiroshi Tanaka\nInternational Sales Div.\nTEL 81-3-1234-5678",
        A,
    ),
    (
        "林小姐：\n剛開完會，抱歉晚回。\nPO-4711 第2項 3/24 到貨。\n再麻煩您了\n\n游先生\n測試化工廠\n桃園市龜山區測試一路 9 號",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "Hi Amy, hope all is well with you and your family.\nPO-4820 items 1 and 2 will be delivered on time.\n\nTake care\nLinda Park\nTest Components Inc.\nZip 10015",
        {"4820/1": "SAME", "4820/2": "SAME"},
    ),
    (
        "您好！\n感謝您的耐心等待，也祝貴公司業績長紅。\nPO-4711 全部準時到貨。\n\n謝先生 敬上\n測試國際貿易\n統編：87654321",
        A,
    ),
    (
        "Amy，\n生日快樂！\nPO-4711 第1項和第2項如期到貨。\n\n彭小姐\n客服專線 0800-123-456",
        {"4711/1": "SAME", "4711/2": "SAME"},
    ),
    (
        "Dear Amy,\nplease give my regards to Mr. Wang.\nPO-4711 item 1 arrives March 15, item 2 arrives March 24.\n\nMit freundlichen Grüßen / Best regards\nStefan Braun\nVertrieb\nDurchwahl -45",
        {"4711/1": "SAME", "4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 第1項、第2項、第3項皆如期交貨，敬請放心。\n\n祝 商祺\n\n測試機電有限公司\n業務部 林志豪 經理\n電話 04-2222-3333 轉 15\n手機 0987-654-321",
        A,
    ),
    (
        "Dear Amy,\nplease find our confirmation: PO-4711 as ordered.\n\nWith kind regards\nMichael Bauer\nHead of Sales\nTestwerk GmbH & Co. KG\nTeststraße 12, 70173 Stuttgart\nFon +49 711 123456-0",
        A,
    ),
    ("採購您好，PO-4711 第2項 3/24 到貨，謝謝。\n蘇小姐 #305", {"4711/2": "DATE 2027-03-24 +6"}),
    (
        "PO-4820 三項均照訂單交期。\n\n測試螺絲工業股份有限公司\n品保部 廖經理\nMail：liao@test.example\n上班時間 08:30~17:30",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "Hi Amy,\nall good on PO-4711, everything on time.\nHave a great day!\n\nBR,\nSandra\nSandra Meyer | Inside Sales | Testwerk\nT: +49 40 555 1234 | M: +49 160 555 1234",
        A,
    ),
    (
        "PO-4711 item 2: delivery on March 24.\n\nThank you and best regards,\nRobert\n\nRobert Lin\nVice President\nTest Precision Corp.\n5F., No. 10, Lane 20, Test St., Banqiao Dist., New Taipei City",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    ("PO-4711 全部準時。辛苦您了！\n\n高小姐\nTEL:0287651234", A),
    (
        "Dear Ms. Chen,\nthank you for your message.\nItems 1 to 3 of PO-4711 will arrive on schedule.\nHave a nice weekend!\n\nBest wishes,\nLaura Rossi\nCustomer Care Team\nTestwerk S.p.A.\nVia Test 5, 20100 Milano",
        A,
    ),
    (
        "PO-4711 第3項 2000 片 3/22 到貨，請查收。\n敬祝\n平安順心\n\n邱先生\n行動：0910-222-333\n統一編號：24567890",
        {"4711/3": "SAME"},
    ),
    (
        "PO-4820 第2項 3/25 到貨。\n\nThanks & regards\nJason Wu 吳家豪\n業務副理 / Deputy Sales Manager\n測試工業 Testwerk Industrial Co., Ltd.\nO: +886-3-333-4444  Ext: 210",
        {"4820/2": "SAME"},
    ),
    (
        "PO-4711 第2項延後，3/24 到貨。造成不便敬請見諒。\n\n-- \n羅文彬\n測試模具廠 廠長",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "Hello,\nPO-4711: all three items confirmed.\nLooking forward to seeing you in Taipei.\n\nYours faithfully\nH. Yamamoto (Mr.)\nTestwerk Japan K.K.\nTokyo Office",
        A,
    ),
    (
        "PO-4711 第1項 3/15 到貨\nPO-4711 第2項 3/24 到貨\n以上，謝謝\n\n客服部 Mandy\n代表號：02-8888-9999",
        {"4711/1": "SAME", "4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "Morning Amy,\nPO-4820 will be delivered as scheduled.\n\nThx\nBen\nSent from my iPhone",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 如期交貨。\n\n順頌 商安\n創新測試股份有限公司\n業務一部 潘建宏\nTel: (04)2255-6677#33",
        A,
    ),
    (
        "PO-4711 all items on time.\n\nBest regards,\nOlivier Dupont\nResponsable Export\nTestwerk SAS\n12 rue du Test, 69000 Lyon\nTél. +33 4 78 00 00 00",
        A,
    ),
    ("PO-4711 all items on time.\n\nThanks!\nWendy Kao\nSales Coordinator\n+886-912-345-678", A),
    ("PO-4711 如期交貨。\n\n祝好\n呂先生\n0922345678", A),
    (
        "PO-4711 all items on time.\n\nRegards,\nRajesh Kumar\nSr. Manager - Exports\nTestwerk Pvt. Ltd.\nPlot 45, Test Nagar, Pune 411001",
        A,
    ),
    (
        "PO-4711 如期交貨。\n\n大昌測試行\n負責人 方大同\n電話：037-123456\n傳真：037-123457\n苗栗縣頭份市測試里8鄰測試路 200 號",
        A,
    ),
    ("PO-4711 all items on time.\n\nB.R.\nK. Y. Tsai\nDID: +886-2-8765-4321", A),
    ("PO-4711 如期交貨。\n感謝\nVicky", A),
    (
        "PO-4711 all items on time.\n\nSincerely,\nMs. Hannah Lee\nTestwerk Korea\nSeoul, Republic of Korea\nH.P: +82-10-1234-5678",
        A,
    ),
    ("PO-4711 如期交貨。\n\n敬頌 商祺\n採購窗口：馬小姐 (分機 8)\n測試鋼鐵股份有限公司 營業處", A),
    (
        "PO-4711 all items on time.\n--\nPaul Novak, Key Account Manager\nTestwerk s.r.o.\nCompany ID 12345678",
        A,
    ),
    ("PO-4711 如期交貨。\n\n以上 謝謝您\n古先生/業務", A),
    (
        "PO-4711 all items on time.\n\nWith best regards / 順祝商祺\nEric Ho 何俊賢\nGeneral Manager",
        A,
    ),
    ("PO-4711 如期交貨。\n\nThis e-mail is confidential and intended only for the addressee.", A),
    (
        "PO-4711 all items on time.\n\nBest\nJ. Smith\nPlease consider the environment before printing this e-mail.",
        A,
    ),
]
# Body, words that must be shown, lines that must not count as confirmed, a topic of a line, and
# the days to ask about.
# 「工廠滿了」 below a closing is shown, and since round 5 it opens no line (rule of CA-169).
AWKWARD: list[tuple[str, list[str], list[str], dict[str, str], dict[str, list[str]]]] = [
    (
        "PO-4711 如期交貨。\n\n謝謝\n陳先生\n02-2345-6789\nPS 第2項改 3/24 到貨",
        ["第2項改 3/24"],
        ["4711/2"],
        {},
        {},
    ),
    (
        "PO-4711 as ordered.\n\nBest regards\nLin\nTel 02-2345-6789\nBy the way, item 3 is cancelled.",
        ["item 3 is cancelled"],
        ["4711/3"],
        {},
        {},
    ),
    (
        "PO-4711 三項如期。\n\n順頌商祺\n測試公司 林小姐 02-2345-6789 單價下月起調漲 5%",
        ["調漲 5%"],
        [],
        {},
        {},
    ),
    (
        "PO-4711 第2項 3/18 到貨。\n\n王小姐\n分機 12，3/18 恐怕趕不及",
        ["恐怕趕不及"],
        ["4711/2"],
        {},
        {"4711/2": []},
    ),
    (
        "PO-4711 all on time.\n\nRegards,\nTom\nPhone 02 2345 6789\nWe cannot ship item 2 before April.",
        ["cannot ship item 2"],
        ["4711/2"],
        {},
        {},
    ),
    ("PO-4711 如期。\n謝謝\n小林\n第3項 3/30", ["3/30"], ["4711/3"], {}, {}),
    (
        "PO-4711 第1項 3/15 到貨，單價改 6.5 元未稅\n\n陳小姐 TEL 02-23456789",
        ["單價改 6.5 元未稅"],
        [],
        {"4711/1": "PRICE"},
        {},
    ),
    ("PO-4711 第2項 3/24 到廠，單價改 2.1 元未稅", ["2.1"], [], {"4711/2": "PRICE"}, {}),
    ("PO-4711 第2項 3/24 到廠，價格改為每千片 9000 元含稅", ["9000"], [], {"4711/2": "PRICE"}, {}),
    (
        "PO-4711 item 2 arrives March 24, price 60 USD plus VAT.",
        ["60 USD"],
        [],
        {"4711/2": "PRICE"},
        {},
    ),
    ("PO-4711 第2項 3/18 太趕", ["太趕"], ["4711/2"], {}, {"4711/2": []}),
    ("PO-4711 第2項 3/18 沒辦法", ["沒辦法"], ["4711/2"], {}, {"4711/2": []}),
    ("PO-4711 第2項 3/24 可以嗎？", ["可以嗎"], ["4711/2"], {}, {"4711/2": []}),
    (
        "PO-4711 第2項要到 3/24 喔，我們最近真的很忙",
        ["很忙"],
        ["4711/2"],
        {},
        {"4711/2": ["03-24"]},
    ),
    ("PO-4711 第2項 3/24 看天氣", ["看天氣"], ["4711/2"], {}, {"4711/2": ["03-24"]}),
    ("PO-4711 第2項 3/24 前別想", ["別想"], ["4711/2"], {}, {"4711/2": []}),
    (
        "PO-4711 第2項我們不接。\n\n謝謝\n林先生\nFAX 02-2345-6789",
        ["不接"],
        ["4711/2"],
        {},
        {"4711/2": []},
    ),
    (
        "PO-4711 第1項 3/19 到貨，PO-4820 第1項 3/15 到貨，其他都照舊。\n\nBest regards, Lin",
        [],
        [],
        {},
        {},
    ),
    ("PO-4711 如期。\n\n林小姐\n測試公司 新匯款帳號 012-345678901", ["新匯款帳號"], [], {}, {}),
    ("PO-4711 如期。\n\nBR\nLin\nMOQ 5000 pcs from now on", ["MOQ"], [], {}, {}),
    ("PO-4711 如期。\n\n謝謝\n業務 小張 0912-345-678\n工廠滿了", ["工廠滿了"], [], {}, {}),
    ("PO-4711 on time.\nBest regards, Lin. Item 1 only 600 pcs.", ["600"], ["4711/1"], {}, {}),
    (
        "PO-4711 如期。\n\n順頌商祺\n電話 02-23456789 請改打 PO-4820 第2項取消",
        ["取消"],
        ["4820/2"],
        {},
        {},
    ),
    ("PO-4711 第2項不是 3/18，除了 3/24 都可以", ["除了 3/24"], ["4711/2"], {}, {"4711/2": []}),
    (
        "PO-4711 如期交貨。\n\n順頌商祺\n測試公司 林經理\nTEL 02-2345-6789\n※第3項數量改為 1500 片",
        ["1500"],
        ["4711/3"],
        {},
        {},
    ),
    (
        "PO-4711 on schedule.\n\nBest regards\nMaria\nTestwerk Ltd\nP.S. price for item 1 goes to TWD 13.",
        ["TWD 13"],
        [],
        {"4711/1": "PRICE"},
        {},
    ),
    (
        "PO-4711 第2項如期。\n謝謝\n林小姐\n分機 12 (PO-4820 第1項要取消)",
        ["要取消"],
        ["4820/1"],
        {},
        {},
    ),
    (
        "PO-4711 confirmed.\n\nKind regards\nTom\nMobile 0912-345-678, item 2 not before March 30",
        ["not before March 30"],
        ["4711/2"],
        {},
        {},
    ),
    ("PO-4711 第1項 3/19 到廠，單價改 8 元含稅，請確認", ["8 元含稅"], [], {"4711/1": "PRICE"}, {}),
    ("PO-4820 第1項 3/12 到貨，價錢要再談", ["價錢要再談"], ["4820/1"], {"4820/1": "PRICE"}, {}),
    ("PO-4711 第2項 3/18 真的做不出來啦", ["做不出來"], ["4711/2"], {}, {"4711/2": []}),
    ("PO-4711 item 2: March 18 is too tight for us", ["too tight"], ["4711/2"], {}, {"4711/2": []}),
    (
        "PO-4711 第2項大概要等到 3/26 喔，師傅請假",
        ["師傅請假"],
        ["4711/2"],
        {},
        {"4711/2": ["03-26"]},
    ),
    (
        "PO-4711 as ordered.\n\nBest regards\nLin\nFactory Fire Yesterday",
        ["Factory Fire"],
        ["4711/1"],
        {},
        {},
    ),
    ("PO-4711 如期。\n\n敬祝 商祺\n陳先生\n停電三天", ["停電三天"], ["4711/1"], {}, {}),
    ("PO-4711 第2項除 3/24 外都行", ["除 3/24 外"], ["4711/2"], {}, {"4711/2": []}),
]
NEWS = [
    "工廠停電",
    "颱風停班",
    "林口廠淹水",
    "電鍍廠倒閉",
    "模具廠火災",
    "上海廠封城",
    "廠長請假",
    "業務異動",
    "船務塞港",
    "陳小姐離職",
    "林經理說不行",
    "品保不放行",
    "Factory Fire",
    "Line Down",
    "Production Stopped",
    "Shipping On Hold",
    "Order Void",
    "Total Loss",
    "Force Majeure",
    "Chapter Eleven",
    "Company Bankrupt",
    "Export Ban",
    "Customs Seizure",
    "Material Shortage",
    "No Stock",
    "Sales Stop",
    "Quality Hold",
    "Production Department on strike",
    "缺料 02-2345-6789",
    "第3項 02-2345-6789",
    "延後兩週 0912-345-678",
    "改 4/5 02-23456789",
    "PO-4711 02-2345-6789 取消",
    "分機 3 項取消",
    "測試公司倒閉",
    "我們公司破產",
    "本公司暫停營業",
    "敝公司歇業",
    "舊公司",
    "地址：新竹市測試路12號 停工",
    "新竹市測試路12號 3/30到",
    "T 500 pcs",
    "M: 300",
    "Fax 3/30",
    "轉 300 片",
    "轉下月",
    "ext 500 pcs only",
    "李先生明天休",
    "王先生 3/30",
    "小林 3/30 到",
    "小心",
    "小量",
    "老問題",
    "小缺",
    "高溫",
    "沈沒",
    "許久",
    "江水",
    "何解",
    "簡化",
    "April",
    "April 5",
    "May 5",
    "Lin 3/30",
    "Lin 600",
    "600",
    "1500",
    "3/30",
    "TWD 13",
    "+5%",
    "13",
    "16.5",
    "Wafer Lot Rejected",
    "Vessel Rolled",
    "Peter Quit",
    "Best before March 30",
    "Best effort",
    "Regards the price: 13",
    "Thanks for accepting 13",
    "謝謝您接受漲價",
    "感謝同意延期",
    "謝謝等待4/5",
    "Cheers - item 3 dead",
    "祝 3/30 順利",
    "祝延期順利",
    "敬祝 漲價愉快",
    "BR 500",
    "加班",
    "業務暫停",
    "統編 12345678 改",
    "LINE: 3/30",
    "Line: 3",
    "line 3: 1500",
    "item: 3 1500",
    "Mobile crane broken",
    "O 1500 1600 1700",
    "P 2027 04 05",
    "M 20 500 000 000",
    "T 04 05 2027 00",
    "2027 04 05",
    "04 05 2027 11",
    "(03) 30 2027 1",
    "電話 3/30 後再說",
    "Office closed",
    "公司放假",
    "辦公室搬遷",
    "Skype: delay",
    "停電公司",
    "延期股份有限公司",
    "5F, 3 Lane, Item 3, 600",
    "Testwerk 600",
    "測試電子 停線",
    "業務部解散",
    "測試行關門",
    "老闆跑路",
    "陳經理 3/30",
    "林先生 600 片",
    "電話中說好 13",
    "傳真訂單減半",
    "分機 12 缺料",
    "業務助理 說延期",
    "Sales Manager: 600 only",
    "Manager says April 5",
    "Testwerk Ltd bankrupt",
    "Testwerk Ltd 600",
    "Tel 0912-345-678 / 3/30",
    "Tel 02-2345-6789 qty 600",
    "新北市測試路 100 號 缺料",
    "新北市測試路 100 號 600 片",
    "謝謝 3/30",
    "感謝 600",
    "Best 3/30",
    "Regards 600",
    "Regards, Item 3 April",
    "祝 600",
    "Thx 13",
    "Lin, April",
    "Sales April",
    "BR Lin 3/30",
    "Fax: 600",
    "P: 600",
    "Mobile: 1500",
    "Office 3/30",
    "統編 600",
    "聯絡電話 600",
    "Kevin 600 pcs",
    "方先生 四月五日",
    "四月五日",
    "五百片",
    "六折",
    "半數",
    "下週一",
    "星期五",
    "Next Friday",
    "Next Week Only",
    "Friday",
    "明天",
    "高漲",
    "白做",
    "方大延",
    "杜絕",
    "No Go",
    "Not OK",
    "Plot 3/30",
    "600, 20100 Pcs",
    "三路 30 號到貨",
    "改路 3 號",
]


@pytest.mark.parametrize(("body", "expected"), QUIET)
def test_a_signature_is_no_content(body: str, expected: dict[str, str]) -> None:
    comparison = compare(body)[0]
    assert summary(comparison) == expected
    assert not comparison.other_sentences and not comparison.not_assigned


def shown(body: str) -> str:
    comparison = compare(body)[0]
    words = [q for n in comparison.lines for q in (*n.unclear, *(d.quote for d in n.differences))]
    words += [s.quote for s in comparison.other_sentences]
    words += [r.quote for r in comparison.not_assigned] + [w.quote for w in comparison.warnings]
    return "\n".join(words)


@pytest.mark.parametrize(("body", "words", "open_lines", "topics", "days"), AWKWARD)
def test_content_beside_a_signature_is_shown(
    body: str,
    words: list[str],
    open_lines: list[str],
    topics: dict[str, str],
    days: dict[str, list[str]],
) -> None:
    text = shown(body)
    for word in words:
        assert word in text
    lines = {f"{n.po_id[3:]}/{n.line_no}": n for n in compare(body)[0].lines}
    for key in open_lines:
        assert lines[key].status.value != "SAME"
    for key, topic in topics.items():
        named = [t.value for t in lines[key].topics]
        assert topic in named + [d.field.value for d in lines[key].differences]
    for key, expected in days.items():
        assert [str(day)[5:] for day in lines[key].mentioned_days] == expected


@pytest.mark.parametrize("news", NEWS)
def test_news_in_a_signature_is_not_dropped(news: str) -> None:
    below = f"PO-4711 如期交貨。\n\nBest regards\nLin\nTel 02-2345-6789\n{news}"
    above = f"PO-4711 如期交貨。\n{news}\n陳小姐 02-2345-6789"
    for body in (below, above):
        # Shown with its words, or at least no line counts as confirmed.
        confirmed = all(n.status.value != "UNCLEAR" for n in compare(body)[0].lines)
        assert news in shown(body) or not confirmed


def test_the_others_of_two_orders() -> None:
    both = "PO-4711 第1項 3/19 到貨，PO-4820 第1項 3/15 到貨，其他都照舊。"
    changed = {"4711/1": "DATE 2027-03-19 +4", "4820/1": "DATE 2027-03-15 +3"}
    others = {key: "SAME" for key in ("4711/2", "4711/3", "4820/2", "4820/4")}
    assert summary(compare(both)[0]) == changed | others
    # Behind the last order alone, only its own lines are meant for certain.
    last = "PO-4711 第1項 3/19 到貨。\nPO-4820 第1項 3/15 到貨，其他都照舊。"
    assert summary(compare(last)[0]) == changed | {"4820/2": "SAME", "4820/4": "SAME"}


def test_the_code_names_the_true_reason() -> None:
    codes = {s.code for s in compare("PO-4711 第1項 3/19 到貨。\n工廠滿了")[0].other_sentences}
    assert codes == {"NOT_UNDERSTOOD"}
    codes = {s.code for s in compare("x" * 3000)[0].other_sentences}
    assert codes == {"NOT_READ"}


UNKNOWN_BELOW = [
    (
        "PO-4711 三項都如期到貨。\n\n謝謝\n業務小幫手 圓圓",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 3/24 到貨。\n\n順頌商祺\n測試科技 國內業務二課 阿土伯\n專注品質、用心服務",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "All items of PO-4711 are on time.\n\nBest regards\nAnnika van der Berg\nYour partner for precision since 1968",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4820 依訂單交期。\n\n謝謝您！\n測試實業 專案窗口 小魚兒 #217",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 item 2 will arrive on March 24.\n\nKind regards,\nsophie l.\ntestwerk sales support",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 第1項 3/15 到貨，第3項 3/22 到貨。\n--\n林語彤 Yutong\nTestwerk 亞太區\nAdd: 5F-2, Test Tech Park",
        {"4711/1": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 confirmed as ordered.\n\nTestwerk\n您最可靠的夥伴",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    ("PO-4711 第2項 500 片 3/18 到貨。\n\n謝謝\n我是代理人佩佩", {"4711/2": "SAME"}),
    (
        "PO-4711 三項都如期到貨。\n\nBest regards, Lin (on behalf of Wendy)",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    ("PO-4711 第2項 3/24 到貨。\n\n敬祝 平安喜樂\n志工媽媽 阿珍", {"4711/2": "DATE 2027-03-24 +6"}),
    (
        "All items of PO-4711 are on time.\n\n感謝您\n古靜怡 | 供應鏈管理師 | 測試集團",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4820 依訂單交期。\n\nRegards\nMr Okafor, Commercial Lead\nCertified ISO 9001 supplier",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 item 2 will arrive on March 24.\n\n祝好\n柯南\n測試模具．沖壓．射出一條龍",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 第1項 3/15 到貨，第3項 3/22 到貨。\n\nThanks,\nthe Testwerk team",
        {"4711/1": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 confirmed as ordered.\n\n以上，謝謝\n湘湘 代",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 500 片 3/18 到貨。\n-----\nIngrid Solberg\nBackoffice Nord\nTestveien 4, 0150 Oslo",
        {"4711/2": "SAME"},
    ),
    (
        "PO-4711 三項都如期到貨。\n\nMany thanks\nJoão\nGestor de Contas\nTelemóvel +351 912 345 678",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 3/24 到貨。\n\n順頌 商祺\n歐陽菲\n測試薄膜事業群\n節能減碳 愛護地球",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "All items of PO-4711 are on time.\n\nBR\n/ Min-jun",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4820 依訂單交期。\n\n謝謝，辛苦了\n林媽媽早餐店樓上 測試公司 小吳",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 item 2 will arrive on March 24.\n謝謝\n業務小幫手 圓圓\n",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 第1項 3/15 到貨，第3項 3/22 到貨。\n順頌商祺\n測試科技 國內業務二課 阿土伯\n專注品質、用心服務\n",
        {"4711/1": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 confirmed as ordered.\nBest regards\nAnnika van der Berg\nYour partner for precision since 1968\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 500 片 3/18 到貨。\n謝謝您！\n測試實業 專案窗口 小魚兒 #217\n",
        {"4711/2": "SAME"},
    ),
    (
        "PO-4711 三項都如期到貨。\nKind regards,\nsophie l.\ntestwerk sales support\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 3/24 到貨。\n--\n林語彤 Yutong\nTestwerk 亞太區\nAdd: 5F-2, Test Tech Park\n",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "All items of PO-4711 are on time.\nTestwerk\n您最可靠的夥伴\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4820 依訂單交期。\n謝謝\n我是代理人佩佩\n",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 item 2 will arrive on March 24.\nBest regards, Lin (on behalf of Wendy)\n",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 第1項 3/15 到貨，第3項 3/22 到貨。\n敬祝 平安喜樂\n志工媽媽 阿珍\n",
        {"4711/1": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 confirmed as ordered.\n感謝您\n古靜怡 | 供應鏈管理師 | 測試集團\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 500 片 3/18 到貨。\nRegards\nMr Okafor, Commercial Lead\nCertified ISO 9001 supplier\n",
        {"4711/2": "SAME"},
    ),
    (
        "PO-4711 三項都如期到貨。\n祝好\n柯南\n測試模具．沖壓．射出一條龍\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    ("PO-4711 第2項 3/24 到貨。\nThanks,\nthe Testwerk team\n", {"4711/2": "DATE 2027-03-24 +6"}),
    (
        "All items of PO-4711 are on time.\n以上，謝謝\n湘湘 代\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4820 依訂單交期。\n-----\nIngrid Solberg\nBackoffice Nord\nTestveien 4, 0150 Oslo\n",
        {"4820/1": "SAME", "4820/2": "SAME", "4820/4": "SAME"},
    ),
    (
        "PO-4711 item 2 will arrive on March 24.\nMany thanks\nJoão\nGestor de Contas\nTelemóvel +351 912 345 678\n",
        {"4711/2": "DATE 2027-03-24 +6"},
    ),
    (
        "PO-4711 第1項 3/15 到貨，第3項 3/22 到貨。\n順頌 商祺\n歐陽菲\n測試薄膜事業群\n節能減碳 愛護地球\n",
        {"4711/1": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 confirmed as ordered.\nBR\n/ Min-jun\n",
        {"4711/1": "SAME", "4711/2": "SAME", "4711/3": "SAME"},
    ),
    (
        "PO-4711 第2項 500 片 3/18 到貨。\n謝謝，辛苦了\n林媽媽早餐店樓上 測試公司 小吳\n",
        {"4711/2": "SAME"},
    ),
]
ANSWERED = [
    (
        "PO-4820 如期交貨。\n\n-----原始郵件-----\n寄件者: Amy\n主旨: 交期\n請確認 PO-4711 項次2 3/18 到貨？ → 3/24到\n謝謝\nAmy",
        "請確認 PO-4711 項次2 3/18 到貨？ → 3/24到",
    ),
    (
        "PO-4820 如期交貨。\n\n-----Original Message-----\nFrom: Amy\nSubject: delivery\nHi,\nPO-4711 第2項 3/18 到貨? 3/24\n謝謝\nAmy",
        "PO-4711 第2項 3/18 到貨? 3/24",
    ),
    (
        "PO-4820 如期交貨。\n\nOn Mon, Mar 8, 2027 Amy wrote:\nPO-4711 item 2 March 18? No, March 24\n謝謝\nAmy",
        "PO-4711 item 2 March 18? No, March 24",
    ),
    (
        "PO-4820 如期交貨。\n\n寄件者: Amy\n日期: 2027/3/8\n主旨: 交期確認\nHi,\nPO-4711 第1項 3/15 [3/19]\n謝謝\nAmy",
        "PO-4711 第1項 3/15 [3/19]",
    ),
    (
        "PO-4820 如期交貨。\n\n-----原始郵件-----\n寄件者: Amy\n主旨: 交期\n> PO-4711 第1項 3/15 【改 3/19】\n謝謝\nAmy",
        "PO-4711 第1項 3/15 【改 3/19】",
    ),
    (
        "PO-4820 如期交貨。\n\n-----Original Message-----\nFrom: Amy\nSubject: delivery\nHi,\nPO-4711 item 1 March 15 -> March 19\n謝謝\nAmy",
        "PO-4711 item 1 March 15 -> March 19",
    ),
    (
        "PO-4820 如期交貨。\n\nOn Mon, Mar 8, 2027 Amy wrote:\nPO-4711 第3項 2000 片 => 1500 片\n謝謝\nAmy",
        "PO-4711 第3項 2000 片 => 1500 片",
    ),
    (
        "PO-4820 如期交貨。\n\n寄件者: Amy\n日期: 2027/3/8\n主旨: 交期確認\nHi,\nPO-4711 第3項 3/22 **沒辦法**\n謝謝\nAmy",
        "PO-4711 第3項 3/22 **沒辦法**",
    ),
    (
        "PO-4820 如期交貨。\n\n-----原始郵件-----\n寄件者: Amy\n主旨: 交期\nPO-4711 第2項 3/18 ＊3/24\n謝謝\nAmy",
        "PO-4711 第2項 3/18 ＊3/24",
    ),
    (
        "PO-4820 如期交貨。\n\n-----Original Message-----\nFrom: Amy\nSubject: delivery\nHi,\n> PO-4711 item 3 due March 22 [ok]\n謝謝\nAmy",
        "PO-4711 item 3 due March 22 [ok]",
    ),
    (
        "PO-4820 如期交貨。\n\nOn Mon, Mar 8, 2027 Amy wrote:\nPO-4711 第2項可以 3/18 到嗎？可以\n謝謝\nAmy",
        "PO-4711 第2項可以 3/18 到嗎？可以",
    ),
    (
        "PO-4820 如期交貨。\n\n寄件者: Amy\n日期: 2027/3/8\n主旨: 交期確認\nHi,\nCan you deliver item 2 on March 18? sorry, a week later\n謝謝\nAmy",
        "Can you deliver item 2 on March 18? sorry, a week later",
    ),
    (
        "PO-4820 如期交貨。\n\n-----原始郵件-----\n寄件者: Amy\n主旨: 交期\nPO-4711 第2項 500 片 >>> 400 片\n謝謝\nAmy",
        "PO-4711 第2項 500 片 >>> 400 片",
    ),
    (
        "PO-4820 如期交貨。\n\n-----Original Message-----\nFrom: Amy\nSubject: delivery\nHi,\nPO-4711 第2項 3/18 3/24\n謝謝\nAmy",
        "PO-4711 第2項 3/18 3/24",
    ),
    (
        "PO-4820 如期交貨。\n\nOn Mon, Mar 8, 2027 Amy wrote:\n> PO-4711 第1項 2027/3/15 2027/3/19 到\n謝謝\nAmy",
        "PO-4711 第1項 2027/3/15 2027/3/19 到",
    ),
    (
        "PO-4820 如期交貨。\n\n寄件者: Amy\n日期: 2027/3/8\n主旨: 交期確認\nHi,\nPO-4711 item 1: 2027-03-15 2027-03-19\n謝謝\nAmy",
        "PO-4711 item 1: 2027-03-15 2027-03-19",
    ),
    (
        "PO-4820 如期交貨。\n\n-----原始郵件-----\n寄件者: Amy\n主旨: 交期\n請問 PO-4711 單價維持 14 元？15 元\n謝謝\nAmy",
        "請問 PO-4711 單價維持 14 元？15 元",
    ),
    (
        "PO-4820 如期交貨。\n\n-----Original Message-----\nFrom: Amy\nSubject: delivery\nHi,\nPO-4711 第1項是否如期？否\n謝謝\nAmy",
        "PO-4711 第1項是否如期？否",
    ),
    (
        "PO-4820 如期交貨。\n\nOn Mon, Mar 8, 2027 Amy wrote:\nPO-4711 第3項 → OK\n謝謝\nAmy",
        "PO-4711 第3項 → OK",
    ),
    (
        "PO-4820 如期交貨。\n\n寄件者: Amy\n日期: 2027/3/8\n主旨: 交期確認\nHi,\n> PO-4711 item 2: 500 pcs ==> 450 pcs\n謝謝\nAmy",
        "PO-4711 item 2: 500 pcs ==> 450 pcs",
    ),
]


@pytest.mark.parametrize(("body", "expected"), UNKNOWN_BELOW)
def test_unknown_words_below_the_closing_open_no_line(body: str, expected: dict[str, str]) -> None:
    comparison = compare(body)[0]
    assert summary(comparison) == expected
    assert [s.code for s in comparison.other_sentences] in ([], ["NOT_UNDERSTOOD"])


@pytest.mark.parametrize(
    "words", ["第2項 3/30", "全部泡水", "導光板 壞了", "MX-20 壞了", "少 50 片", "可能要等", "作廢"]
)
def test_what_may_mean_an_order_is_read_below_the_closing(words: str) -> None:
    comparison = compare(f"PO-4711 如期。\n謝謝\n{words}")[0]
    assert list(summary(comparison).values()) != ["SAME"] * 3
    before = compare("PO-4711 如期。\n謝謝\n工廠滿了\n第2項 3/30 到貨")[0]
    assert before.lines[0].status.value == "UNCLEAR"  # the message went on


@pytest.mark.parametrize(("body", "answer"), ANSWERED)
def test_an_answer_inside_the_quoted_mail_is_noticed(body: str, answer: str) -> None:
    warnings = [w for w in compare(body)[0].warnings if w.code == "TEXT_IN_QUOTED_MAIL"]
    assert any(answer in warning.quote for warning in warnings)


@pytest.mark.parametrize(
    "words",
    ["will miss March 18, new date to follow", "March 24 if approved", "after approval March 24"],
)
def test_no_day_is_asked_beside_a_miss_or_a_condition(words: str) -> None:
    line = compare(f"PO-4711 item 2 {words}")[0].lines[1]
    assert line.status.value == "UNCLEAR" and line.mentioned_days == ()
