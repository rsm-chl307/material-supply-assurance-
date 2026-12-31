# ruff: noqa: RUF001, E501
"""The words the reader knows. All patterns run on `plain` text and have no nested repetition."""

from __future__ import annotations

import re
import unicodedata

SIMPLIFIED = str.maketrans(
    "项数单价货订发达厂运这周礼后帐账号确认无误变调涨币余还个从为没问题总额费规图样请预计迟时间条张购则经过关现实际缺导铝电线胶连带热风维让传将处协务业质检验护库仓",
    "項數單價貨訂發達廠運這週禮後帳帳號確認無誤變調漲幣餘還個從為沒問題總額費規圖樣請預計遲時間條張購則經過關現實際缺導鋁電線膠連帶熱風維讓傳將處協務業質檢驗護庫倉",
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
    r"|\b(?:if|should) (?:you have|there (?:are|is|be)|you need|you require|any)(?: (?:any|further|more|other|additional|a|need)){0,3} (?:questions?|problems?|concerns?|issues?|quer(?:y|ies)|information|details|help|assistance|comments?|clarification|doubts?)\b(?: arises?)?|\b(?:please )?(?:do not|don't) hesitate to (?:contact|call|ask|write)(?: (?:us|me))?|\bplease let (?:us|me) know\b"
    r"|(?:不|沒)會再(?:有)?變(?:動|更)?|敬請見諒|請多包涵|請查收"
    r"|(?:這麼|那麼|太|比較)?(?:延遲|延誤|遲|晚)了?才?(?:回覆|回信|回復|回您)|\bfor (?:the |my |our )?(?:late|delayed|delay in) (?:reply|response|answer|replying|responding)"
    r"|(?:如|若|倘若?)有(?:任何)?(?:變動|異動|變化|變更)(?:我們|會|將|必|再|提前|立即|隨時|馬上|另行|儘快|盡快|第一時間){0,4}(?:告知|通知|回報|聯絡)(?:您|貴司)?|\b(?:sir or madam|sirs? / ?madams?)\b"
    r"|有(?:任何)?問題(?:再|請|歡迎|可以?|都可以?|就|隨時){0,3}\s?(?:call|打電話|打給|來電|聯絡|聯繫|找|告訴|跟|問)\s?(?:給)?(?:我們?|說|講)?|(?:不用|不必|不需|不要|別|勿)(?:太|再)?(?:擔心|掛心|操心|客氣)"
    r"|(?<=[，,。;\s\x01])(?:出貨|送貨|到貨|交貨)(?:前|時|當天|前一天)(?:我們|我)?(?:會|將)?(?:再|先|另外?)?(?:與|跟|和)?(?:您|你|貴司)?(?:通知|聯絡|聯繫|告知|電話通知)(?:您|你|貴司)?(?=\s*(?:$|[，,。!~;]))"
    r"|\b(?:i |we )?(?:hope|trust) (?:that )?(?:you are|you're|this (?:e-?mail|message|mail) finds you|all is|everything is)(?: (?:doing|keeping|all|going))? (?:well|fine|good)\b"
    r"|\b(?:please )?(?:feel free to |just )?(?:call|contact|reach) (?:me|us) (?:at|on|under|any ?time)|\bany (?:questions?|problems?),? (?:please |just )?(?:call|contact|ask|write)(?: to)?(?: (?:me|us))?\b|(?:司機|貨運|我們|我)?(?:會|將)?(?:先|再)?(?:打電話|致電|電話聯絡|電話通知)(?:給)?(?:您|你|貴司)?(?=\s*(?:$|[，,。!~;]))|(?:上午|下午|早上|中午|傍晚)?\s?(?:[一二兩三四五六七八九十]{1,2}|\d{1,2})\s?點半?(?:左右|前後|之前|以前|前)?|\b(?:inquiry|enquiry|questions?|e-?mail|mail|message|request|reminder|letter|call) about\b|\bno worries\b|\bnot to worry\b|\b(?:do not|don't) worry\b"
    r"|\b(?:could|can|would) you (?:please |kindly )?(?:confirm|acknowledge) (?:the )?receipt|請問收到了?嗎?"
)
# "Dear Ms. Lin," and "王小姐早安": the name stands where a name belongs.
# Talk about the weather, holidays and health: whole phrases, so no news can hide in them.
SMALL_TALK = words(
    r"(?:最近|近來|近日)?(?:天氣|氣溫|早晚)[^，,。!\n\d]{0,6}(?:變化大?|轉涼|轉冷|變冷|炎熱|很熱|很冷|多變|溫差大)|天[冷熱涼](?:了)?|(?:也)?(?:請|記得|要)?(?:您|你|大家)?(?:多|好好)?(?:保重|保暖|注意(?:身體|保暖|健康)|照顧身體)(?:身體|健康)?|(?:記得)?多穿(?:點|些|件)?衣服?|多喝水"
    r"|(?:中秋節?|端午節?|聖誕節?|元宵節?|春節|新年|新春|佳節|母親節|父親節|教師節|生日|週末|假期|連假)(?:快樂|愉快)|恭喜發財|大家辛苦了?|加油(?=\s*(?:$|[，,。!~]))|祝(?:您|你|貴司|貴公司|大家)?(?:業績長紅|業務興隆|生意興隆|事事順心|一切順利|工作順利|身體健康|萬事如意|闔家平安)|(?<=[祝司])業績長紅"
    r"|好久不見|好久沒聯絡|(?:近來|最近|一切|週末|假期|年)(?:都)?(?:過得|還)?(?:可好|好嗎|還好嗎)\??|(?:昨天|今天|剛剛|上次|前幾天)?(?:的)?(?:電話|來電)?(?:中)?打擾(?:了|您了)?|(?:謝謝|感謝)(?:您|你|貴司|貴公司)?(?:昨天|上次|前幾天|今天)?的?(?:熱情)?(?:招待|款待|撥冗|撥空|來電|來訪|禮物|咖啡)|(?:有空|改天|下次)(?:再)?(?:來|一起|請您|請你)?(?:來)?(?:喝咖啡|喝茶|吃飯|坐坐|泡茶|聊聊)"
    r"|恭喜(?:您|你|貴司|貴公司)?(?:得獎|升官|升遷|高升|開幕|喬遷)|(?:剛|才剛?|一直)?(?:開完會|在開會)(?=[，,])|(?:抱歉|不好意思)(?:這麼)?(?:晚|遲)回(?:覆|信)?"
    r"|\bplease consider the environment before printing(?: this (?:e-?mail|message|mail))?\b|\bthis (?:e-?mail|message) (?:and (?:any|its) attachments? )?(?:is|are|may be|may contain) confidential[a-z ,]{0,60}\b(?:addressee|recipient)s?\b"
    r"|\blooking forward to (?:seeing|meeting|working with|hearing from) you(?: (?:soon|again|in [a-z]{3,15}|next (?:week|month|time)))?(?=\s*(?:$|[,.!]))"
    r"|\bhow are you(?: doing| today)?\b\??|\b(?:it was |it's |it is )?(?:very |so )?(?:nice|great|good|a pleasure) (?:to (?:meet|see|talk to|speak (?:to|with)|hear from)|meeting|seeing|talking to) you(?: (?:again|all|yesterday|today|last week|at the (?:fair|show|exhibition|meeting)))?\b"
    r"|\b(?:i |we )?hope (?:that )?(?:you|all is|everything is)(?: (?:had|have|are having|are|well|fine|going))?(?: (?:a |an )?(?:nice|good|great|pleasant|lovely|relaxing|well|fine) ?(?:weekend|week|day|time|holidays?|start(?: in(?:to)? the week)?|vacation|trip)?)?(?: with (?:you|your family)(?: and (?:you|your family|your team))?)?(?=\s*(?:$|[,.!\n]))"
    r"|\b(?:i |we )?wish(?:ing)? you (?:all )?(?:and your (?:family|team) )?(?:a |an )?(?:very )?(?:nice|good|great|pleasant|lovely|happy|merry|wonderful) (?:weekend|week|day|evening|holidays?|new year|christmas|time|month)\b|\benjoy (?:the|your) (?:holidays?|weekend|vacation|evening|summer|day)\b|\bhappy (?:holidays|new year|birthday|chinese new year|easter)\b|\bmerry christmas\b"
    r"|\b(?:thanks|thank you) for (?:the |your |our )?(?:quick |nice |kind |good |friendly )?(?:call|chat|talk|visit|hospitality|reminder|meeting)(?: (?:yesterday|today|last week))?\b|\b(?:please )?(?:give|send|pass) (?:my|our) (?:best |kind |warm )?regards to (?:mr\.?|ms\.?|mrs\.?|dr\.?|your)? ?[a-z]{2,15}\b|\bcongratulations(?: (?:on|for) (?:the|your) (?:award|promotion|anniversary|new office))?\b"
    r"|\bi (?:was|have been) (?:on a business trip|on holiday|on vacation|out of (?:the )?office|travell?ing)(?=\s*(?:$|[,.!]))|\bwe are (?:very )?busy but (?:fine|well|ok|happy)\b"
)
GREETING = re.compile(
    r"^\s*(?:[Dd]ear|[Hh]i|[Hh]ello|[Hh]ey|DEAR|哈囉|嗨|親愛的)?\s?[A-Z][a-z]+(?:\s[A-Z][a-z]+)?-(?:san|sama)(?=\s?(?:[,，:!。]|$))"
    r"|^\s*[Gg]ood (?:morning|afternoon|evening|day),? [A-Z][a-z]+(?:\s[A-Z][a-z]+)?(?=\s?(?:[,，:!。]|$))"
    r"|^\s*(?:哈囉|嗨|親愛的)\s?[A-Z]?[A-Za-z]+(?=\s?(?:[,，:!。]|$))"
    r"|^\s*(?:[Dd]ear|[Hh]i|[Hh]ello|[Hh]ey|HI|DEAR)\s(?:Mr\.?|Ms\.?|Mrs\.?|Dr\.?)?\s?[A-Z][a-z]+(?:\s[A-Z][a-z]+)?(?=\s?(?:[,，:!。]|$))"
    r"|^\s*(?:[Dd]ear|DEAR)\s[A-Za-z]+(?: [A-Za-z]+)?(?=\s?,?\s*$)"
    r"|^[\s\x01]*(?:[Dd]ear |[Hh]i |[Hh]ello )?[\u4e00-\u9fff]{1,3}\s?(?:先生|小姐|女士|經理|課長|副理|主任|總監|專員)好?"
    r"|\b(?:[Tt]alk|[Ss]peak|[Ss]ee you|[Hh]ear from you) (?:to you )?soon\b(?:,?\s?[A-Z][a-z]+(?=\s*[.!]?\s*$))?"
    r"|(?:^|(?<=[.,!]))\s?(?:[Cc]heers|[Rr]egards|[Tt]hanks),?\s[A-Z][a-z]+(?=\s*[.!]?\s*$)"
    r"|^\s*(?:[Dd]ear |[Hh]i |[Hh]ello )?[A-Z][a-z]+\s?(?=您好|你好|妳好|早安|午安|,?\s?good (?:morning|afternoon))"
)
QUESTION = words(
    r"\?|嗎|可否|能否|是否|可不可以|能不能|行不行|好不好|請問|\b(?:can|could|may|shall|would) (?:we|you|it|i|this|that|the|they)\b"
    r"|\bis (?:it|that|this) (?:ok|okay|possible|fine|acceptable|alright)|\b(?:if|whether) (?:that|this|it) is (?:ok|okay|fine|acceptable|possible)"
    r"|(?:confirm|advise|check|know) (?:if|whether)\b|\bdo you\b|\bare you\b|\bwould like to\b|\brequest(?:ing)? (?:to|a|an|for)\b|希望(?!您|貴|能?諒)|想請|懇請|拜託|建議|\bpropos"
)
HEDGE = words(
    r"\bweeks? of\b|再說(?!明)|再看|(?:那|當|該)(?:一)?[週周]|大概|大約|每(?:週|天|日|月)|\bweekly\b|\bdaily\b|\bper week\b|(?<![合簽])約(?![定好])|可能|應該|或許|也許|左右|前後|暫定|暫時|爭取|盡量|儘量|盡力|力拼|原則上|最快|最早|以後|之後|目標|估計|如果|假如|倘若|若(?!干)|除非|前提|為準|看情況|不一定|不確定|未定|待定|還沒定"
    r"|收到.{0,8}後|付款後|(?:OK|核可|核准|認可|承認|同意|簽回|簽樣|打樣|試樣|驗收|測試)(?:了|完成)?(?:之|以)?後|(?<!期)(?<!耐心等)待(?!遇)|\babout\b|\baround\b|\bapprox|\broughly\b|\bmaybe\b|\bmight\b|\bpossibl[ey]\b|\bprobabl[ey]\b|\bperhaps\b|\btentative|\bhope|\bshould\b|\btry(?:ing)?\b|\baim|\btarget|\bearliest\b"
    r"|\bafter\b|\bnot before\b|\bif\b|\bunless\b|\bsubject to\b|\bprovided\b|\bdepend|\bonce\b|\bonly when\b|\bbest effort"
)
PENDING = words(
    r"再談|再議|再商量|待.{0,6}確認|確認中|未確認|尚未|還沒|尚待|再回覆|再通知|再告知|再確認|確認後|另行|會再|洽詢中|查詢中|詢問中|追蹤中|\btb[ACD]\b|to be (?:advised|confirmed|determined)|\bpending\b|\bnot yet\b"
    r"|\bwill (?:get back|advise|update|check|confirm|let you|revert|inform)|\bchecking\b|\bstill (?:waiting|checking)"
)
NEGATION = words(
    r"無法|不能|不可(?!抗)|沒辦法|沒法|未能|不行|不會|來不及|趕不|到不了|交不出|不及|不是|並非|不OK|有困難|困難|(?<![沒無])有問題|出問題|(?:做|趕|排|生產)不(?:出|完|了|及)|異常|不同意|不接受|難以|做不到|達不到"
    r"|\bcannot\b|\bcan ?not\b|\bcan't\b|\bunable\b|\bwon't\b|\bnot\b|\bisn't\b|\baren't\b|\bdon't\b|\bimpossible\b|\bfail|\bdifficult|\bproblems? with\b|\bhave (?:a|some) (?:problem|issue)|\bnever\b|\bno longer\b"
)
# Beside a day: the words refuse it, leave it out or only wish for it.
CONDITION_BESIDE_DAY = words(
    r"若|如果|假如|倘|要是|只要|等[^，,。;\n]{0,14}後|\b(?:if|once|when|after|unless|until|provided|subject to|depend\w*|as soon as|as long as)\b"
)
NOT_THIS_DAY = words(
    r"不|沒|無|非|未|別|勿|休想|免談|拒|太[趕早快急緊近遠晚久]|過於|來得及|除了?|以外|之外|例外|難|恐|怕|想得美|隨便|哪|何|怎|是否|幾號|放假|休假|停工"
    r"|\b(?:no|nor|not|none|never|neither|without|except|excluding|other than|apart from|too|hardly|barely|refus\w*|reject\w*|declin\w*|den(?:y|ied)|unlikely|doubt\w*|instead|unfortunately not|out of the question|joking|miracle|dream\w*|afraid|unrealistic|challeng\w*|tight|closed|holiday|miss\w*|fail\w*|slip\w*)\b|n't\b"
)
# The supplier says that the ordered day does not work.
DIFFICULT = words(
    r"太趕|太緊|太急|趕不|來不及|沒辦法|無法|不行|做不|不可能|有困難|\b(?:cannot|can't|can not|unable|impossible|no chance|no way|not possible|not feasible|won't make)\b|\btoo (?:tight|early|soon|short|ambitious)\b"
)
NO_LATER = words(r"不會?晚於|不遲於|不會?超過|(?:no|not) later than|at the latest|最晚|最遲|最慢")
CHANGE = words(
    r"延|晚|遲|改|變更|變動|調整|提前|提早|取消|停產|缺料|短缺|不足|短少|缺|停工|故障|罷工|一半|半數|部分|例外|\bhalf\b|\bpartial|\bpartly|\bdelay|\bpostpon|\bcancel|\bshort|\breschedul|\bpush|\bchang|\blate\b|\bearl|\bstop|\bdiscontinu|\bon hold\b|\bbackorder|暫停|保留|異動|作廢|\bvoid\b|\bwithdraw"
)
NO_CHANGE = words(
    r"不變|不(?:會|再)變|(?:沒有?|無|未)(?:變(?:更|動|化)?|異動)|照舊|不改|不受影響|不影響|不(?:會|再)?(?:延|晚|遲)(?!於)(?:期|遲|誤|後|到|交貨|交)?|沒有?(?:延(?:期|遲|誤|後)?|任何(?:變(?:更|動|化)?|異動))|無任何(?:變(?:更|動|化)?|異動)|無延(?:期|遲|誤|後)?|\bunchanged\b|\bnot affected\b|\b(?:won't|will not|not) be (?:changed|delayed|affected|late)\b|\bno changes?\b|\bnot? (?:be )?(?:change|delay)[a-z]*|\bwithout (?:any )?(?:change|delay)s?|\bnot changed\b|\bnothing (?:has |is |was )?chang(?:ed|es)\b"
)
CONFIRM = words(
    r"(?:依|按|照|同|如|與|和|符合|遵照)照?(?:著)?(?:貴司|貴公司|您的?|(?:貴司|貴公司|您)?(?:要求|指定|需求|希望)的?|原|原本的?|原來的?|原訂的?|原定的?)?(?:訂單|採購單|合約|交期|計畫|計劃|排程|日期|時間|數量|單價|條件|PO\b)"
    r"|照單|(?:照|按|依)(?:著)?計[畫劃]走?|(?:在|於)?(?:訂單|要求|指定)的?(?:日期|交期)(?:之前|前|以前|內)|(?:數量|單價|價格|交期|日期)(?:都|均|也)?(?:正確|沒變)|如期|準時|按時|準期|維持(?:原|不變)|(?:維持在?|仍為|仍是|仍舊|還是)(?=\s*\x01)|無誤|沒有?問題|無問題|(?<![a-z不])ok(?:ay)?(?![a-z])|照(?=(?:訂單|原))|可以配合|可配合|(?<![請待再會未需後要])確認(?![後中是收一過])"
    r"|on time|on schedule|on track|\bmeet the (?:requested |required |agreed )?(?:dates?|schedule|delivery)\b|\bas (?:per )?(?:the |your |our )?(?:orders?|po|p\.o\.|scheduled?|planned|agreed|ordered|original|stated|requested)\b"
    r"|(?:remain|stay|keep|is|are)s? the same|same (?:(?:dates?|quantity|price|terms|delivery|schedule|conditions|and) ){0,4}as (?:the |your |in the |on the |our )?(?:order|po|purchase|original)|\bconfirmed\b|\bwe (?:can |hereby |herewith )?confirm\b(?! receipt)|\b(?:hereby|herewith) confirm\b(?! receipt)"
    r"|(?<!please )(?<!to )(?<!will )(?<!kindly )\bconfirm(?:ing)? (?:the|your|all|delivery|both|every)\b(?! receipt)|^\W*confirming\b(?! receipt)|\bno problem\b|\bin line with (?:the|your) (?:order|po)|\bas is\b|\bon the (?:dates?|days?) (?:that )?(?:you )?(?:requested|ordered|asked for|wanted|agreed)\b|\baccording to (?:the|your) (?:order|po|schedule)"
)
WEAK_CONFIRM = words(
    r"^(?:沒有?問題|無問題|\W*ok\W*|okay|確認|confirmed|no problem|可以配合|可配合)$"
)
ON_TIME = words(
    r"如期|準時|按時|準期|排程|計畫|計劃|on time|on schedule|as (?:scheduled|planned)|no(?:t)? (?:be )?delay|不(?:會|再)?(?:延|晚|遲)|沒有?延|無延"
)

