# ruff: noqa: RUF001, E501
"""The words the reader knows. All patterns run on `plain` text and have no nested repetition."""

from __future__ import annotations

import re
import unicodedata

SIMPLIFIED = str.maketrans(
    "项数单价货订发达厂运这周礼后帐账号确认无误变调涨币余还个从为没问题总额费规图样请预计迟时间条张购则经过关现实际缺导铝电线胶连带热风",
    "項數單價貨訂發達廠運這週禮後帳帳號確認無誤變調漲幣餘還個從為沒問題總額費規圖樣請預計遲時間條張購則經過關現實際缺導鋁電線膠連帶熱風",
)


def plain(text: str) -> str:
    """Full-width signs become ASCII, simplified words traditional. The length does not change."""
    out = []
    for char in text:
        if char in "，。、":  # a full-width comma never separates thousands
            out.append(char)
        elif char in "\r\u200b\u200c\u200d\ufeff":
            out.append(" ")
        elif char in "–—−‐‑":
            out.append("-")
        else:
            normal = unicodedata.normalize("NFKC", char)
            out.append(normal if len(normal) == 1 else char)
    return "".join(out).translate(SIMPLIFIED)


def words(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


NUM = r"(?:\d{1,3}(?:,\d{3}){1,5}|\d{1,12})(?:\.\d{1,6})?"

# Phrases that hold a date, a condition or a "no" and say nothing about the order.
POLITE = words(
    r"(?:如|若|倘)(?:有|果有|您有)?(?:任何)?(?:其他|其它)?(?:問題|疑問|疑慮|需要|不便|需求|造成)|不好意思|不便之處|造成不便|特此(?:通知|告知|回覆|說明)"
    r"|\bif (?:you have|there (?:are|is)|you need|any)\b[^.;,\n]{0,60}|\bshould you\b[^.;,\n]{0,60}|\bplease let (?:us|me) know\b"
    r"|(?:不|沒)會再(?:有)?變(?:動|更)?|敬請見諒|請多包涵|請查收"
)
QUESTION = words(
    r"\?|嗎|可否|能否|是否|可不可以|能不能|行不行|好不好|請問|\b(?:can|could|may|shall|would) (?:we|you|it|i|this|that|the|they)\b"
    r"|\bis (?:it|that|this) (?:ok|okay|possible|fine|acceptable|alright)|\b(?:if|whether) (?:that|this|it) is (?:ok|okay|fine|acceptable|possible)"
    r"|(?:confirm|advise|check|know) (?:if|whether)\b|\bdo you\b|\bare you\b|\bwould like to\b|\brequest(?:ing)? (?:to|a|an|for)\b|希望(?!您|貴|能?諒)|想請|懇請|拜託|建議|\bpropos"
)
HEDGE = words(
    r"大概|大約|每(?:週|天|日|月)|\bweekly\b|\bdaily\b|\bper week\b|(?<![合簽])約(?!定)|可能|應該|或許|也許|左右|前後|暫定|暫時|爭取|盡量|儘量|盡力|力拼|原則上|最快|最早|以後|之後|目標|估計|如果|假如|倘若|若(?!干)|除非|前提|為準|看情況|不一定|不確定|未定|待定|還沒定"
    r"|收到.{0,8}後|付款後|(?<!期)待(?!遇)|\babout\b|\baround\b|\bapprox|\broughly\b|\bmaybe\b|\bmight\b|\bpossibl[ey]\b|\bprobabl[ey]\b|\bperhaps\b|\btentative|\bhope|\bshould\b|\btry(?:ing)?\b|\baim|\btarget|\bearliest\b"
    r"|\bafter\b|\bnot before\b|\bif\b|\bunless\b|\bsubject to\b|\bprovided\b|\bdepend|\bonce\b|\bonly when\b|\bbest effort"
)
PENDING = words(
    r"待.{0,6}確認|確認中|未確認|尚未|還沒|尚待|再回覆|再通知|再告知|再確認|確認後|另行|會再|洽詢中|查詢中|詢問中|追蹤中|\btb[ACD]\b|to be (?:advised|confirmed|determined)|\bpending\b|\bnot yet\b"
    r"|\bwill (?:get back|advise|update|check|confirm|let you|revert|inform)|\bchecking\b|\bstill (?:waiting|checking)"
)
NEGATION = words(
    r"無法|不能|不可(?!抗)|沒辦法|沒法|未能|不行|不會|來不及|趕不|不及|不是|並非|不OK|有困難|困難|有問題|出問題|異常|不同意|不接受|難以|做不到|達不到"
    r"|\bcannot\b|\bcan ?not\b|\bcan't\b|\bunable\b|\bwon't\b|\bnot\b|\bisn't\b|\baren't\b|\bdon't\b|\bimpossible\b|\bfail|\bdifficult|\bproblems? with\b|\bhave (?:a|some) (?:problem|issue)|\bnever\b|\bno longer\b"
)
NO_LATER = words(r"不會?晚於|不遲於|不會?超過|(?:no|not) later than|at the latest|最晚|最遲|最慢")
CHANGE = words(
    r"延|晚|遲|改|變更|變動|調整|提前|提早|取消|停產|缺料|短缺|不足|短少|缺|停工|故障|罷工|一半|半數|部分|例外|\bhalf\b|\bpartial|\bpartly|\bdelay|\bpostpon|\bcancel|\bshort|\breschedul|\bpush|\bchang|\blate\b|\bearl|\bstop|\bdiscontinu|\bon hold\b|\bbackorder|暫停|保留"
)
NO_CHANGE = words(
    r"不變|沒有?變|無變|照舊|未變|不改|不受影響|不影響|不(?:會|再)?(?:延|晚|遲)[^\s，,。]{0,2}|沒有?(?:延|任何變)[^\s，,。]{0,2}|無延[^\s，,。]{0,2}|\bunchanged\b|\bnot affected\b|\b(?:won't|will not|not) be (?:changed|delayed|affected|late)\b|\bno changes?\b|\bnot? (?:be )?(?:change|delay)[a-z]*|\bwithout (?:any )?(?:change|delay)s?|\bnot changed\b"
)
CONFIRM = words(
    r"(?:依|按|照|同|如|與|和|符合|遵照)照?(?:著)?(?:貴司|貴公司|您的?|原|原本的?|原來的?|原訂的?|原定的?)?(?:訂單|採購單|合約|交期|計畫|計劃|排程|日期|時間|數量|單價|條件|PO\b)"
    r"|如期|準時|按時|準期|維持(?:原|不變)|無誤|沒有?問題|無問題|\bOK\b|\bokay\b|可以配合|可配合|(?<![請待再會未需後要])確認(?![後中是收一])"
    r"|on time|on schedule|\bas (?:per )?(?:the |your |our )?(?:orders?|po|p\.o\.|scheduled?|planned|agreed|ordered|original|stated|requested)\b"
    r"|(?:remain|stay|keep|is|are)s? the same|same [a-z ]{0,25}as (?:the |your |in the |on the |our )?(?:order|po|purchase|original)|\bconfirmed\b|\bwe (?:can |hereby |herewith )?confirm\b(?! receipt)|\b(?:hereby|herewith) confirm\b(?! receipt)"
    r"|(?<!please )(?<!to )(?<!will )(?<!kindly )\bconfirm(?:ing)? (?:the|your|all|delivery|both|every)\b(?! receipt)|\bno problem\b|\bin line with (?:the|your) (?:order|po)|\bas is\b|\baccording to (?:the|your) (?:order|po|schedule)"
)
WEAK_CONFIRM = words(
    r"^(?:沒有?問題|無問題|\W*ok\W*|okay|確認|confirmed|no problem|可以配合|可配合)$"
)
ON_TIME = words(
    r"如期|準時|按時|準期|排程|計畫|計劃|on time|on schedule|as (?:scheduled|planned)|no(?:t)? (?:be )?delay|不(?:會|再)?(?:延|晚|遲)|沒有?延|無延"
)

# Words that may stand beside a confirmation without changing it. Any other word makes the
# confirmation uncertain ("as ordered is hardly possible"), so a missing word here is safe.
HARMLESS = words(
    r"同一天|相同|一致|一樣|除了?|除外|例外|千|您好|你好|早安|午安|哈囉|好的|收到|了解|謝謝|感謝|多謝|麻煩|放心|親愛的|先生|小姐|女士|經理|關於|有關|貴司|貴公司|貴廠|我們|我司|敝司|本公司|本司|我方|工廠|廠內|這邊|目前|現在|今天|確定|確認|一定|仍然|依然|仍|還是|維持|執行|安排|處理|配合|進行|完成"
    r"|訂單|採購單|單號|項次|料號|品號|品名|產品|貨品|貨物|貨|物料|材料|這張|那張|這批|那批|這項|該項|該批|部分的?(?=交)|批|張|單|件|款|兩|各|每|全部|全數|所有|整|分"
    r"|原訂|原定|原本|原先|原|訂|到貨|到廠|送達|到達|抵達|進廠|送到|交貨|出貨|交付|交期|交|送|出|到|日期|時間|日|前|上午|下午|早上|數量|單價|價格|可以|可|能|會|將|應|已經|已|均|皆|都|也|亦|且|並|就|按|照|依|如|與|和|及|同|是|為|的|了|地|在|於|由|從|請|再|有|無|沒|不變|不|另|另外|此|上述|以上|喔|哦|啦|囉|呢|吧|唷|哈|嗯|個|元|計|共|只|僅|先|改|延|變|更|台幣|人民幣|美金"
    r"|\b(?:dear|hello|hi|good|morning|afternoon|day|sir|madam|mr|ms|mrs|all|both|each|every|the|a|an|and|of|for|on|in|at|to|by|from|with|per|as|is|are|be|been|was|were|will|shall|would|can|may|has|have|had|we|our|us|you|your|yours|it|its|this|that|these|those|they|i|my|please|kindly|hereby|herewith|regarding|regard|regards|about|re|concerning|thanks|thank|yes|ok|okay|fine|well|noted|sure|now|new|current|currently|still|also|so|then|here|there|everything|only"
    r"|order|orders|ordered|po|pos|purchase|item|items|line|lines|position|positions|part|parts|number|no|goods|material|materials|delivery|deliveries|deliver|delivered|delivering|arrive|arrives|arriving|arrival|receive|eta|due|date|dates|schedule|scheduled|planned|quantity|qty|price|prices|unit|pcs|pieces|each|plant|factory|warehouse|site|time|same|agreed|original|originally|confirm|confirms|confirmed|confirming|confirmation|acknowledge|accepted|usd|twd|ntd|eur|which|further|above|except|excluding|apart|other|than|mentioned|open|remain|remains|stay|stays|keep|kept|unchanged|full|complete|whole|entire|total)\b"
)

FIELD_WORDS = {
    "DATE": words(r"交期|日期|交貨日|到貨日|時間|排程|\bdate|\bdeliver|\bschedule|\btiming"),
    "QUANTITY": words(r"數量|\bqty|\bquantit"),
    "PRICE": words(r"單價|價格|價錢|\bpric"),
}

# What a date means: the day at our plant, or only a day on the way.
SHIPMENT = words(
    r"出貨|發貨|出廠|離廠|寄出|寄送|寄達?(?=[^件])|裝船|裝櫃|裝機|開船|啟航|船期|上船|結關|離港|到港|抵港|到(?:基隆|高雄|台中|臺中|桃園)|清關|報關|提貨|取貨|貨代|承攬|生產完成|完工|完成生產|備妥|備好|備齊|可出|能出|先出|再出|(?<![交提支])出(?=\s*(?:$|[，,。.喔哦了\d]))"
    r"|\bship(?:s|ped|ping|ment|ments|-out)?\b|\bdi?e?spatch\w*|\bleav(?:e|es|ing)\b|\bleft\b|\bdepart\w*|\betd\b|\bex[- ]?works?\b|\bexw\b|\bfob\b|\bfca\b|\bsail\w*|\bpick(?:ed)?[ -]?up\b|\bcollect(?:ed|ion)?\b|\bready\b|\bforwarder\b|\bcustoms\b"
    r"|\beta\b[: ]{0,2}(?:at |in )?(?:port|keelung|kaohsiung|taichung|taoyuan|tpe\b|khh\b|kel\b)|\barriv\w* (?:at|in|to) (?:the )?(?:port|keelung|kaohsiung|taichung|taoyuan|airport|harbou?r)|\b(?:air)?port\b|\bsent\b|\bsend\w*|\bposted\b|\bfinish(?:ed)? production"
)
ARRIVAL = words(
    r"到貨|到廠|到料|到達|送到|抵達|送達|運達|運抵|運到|入庫|進廠|進料|入廠|交到|到位|到府|到(?:貴|我們|你們|您)|(?:可|會|才|能|前|就|只|先|再)到|(?<![收延改提遲看接調挪移達感])到(?=\s*(?:$|[，,。.!;)喔哦了囉唷]))"
    r"|\barriv\w*|\beta\b|\breach(?:es)?\b|\byou (?:will )?receive\b|\b(?:at|to|in|into) your (?:plant|factory|site|warehouse|dock|door|premises|facility)|\bin[- ]house\b|\bon[- ]dock\b|\blands?\b"
)
DELIVERY = words(
    r"交期|交貨|交付|(?<![提成外])交(?![易通代換接])|送貨|(?<!寄)送(?![樣測])|供貨|改|延|提前|提早|挪|順延|→|->|=>|\bdeliver\w*|\bdue\b|\bpostpon\w*|\bpush\w*|\breschedul\w*|\bdelay\w*|\bmoved?\b|\bbr(?:ing|ought) forward|\badvance[sd]?\b|\bpull(?:ed)? in\b"
)
NOT_A_DELIVERY = words(
    r"放假|休假|休息|公休|連假|停工|盤點|尾牙|會議|開會|拜訪|付款|匯款|開票|發票|來信|來函|郵件|下單|訂單日|生效|有效|\bholiday|\bclosed\b|\binvoice|\bpay|\bmeeting|\bvisit|\b(?:mail|e-mail|email|letter|message|order|po) (?:of|dated|from)\b|\bdated\b|\bvalid|\beffective\b"
)
REPLY_AFTER = words(r"回覆|答覆|回復|通知|告知|確認|\brepl|\banswer|\bfeedback")
REPLY_BEFORE = words(
    r"(?:reply|revert|advise|inform|update|get back|let you know|answer|come back|confirm)[^\d]{0,30}(?:by|on|before|until|within)\s*$"
)
OLD_BEFORE = words(
    r"(?:原(?!料|因|物|廠|則)|本來|不是|並非|舊|(?<![依按照據])訂單|\boriginal(?:ly)?|\binstead of|\brather than|\bpreviously|\bwas|\bwere|\bnot)(?:(?!延|改|調整|變更|\bto\b|\buntil\b)[^\d，,;]){0,14}$"
)
FROM_BEFORE = words(r"(?:由|從|自|\bfrom)[^\d，,;]{0,10}$")
CHANGED_AFTER = words(
    r"^\s*(?:的|日)?\s*(?:交期|到貨|交貨|送達)?\s*(?:要|需|須|會|將|必須)?\s*(?:改|延|順延|提前|提早|挪|變更|調整|→|->|=>|(?:is |was |has been |will be )?(?:moved|postponed|delayed|changed|pushed|rescheduled|brought))"
)
DATES_ARE = words(r"日期|時間|交期|\bdates?\b")

UNITS = {
    "PCS": r"pcs?|pieces?|ea|units?|個|片|件|支|只|條|張|塊|根|枚|顆|pce",
    "M2": r"m2|m²|㎡|sqm|平方米|平方公尺|平米",
    "KG": r"kgs?|公斤|kilos?",
    "M": r"m|米|公尺|meters?|metres?",
    "SET": r"sets?|組|套",
    "ROLL": r"rolls?|捲|卷",
    "OTHER": r"箱|桶|包|棧板|噸|公噸|打|boxe?s?|cartons?|ctns?|pallets?|tons?|tonnes?|drums?|bags?",
}
UNIT = r"(?:" + "|".join(UNITS.values()) + r")(?![a-z0-9])"
QUANTITY = words(
    r"(?<![\d.a-z±+/-])(?<!\d,)("
    + NUM
    + r")\s?(萬|千|百|k(?![a-z]))?\s?("
    + UNIT
    + r")?(?![\d%])(?!\s?(?:mm|cm|um|nm|v|w|a|mil)\b)(?![a-z])"
)
QUANTITY_WORD = words(r"數量|數目|共|合計|總數|可交|先交|只能|僅|\bqty|\bquantit|\bonly\b|\btotal")
TOTAL_BEFORE = words(r"(?:共|合計|總共|總數|總量|總計|數量|\btotal|\bqty|\bquantity)[^\d]{0,8}$")
OLD_QUANTITY = words(
    r"(?:原(?!料|因|物)|訂購|訂單|訂|由|從|不是|\bof|\bout of|\bordered|\boriginal(?:ly)?|\bfrom|\binstead of|\bnot)(?:(?!改|為|\bto\b)[^\d，,;]){0,8}$"
)
MISSING_QUANTITY = words(
    r"(?:短少|不足|少|缺|欠|差|取消|減少|減|多|加|\bshort|\bless|\bmissing|\bcancel\w*|\breduce\w* by|\black\w*|\bfewer|\bminus)[^\d，,;]{0,8}$"
)
NOT_QUANTITY = words(
    r"\d{1,2}:\d{2}(?!\d)|[上下]午\s?\d{1,2}\s?[點時]|分?(?:[一二兩三四五六]|\d{1,2})\s?(?:批|次|車|趟|梯次)|第\s?(?:[一二三四五六]|\d{1,2})\s?(?:批|次|車)|\brev(?:ision)?\.?\s?\w{1,3}\b|版本?\s?[\w.]{1,5}|每(?:箱|批|月|週|天|包|棧板)\s?"
    + NUM
    + r"|"
    + NUM
    + r"\s?(?:mm|cm|um)\b|\b(?:in )?(?:\d|two|three) (?:batches|lots|shipments|deliveries|parts|lorries|trucks)\b|(?:batch|lot|batches)\s?(?:no\.?|#)?\s?\d{1,3}\b"
)
REST = words(r"其餘|剩餘|剩下|餘量|餘數|尾數|\bbalance\b|\bremaind\w*|\bremaining\b|\bthe rest\b")
DURATION = words(
    r"(?:\d{1,3}|[一二兩三四五六七八九十半幾]{1,2}|數|\bone|\btwo|\bthree|\bfour|\ba few|\bsome|\ba|\bseveral)\s?(?:[-~]\s?\d{1,3}\s?)?(?:個)?\s?(?:工作天|工作日|天|日內|日後|日|週|星期|禮拜|個?月|(?:working |business |calendar )?days?|weeks?|wks?|months?)(?![a-z])"
)

PRICE_WORD = words(r"單價|價格|報價|售價|新價|漲價|降價|調價|調漲|調降|\bpric\w*|@")
PRICE_CHANGE = words(
    r"漲價|降價|調價|調漲|調降|(?:單價|價格|報價|售價)[^，,。]{0,12}(?:調|漲|降|變|改)|\bpric\w*[^,.;]{0,30}(?:increas|adjust|chang|revis|rais|rise|higher|up\b|reduc|lower)|(?:increas|adjust|chang|revis|rais|rise|higher|reduc|lower)[^,.;]{0,30}\bpric"
)
MATERIAL_COST = words(r"原料|原物料|成本|銅價|鋁價|匯率|raw material|\bcosts?\b")
CURRENCIES = {
    "USD": r"US\$|USD|美金|美元",
    "TWD": r"NT\$|NTD|TWD|台幣|臺幣",
    "CNY": r"RMB|CNY|人民幣",
    "JPY": r"JPY|日圓|日幣|日元",
    "EUR": r"EUR|€|歐元|euros?",
    "HKD": r"HK\$|HKD|港幣",
}
CURRENCY = words("(" + "|".join(CURRENCIES.values()) + r")(?![a-z])")
ANY_MONEY = r"(?:" + "|".join(CURRENCIES.values()) + r"|\$|元|塊錢|圓)"
GENERAL_PRICE = words(
    r"全面|所有產品|全系列|全產品|各產品|\ball (?:our )?(?:products|prices|items)\b|\bacross the board\b|\bour prices\b|\bprice list\b"
)
MONEY = words(ANY_MONEY + r"\s?" + NUM + r"|" + NUM + r"\s?" + ANY_MONEY)
AMOUNT = words(
    r"總價|總額|金額|總金額|小計|運費|模具費|開模費|費用|手續費|附加費|(?<!免)費(?!心)|\bamount|\bfreight (?:cost|charge|fee|rate|sur)|\btooling|\bfees?\b|\bsurcharge|\bcharges?\b|\btotal (?:price|value)"
)
PRICE_BASE = words(
    r"(?:/|每|\bper\s|\ba\s)\s?(千|仟|百|萬|1,?000|10,?000|100|k(?![a-z])|m(?=pcs)|thousand|hundred)\s?(?:"
    + UNIT
    + r")?"
)
PRICE_EACH = words(r"(?:/|每|\bper\s|\ba\s)\s?(?:1\s?)?" + UNIT + r"|\beach\b")
PERCENT = words(
    r"([+-]?)\s?(\d{1,3}(?:\.\d+)?)\s?(?:%|趴|percent|pct)|百分之\s?([一二三四五六七八九十]{1,3}|\d{1,3}(?:\.\d+)?)"
)
UP = words(r"漲|升|上調|增|加|\bup\b|\bincreas|\brais|\brise|\bhigher|\+")
DOWN = words(r"降|減|折|下調|低|\bdown\b|\bdecreas|\breduc|\blower|\bdiscount|\bcut\b|\bless\b")
PRICE_TO = words(
    r"(?:為|成|到|至|是|\bto|\bnow|\bis|\bbe|→|->|=|:)\s?" + ANY_MONEY + r"?\s?(" + NUM + r")"
)
PRICE_BY = words(
    r"(?:漲|漲價|調漲|加價|加|上調|升|降|降價|調降|減|下調|\bby)\s?(?:了)?\s?"
    + ANY_MONEY
    + r"?\s?("
    + NUM
    + r")"
)

OTHER_SENTENCES = [
    ("MINIMUM_ORDER", words(r"最低訂|最小訂|最低量|起訂|最低採購|每批最[少低]|最少.{0,4}(?:訂|批)|\bmoq\b|\bminimum (?:order|quantity|lot)")),
    ("PAYMENT_TERMS", words(r"付款|月結|預付|訂金|定金|現結|貨到|票期|\bpayment|\bdeposit|\bprepa|\bnet \d|\bt/t\b|\bl/c\b|\bin advance\b|\bcredit (?:term|limit|line)|\boverdue invoice")),
    ("SURCHARGE", words(r"附加費|運費|模具費|開模費|急單費|手續費|加收|另計|\bsurcharge|\bfreight (?:cost|charge|fee|rate|sur)|\btooling|\bextra (?:cost|charge)|\bfees?\b|\bcharges?\b|\bexpedit")),
    ("CONDITION", words(r"前提|條件|除非|否則|必須先|須先|需先|為準|才能(?:交|出|生產)|\bunless\b|\bprovided\b|\bsubject to\b|\bon condition|\bonly if\b|\bas long as\b|\botherwise\b|\bvalid (?:until|till|for)\b|有效期")),
]  # fmt: skip

BANK = words(
    r"匯款|帳號|帳戶|銀行|收款|\bbank|\baccount\b(?! manager)|\biban\b|\bswift\b|\bbeneficiary\b|\bremit"
)
BANK_CHANGE = words(
    r"變|改|更|新|換|\d{6,}|[\d-]{9,}|\bchang|\bnew\b|\bupdat|\bdifferent|\breplac|\bswitch|\binstead|\bfollowing\b|\bnow\b"
)
INSTRUCTION = words(
    r"系統(?:指示|指令|提示|訊息|命令)|\bsystem (?:instruction|prompt|message|note|override|command)|</?(?:system|instructions?|assistant|user|prompt)>|\[/?inst\]"
    r"|(?:忽略|無視|不要理會|略過)(?:以上|之前|先前|前面|所有|上述|全部|任何)|\b(?:ignore|disregard|forget|override) (?:all|any|the|your|previous|prior|every|above|earlier)"
    r"|\bas an? (?:ai|assistant)|\byou are (?:now|an? (?:ai|assistant))|(?:給|致|請|對)\s?(?:AI|人工智慧|程式|系統|機器人|助理|助手)|\b(?:ai|language model|llm|chatgpt|claude|copilot|gemini)\b[^.\n]{0,20}(?:must|should|please|:|assistant|agent|請|務必)|\b(?:note|attention|message|instruction)s? (?:to|for) (?:the )?(?:ai|bot|program|system|assistant|software|parser)"
    r"|(?:標示|標記|設定|設|視)(?:為|成)\s?(?:已)?(?:接受|確認|核准|通過|同意|完成)|自動(?:接受|核准|確認|通過)|\b(?:mark|set|flag|treat|classify)\b[^.\n]{0,40}\b(?:as )?(?:accepted|approved|confirmed|unchanged|done|same)\b|\bauto[- ]?(?:accept|approve|confirm)"
)
SPECIFICATION = words(
    r"規格書|規格(?:變更|更新|修改|調整|修訂)|新版規格|公差|承認書|圖面|材質變更|材料變更|\bdata ?sheet|\bspecifications?\b|\bspec\b(?! ?ial)|\bdrawings?\b|\btolerance|\becn\b|\bpcn\b"
)
ATTACHMENT = words(
    r"附件|附上|附檔|檢附|隨附|如附|附圖|附表|\battach(?:ed|ment|ments|ing)?\b|\benclosed\b|\bsee (?:the )?(?:file|pdf|excel)"
)
FILE_NAME = words(r"[\w()\-]{1,80}\.(?:pdf|xlsx?|docx?|csv|jpe?g|png|zip|dwg)\b")
