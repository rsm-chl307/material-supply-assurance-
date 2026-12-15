"""XLSX reader (openpyxl): header block in columns A/B, then the table (brief §3-4).

Layout rules:
* The sheet is ``SPEC`` or ``COA``; otherwise the first sheet is read and a warning is given.
* Before the first table header row, a row whose column A is a known key is a header pair.
  Other non-empty rows there are free text.
* A table header row is a row whose cells name the parameter column and a requirement or
  result column. Data rows follow until a fully blank row; after that, rows are free text
  until the next table header row.
* Cell text is taken as stored. A non-text cell (number, date) is converted with ``str()`` and
  a warning is given, because the brief says cells hold text.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import Cell, MergedCell
from openpyxl.utils import get_column_letter

from spec_compliance.parsing.layout import (
    SHEETS,
    Column,
    RawDocument,
    RawRow,
    Segment,
    TextBlock,
    column_role,
    header_key,
    is_table_header,
)
from spec_compliance.parsing.model import DocFormat, Locator


def read_xlsx(path: Path) -> RawDocument:
    doc = RawDocument(format=DocFormat.XLSX, page_count=1)
    wb = load_workbook(path, read_only=False, data_only=True)
    try:
        names = [n for n in wb.sheetnames if n in SHEETS]
        if len(names) > 1:
            doc.errors.append(f"workbook has both {names} sheets; document type is unclear")
            return doc
        if names:
            ws = wb[names[0]]
            doc.sheet_type = SHEETS[names[0]]
        else:
            ws = wb[wb.sheetnames[0]]
            doc.warnings.append(f"no SPEC / COA sheet; read first sheet {ws.title!r}")
        if len(wb.sheetnames) > 1:
            others = [n for n in wb.sheetnames if n != ws.title]
            doc.warnings.append(f"other sheets not read: {others}")
        sheet = ws.title
        segment: Segment | None = None
        segment_cols: list[int] = []
        in_table = False
        seen_table = False
        for row in ws.iter_rows(min_row=1, min_col=1):
            cells = [c for c in row if not isinstance(c, MergedCell)]
            texts = [_text(c, doc) for c in cells]
            if not any(texts):
                in_table = False
                continue
            first = cells[0].row
            roles = [column_role(t) if t else None for t in texts]
            if is_table_header(roles):
                columns: list[Column] = []
                segment_cols = []
                for c, t, r in zip(cells, texts, roles, strict=True):
                    if t:
                        columns.append(Column(t, r))
                        segment_cols.append(c.column)
                segment = Segment(
                    columns=tuple(columns),
                    locator=Locator(sheet=sheet, cell=f"A{first}"),
                    strategy="xlsx",
                )
                doc.segments.append(segment)
                in_table = seen_table = True
                continue
            if in_table and segment is not None:
                by_col = {c.column: (c, t) for c, t in zip(cells, texts, strict=True)}
                outside = [
                    t
                    for c, t in zip(cells, texts, strict=True)
                    if t and c.column not in segment_cols
                ]
                if outside:
                    doc.warnings.append(
                        f"{sheet} row {first}: text outside the table columns ignored: {outside}"
                    )
                values = tuple(by_col[col][1] if col in by_col else None for col in segment_cols)
                coords = tuple(f"{get_column_letter(col)}{first}" for col in segment_cols)
                span = (
                    f"{get_column_letter(segment_cols[0])}{first}:"
                    f"{get_column_letter(segment_cols[-1])}{first}"
                )
                segment.rows.append(
                    RawRow(
                        cells=values,
                        locator=Locator(sheet=sheet, cell=span),
                        cell_refs=coords,
                        text=" | ".join(v for v in values if v),
                    )
                )
                continue
            key = header_key(texts[0]) if texts[0] else None
            if not seen_table and key is not None:
                value = texts[1] if len(texts) > 1 else None
                extra = [t for t in texts[2:] if t]
                if extra:
                    doc.warnings.append(
                        f"{sheet} row {first}: cells after {key!r} ignored (value must be in "
                        f"column B): {extra}"
                    )
                doc.header.append((key, value or "", Locator(sheet=sheet, cell=f"B{first}")))
                continue
            doc.free_text.append(
                TextBlock(" ".join(t for t in texts if t), Locator(sheet=sheet, cell=f"A{first}"))
            )
    finally:
        wb.close()
    return doc


def _text(cell: Cell, doc: RawDocument) -> str | None:
    value = cell.value
    if value is None:
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    doc.warnings.append(
        f"{cell.coordinate}: non-text cell ({type(value).__name__}) read as {value!s}"
    )
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value)
