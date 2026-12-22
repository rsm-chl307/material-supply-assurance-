"""Words the extractor understands in the statement of a value (see ``explained``).

A word belongs here only if it cannot change which number counts. Words such as "typical",
"requested", "former", "average", "rear" or "optional" are left out on purpose: a statement that
uses them goes to a person, unless a rule for that word exists. Add a word only with a document
that shows its use.
"""

from __future__ import annotations

import re

_GRAMMAR = """
a an the of for in on at as by with and or to from we our us you your this that these it its is
are be been was were will shall must has have does do every each all any whole entire than between
same per against when while where no nr ref
"""
_LIMITS = """
min max minimum maximum least most less more lower upper limit limits tol tolerance tolerances nom
nominal exact bound exceed exceeds fall falls below above
"""
_PROMISE = """
figures
brief
offers content row
guarantee guarantees guaranteed warrant warrants warranted promise promises promised commit
commits committed commitment assure assures assured ensure ensures ensured confirm confirms
confirmed specify specifies specified specification specifications spec requirement requirements
required acceptance accepted permitted criterion criteria contract agreed binding delivery
shipment release customer towards held kept keep meet meets conform conforms supplier manufacturer
seller
"""
_THINGS = """
delivered material materials goods product products item items article type series model grade
class sheet sheets pane panes piece pieces roll rolls module modules cell cells wafer glass film
frame box property properties parameter characteristic characteristics feature value values figure
data element unit units rating condition conditions state method methods test tested measured
standard standards clause point note table drawing document edition issue validity force current
valid since new status mechanical optical electrical chemical thermal physical dimensional visual
material dimensions station check metrology room bench laboratory lab evaluation sampling
frequency
"""
_CONDITIONS = """
nm h hours rh stc uv xrf band temperature ambient storage stored sealed mated vertical straight
edge abrasion x m b c μ
"""
_RESULT = """
within released characteristics their
expected
found result results actual obtained gave lot lots batch sample samples specimen specimens
inspection judgement judgment assessment decision pass passed ok fail failed rejected accepted
reported order ordered target
"""

KNOWN = frozenset((_GRAMMAR + _LIMITS + _PROMISE + _THINGS + _CONDITIONS).split())
KNOWN_RESULT = KNOWN | frozenset(_RESULT.split())
KNOWN_CJK = tuple(
    sorted(
        [
            "不小于",
            "不低于",
            "不大于",
            "不高于",
            "不超过",
            "要求",
            "标准",
            "规格",
            "指标",
            "保证值",
            "保证",
            "承诺",
            "技术",
            "性能",
            "参数",
            "项目",
            "数值",
            "单位",
            "方法",
            "条件",
            "最小值",
            "最大值",
            "最小",
            "最大",
            "公差",
            "每个",
            "每片",
            "产品",
            "材料",
            "玻璃",
            "注",
            "密封保存",
            "相对湿度",
            "实测值",
            "实测",
            "检测结果",
            "检测",
            "结果",
            "合格",
            "判定",
            "批号",
        ],
        key=len,
        reverse=True,
    )
)

# Limits a supplier sets for itself; only what is promised to the customer counts.
NOT_BINDING = re.compile(
    r"\binternally\b|\bin-?\s?house\b"
    r"|\b(?:internal|in-?\s?house|own)\s+(?:\w+\s+)?(?:control|limits?|values?|targets?|spec\w*|use"
    r"|guidelines?|tolerances?|release)\b"
    r"|\b(?:process|warning|alarm|action|control|design)\s+(?:\w+\s+)?(?:limits?|values?|targets?"
    r"|levels?|goals?)\b"
    r"|\b(?:non|not)[- ]binding\b|\bfor (?:information|reference) only\b"
    r"|\b(?:previous|former|superseded)\s+(?:limits?|values?|spec\w*)\b|内控|厂内|仅供参考",
    re.I,
)
