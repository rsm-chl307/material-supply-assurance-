# ruff: noqa: RUF001, E501
"""Patterns for the parts of a message: earlier mails, order lines, scopes and tables."""

from __future__ import annotations

import re
from enum import StrEnum

from order_followup.replies import words as w

BLANK = "\x01"  # stands where something was already read


class Scope(StrEnum):
    LINE = "LINE"  # exactly one order line
    ORDER = "ORDER"  # only the order is named
    ALL = "ALL"  # "all lines" of the order
    OTHERS = "OTHERS"  # "the other lines" of the order
    ALL_ORDERS = "ALL_ORDERS"
    OTHER_ORDERS = "OTHER_ORDERS"
    OPEN = "OPEN"  # a person assigns it


# Where the text of an earlier mail begins.
MARKER = re.compile(
    r"^[ \t>]*(?:-{2,20}\s?(?:原始郵件|原始信件|原始訊息|原郵件|轉寄郵件|轉寄的郵件|轉發郵件|Original (?:Message|Appointment)|Forwarded (?:message|by)[^\n]{0,80})\s?-{0,}"
    r"|Begin forwarded message:?|_{10,}|On [^\n]{5,200}(?:\n[^\n]{0,100})?wrote:|[^\n]{0,150}(?:寫道|來信內容|写道):?"
    r"|(?:From|寄件者|寄件人|發件人|发件人)\s?:[^\n]{0,300}\n(?=(?:[^\n]{0,300}\n){0,2}[ \t>*]*(?:Sent|Date|To|Subject|寄件日期|傳送時間|日期|收件者|收件人|主旨|主題|發送時間|发送时间|主题)\s?:))",
    re.IGNORECASE | re.MULTILINE,
)
HEADER = re.compile(
    r"^[ \t>*]*(?:From|Sent|Date|To|Cc|Bcc|Subject|Reply-To|Attachments?|寄件者|寄件人|發件人|发件人|寄件日期|傳送時間|發送時間|发送时间|日期|收件者|收件人|副本|密件副本|主旨|主題|主题|附件)\s?:",
    re.IGNORECASE,
)
FORWARD = re.compile(r"轉寄|轉發|forwarded", re.IGNORECASE)
CLOSING = re.compile(
    r"^\s*(?:--\s*|_{3,}|(?:best |kind |warm |with (?:best |kind )?)?regards|best|sincerely(?: yours)?|yours (?:sincerely|truly|faithfully)|thanks (?:and|&) (?:best )?regards|many thanks|cheers"
    r"|sent from my [^\n]{1,40}|祝?\s?商祺|順頌[^\n]{0,8}|敬祝[^\n]{0,10}|祝[^\n]{0,8}(?:安好|順心|愉快|商祺)|with best wishes|best wishes|with thanks|talk soon|speak soon|take care|此致|敬上|順祝[^\n]{0,8}|thx|thanks!?|br|rgds|b\.?r\.?|(?:thanks|thx) (?:&|and) (?:br|rgds|regards)|從我的 [^\n]{1,20}傳送)\s*[,.，。!]?\s*$",
    re.IGNORECASE,
)
# A name below "thank you" begins the signature, too. Only what can hardly be anything but a name.
THANKS = re.compile(
    r"^\s*(?:(?:非常)?(?:謝謝|感謝|感恩|多謝)[^\n]{0,6}|thx|br|thanks[^\n]{0,12}|thank you[^\n]{0,12}|have a [a-z ]{3,20})\s*[,.，。!！~]*\s*$",
    re.IGNORECASE,
)
SIGNED = re.compile(
    r"^\s*(?:[小阿][\u4e00-\u9fff]|[陳林黃張李王吳劉蔡楊許鄭謝洪郭邱曾廖賴徐周葉蘇莊呂江何蕭羅簡朱鍾彭游詹胡施沈余盧梁趙顏柯翁魏孫戴][\u4e00-\u9fff]{1,2}|[A-Z][a-z]+(?: [A-Z][a-z]+)?)\s*$"
)
# At the end of the message also with a company or a job in front, without a "thank you" above.
SIGNED_BELOW = re.compile(
    r"^\s*[\u4e00-\u9fff]{2,4}\s?(?:敬上|謹上|謹啟)\s*$|"
    r"^\s*(?:\x01+\s*)?(?:[\u4e00-\u9fff]{2,10}(?:公司|材料|科技|電子|工業|企業|實業|精密|塑膠|五金|金屬|化工|光電|機械|國際|貿易|工廠)\s?)?(?:(?:國內|國外|海外)?(?:業務|營業|生管|採購|客服|品保|物流)(?:部|課|處|助理|專員|經理|代表|主任)?\s?)?"
    r"(?:[\u4e00-\u9fff]{1,3}\s?(?:先生|小姐|女士|經理|課長|副理|主任)|(?<=[\u4e00-\u9fff\x01 ])(?:[小阿][\u4e00-\u9fff]|[陳林黃張李王吳劉蔡楊許鄭謝洪郭邱曾廖賴徐周葉蘇莊呂江何蕭羅簡朱鍾彭游詹胡施沈余盧梁趙顏柯翁魏孫戴][\u4e00-\u9fff]{1,2}))?\s*(?:敬上|上|留)?\s*$"
)
ADDRESSES = re.compile(
    r"^\s*(?:to|from|attn|cc|致|受文者|發文者)\s?[:：][^\n]{1,60}$", re.IGNORECASE
)
PHONE = re.compile(
    r"(?<![\d-])(?:\+\d{2,3}[ -]?\(?0?\)?\d{1,3}|0\d{1,3}|\(0\d{1,2}\))[ -]?\d{3,4}[ -]?\d{3,4}(?:\s?(?:#|分機|ext\.?)\s?\d{1,5})?(?![\d-])",
    re.IGNORECASE,
)
CONTACT = re.compile(
    r"\b(?:tel|phone|fax|mobile|cell|e-?mail|dept|department|manager|director|engineer|co\.|ltd|gmbh|inc)\b|@|www\.|https?:|電話|傳真|手機|分機|地址|統編|有限公司|(?:部|課|處)\s*$|\bconfidential\b|\bintended recipient\b|機密|保密",
    re.IGNORECASE,
)
LINE_NUMBER = re.compile(r"第\s?\d+\s?項|\b(?:item|line|po)[ -]?\d", re.IGNORECASE)
KEEP_AFTER_CLOSING = re.compile(
    r"^\s*(?:p\.?\s?s\b|附註|又|另|註|note)|%|單價|漲|第\s?\d+\s?項|\bitem\s?\d|\bline\s?\d|到貨|交期|延|出貨|匯款|帳號|\baccount\b|\bbank\b|\bdeliver|\bship|\bpric|\bdelay|\barriv",
    re.IGNORECASE,
)

