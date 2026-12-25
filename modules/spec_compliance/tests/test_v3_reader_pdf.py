"""PDF reading: a table drawn beyond the page must not cost the text of the document (CA-117)."""

from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from spec_compliance.v3.reader import read_document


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
