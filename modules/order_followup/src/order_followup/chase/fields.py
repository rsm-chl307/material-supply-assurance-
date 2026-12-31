"""The fields of the three exports and the column names ERP systems in Taiwan use for them."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

Kind = Literal["needs", "orders", "stock"]
KINDS: tuple[Kind, ...] = ("needs", "orders", "stock")
WarehouseUse = Literal["USABLE", "INSPECTION", "IGNORE"]
FieldType = Literal["id", "text", "unit", "date", "quantity", "whole", "price", "currency"]


@dataclass(frozen=True)
class Field:
    name: str
    type: FieldType
    required: bool
    columns: tuple[str, ...]  # known names, the most certain one first


MATERIAL = Field(
    "material_id",
    "id",
    True,
    (
        "料號",
        "料件編號",
        "材料品號",
        "元件料號",
        "元件品號",
        "子件料號",
        "子件品號",
        "物料編號",
        "物料編碼",
        "物料號",
        "子項物料編碼",
        "存貨編碼",
        "物料號碼",
        "物料代碼",
        "物料",
        "材料編號",
        "材料代號",
        "品號",
        "料件",
        "料品編號",
        "material no",
        "material number",
        "material id",
        "material",
        "component",
        "component no",
        "part no",
        "part number",
        "item no",
        "item number",
        "item code",
    ),
)
NAME = Field(
    "material_name",
    "text",
    False,
    (
        "品名",
        "料件名稱",
        "材料名稱",
        "材料品名",
        "元件品名",
        "物料名稱",
        "物料描述",
        "存貨名稱",
        "物料說明",
        "品名規格",
        "material name",
        "material description",
        "part name",
        "item name",
        "description",
    ),
)
UNIT = Field(
    "unit",
    "unit",
    True,
    (
        "單位",
        "庫存單位",
        "發料單位",
        "領料單位",
        "採購單位",
        "基本單位",
        "計量單位",
        "unit",
        "uom",
        "base unit",
        "unit of measure",
    ),
)

FIELDS: dict[Kind, tuple[Field, ...]] = {
    "needs": (
        Field(
            "work_order_id",
            "id",
            True,
            (
                "工單號",
                "工單單號",
                "工單號碼",
                "工單編號",
                "工單",
                "製令單號",
                "製令編號",
                "製令",
                "生產訂單",
                "生產訂單號",
                "生產訂單編號",
                "生產工單",
                "生產工單號",
                "生產單號",
                "製造命令",
                "work order",
                "work order no",
                "wo no",
                "wo",
                "production order",
                "order",
            ),
        ),
        Field(
            "product",
            "text",
            False,
            (
                "成品",
                "成品料號",
                "主件料號",
                "主件品號",
                "產品",
                "產品品號",
                "產品料號",
                "母件料號",
                "生產料號",
                "product",
                "product no",
                "parent",
            ),
        ),
        MATERIAL,
        NAME,
        Field(
            "need_date",
            "date",
            True,
            (
                "需求日",
                "需求日期",
                "需用日",
                "需用日期",
                "應發料日",
                "預計領料日",
                "預計領用日",
                "預計發料日",
                "領料日期",
                "預計開工日",
                "預計開工",
                "開工日",
                "開工日期",
                "上線日",
                "上線日期",
                "need date",
                "required date",
                "requirement date",
                "start date",
            ),
        ),
        Field(
            "required_qty",
            "quantity",
            True,
            (
                "應發量",
                "應發數量",
                "應領量",
                "應領數量",
                "應領用量",
                "需領用量",
                "需領料量",
                "需求量",
                "需求數量",
                "需用量",
                "需用數量",
                "標準用量",
                "required qty",
                "required quantity",
                "requirement quantity",
                "need qty",
            ),
        ),
        Field(
            "issued_qty",
            "quantity",
            False,
            (
                "已發量",
                "已發數量",
                "已發料量",
                "已領量",
                "已領數量",
                "已領用量",
                "已領料量",
                "實發數量",
                "實領數量",
                "issued qty",
                "issued quantity",
                "issued",
                "withdrawn quantity",
                "quantity withdrawn",
            ),
        ),
        UNIT,
        Field(
            "line",
            "text",
            False,
            ("產線", "生產線", "線別", "生產線別", "工作中心", "line", "work center"),
        ),
    ),
    "orders": (
        Field(
            "po_id",
            "id",
            True,
            (
                "採購單號",
                "採購單",
                "採購單號碼",
                "採購單編號",
                "採購訂單",
                "採購訂單號",
                "採購訂單編號",
                "訂單號",
                "採購憑證",
                "訂單號碼",
                "訂單編號",
                "po no",
                "po number",
                "po",
                "purchase order",
                "purchasing document",
            ),
        ),
        Field(
            "line_no",
            "whole",
            True,
            (
                "項次",
                "採購項次",
                "單身序號",
                "採購序號",
                "項目",
                "行號",
                "序號",
                "line no",
                "po line",
                "line",
                "item",
            ),
        ),
        Field(
            "schedule_no",
            "whole",
            False,
            (
                "交期序",
                "交期序號",
                "交貨序號",
                "分批序號",
                "批次序號",
                "分批項次",
                "交期項次",
                "排程行",
                "schedule no",
                "schedule",
                "schedule line",
            ),
        ),
        MATERIAL,
        NAME,
        Field(
            "supplier_id",
            "id",
            True,
            (
                "廠商代號",
                "廠商編號",
                "廠商代碼",
                "供應商代號",
                "供應商編號",
                "供應商編碼",
                "供應商代碼",
                "供應廠商",
                "廠商",
                "供應商",
                "supplier id",
                "supplier no",
                "supplier code",
                "vendor no",
                "vendor code",
                "vendor",
                "supplier",
            ),
        ),
        Field(
            "supplier_name",
            "text",
            False,
            (
                "廠商名稱",
                "廠商簡稱",
                "供應商名稱",
                "供應商簡稱",
                "廠商全名",
                "supplier name",
                "vendor name",
            ),
        ),
        Field(
            "ordered_qty",
            "quantity",
            True,
            (
                "訂購量",
                "訂購數量",
                "採購量",
                "採購數量",
                "訂單數量",
                "訂單量",
                "數量",
                "ordered qty",
                "ordered quantity",
                "order qty",
                "order quantity",
                "scheduled quantity",
                "po qty",
                "qty",
                "quantity",
            ),
        ),
        Field(
            "received_qty",
            "quantity",
            False,
            (
                "已交量",
                "已交數量",
                "已交貨量",
                "已收量",
                "已收數量",
                "已收貨數量",
                "累計入庫數量",
                "已進貨量",
                "已進數量",
                "已入庫量",
                "已入庫數量",
                "已到貨量",
                "received qty",
                "received quantity",
                "delivered quantity",
                "received",
            ),
        ),
        UNIT,
        Field(
            "due_date",
            "date",
            True,
            (
                "預交日",
                "預交日期",
                "預計交貨日期",
                "預計交貨日",
                "預計到貨日",
                "預計到貨日期",
                "預計到廠日",
                "約定交期",
                "承諾交期",
                "確認交期",
                "回覆交期",
                "交貨日期",
                "交貨日",
                "到貨日",
                "到貨日期",
                "交期",
                "交期日期",
                "due date",
                "delivery date",
                "promised date",
                "confirmed date",
                "eta",
            ),
        ),
        Field(
            "unit_price",
            "price",
            False,
            ("單價", "採購單價", "未稅單價", "原幣單價", "unit price", "net price", "price"),
        ),
        Field(
            "price_per",
            "price",
            False,
            ("價格單位數量", "計價數量", "每單位", "price per", "per", "price unit"),
        ),
        Field("currency", "currency", False, ("幣別", "幣種", "交易幣別", "currency", "curr")),
        Field(
            "buyer",
            "text",
            False,
            ("採購員", "採購人員", "採購", "採購承辦", "承辦人", "採購群組", "buyer", "purchaser"),
        ),
    ),
    "stock": (
        MATERIAL,
        NAME,
        Field(
            "warehouse",
            "text",
            False,
            (
                "倉別",
                "倉庫",
                "庫別",
                "倉別名稱",
                "庫別名稱",
                "倉庫名稱",
                "倉庫別",
                "倉庫代號",
                "倉庫編碼",
                "庫別代號",
                "倉別代號",
                "儲存地點",
                "warehouse",
                "warehouse name",
                "storage location",
            ),
        ),
        Field("lot", "text", False, ("批號", "批次", "lot", "lot no", "batch", "batch no")),
        Field("location", "text", False, ("儲位", "庫位", "倉位", "儲位代號", "bin", "location")),
        Field(
            "on_hand_qty",
            "quantity",
            True,
            (
                "庫存數量",
                "庫存量",
                "結存數量",
                "現有庫存",
                "現有庫存量",
                "現存量",
                "現有量",
                "庫存",
                "在庫量",
                "在庫數量",
                "帳上數量",
                "可用庫存",
                "可用量",
                "數量",
                "on hand",
                "on hand qty",
                "stock qty",
                "stock",
                "unrestricted",
                "qty",
                "quantity",
            ),
        ),
        Field(
            "in_inspection_qty",
            "quantity",
            False,
            (
                "待驗量",
                "待驗數量",
                "檢驗中",
                "檢驗量",
                "品檢中數量",
                "in inspection",
                "quality inspection",
                "in quality insp",
            ),
        ),
        UNIT,
    ),
}


# Simplified Chinese names are read as the traditional ones above.
_TO_TRADITIONAL = str.maketrans(
    "号单库数仓采购厂应发领订价别员预计货编码称产制线项币种废检验进滞离维冻结现场总际约"
    "确认复覆达开时间划储标准规说给实与积个环诺简边帐账",
    "號單庫數倉採購廠應發領訂價別員預計貨編碼稱產製線項幣種廢檢驗進滯離維凍結現場總際約"
    "確認複複達開時間劃儲標準規說給實與積個環諾簡邊帳帳",
)


def traditional(text: str) -> str:
    return text.translate(_TO_TRADITIONAL)


def normal(header: str) -> str:
    """Case, width, spaces, punctuation and a remark in brackets make no other column."""
    text = traditional(unicodedata.normalize("NFKC", header).casefold())
    without_remark = re.sub(r"\(.*?\)|\[.*?\]", "", text)
    if without_remark.strip():
        text = without_remark
    return re.sub(r"[\W_]+", "", text)


# A normal header -> fields that may use it, with the place of the name in the field's list.
KNOWN_HEADERS: dict[Kind, dict[str, list[tuple[str, int]]]] = {}
for _kind, _fields in FIELDS.items():
    KNOWN_HEADERS[_kind] = {}
    for _field in _fields:
        for _place, _column in enumerate(_field.columns):
            KNOWN_HEADERS[_kind].setdefault(normal(_column), []).append((_field.name, _place))


# Words in warehouse names. What is unusable is looked for first: 不良品倉 also contains 良品.
_WAREHOUSE_WORDS: tuple[tuple[WarehouseUse, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "IGNORE",
        (
            "不良",
            "非良",
            "不合格",
            "報廢",
            "廢",
            "呆滯",
            "退",
            "隔離",
            "維修",
            "停用",
            "封存",
            "凍結",
        ),
        (
            "scrap",
            "reject",
            "rejected",
            "ng",
            "defect",
            "defective",
            "return",
            "returns",
            "blocked",
        ),
    ),
    (
        "INSPECTION",
        ("待驗", "待檢", "檢驗", "品檢", "驗收", "進檢"),
        ("inspection", "iqc", "qc", "qa", "quality"),
    ),
    (
        "USABLE",
        ("原料", "原物料", "材料", "物料", "零件", "主倉", "總倉", "良品", "線邊", "現場倉"),
        ("raw", "main", "usable", "good", "lineside"),
    ),
)


def propose_warehouse(name: str) -> WarehouseUse | None:
    """None: the name says nothing, the user decides."""
    text = traditional(unicodedata.normalize("NFKC", name).casefold())
    english = re.findall(r"[a-z]+", text)
    for use, chinese_words, english_words in _WAREHOUSE_WORDS:
        for word in chinese_words:
            if word in text:
                return use
        for word in english_words:
            if word in english:
                return use
    return None
