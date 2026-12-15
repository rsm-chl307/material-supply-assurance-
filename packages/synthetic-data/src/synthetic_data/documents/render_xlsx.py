"""XLSX rendering with openpyxl (MIT), byte-identical for the same input.

openpyxl stamps the current time into the document properties and into every ZIP entry. Both
are pinned: document properties get fixed values, and the archive is rewritten with a fixed
entry timestamp, fixed order and fixed compression.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.writer.excel import ExcelWriter

from synthetic_data import GENERATOR_NAME
from synthetic_data.documents.model import DISCLAIMER_LINE, SHEET_NAME, Document

ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)


class XlsxRenderError(RuntimeError):
    pass


def _set(ws: object, ref: str, text: str) -> None:
    if text.startswith("="):
        raise XlsxRenderError(f"{text!r} would be stored as a formula")
    cell = ws[ref]  # type: ignore[index]
    cell.value = text
    cell.data_type = "s"


def render_xlsx(doc: Document, stamp: datetime) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET_NAME[doc.doc_type]
    for i, (key, value) in enumerate(doc.header, start=1):
        _set(ws, f"A{i}", key)
        _set(ws, f"B{i}", value)
    head = doc.xlsx_header_row
    for j, col in enumerate(doc.columns):
        letter = get_column_letter(j + 1)
        _set(ws, f"{letter}{head}", col.header)
        ws[f"{letter}{head}"].font = Font(bold=True)
        texts = [col.header] + [r.text(col.key) for r in doc.rows]
        if j < 2:
            texts += [k if j == 0 else v for k, v in doc.header]
        ws.column_dimensions[letter].width = min(60, max(len(t) for t in texts) + 2)
    for i, row in enumerate(doc.rows):
        for col in doc.columns:
            text = row.text(col.key)
            if text:
                _set(ws, doc.xlsx_cell(i, col.key), text)
    props = wb.properties
    props.creator = GENERATOR_NAME
    props.lastModifiedBy = GENERATOR_NAME
    props.title = doc.document_id
    props.subject = SHEET_NAME[doc.doc_type]
    props.description = DISCLAIMER_LINE
    props.keywords = "SYNTHETIC"
    props.created = stamp
    props.modified = stamp
    raw = io.BytesIO()
    # ExcelWriter directly: ``Workbook.save`` would overwrite ``modified`` with the wall clock.
    ExcelWriter(wb, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED)).save()
    return normalise_zip(raw.getvalue())


def normalise_zip(data: bytes) -> bytes:
    """Rewrite a ZIP with fixed timestamps / attributes so identical content gives identical
    bytes."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as src,
        zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst,
    ):
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=ZIP_EPOCH)
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = 0o600 << 16
            dst.writestr(fixed, src.read(info.filename), compresslevel=6)
    return out.getvalue()
