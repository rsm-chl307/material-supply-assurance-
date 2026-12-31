"""The list for the morning meeting as XLSX or CSV, in Chinese because people read it."""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from openpyxl import Workbook

from followup_contracts import ChaseList, ChaseState, NextParty, SolvedReason
from order_followup.chase.calculate import add_workdays

HEADER = (
    "分類",
    "料號",
    "品名",
    "停線日",
    "缺料工單",
    "停線日缺",
    "到料前最多缺",
    "單位",
    "補足的到貨日",
    "補足的採購單",
    "停線後幾天到料",
    "下次交貨",
    "下次交貨採購單",
    "沒有交期的數量",
    "供應商",
    "採購員",
    "延後次數",
    "提前次數",
    "待驗數量",
    "下一步找誰",
    "與前一次比較",
    "前次停線日",
    "前次缺",
    "備註",
)
PARTY = {
    NextParty.BUYER: "採購",
    NextParty.QUALITY: "品保",
    NextParty.PURCHASE_REQUEST: "請購",
    NextParty.NOBODY: "",
}
STATE = {
    ChaseState.FIRST: "第一次匯入",
    ChaseState.NEW: "新出現",
    ChaseState.DATE_MOVED: "交期改了",
    ChaseState.WORSE: "變差",
    ChaseState.BETTER: "比上次好",
    ChaseState.UNCHANGED: "和上次一樣",
    ChaseState.SOLVED: "解決了",
}
SOLVED = {
    SolvedReason.RECEIVED: "貨到了",
    SolvedReason.ORDER_CHANGED: "訂單的交期或數量改了",
    SolvedReason.NEED_CHANGED: "工單的用料改了",
    SolvedReason.STOCK_CORRECTED: "庫存數量更正了",
    SolvedReason.FILE_INCOMPLETE: "檔案可能不完整,不一定真的解決",
    SolvedReason.UNKNOWN: "看不出原因,請確認",
}
FILE = {"needs": "工單用料檔", "orders": "採購單檔", "stock": "庫存檔"}
# Why a material cannot be calculated.
PROBLEM = {
    "BAD_DATE": "日期不正確",
    "BAD_NUMBER": "數字不正確",
    "BAD_VALUE": "內容不能用",
    "MISSING_VALUE": "少了內容",
    "CONFLICTING_ROWS": "同一筆出現好幾次,內容不一樣",
    "DIFFERENT_UNITS": "三個檔案的單位不一樣",
    "NO_STOCK_ROW": "庫存檔裡沒有這個料",
}

Cell = str | int | Decimal | None


def meeting_rows(chase: ChaseList) -> list[list[Cell]]:
    """Title, warnings, header, what cannot be calculated, then the list in its order. At the end
    what a person typed for a material that is not on the list: it may be the reason for that."""
    title = f"追料清單 {chase.as_of}(資料來源:{chase.data_origin.value})"
    rows: list[list[Cell]] = [[title]]
    for p in chase.problems:
        if p.code == "FILE_INCOMPLETE":
            name = FILE[p.file]
            rows.append([f"注意:{name}可能不完整(列數 {p.detail}),少掉的料不一定真的解決"])
    rows.append(list(HEADER))
    for u in chase.undetermined:
        reasons: list[str] = []
        for p in u.problems:
            place = FILE[p.file] if p.row is None else f"{FILE[p.file]}第 {p.row} 列"
            reasons.append(f"{PROBLEM.get(p.code, '資料有問題')}({place})")
        first_need = f"最早需求 {u.first_need_date}" if u.first_need_date else ""
        row: list[Cell] = ["無法計算", u.material_id, u.material_name, first_need]
        rows.append([*row, *[None] * (len(HEADER) - 5), "; ".join(reasons)])

    tomorrow = add_workdays(chase.as_of, 1, chase.settings)
    # What a person typed, for the last column.
    notes: dict[str, list[str]] = {}
    typed_names: dict[str, str | None] = {}
    for c in chase.count_conflicts:
        text = f"點到 {c.counted_qty:f}、ERP {c.erp_qty:f},還沒決定,先用較小的"
        notes.setdefault(c.material_id, []).append(text)
        typed_names[c.material_id] = c.material_name
    for e in chase.entered_dates:
        dates: list[str] = []
        for typed in e.parts:
            quantity = f" 來 {typed.quantity:f}" if typed.quantity is not None else ""
            dates.append(f"{typed.promised_date}{quantity}")
        text = f"電話問到的交期,不是 ERP 的:{e.po_id}-{e.line_no} {'、'.join(dates)}"
        if e.parts[0].entered_by:
            text += f"({e.parts[0].entered_by})"
        notes.setdefault(e.material_id, []).append(text)
        typed_names[e.material_id] = e.material_name

    in_conflict = {c.material_id for c in chase.count_conflicts}
    for item in chase.items:
        stop, before = item.stop_date, item.previous_stop_date
        if stop is None:
            part = "解決了"
        elif stop <= tomorrow:
            part = "今天與明天"
        elif stop <= chase.near_end:
            part = f"到 {chase.near_end}"
        else:
            part = "之後"

        delivery = item.next_delivery
        coming = str(delivery.promised_date) if delivery else "沒有交期"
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
                change = "更早停線"
            elif item.missing_qty > (item.previous_missing_qty or 0):
                change = "缺得更多"
            elif item.overdue:
                change = "交貨逾期"
        if item.solved_reason is not None:
            change += f"({SOLVED[item.solved_reason]})"

        note = notes.pop(item.material_id, [])
        if item.counted and item.material_id not in in_conflict:
            counted = "庫存是人點的"
            if item.days:
                first = item.days[0]
                counted = f"庫存是人點的:{first.balance - first.incoming + first.needed:f}"
            note.insert(0, counted)
        if stop is not None and ended_by is None:
            note.append(f"最多缺算到 {chase.horizon_end}")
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
    sheet.title = "追料清單"
    rows = meeting_rows(chase)
    for row in rows:
        sheet.append(row)
    sheet.freeze_panes = f"A{rows.index(list(HEADER)) + 2}"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