# Words that explain themselves: greetings, thanks, names of order fields, reasons without effect.
# Every word of a message that is not in this list, not a value and not a confirmation is shown to
# a person and makes a confirmation beside it uncertain. So a missing word here is safe, and a word
# that can limit or change something ("only", "but", "first", "except") must not stand here.
HARMLESS = words(
    # Greetings, thanks, regret
    r"[這本][週周]的?|您好|你好|妳好|妳|順祝|週休|歹勢|(?:發票|送貨單|出貨單|檢驗報告)(?:會)?隨貨(?:附上|附|檢附)?|(?:已經?)?(?:和|跟|與)?(?:貨運|物流|司機|快遞)(?:行|公司|那邊)?(?:都|也)?(?:已經?)?(?:約好|安排好|排好|聯絡好|講好)(?:了)?|大家好|早安|午安|早上好|下午好|哈囉|親愛的|敬愛的|敬啟者|附註|備註|先生|小姐|女士|經理|課長|主任|副理|採購部?|部門|同仁|窗口"
    r"|好的|收到了?|了解|明白|知悉|謝謝|感謝|多謝|感恩|辛苦了?|請?安心|再次|提醒|訂購|下單|惠顧|愛用|敬悉|如題|當然|絕對|保證|必會|立即|馬上|隨即|持續|追蹤|盯緊|緊盯|掌握|進度|情況|狀況|如常|依約|承諾|約定好?的?|說好的|討論|通話|會議|承辦|貴單位|貴客戶|詢問|請教|要求的?|屆時|到時|收貨|點收|簽收|美好的一天|多多|麻煩(?:您|你|貴司|貴公司)?(?:了|查收|知悉|收貨|點收|簽收)|放心|請?知悉|請?參考|請?查照|查收|敬請|祝福|祝|順頌|商祺|順心|愉快|週末愉快|新年快樂|平安|生意興隆|合作愉快|期待|繼續|長期|支持|愛護|指教|關照|照顧|體諒|見諒|諒解|包涵|抱歉|歉意|致歉|耐心(?:等候|等待)?|協助|幫忙|合作|通知|告知|回覆|回信|回復|答覆|來信|來函|郵件|信件|訊息|電話|聯絡|聯繫|隨時"
    # Us, you, the order and its fields
    r"|關於|有關|針對|如主旨|主旨|以下|如下|上述|以上|貴司|貴公司|貴廠|貴我|我們|我司|敝司|敝公司|本公司|本司|我方|雙方|工廠|廠內|廠|這邊|那邊|目前|現在|今天|今年|本次|這次|此次|確定|確認過?|一定|[一二三四五六七八九]個(?=項)|必定|仍然|依然|仍|還是|維持|執行|安排|處理|配合|進行|完成|準備|順利|正常|一切|正在|排定|排好|無虞|送貨|在途中?|會?準時|均已?|皆已?|(?:原料|材料|零件)(?:都|均|皆)?已(?:經)?(?:到齊|到|備妥)|同意|剛剛?|才剛|跟|過去|過來|倉庫|收料區"
    r"|訂單|採購單|單號|項次|項目|料號|品號|品名|產品|貨品|貨物|貨|物料|材料|數目|內容|資料|這張|那張|這批|那批|這項|該項|該批|全部|全數|所有"
    r"|預計|預定|預估|分別|依序|各為|原訂|原定|原本|原先|原始|原來|原|訂|(?:一次|全部)到齊|(?:已經?)?(?:完工|生產完成|做好|包裝好)了?|過去|到貨|到廠|送達|送到|送抵|運抵|到達|抵達|進廠|交貨|出貨|交付|供貨|供應|交期|交到|交|送|出|到|日期|時間|時程|日|前|當天|上午|下午|早上|中午|傍晚|數量|單價|價格|報價|同一天|相同|一致|一樣|不變"
    r"|但是?|惟|不過|編號|號碼|明細|清單|列表|可以|可|能夠?|會|將|給|(?<![a-z])ok(?:ay)?(?![a-z])|應已|已經|已|均|皆|都|也|亦|且|而且|並且?|就|按|照|依|如|與|和|及|同|是|為|的|了|地|在|於|由|從|對|向|請|再|有|此|您|你|我|他|她|這|那|另外|另(?=[,， ])|所以|因此|喔|哦|啦|囉|呢|吧|唷|哈|嗯|呀|啊|台幣|人民幣|美金|該|批|張|單|件|款|兩|各|每(?=項|張|一項)|整|個|元|共"
    # Reasons that say why a date is as it is, and work that has no effect of its own
    r"|因為?|由於|原因是?|(?:原料|材料|模具|機台|設備|產能|人力|工廠|生產線|產線|船班|航班|物流|連假|假期|春節|颱風|天候)(?:問題|因素|關係|影響|維修|保養|吃緊|緊張)?(?=[,，。\s]|$|的?(?:關係|緣故|影響))|(?:模具|機台|設備)(?:維修|保養|修理)|已?排入生產|正在生產|生產中|製作中|(?:都|皆|均)?有?(?:備好|備妥|備齊)|生產|備貨|備料|排產"
    r"|(?:因為?|由於|受到?|原因(?:是|為)?\s?:?)\s?(?:(?:電鍍|塗裝|烤漆|沖壓|射出|組裝|包裝|印刷|切割|焊接|熱處理|表面處理)(?:線|廠|製程|排程|完成)?(?:延誤|延遲|塞車|滿載|忙碌)?|(?:颱風|停電|假期|連假)(?:停班|停工|停課)?(?:了)?(?:一|兩|二|三|半|\d)?天?|塞港|塞車|(?:銅|鋁|鋼|鐵|油|原料|原物料|塑料)價?(?:格)?(?:上漲|漲價|調漲|波動))(?:的?(?:關係|緣故|影響))?|(?:造成|帶來)(?:您|貴司|貴公司)?(?:的)?困擾|深感"
    r"|\b(?:because of|due to|caused by|reason(?: is)?\s?:?)\s(?:a |an |the |our )?(?:(?:machine|mold|mould|tool|tooling|equipment|line) (?:maintenance|breakdown|repairs?|failure|problems?|downtime)|(?:raw )?materials? shortages?|(?:port|traffic) congestion|vessel delays?|typhoon|power (?:cut|outage|failure)|public holidays?|bank holiday|capacity problems?)\b"
    r"|空間|排進|下[週周](?:的)?(?=出貨|生產)|計[畫劃]|走(?=\s*(?:[，,。!]|$))|(?:倉庫)?(?:有|備有)?現貨|庫存充足|說|盯|真的|很(?=抱歉|高興|順利)|非常|十分|盡快|儘快|趕工|正確|辛苦|早(?=\s*[，,!。])"
    r"|\b(?:p\.?s|dear|hello|hi|hey|good|morning|afternoon|evening|day|sirs?|madam|mr|ms|mrs|dr|team|all|everyone|both|each|every|the|a|an|and|of|for|on|in|at|to|by|from|with|per|as|is|are|be|been|was|were|will|shall|would|can|may|has|have|had|having|we|our|us|you|your|yours|it|its|this|that|these|those|they|them|i|i'm|we're|we'll|it's|my|me|please|kindly|hereby|herewith|regarding|regard|regards|about|re|concerning|reference|thanks?|yes|ok|okay|fine|great|perfect|well|noted|sure|now|current|currently|still|also|so|then|here|there|everything"
    r"|but|however|though|many|much|very|appreciate[ds]?|business|cooperation|support|patience|understanding|attention|interest|continued|kind|best|warm|sincerely|happy|glad|pleased|nice|weekend|week ahead|new year|look(?:ing)? forward|hearing|sorry|apologi[sz]e|apologies|inconvenience|caused|mail|e-?mail|message|letter|reply|response|respond|replying|inform|advise|let|know|note|contact|call|questions?|further|feel free|hesitate|any time|anytime|wish(?:es)?"
    r"|orders?|ordered|po|pos|purchase|items?|lines?|positions?|parts?|numbers?|no|goods|products?|materials?|delivery|deliveries|deliver|delivered|delivering|arrives?|reach(?:es)?|arriving|arrived|arrival|receive[ds]?|eta|due|dates?|schedule|scheduled|planned|quantity|quantities|qty|prices?|unit|pcs|pieces|plant|factory|warehouse|site|time|same|agreed|original|originally|confirms?|confirmed|confirming|confirmation|receipt|acknowledge[ds]?|able|meets?|requested|requirements?|reports?|on track|find|trouble|reminder|again|always|certainly|definitely|absolutely|of course|update|expect|in stock|arranged?|promised?|promptly|usual|madam|cheers|enquiry|inquiry|request|accept(?:ed)?|usd|twd|ntd|eur|which|above|mentioned|respectively|expected|estimated|open|remains?|stays?|keep|kept|unchanged|full|complete|whole|entire|total|production|running|normally|as usual|smoothly|ready|discussed|phone|talked|spoken|today|yesterday|nice day|great day|because|due to|reason|news|good news|finished|completed|informed|informing|safe|looks?|looking|quick|soon|talk|speak|dock|door|have|'ll|unfortunately|regretfully|careful|checking in|welcome|hello again|safely|gladly|unfortunately|regrettably)\b"
)

