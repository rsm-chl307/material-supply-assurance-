"""The list for the morning meeting as XLSX or CSV, in Chinese because people read it."""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from openpyxl import Workbook

from followup_contracts import ActionCode, ChaseList, ChaseState, NextParty, SolvedReason

HEADER = (
    "分類",
    "料號",
    "品名",
    "預計缺料停線日",
    "影響工單",
    "停線日缺量",
    "累計缺量",
    "單位",
    "補足日",
    "補足採購單",
    "缺料天數",
    "下一批交期",
    "下一批採購單",
    "無交期數量",
    "供應商",
    "採購員",
    "延後次數",
    "提前次數",
    "待檢驗數量",
    "負責",
    "推薦處置",
    "建議加購",
    "與前次比較",
    "前次停線日",
    "前次缺量",
    "備註",
)
PARTY = {
    NextParty.BUYER: "採購",
    NextParty.QUALITY: "品保",
    NextParty.PURCHASE_REQUEST: "請購",
    NextParty.NOBODY: "",
}
ACTION = {
    ActionCode.RELEASE_INSPECTION: "優先檢驗並放行待驗物料",
    ActionCode.GET_OVERDUE: "催交逾期批次並取得確定到貨日",
    ActionCode.PULL_FORWARD: "請供應商提前交貨",
    ActionCode.ORDER_REQUESTED: "將請購單轉為採購單",
    ActionCode.BUY: "向可及時交貨的供應商加購",
    ActionCode.BUY_AND_RESCHEDULE: "加購並調整工單順序",
}
STATE = {
    ChaseState.FIRST: "首次匯入",
    ChaseState.NEW: "新增",
    ChaseState.DATE_MOVED: "交期異動",
    ChaseState.WORSE: "惡化",
    ChaseState.BETTER: "改善",
    ChaseState.UNCHANGED: "無變化",
    ChaseState.SOLVED: "已解除",
}
SOLVED = {
    SolvedReason.RECEIVED: "已到貨",
    SolvedReason.ORDER_CHANGED: "採購單交期或數量異動",
    SolvedReason.NEED_CHANGED: "工單需求異動",
    SolvedReason.STOCK_CORRECTED: "庫存數量更正",
    SolvedReason.FILE_INCOMPLETE: "檔案可能不完整,尚不能確定已解除",
    SolvedReason.UNKNOWN: "原因不明,請確認",
}
FILE = {"needs": "工單用料檔", "orders": "採購單檔", "stock": "庫存檔", "item": "料號主檔"}
# Why a material cannot be calculated.
PROBLEM = {
    "BAD_DATE": "日期不正確",
    "BAD_NUMBER": "數字不正確",
    "BAD_VALUE": "內容無效",
    "MISSING_VALUE": "缺少內容",
    "CONFLICTING_ROWS": "同一筆資料重複且內容不同",
    "DIFFERENT_UNITS": "三個檔案的單位不同",
    "NO_STOCK_ROW": "庫存檔無此物料",
}

Cell = str | int | Decimal | None


