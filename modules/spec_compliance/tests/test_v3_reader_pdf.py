"""PDF reading: a table drawn beyond the page must not cost the text of the document (CA-117)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from spec_compliance.v3.reader import clean, read_document


@pytest.mark.parametrize("beyond", [0, 40])
def test_table_beyond_the_page(tmp_path: Path, beyond: int) -> None:
    width, height = A4
    path = tmp_path / "sheet.pdf"
    c = Canvas(str(path), pagesize=A4)
    c.drawString(50, height - 40, "Solar glass data sheet")
    xs, ys = (
        [50, 300, width + beyond - (0 if beyond else 50)],
        [height - 80 - 20 * i for i in range(4)],
    )
    c.grid(xs, ys)
    lines = [("Item", "Value"), ("Haze", "max. 1 %"), ("Thickness", "2.0 mm")]
    for i, (name, value) in enumerate(lines):
        c.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 10)
        c.drawString(55, ys[i] - 14, name)
        c.drawString(305, ys[i] - 14, value)
    c.save()
    doc = read_document(path)
    assert doc.errors == [] and doc.text_layer
    rows = [r for r in doc.rows if r.kind == "table"]
    assert [tuple(r.cells) for r in rows] == lines
    assert [r.is_header for r in rows] == [True, False, False]
    assert any(r.cells == ["Solar glass data sheet"] for r in doc.rows)


# -- layouts of real documents (0.6.0, CA-122) ------------------------------------------------


def _table(
    c: Canvas, xs: Sequence[float], top: float, rows: Sequence[Sequence[str]], font: str
) -> None:
    c.setFont(font, 9)
    for i, row in enumerate(rows):
        for x, cell in zip(xs, row, strict=False):
            c.drawString(x + 5, top - 14 - 20 * i, cell)


def _rows(path: Path) -> list[tuple[str, ...]]:
    doc = read_document(path)
    assert doc.errors == []
    return [tuple(r.cells) for r in doc.rows if r.kind == "table"]


def test_a_table_without_outer_lines_keeps_its_first_and_last_column(tmp_path: Path) -> None:
    path = tmp_path / "open.pdf"
    c = Canvas(str(path), pagesize=A4)
    rows = [
        ("Item", "Standard", "Unit", "Value"),
        ("Gel content", "ASTM 1", "%", "70 or more"),
        ("Haze", "ASTM 2", "%", "1 or less"),
    ]
    xs, top = [50.0, 180.0, 300.0, 380.0, 520.0], 700.0
    c.grid(xs, [top, top - 20])  # only the title row is boxed
    for y in (top - 40, top - 60):
        c.line(xs[0], y, xs[-1], y)
    for x in xs[1:-1]:
        c.line(x, top, x, top - 60)
    _table(c, xs, top, rows, "Helvetica")
    c.save()
    assert _rows(path) == rows


def test_a_merged_cell_stays_in_its_own_row(tmp_path: Path) -> None:
    path = tmp_path / "merged.pdf"
    c = Canvas(str(path), pagesize=A4)
    xs, top = [50.0, 180.0, 300.0, 420.0], 700.0
    c.rect(xs[0], top - 60, xs[-1] - xs[0], 60)
    for x in xs[1:-1]:
        c.line(x, top, x, top - 60)
    for y in (top - 20, top - 40):
        c.line(xs[1], y, xs[-1], y)
    _table(
        c, xs, top, [("", "Haze", "1"), ("Optical", "Gloss", "2"), ("", "Tint", "3")], "Helvetica"
    )
    c.save()
    assert [r[1:] for r in _rows(path)] == [("Haze", "1"), ("Gloss", "2"), ("Tint", "3")]
    assert sum(r[0] == "Optical" for r in _rows(path)) == 1


def test_a_bold_table_is_not_all_header(tmp_path: Path) -> None:
    path = tmp_path / "bold.pdf"
    c = Canvas(str(path), pagesize=A4)
    rows = [
        ("Item", "Unit", "Value"),
        ("Haze", "%", "max 1"),
        ("Gloss", "%", "80"),
        ("Tint", "%", "3"),
    ]
    c.grid([50, 180, 300, 420], [700 - 20 * i for i in range(5)])
    _table(c, [50, 180, 300], 700, rows, "Helvetica-Bold")
    c.save()
    doc = read_document(path)
    assert [r.is_header for r in doc.rows if r.kind == "table"] == [True, False, False, False]


@pytest.mark.parametrize(
    ("before", "raised", "want"),
    [("1 x 10", "15", "1x10^15V"), ("10", "15", "1015V"), ("1 x 10", "1", "1x101V")],
)
def test_a_raised_exponent_is_written_out(
    tmp_path: Path, before: str, raised: str, want: str
) -> None:
    path = tmp_path / "power.pdf"
    c = Canvas(str(path), pagesize=A4)
    t = c.beginText(50, 700)
    t.setFont("Helvetica", 10)
    t.textOut(before)
    t.setFont("Helvetica", 6)
    t.setRise(4)
    t.textOut(raised)
    t.setFont("Helvetica", 10)
    t.setRise(0)
    t.textOut(" V")
    c.drawText(t)
    c.save()
    assert read_document(path).rows[0].text.replace(" ", "") == want


def test_superscript_characters_after_a_power_of_ten() -> None:
    assert clean("≥1.0 × 10¹⁵ Ω·cm") == "≥1.0 × 10^15 Ω·cm"
    assert (clean("5 × 10⁻³"), clean("10¹⁵"), clean("4 mm²")) == ("5 × 10^−3", "1015", "4 mm2")
    assert clean("400 μ m") == "400 μm"


@pytest.mark.parametrize(
    ("font", "mode", "picture_first", "scan"),
    [
        ("Helvetica+Vera", 0, True, False),  # Word embeds only some fonts (CA-155)
        ("Helvetica+Vera", 3, True, True),
        ("Helvetica+Vera", 0, False, True),
        ("Vera", 0, True, False),  # real text on a background picture
        ("Vera", 3, True, True),  # invisible text: an OCR layer
        ("Vera", 0, False, True),  # the picture covers the text
        ("Helvetica", 0, True, True),  # a font that is not embedded: not certain
    ],
)
def test_a_background_picture_is_not_a_scan(
    tmp_path: Path, font: str, mode: int, picture_first: bool, scan: bool
) -> None:
    pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
    width, height = A4
    path = tmp_path / "picture.pdf"
    c = Canvas(str(path), pagesize=A4)

    def picture() -> None:
        c.drawImage(ImageReader(Image.new("RGB", (20, 28), "white")), 0, 0, width, height)

    if picture_first:
        picture()
    t = c.beginText(50, 700)
    t.setTextRenderMode(mode)
    for name in font.split("+"):
        t.setFont(name, 10)
        t.textLine("Thickness 130 um")
    c.drawText(t)
    if not picture_first:
        picture()
    c.save()
    assert read_document(path).ocr_layer is scan