# A request with an object is a task for the buyer: "please confirm the quantity".
REQUEST = words(
    r"請(?:貴司|貴公司|您)?(?:再|另)?(?:確認|通知|告知|回覆|安排|處理|配合|協助)(?:我們|我司)?(?:交|出|數|單價|價|日|時|訂單|材|貨)"
    r"|\bplease (?:confirm|advise|inform|arrange|note|reply|contact|keep|accept|deliver|let us know)(?: us| me)?(?: of| with| to)? (?:the |your |our |a |new )?(?:quantity|qty|price|dates?|delivery|schedule|goods|material|time|warehouse)\b"
)

# Words that explain themselves beside a value: the value says what they mean for the order.
BESIDE_VALUE = words(
    r"只能?|僅能?|先|給|照樣|仍然|再|另|才能?|剩下?|餘|其餘|剩餘|尾數|共|合計|總共|總數|改為?|改到|改成|改交|分批|分|庫存不足|產能不足|原料不足|調整|變更|更新|延後|延至|延到|順延|延遲|延誤|延|提前|提早|晚|遲|要|需要?|須|預計|預定|預期|最新|新|目前|缺貨|缺料|短缺|最快|一次|全部|當中|其中|之中|中|至|自|成|前後|開始|不是|並非|無法|不能|沒辦法|來不及|趕不及|不及|空運|海運|陸運|貨運"
    r"|\b(?:only|just|first|then|rest|regret|days?|weeks?|(?:one|two|three|four|five|six|seven|eight|nine|ten) (?:working )?(?:days?|weeks?)|balance|remaining|remainder|new|now|instead|of|revised|changed?|moved?|postponed|delayed|delay|late|later|earlier|pushed|slips?|slipped|expected|expect|estimated|estimate|until|unable|cannot|can't|not|partial|another|stock|short|shortage|need|have to|must|able|ship|shipped|shipment|in two|two|three|batch|batches|lots?|air|sea|truck)\b"
)