def meeting_rows(chase: ChaseList) -> list[list[Cell]]:
    """Title, warnings, header, what cannot be calculated, then the list in its order. At the end
    what a person typed for a material that is not on the list: it may be the reason for that."""
    title = f"缺料清單 {chase.as_of}(資料來源:{chase.data_origin.value})"
    rows: list[list[Cell]] = [[title]]
    for p in chase.problems:
        if p.code == "FILE_INCOMPLETE":
            name = FILE[p.file]
            rows.append([f"注意:{name}可能不完整(列數 {p.detail}),清單減少的物料不一定已解除"])
    rows.append(list(HEADER))
    for u in chase.undetermined:
        reasons: list[str] = []
        for p in u.problems:
            place = FILE[p.file] if p.row is None else f"{FILE[p.file]}第 {p.row} 列"
            reasons.append(f"{PROBLEM.get(p.code, '資料有問題')}({place})")
        first_need = f"最早需求 {u.first_need_date}" if u.first_need_date else ""
        row: list[Cell] = ["無法計算", u.material_id, u.material_name, first_need]
        rows.append([*row, *[None] * (len(HEADER) - 5), "; ".join(reasons)])

    # What a person typed, for the last column.
    notes: dict[str, list[str]] = {}
    typed_names: dict[str, str | None] = {}
    for c in chase.count_conflicts:
        text = f"實盤 {c.counted_qty:f}、ERP {c.erp_qty:f},尚未決定,暫以較小者計算"
        notes.setdefault(c.material_id, []).append(text)
        typed_names[c.material_id] = c.material_name
    for e in chase.entered_dates:
        dates: list[str] = []
        for typed in e.parts:
            quantity = f" 到貨 {typed.quantity:f}" if typed.quantity is not None else ""
            dates.append(f"{typed.promised_date}{quantity}")
        text = f"電話確認的交期,ERP 尚未更新:{e.po_id}-{e.line_no} {'、'.join(dates)}"
        if e.parts[0].entered_by:
            text += f"({e.parts[0].entered_by})"
        notes.setdefault(e.material_id, []).append(text)
        typed_names[e.material_id] = e.material_name

    in_conflict = {c.material_id for c in chase.count_conflicts}
    for item in chase.items:
        stop, before = item.stop_date, item.previous_stop_date
        if stop is None:
            part = "已解除"
        elif stop <= chase.near_end:
            part = f"{chase.near_end} 前"
        else:
            part = f"{chase.horizon_end} 前"

        delivery = item.next_delivery
        coming = str(delivery.promised_date) if delivery else "無交期"
        if delivery is None and item.undated_qty == 0:
            coming = "無採購單"
        if delivery and delivery.usable_from is None:
            coming += f"(逾期 {delivery.overdue_days} 天)"
        if delivery and delivery.not_yet_in_erp:
            coming += "(ERP 尚未更新)"
        ended_by = item.ended_by
        ends: str | int | None = item.days_late
        if ends is None and stop is not None:
            ends = "無可靠交期"

        # Worse has several meanings; a stop that only lasts is not called earlier.
        change = STATE[item.state]
        if item.state is ChaseState.WORSE and stop is not None and before is not None:
            if stop < before:
                change = "停線日提前"
            elif item.missing_qty > (item.previous_missing_qty or 0):
                change = "缺量增加"
            elif item.overdue:
                change = "交貨逾期"
        if item.solved_reason is not None:
            change += f"({SOLVED[item.solved_reason]})"

        action, buy = "", ""
        advice = item.recommendation
        if advice is not None:
            action = ACTION[advice.action]
            if advice.order is not None:
                action += f"({advice.order.po_id}-{advice.order.line_no})"
            if advice.needed_by is not None:
                action += f",最晚 {advice.needed_by} 到貨"
            offers = [
                f"{o.supplier_name} {o.quantity:f}(約 {o.arrives} 到貨)" for o in advice.options
            ]
            buy = "; ".join(offers)

        note = notes.pop(item.material_id, [])
        if item.counted and item.material_id not in in_conflict:
            counted = "採用實盤數量"
            if item.days:
                first = item.days[0]
                counted = f"實盤數量:{first.balance - first.incoming + first.needed:f}"
            note.insert(0, counted)
        if stop is not None and ended_by is None:
            note.append(f"累計缺量計算至 {chase.horizon_end}")
        rows.append(
            [
                part,
                item.material_id,
                item.material_name,
                str(stop) if stop else "",
                ", ".join(item.work_orders),
                item.missing_qty,
                item.missing_total,
                item.unit,
                str(ended_by.promised_date) if ended_by else "",
                f"{ended_by.po_id}-{ended_by.line_no}" if ended_by else "",
                ends,
                coming,
                f"{delivery.po_id}-{delivery.line_no}" if delivery else "",
                item.undated_qty,
                item.supplier_name,
                item.buyer,
                item.times_later,
                item.times_earlier,
                item.in_inspection_qty,
                PARTY[item.next_party],
                action,
                buy,
                change,
                str(before) if before else "",
                item.previous_missing_qty,
                "; ".join(note),
            ]
        )

    for material, texts in notes.items():
        name_only: list[Cell] = ["不在清單上", material, typed_names[material]]
        rows.append([*name_only, *[None] * (len(HEADER) - 4), "; ".join(texts)])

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
    sheet.title = "缺料清單"
    rows = meeting_rows(chase)
    for row in rows:
        sheet.append(row)
    sheet.freeze_panes = f"A{rows.index(list(HEADER)) + 2}"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
