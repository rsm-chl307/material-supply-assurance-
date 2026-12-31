"""The list for the morning meeting as XLSX or CSV, in Chinese because people read it."""

from __future__ import annotations

import csv
import io
from datetime import timedelta
from decimal import Decimal

from openpyxl import Workbook

from followup_contracts import ChaseList, ChaseState, NextParty
from order_followup.chase.calculate import add_workdays

HEADER = (
    "分類",
    "料號",
    "品名",
    "停線日",
    "缺料工單",
    "缺料數量",
    "單位",
    "下次交貨",
    "採購單",
    "供應商",
    "採購員",
    "停線後幾天到料",
    "延後次數",
    "提前次數",
    "待驗數量",
    "下一步找誰",
    "與前一次比較",
)
PARTY = {
    NextParty.BUYER: "採購",
    NextParty.QUALITY: "品保",
    NextParty.PURCHASE_REQUEST: "請購",
    NextParty.NOBODY: "",
}
STATE = {
    ChaseState.FIRST: "首次匯入",
    ChaseState.NEW: "新增",
    ChaseState.DATE_MOVED: "交期變動",
    ChaseState.WORSE: "變差",
    ChaseState.BETTER: "好轉",
    ChaseState.UNCHANGED: "無變化",
    ChaseState.SOLVED: "已解除",
}
NOT_CHANGED = (ChaseState.FIRST, ChaseState.UNCHANGED)

Cell = str | int | Decimal | None


def meeting_rows(chase: ChaseList) -> list[list[Cell]]:
    """Title, header, what cannot be calculated, then the three parts of the meeting."""
    title = f"追料清單 {chase.as_of}(資料來源:{chase.data_origin.value})"
    rows: list[list[Cell]] = [[title], list(HEADER)]
    for u in chase.undetermined:
        reasons = ", ".join(sorted({p.code for p in u.problems}))
        first_need = f"最早需求 {u.first_need_date}" if u.first_need_date else ""
        row: list[Cell] = ["無法計算", u.material_id, u.material_name, first_need]
        rows.append([*row, *[None] * (len(HEADER) - 5), reasons])

    tomorrow = add_workdays(chase.as_of, 1, chase.settings)
    sunday = chase.as_of + timedelta(days=6 - chase.as_of.weekday())
    parts: dict[str, list[list[Cell]]] = {"今天與明天": [], "本週": [], "前一次後有變化": []}
    for item in chase.items:
        if item.stop_date is not None and item.stop_date <= tomorrow:
            part = "今天與明天"
        elif item.stop_date is not None and item.stop_date <= sunday:
            part = "本週"
        elif item.state not in NOT_CHANGED:
            part = "前一次後有變化"
        else:
            continue
        delivery = item.next_delivery
        coming = str(delivery.promised_date) if delivery else "無採購單"
        if delivery and delivery.usable_from is None:
            coming += f"(逾期 {delivery.overdue_days} 天)"
        if delivery and delivery.not_yet_in_erp:
            coming += "(ERP 尚未更新)"
        ends = item.days_late
        parts[part].append(
            [
                part,
                item.material_id,
                item.material_name,
                str(item.stop_date) if item.stop_date else "",
                ", ".join(item.work_orders),
                item.missing_qty,
                item.unit,
                coming,
                f"{delivery.po_id}-{delivery.line_no}" if delivery else "",
                item.supplier_name,
                item.buyer,
                ends if ends is not None or item.stop_date is None else "無可靠交期",
                item.times_later,
                item.times_earlier,
                item.in_inspection_qty,
                PARTY[item.next_party],
                STATE[item.state],
            ]
        )
    for part_rows in parts.values():
        rows += part_rows

    # Text from a file must not start a formula in Excel.
    for cells in rows:
        for index, cell in enumerate(cells):
            if isinstance(cell, str) and cell.startswith(("=", "+", "-", "@", "\t", "\r")):
                cells[index] = "'" + cell
    return rows


def to_csv(chase: ChaseList) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    for row in meeting_rows(chase):
        writer.writerow([format(c, "f") if isinstance(c, Decimal) else c for c in row])
    return out.getvalue().encode("utf-8-sig")  # Excel needs the mark to read Chinese


def to_xlsx(chase: ChaseList) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "追料清單"
    for row in meeting_rows(chase):
        sheet.append(row)
    sheet.freeze_panes = "A3"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