# The subject of a mail names its topic; the text says what it is.
TOPIC = words(
    r"延期|延後|延遲|延誤|提前|分批|短交|不足|交期|數量|單價|價格|漲價|調漲|調整|規格書?|變更|變動|更新|更改|異動|改期|改善|計畫|進度|狀況|說明|最新|急件|重要"
    r"|\b(?:delay(?:ed)?|update[ds]?|change[ds]?|revised|new|notice|status|split|partial|early|urgent|important|specification|increase|adjustment|information)\b"
)

# Beside these words a sentence of its own can limit what was confirmed before.
RESTRICTS = words(
    r"但|惟|不過|然而|只|僅|需|須|必須|先(?!生)|才|除非|前提|否則|\bbut\b|\bhowever\b|\bonly\b|\bmust\b|\bexcept\b|\bunless\b|\bbefore we\b|\bprovided\b"
)

# Reasons in a clause of their own that hold a "not", and "the missing part will not follow".
REASON = words(
    r"(?:模具|機台|設備|產線|原料|材料|零件)[^，,。;\n\d]{0,4}(?:還沒|尚未|還未)(?:修好|修復|完成|到位?|到齊|進來|好)"
    r"|(?:缺|不足|少)的?(?:部分|數量)?(?:這次|本次|此次|目前)?(?:就)?(?:沒辦法|無法|不能|不會?)再?補(?:交|貨|上|齊)?"
)

