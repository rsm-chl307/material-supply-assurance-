"""XLSX rendering for v3 documents (openpyxl): blocks written top to bottom on one sheet.

Fact locators are cell references (``Sheet!B12``). Table spans become merged cells, the
document header / footer goes into the print header, and the archive is normalised so the
same document gives the same bytes.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.writer.excel import ExcelWriter

from synthetic_data.documents.render_xlsx import normalise_zip
from synthetic_data.spec_v3.ir import Doc


def render_xlsx(doc: Doc) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    sheet = "Spec" if doc.issuer_role == "BUYER" else ("COA" if "COA" in doc.genre else "Data")
    ws.title = sheet
    row = 1
    cells: dict[str, set[str]] = {}

    def mark(fids: list[str], ref: str) -> None:
        for fid in fids:
            cells.setdefault(fid, set()).add(f"{sheet}!{ref}")

    def loc(block: object, ri: int, ref: str) -> None:  # truth only (v3.2 references)
        doc.block_locs.setdefault((id(block), ri), set()).add(f"{sheet}!{ref}")

    for b in doc.blocks:
        if b.kind in ("heading", "para", "footnote"):
            ws.cell(row, 1, b.text)
            if b.kind == "heading":
                ws.cell(row, 1).font = Font(bold=True, size=13 if b.level == 1 else 11)
            mark(b.facts, f"A{row}")
            loc(b, -1, f"A{row}")
            row += 1
        elif b.kind in ("table", "table_chart"):
            start = row
            for ri, r in enumerate(b.rows):
                for ci, text in enumerate(r):
                    cell = ws.cell(row, ci + 1, text)
                    cell.data_type = "s"
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    if ri < b.header_rows:
                        cell.font = Font(bold=True)
                for fid in b.row_facts.get(ri, []) + b.facts:
                    mark([fid], f"A{row}:{get_column_letter(len(r))}{row}")
                loc(b, ri, f"A{row}:{get_column_letter(len(r))}{row}")
                row += 1
            for c0, r0, c1, r1 in b.spans:
                ws.merge_cells(
                    start_row=start + r0, start_column=c0 + 1, end_row=start + r1, end_column=c1 + 1
                )
            row += 1
        elif b.kind == "checklist":
            for question, opts in b.options:
                ws.cell(row, 1, question)
                for k, (label, on) in enumerate(opts):
                    ws.cell(row, 2 + k, ("■ " if on else "□ ") + label)
                mark(b.facts, f"A{row}:{get_column_letter(1 + len(opts))}{row}")
                row += 1
        elif b.kind == "columns":
            for child in b.children:
                ws.cell(row, 1, child.text)
                mark(child.facts, f"A{row}")
                loc(child, -1, f"A{row}")
                row += 1
        elif b.kind in ("spacer", "pagebreak", "blankpage"):
            row += 1
    for col in range(1, 9):
        ws.column_dimensions[get_column_letter(col)].width = 28 if col <= 2 else 18
    if doc.header_footer:
        left, right, foot = doc.header_footer
        ws.oddHeader.left.text = left
        ws.oddHeader.right.text = right
        ws.oddFooter.left.text = foot
    wb.properties.creator = "msa-synthetic-data (SYNTHETIC)"
    wb.properties.lastModifiedBy = "msa-synthetic-data"
    wb.properties.title = doc.title
    wb.properties.created = datetime(2020, 1, 1)
    wb.properties.modified = datetime(2020, 1, 1)
    buf = io.BytesIO()
    ExcelWriter(wb, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED)).save()
    for fid, refs in cells.items():
        if fid in doc.facts:
            doc.facts[fid].cells = sorted(refs)
    doc.pages = 0
    return normalise_zip(buf.getvalue())