# Words typed into the quoted mail: marks before an answer, and what a supplier says of an order.
ANSWER_MARK = re.compile(
    r"^(?:\W{0,3}(?:==?=?>|-->|→|<<|>>|【|★|※|回覆\s?:|答覆\s?:|答\s?:|ans(?:wer)?\s?:|reply\s?:|a\s?:))|==+>|-->|<==|<<",
    re.IGNORECASE,
)
SUPPLIER_WORDS = w.words(
    r"最快|才能|來不及|無法|沒辦法|缺料|停產|延到|延至|順延|改為|我司|敝司|\bcannot\b|\bunable\b|\bwill be (?:delayed|late|shipped)|\bearliest\b|\bonly possible"
)
BUYER_WORDS = w.words(
    r"請|若|如|是否|能否|可否|嗎|\?|\bplease\b|\bif\b|\bcan you\b|\bcould you\b|\bwould you\b|\bwe need\b"
)

CHINESE = r"[一二三四五六七八九十]{1,3}"
NOT_A_LINE = r"(?!\d|[/.]\d|,\d{3}|\s?(?:[月日號%]|(?!unit price)" + w.UNIT + r"))"
MORE = r"(?:\s?(?:[、~&+-]|和|及|與|跟|到|至|and|to)\s?第?\s?\d{1,5}" + NOT_A_LINE + r"){0,20}"
LINE_WORDS = [
    re.compile(r"(?<![\w#])#\s?(\d{1,3})" + NOT_A_LINE),
    re.compile(r"第\s?(\d{1,5}(?:\s?(?:[、,&/+~-]|和|及|與|跟|到|至)\s?第?\s?\d{1,5}){0,20}|" + CHINESE + r"(?:[、和及與]第?" + CHINESE + r"){0,9})\s?(?:個)?(?:項次|項|筆|行|列)"),
    re.compile(r"(?:項次|項目|序號|行號|品項|料項)\s?[:#.]?\s?(\d{1,5}" + NOT_A_LINE + MORE + r"|" + CHINESE + r"(?![\d一二三四五六七八九十月]))"),
    re.compile(r"\b(?:items|lines|line items|positions)\s?(?:nos?\.?|#|:)?\s?(\d{1,5}(?:\s?,\s?\d{1,5}){0,20}" + NOT_A_LINE + MORE + r")", re.I),
    re.compile(r"(?<!production )(?<!assembly )\b(?:line\s?item|item|line|position|pos|ln|itm)\.?\s?(?:no\.?|number|#|:)?\s?(\d{1,5}" + NOT_A_LINE + MORE + r")", re.I),
    re.compile(r"\b(\d{1,2})(?:st|nd|rd|th) (?:line item|item|line|position)\b", re.I),
    re.compile(r"\b(?:the )?(first|second|third|fourth|fifth|sixth) (?:line item|item|line|position)\b", re.I),
]  # fmt: skip
ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth"]
SCOPES = [
    (Scope.OTHER_ORDERS, w.words(r"(?:其餘|其他|其它|別的)的?(?:訂單|採購單|PO\b)|\b(?:the |all |all the )?(?:other|remaining) (?:open )?(?:orders|pos|purchase orders)\b")),
    (Scope.ALL_ORDERS, w.words(r"(?:所有|全部|每張|各)的?(?:未交|未結)?(?:訂單|採購單|PO\b)|\b(?:all|every) (?:the |of the |your |our |open )?(?:open )?(?:orders?|pos?|purchase orders?)\b")),
    (Scope.OTHERS, w.words(
        r"(?:其餘|其他|其它|剩下|剩餘|另外|別)的?(?:[兩二三四五六七八九\d]\s?)?(?:項次|項目|品項|料號|料件|材料|物料|項)|(?:其餘|其他|其它)的?(?=\s?(?:[,，]|皆|都|均|照|依|按|不變|不受|不會|沒|無|如|維持|準時|OK|同|確認|也|一樣|仍))"
        r"|\b(?:all )?(?:the )?(?:other|remaining) (?:items?|lines?|positions?|parts|materials)\b|\b(?:all (?:the )?|the )others?\b|\bothers\b|\bthe rest(?: of the (?:items|lines|order))?(?= (?:is|are|as|will|remains?|stays?|unchanged|on time|can)\b)|\beverything else\b"
    )),
    (Scope.ALL, w.words(r"(?:全部|所有|各|每一?個?)的?(?:訂單)?(?:項次|項目|品項|料號|料件|物料|材料|項)|整張(?:訂單|單)?|整單|全單|\b(?:all|every|each) (?:the |of the |of |\d{1,2} |two |three |four |five |six |seven |eight |nine |ten )?(?:items?|lines?|line items?|positions?|materials|parts|goods)\b|\b(?:entire|whole|complete|full) (?:order|po)\b|\beverything\b")),
    (Scope.OPEN, w.words(r"(?:前|後|最後|其中|另外|另|有|以上)的?[一兩二三四五六\d]\s?(?:項|筆|個料)|(?<!第\s)(?<![\d第共])兩項|部分(?:項次|料號|品項|物料)|\b(?:first|last|two|some|several|both|another|one|either) (?:two |three |of the |of )?(?:items?|lines?|parts|materials)\b")),
]  # fmt: skip
# "All five on time": five lines named above, or an order that has five lines.
COUNTED = w.words(
    r"(?:(?:以上|上述|這|共|全部)\s?|(?<![第、,，~到至和及與跟\-]\s)(?<![第他它餘外下前後的、~到至\-\d一兩二三四五六七八九十]))([一兩二三四五六七八九十]{1,3}|\d{1,2})\s?(?:個)?項(?:材料|料件|產品|貨)?(?=\s?(?:全部|全數|全|皆|都|均|也都|可以?|OK|交期|數量|單價|如期|準時|[，,]\s?(?:全部|都|皆|均|也都)))"
)
ALL_ABOVE = w.words(
    r"(?:以上|上述)(?:所列)?(?:各項|項目|項次|日期|交期|品項)?(?=\s?(?:全部|全數|皆|都|均|無誤|確認|OK|沒有?問題|準時|如期))|\ball (?:of )?the above\b|\bthe above (?:dates?|items?|lines?|deliveries)\b"
)
BEFORE_ALL_ABOVE = w.words(
    r"[，,](?=\s*(?:(?:以上|上述)[^，,。]{0,8}(?:皆|都|均|全|OK|沒|無|準時|如期|確認)|[一兩二三四五六七八九十\d]{1,2}\s?項(?:全部|全數|皆|都|均)))"
)
ALL_SHORT = w.words(r"全部|全數|所有|一律|都|皆|均|\ball\b")
UNKNOWN_PO = re.compile(
    r"(?<![A-Za-z0-9])P\.?\s?O\.?(?![A-Za-z])(?:\s?(?:no\.?|number|#|:|-|_))*\s?([A-Z]{0,3}-?\d[\dA-Z-]{0,20})|(?:訂單|採購單|單號)(?:號碼|編號|號)?\s?[:#]?\s?([A-Z]{0,4}-?\d{4,}[\d-]{0,10})",
    re.I,
)
GLUE = w.words(
    r"[\s,，、()\[\]/:#.\-_|&+~「」]|\b(?:of|in|on|under|for|the|and|from|order|po|no|material|part|p/n|item|line|our|your|code|purchase|number)\b|貴司|貴公司|訂單|採購單|單號|料號|品號|品名|項次|關於|有關|編號|的|之|和|及|與|跟|中|裡|"
    + BLANK
)
RESPECTIVELY = w.words(r"分別|依序|各為|\brespectively\b")
EXCEPT = w.words(r"除了?|例外|不含|不包括|\bexcept\b|\bexcluding\b|\bapart from\b|\bother than\b")
HEADING = w.words(r"如下|以下|:\s*$|\bas follows\b|\bbelow\b|\bfollowing\b")

