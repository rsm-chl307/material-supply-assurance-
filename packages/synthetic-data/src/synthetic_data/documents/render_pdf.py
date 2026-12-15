"""Digital (text-layer) PDF rendering with reportlab (BSD). No OCR is ever needed (ADR-005).

* ``invariant=1``: no timestamps or random IDs, so the same document gives the same bytes.
* Font: Bitstream Vera, shipped inside reportlab, embedded as a subset with a ToUnicode map so
  that comparison signs, plus-minus, micro, ohm, the multiplication sign and the degree sign
  extract as text. Vera has no superscript digits 0 and 4-9, so PDFs write exponents as
  ``x10^15`` / ``E+15`` (XLSX may use superscript digits).
* Every table cell is drawn as one text run inside a ruled grid; the header row is repeated on
  every page; rows never wrap. The header block (``Key: Value``) is on page 1.
"""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.documents.model import DISCLAIMER_LINE, PDF_TITLE, Document

FONT = "MSA-Vera"
FONT_BOLD = "MSA-Vera-Bold"
SIZE = 8.5
HEADER_SIZE = 9.0
TITLE_SIZE = 14.0
ROW_H = 16.0
MARGIN = 40.0
PAD = 4.0
FOOTER_H = 40.0


class RenderError(RuntimeError):
    pass


def _fonts() -> None:
    registered = pdfmetrics.getRegisteredFontNames()
    if FONT not in registered:
        pdfmetrics.registerFont(TTFont(FONT, "Vera.ttf"))
    if FONT_BOLD not in registered:
        pdfmetrics.registerFont(TTFont(FONT_BOLD, "VeraBd.ttf"))


def check_glyphs(text: str) -> None:
    """Fail closed if a character would not render (and so would not extract) in the PDF."""
    _fonts()
    font = pdfmetrics.getFont(FONT)
    face = font.face
    missing = sorted({ch for ch in text if ord(ch) not in face.charToGlyph})
    if missing:
        raise RenderError(f"characters {missing!r} are not in the PDF font")


def render_pdf(doc: Document) -> bytes:
    _fonts()
    header_texts = [c.header for c in doc.columns]
    widths = []
    for i, col in enumerate(doc.columns):
        cells = [row.text(col.key) for row in doc.rows]
        for t in [header_texts[i], *cells]:
            check_glyphs(t)
        w = max(
            [
                pdfmetrics.stringWidth(header_texts[i], FONT_BOLD, SIZE),
                *(pdfmetrics.stringWidth(t, FONT, SIZE) for t in cells),
            ]
        )
        widths.append(w + 2 * PAD)
    page = A4
    if sum(widths) > A4[0] - 2 * MARGIN:
        page = landscape(A4)
    if sum(widths) > page[0] - 2 * MARGIN:
        raise RenderError(f"{doc.document_id}: table too wide ({sum(widths):.0f} pt)")
    page_w, page_h = page
    pages = doc.pages or 1

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=page, invariant=1, pageCompression=1)
    c.setTitle(doc.document_id)
    c.setAuthor(GENERATOR_NAME)
    c.setCreator(f"{GENERATOR_NAME} {__version__}")
    c.setSubject(DISCLAIMER_LINE)
    title = PDF_TITLE[doc.doc_type]

    for page_no in range(1, pages + 1):
        y = page_h - MARGIN - TITLE_SIZE
        c.setFont(FONT_BOLD, TITLE_SIZE)
        c.drawString(MARGIN, y, title)
        y -= 10
        if page_no == 1:
            for key, value in doc.header:
                y -= HEADER_SIZE + 4
                line = f"{key}: {value}"
                check_glyphs(line)
                c.setFont(FONT, HEADER_SIZE)
                c.drawString(MARGIN, y, line)
        else:
            y -= HEADER_SIZE + 4
            c.setFont(FONT, HEADER_SIZE)
            c.drawString(MARGIN, y, f"Document No.: {doc.document_id} (continued)")
        y -= 14
        rows = [(i, row) for i, row in enumerate(doc.rows) if doc.page_of(i) == page_no]
        needed = (len(rows) + 1) * ROW_H
        if y - needed < MARGIN + FOOTER_H:
            raise RenderError(f"{doc.document_id}: page {page_no} overflows")
        _row(c, y, widths, header_texts, bold=True)
        y -= ROW_H
        for _, row in rows:
            _row(c, y, widths, [row.text(col.key) for col in doc.columns], bold=False)
            y -= ROW_H
        c.setFont(FONT, 7)
        c.drawString(MARGIN, MARGIN, DISCLAIMER_LINE)
        c.drawRightString(page_w - MARGIN, MARGIN, f"Page {page_no} of {pages}")
        c.showPage()
    c.save()
    return buf.getvalue()


def _row(c: canvas.Canvas, top: float, widths: list[float], texts: list[str], bold: bool) -> None:
    x = MARGIN
    c.setLineWidth(0.5)
    for w, text in zip(widths, texts, strict=True):
        c.rect(x, top - ROW_H, w, ROW_H, stroke=1, fill=0)
        if text:
            c.setFont(FONT_BOLD if bold else FONT, SIZE)
            c.drawString(x + PAD, top - ROW_H + 5, text)
        x += w