PRICE_BESIDE = words(
    r"從?下(?:一)?(?:批|次|張|筆)(?:訂單|採購單|貨)?(?:開始|起)?|(?:之後|以後|往後|後續|未來)的?(?:訂單|採購單)|開始|生效|漲幅|漲價|降價|調價|調漲|調降|上漲|下降|上調|下調|漲|降|升|調到|調|新價|新|自?下一?批起|即日起|自|起|用|每|改|反映|成本|元|塊錢|圓"
    r"|\b(?:increase[ds]?|raise[ds]?|rises?|reduced?|reduce|lower(?:ed)?|higher|goes|go|adjust(?:ed|ment)?|up|down|by|to|from|we|per|discount|price|pricing|next|future|orders?|batch|starting|onwards?|effective|from now on|going forward)\b"
)
# "At the earliest" beside a day of arrival, and "600 first" without the other ones.
EARLIEST_ARRIVAL = words(
    r"(?:最快|最早)(?=[^，,。;\w]{0,20}(?:可以?|才能?|會|能)?(?:送到|到貨|到廠|送達|交到|運到))"
)
FIRST_PART = words(r"先(?!生)|第一批|首批|部分|\bfirst\b|\bpartial|\bpart of\b")
# Another delivery than the one spoken of; which order it belongs to is not said.
ANOTHER = words(
    r"(?:另外?|還|還有|尚|下)(?:還)?(?:有)?(?:的)?(?:一|兩|幾|\d{1,2})?\s?(?:批|車|櫃|票)|(?:別|其他|其它)的?(?:批|貨)"
    r"|\b(?:another|other|next|second) (?:lot|batch|shipment|delivery|consignment|part)\b"
)
WITHOUT_TAX = words(
    r"(?:未|不|內|外)?(?:含|加)?\s?(?:營業)?稅|\b(?:excluding|including|excl\.?|incl\.?|without|plus|before|net of) (?:tax|vat|gst)\b|\b(?:tax|vat|gst)\b"
)
TAX = words(r"稅|\btax\b|\bvat\b|\bgst\b")
LATER = words(
    r"順延|延後|延至|延到|延遲|延誤|推遲|往後|晚到|\bdelay\w*|\bpostpon\w*|\bpushed? (?:back|out)|\blater\b"
)
EARLIER = words(
    r"提前|提早|\bearlier\b|\bbr(?:ing|ought) forward|\bpull(?:ed)? in\b|\badvanced? to\b"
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
    r"到貨|到廠|到料|到齊|到達|送到|抵達|送達|送抵|運達|運抵|運到|入庫|進廠|進料|入廠|交到|到位|到府|到(?:貴|我們|你們|您)|(?:可|會|才|能|前|就|只|先|再)到|(?<![收延改提遲看接調挪移達感])到(?=\s*(?:$|[，,。.!;)喔哦了囉唷]|\d[\d,]*\s?(?:pcs|片|個|件|支|條|張|塊|根|枚|顆|kg|公斤|組|套|捲)))"
    r"|\barriv\w*|\beta\b|\breach(?:es)?\b|\byou (?:will )?receive\b|\b(?:at|to|in|into) your (?:plant|factory|site|warehouse|dock|door|premises|facility)|\bin[- ]house\b|\bon[- ]dock\b|\blands?\b"
)
DELIVERY = words(
    r"交期|交貨|交付|(?<![提成外])交(?![易通代換接])|送貨|(?<!寄)送(?![樣測])|供貨|改|延|提前|提早|挪|順延|→|->|=>|\bdeliver\w*|\bdue\b|\bpostpon\w*|\bpush\w*|\breschedul\w*|\bdelay\w*|\bmoved?\b|\bslip(?:s|ped)?\b|\bbr(?:ing|ought) forward|\badvance[sd]?\b|\bpull(?:ed)? in\b"
)
# A sample is not the ordered delivery, whatever is said about its way.
SAMPLE = words(r"打樣|送樣|樣品|樣本|試樣|首件|試產|試模|\bsamples?\b|\bprototypes?\b|\bmock-?up")
# "The same day as the one before": the reader does not carry a date from one line to another.
DITTO = words(
    r"(?<!訂單)(?:同日|同(?:一|個)天)|同上|同前|同步|\bsame (?:day|date|time)\b(?! as (?:in |on )?(?:the |your |our )?(?:order|po\b|purchase|original))|\bditto\b|\blikewise\b"
)
CANCEL = words(
    r"取消|作廢|不(?:再)?(?:做|生產|供應|供貨|出貨|接)了|(?:做|生產)不出來|停產|退單|終止|\bcancel|\bcannot supply|\bcan't supply|\bunable to supply|\bdiscontinued?\b|\bterminat"
)
# A price of later orders: this order may not be meant.
FROM_LATER = words(
    r"下(?:一)?(?:批|次|張|個訂單|筆)(?:訂單|採購單|貨)?(?:開始|起)?|(?:之後|以後|往後|後續|未來|日後|新)的?(?:訂單|採購單|批次|單(?!價))|(?:以後|往後|日後|今後)(?!延|移|推)|從此"
    r"|\b(?:next|future|new|later|following|subsequent|upcoming) (?:purchase )?(?:order|batch|lot|po|shipment|deliver(?:y|ie)|contract)s?\b|\bfrom now on\b|\bfrom then on\b|\bgoing forward\b|\bin (?:the )?future\b|\bnext time\b|\bhenceforth\b|\borders after\b"
)
# "9折", "5% discount": a rebate, whose number is no price.
DISCOUNT = words(
    r"(?:(?:\d{1,2}(?:\.\d)?|[一二三四五六七八九對]{1,3})\s?折)|折扣|優惠|\bdiscount\w*|\brebate|(?:%|percent)\s?off\b"
)
# A number with signs that the reader does not know: 13.6.5, 1,23,4, 13'65, 13k.
ODD_NUMBER = re.compile(
    r"(?<![\w.,'])\d+(?:[.,']\d+)+(?![\d])|(?<![\w.,'])\d+(?:\.\d+)?(?:k(?![a-z])|\s?[萬千百億½¼¾])",
    re.IGNORECASE,
)
DECIMAL_COMMA = re.compile(r"\d{1,9},\d{1,2}")
# Known words that still give a reason to doubt a day beside them.
REASON_TO_DOUBT = words(
    r"因|由於|問題|影響|吃緊|緊張|塞|\bbecause\b|\bdue to\b|\bcaused by\b|\breason\b|\bproblem|\btrouble|\bshortage|\bfailure"
)
PRICE_CLAUSE = words(
    r"[^，,。;\n]{0,40}(?:單價|價格|報價|售價|新價|漲價|降價|\bprice)[^，,。;\n]{0,60}"
)
FROM_DAY = words(
    r"\x01\s*(?:日)?(?:起|開始|後)?生效|\x01\s*起|\b(?:effective|starting|valid)\s(?:from |on |as of )?\x01"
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
# A price for a certain quantity, not the quantity that is delivered.
SCALE = words(
    r"(?:滿|達|超過|至少|每次)\s?"
    + NUM
    + r"|"
    + NUM
    + r"\s?"
    + UNIT
    + r"\s?(?:以上|以下|以內|起)|\b(?:for|over|above|from|at least|under|below) (?:orders of )?"
    + NUM
    + r"\s?"
    + UNIT
    + r"|"
    + NUM
    + r"\s?"
    + UNIT
    + r" (?:or more|and above|and more|minimum)\b"
)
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
ONLY_OLD = words(
    r"(?:原(?!料|因|物)|不是|並非|\boriginal(?:ly)?|\binstead of|\bnot)[^\d，,;]{0,6}$"
)
MISSING_QUANTITY = words(
    r"(?:短少|不足|少|缺|欠|差|取消|減少|減|多|加|\bshort|\bless|\bmissing|\bcancel\w*|\breduce\w* by|\black\w*|\bfewer|\bminus)[^\d，,;]{0,8}$"
)
MISSING_QUANTITY_WORDS = words(r"短交|短少|不足|少交|一半|半數|部分|\bshort\b|\bhalf\b|\bpartial")
NOT_QUANTITY = words(
    r"一次到齊|\d{1,2}:\d{2}(?!\d)|[上下]午\s?\d{1,2}\s?[點時]|分?(?:[一二兩三四五六]|\d{1,2})\s?(?:批|次|車|趟|梯次)|第\s?(?:[一二三四五六]|\d{1,2})\s?(?:批|次|車)|\brev(?:ision)?\.?\s?\w{1,3}\b|版本?\s?[\w.]{1,5}|每(?:箱|批|月|週|天|包|棧板)\s?"
    + NUM
    + r"|"
    + NUM
    + r"\s?(?:mm|cm|um)\b|\b(?:in )?(?:\d|two|three) (?:batches|lots|shipments|deliveries|parts|lorries|trucks)\b|(?:batch|lot|batches)\s?(?:no\.?|#)?\s?\d{1,3}\b"
)
REST = words(r"其餘|剩餘|剩下|餘量|餘數|尾數|\bbalance\b|\bremaind\w*|\bremaining\b|\bthe rest\b")
DURATION = words(
    r"(?:\d{1,3}|[一二兩三四五六七八九十半幾]{1,2}|數|\bone|\btwo|\bthree|\bfour|\ba few|\bsome|\ba|\bseveral)\s?(?:[-~]\s?\d{1,3}\s?)?(?:個)?\s?(?:工作天|工作日|天|日內|日後|日|週|星期|禮拜|個?月|(?:working |business |calendar )?days?|weeks?|wks?|months?)(?![a-z])"
)

PRICE_WORD = words(r"單價|價格|價錢|報價|售價|新價|漲價|降價|調價|調漲|調降|\bpric\w*|@")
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
PRICE_MOVES = words(r"改|調|→|->|=>|變|漲|降|原|\bto\b|\bfrom\b|\binstead\b|\bwas\b|\bnow\b")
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
    ("SURCHARGE", words(r"附加費|運費|模具費|開模費|急[單件]費|加急費|趕工費|加班費|包裝費|處理費|手續費|加收|另計|(?:收|負擔|支付)[^，,。;\n]{0,6}費|\bsurcharge|\bfreight (?:cost|charge|fee|rate|sur)|\btooling|\bextra (?:cost|charge)|\bfees?\b|\bcharges?\b|\bexpedit")),
    ("CONDITION", words(r"前提|條件|除非|否則|必須先|須先|需先|為準|才能(?:交|出|生產)|(?:若|如果|假如|要是)[^。;\n]{1,30}[就則]|\bif\b[^.;\n]{1,60}\b(?:we|will|then|must)\b|\bunless\b|\bprovided\b|\bsubject to\b|\bon condition|\bonly if\b|\bas long as\b|\botherwise\b|\bvalid (?:until|till|for)\b|有效期")),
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
    r"附件|(?<!隨貨)附上|附檔|檢附|隨附|如附|附圖|附表|\battach(?:ed|ment|ments|ing)?\b|\benclosed\b|\bsee (?:the )?(?:file|pdf|excel)"
)
FILE_NAME = words(r"[\w()\-]{1,80}\.(?:pdf|xlsx?|docx?|csv|jpe?g|png|zip|dwg)\b")
