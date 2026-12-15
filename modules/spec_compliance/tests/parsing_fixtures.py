"""Builders for SYNTHETIC SPEC / COA fixture files, written at test time (no binaries committed).

They follow docs/data/SYNTHETIC_SPEC_DOCUMENTS.md literally: header block keys (§3), table
column synonyms in any order (§4), repeated header rows on each PDF page, units in the unit
column or inline. Values are illustrative assumptions, not any supplier's specification.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import reportlab
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# Bitstream Vera ships with reportlab. It has the glyphs used here (comparison signs, plus-minus,
# multiplication sign, middle dot, micro, ohm, superscript 1-3) but not superscripts 4-9.
FONT = "Vera"
pdfmetrics.registerFont(
    TTFont(FONT, os.path.join(os.path.dirname(reportlab.__file__), "fonts", "Vera.ttf"))
)

Row = Sequence[str | None]


@dataclass
class Doc:
    title: str  # "SPECIFICATION" / "CERTIFICATE OF ANALYSIS"
    header: list[tuple[str, str]]
    columns: list[str]
    rows: Sequence[Row]
    free_text: list[str] = field(default_factory=list)

    @property
    def sheet(self) -> str:
        return "SPEC" if self.title == "SPECIFICATION" else "COA"


def coa_header(
    doc_no: str = "COA-GL-0001",
    supplier: str = "SUP-1",
    material: str = "MAT-GL-001",
    lot: str = "LOT-1",
    spec: str = "SPEC-GL v2",
) -> list[tuple[str, str]]:
    return [
        ("Document No.", doc_no),
        ("Document Type", "Certificate of Analysis"),
        ("Supplier ID", supplier),
        ("Material Code", material),
        ("Specification", spec),
        ("Lot No.", lot),
        ("Production Date", "2026-11-20"),
        ("Issue Date", "2026-11-22"),
    ]


def spec_header(
    doc_no: str = "SPEC-DOC-GL-2",
    family: str = "SOLAR_GLASS",
    material: str = "MAT-GL-001",
    spec: str = "SPEC-GL v2",
) -> list[tuple[str, str]]:
    return [
        ("Document No.", doc_no),
        ("Document Type", "Specification"),
        ("Material", material),
        ("Material Family", family),
        ("Specification", spec),
        ("Effective Date", "2026-01-01"),
    ]


def write_pdf(
    path: Path, doc: Doc, *, ruled: bool = True, font_size: float = 9, header_grid: bool = False
) -> Path:
    """``header_grid``: draw the header block as a gridded key / value table directly above
    the data table (no colon, no gap), instead of ``Key: value`` lines."""
    style = ParagraphStyle("body", fontName=FONT, fontSize=font_size, leading=font_size * 1.4)
    title = ParagraphStyle("title", parent=style, fontSize=14, leading=18)
    story: list[object] = [Paragraph(doc.title, title), Spacer(1, 6)]
    grid = [("GRID", (0, 0), (-1, -1), 0.5, colors.black)]
    fonts = [("FONTNAME", (0, 0), (-1, -1), FONT), ("FONTSIZE", (0, 0), (-1, -1), font_size)]
    if header_grid:
        pairs = [[k, v] for k, v in doc.header]
        story.append(Table(pairs, style=TableStyle([*fonts, *grid]), hAlign="LEFT"))
    else:
        for key, value in doc.header:
            story.append(Paragraph(_esc(f"{key}: {value}"), style))
        story.append(Spacer(1, 12))
    data = [list(doc.columns), *[[c or "" for c in r] for r in doc.rows]]
    commands: list[tuple[object, ...]] = [
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]
    if ruled:
        commands.append(("GRID", (0, 0), (-1, -1), 0.5, colors.black))
    story.append(Table(data, repeatRows=1, style=TableStyle(commands), hAlign="LEFT"))
    if doc.free_text:
        story.append(Spacer(1, 24))
        story.extend(Paragraph(_esc(t), style) for t in doc.free_text)
    pdf = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        invariant=1,
        title=doc.title,
        author="synthetic-fixture",
        leftMargin=40,
        rightMargin=40,
        topMargin=40,
        bottomMargin=40,
    )
    pdf.build(story)
    return path


def write_xlsx(path: Path, doc: Doc, *, sheet: str | None = None, gap: int = 1) -> Path:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = sheet or doc.sheet
    for key, value in doc.header:
        ws.append([key, value])
    for _ in range(gap):
        ws.append([])
    ws.append(list(doc.columns))
    for r in doc.rows:
        ws.append(list(r))
    if doc.free_text:
        ws.append([])
        for t in doc.free_text:
            ws.append([t])
    wb.save(path)
    return path


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