COLUMNS = [
    ("OLD", w.words(r"^(?:(?:原|原訂|原定|訂購|訂單|訂|需求|要求|希望)(?:單)?(?:的)?(?:數量|量|交期|日期|到貨日|交貨日|單價)|(?:old|original|requested|request|required|ordered|order|po|need|wanted|your)\s?(?:date|qty|quantity|eta|delivery(?: date)?|price|due date))$")),
    ("QUANTITY", w.words(r"^(?:.{0,6}數量|數|.{0,4}[交貨]量|.{0,12}\b(?:qty|quantity)\b.{0,8}|(?:qty|quantity))$")),
    ("SHIPMENT", w.words(r"^(?:.{0,6}(?:出貨|裝船|開船|離港|出廠|寄出|結關).{0,4}|etd|.{0,10}\b(?:ship|shipping|shipment|dispatch|departure|ex-works)\b.{0,8})$")),
    ("ARRIVAL", w.words(r"^(?:.{0,6}(?:到貨|到廠|交期|交貨|送達|進廠|抵達).{0,6}|eta|.{0,12}\b(?:arrival|delivery|due|eta)\b.{0,8})$")),
    ("LINE", w.words(r"^(?:訂單|採購單)?(?:項次|項目|項|序|序號|行號)$|^(?:po )?(?:item|line|pos|position|ln|#)(?: ?(?:no\.?|number|#|item))?$|^no\.?$")),
    ("PO", w.words(r"^(?:訂單|採購單|單號|訂單號|訂單號碼|訂單編號|採購單號|採購訂單|訂單單號|po|p\.o\.|order|purchase order|po ?#|(?:po|order) ?(?:no\.?|number))$")),
    ("MATERIAL", w.words(r"^(?:料號|品號|物料|料件編號|貴司料號|material|part|item code|p/n|pn|(?:part|material) ?(?:no\.?|number|code|#))$")),
    ("NAME", w.words(r"^(?:品名|名稱|品項|規格|品名規格|description|name|product|part name|goods)$")),
    ("PRICE", w.words(r"^(?:.{0,4}單價.{0,8}|價格|unit price.{0,8}|price|new price)$")),
    ("CURRENCY", w.words(r"^(?:幣別|幣種|currency|cur\.?)$")),
    ("UNIT", w.words(r"^(?:單位|unit|uom)$")),
    ("DAY", w.words(r"^(?:日期|新日期|date|new date)$")),
    ("REMARK", w.words(r"^(?:備註|說明|狀態|狀況|remarks?|notes?|comments?|status|reason|原因)$")),
]  # fmt: skip
CELL_BORDERS = [r"\s*\|\s*", r"\t+", r"\s{2,}", r"\s*,\s*", r"\s+"]
