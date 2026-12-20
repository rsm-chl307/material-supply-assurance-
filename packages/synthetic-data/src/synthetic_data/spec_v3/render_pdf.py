"""Flowing PDF layout for v3 documents (reportlab, digital text layer only).

Two passes: ``_layout`` turns blocks into per-page drawing operations and records the pages on
which each fact landed; ``render_pdf`` then draws them, adding per-page headers / footers with
the final page count. Text uses Bitstream Vera; any run that contains a character outside Vera
(Chinese, checkbox squares) uses the Adobe CID font STSong-Light, which ships with reportlab and
extracts as Unicode. A run whose characters neither font can show fails closed.
"""

from __future__ import annotations

import io
import itertools
import re
from dataclasses import dataclass, field

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from synthetic_data.spec_v3.ir import Block, Doc

LATIN = "V3-Vera"
LATIN_BOLD = "V3-Vera-Bold"
CJK = "STSong-Light"
# Characters STSong-Light does not map to extractable text (checked with pdfplumber).
CJK_UNSAFE = frozenset("²µ·☐☑")
MARGIN = 50.0
BODY = 9.0
LEADING = 1.35
FOOTER_SPACE = 36.0
HEADER_SPACE = 30.0
CELL_PAD = 3.0


class RenderError(RuntimeError):
    pass


def _fonts() -> None:
    names = pdfmetrics.getRegisteredFontNames()
    if LATIN not in names:
        pdfmetrics.registerFont(TTFont(LATIN, "Vera.ttf"))
    if LATIN_BOLD not in names:
        pdfmetrics.registerFont(TTFont(LATIN_BOLD, "VeraBd.ttf"))
    if CJK not in names:
        pdfmetrics.registerFont(UnicodeCIDFont(CJK))


def _latin_ok(text: str) -> bool:
    face = pdfmetrics.getFont(LATIN).face
    return all(ord(ch) in face.charToGlyph for ch in text)


def font_for(text: str, bold: bool = False) -> str:
    """Wrapping mode for a text: CJK (may break between characters) or Latin."""
    _fonts()
    if any(f == CJK for f, _ in runs(text, bold)):
        return CJK
    return LATIN_BOLD if bold else LATIN


def runs(text: str, bold: bool = False) -> list[tuple[str, str]]:
    """Split text into (font, chunk) runs: Vera where it has the glyph, STSong otherwise."""
    _fonts()
    face = pdfmetrics.getFont(LATIN).face
    out: list[tuple[str, str]] = []
    for ch in text:
        if ord(ch) in face.charToGlyph:
            font = LATIN_BOLD if bold else LATIN
        elif ch in CJK_UNSAFE:
            raise RenderError(f"no font shows {ch!r} in {text!r}")
        else:
            font = CJK
        if out and out[-1][0] == font:
            out[-1] = (font, out[-1][1] + ch)
        else:
            out.append((font, ch))
    return out


def width(text: str, font: str, size: float) -> float:
    return sum(
        float(pdfmetrics.stringWidth(chunk, f, size)) for f, chunk in runs(text, font == LATIN_BOLD)
    )


def draw(c: canvas.Canvas, x: float, y: float, text: str, size: float, bold: bool = False) -> None:
    for font, chunk in runs(text, bold):
        c.setFont(font, size)
        c.drawString(x, y, chunk)
        x += float(pdfmetrics.stringWidth(chunk, font, size))


_CJK_TOKENS = re.compile(r"[\u3000-\u9fff\uff00-\uffef]|\s+|[^\s\u3000-\u9fff\uff00-\uffef]+")


def wrap(text: str, font: str, size: float, max_w: float) -> list[str]:
    """Greedy wrap on spaces; text with CJK may also break between characters."""
    if not text:
        return [""]
    lines: list[str] = []
    for para in text.split("\n"):
        cjk = font == CJK
        # CJK text may break between ideographs, but never inside a run of Latin letters,
        # digits and symbols ("不小于93.5%" must not become "不小于93" / ".5%").
        tokens: list[str] = _CJK_TOKENS.findall(para) if cjk else para.split(" ")
        sep = "" if cjk else " "
        line = ""
        split: list[str] = []
        for tok in tokens:  # hard-break a single word wider than the cell
            while not cjk and len(tok) > 1 and width(tok, font, size) > max_w:
                cut = len(tok) - 1
                while cut > 1 and width(tok[:cut], font, size) > max_w:
                    cut -= 1
                split.append(tok[:cut])
                tok = tok[cut:]
            split.append(tok)
        tokens = split
        for tok in tokens:
            cand = tok if not line else line + sep + tok
            if width(cand, font, size) <= max_w or not line:
                line = cand
            else:
                lines.append(line.rstrip())
                line = tok.lstrip()
        lines.append(line)
    return lines


Op = tuple[object, ...]


@dataclass(slots=True)
class _Page:
    ops: list[Op] = field(default_factory=list)


@dataclass(slots=True)
class _State:
    doc: Doc
    w: float
    h: float
    pages: list[_Page] = field(default_factory=list)
    y: float = 0.0
    top: float = 0.0
    bottom: float = 0.0
    fact_pages: dict[str, set[int]] = field(default_factory=dict)
    split_tables: int = 0

    @property
    def page_no(self) -> int:
        return len(self.pages)

    def new_page(self) -> None:
        self.pages.append(_Page())
        self.y = self.top

    def need(self, height: float) -> None:
        if self.y - height < self.bottom:
            self.new_page()

    def mark(self, fact_ids: list[str]) -> None:
        for fid in fact_ids:
            self.fact_pages.setdefault(fid, set()).add(self.page_no)

    def loc(self, b: Block, row: int = -1) -> None:
        """Record the page of a block (or table row); truth only, nothing is drawn."""
        self.doc.block_locs.setdefault((id(b), row), set()).add(self.page_no)

    def text(self, x: float, y: float, s: str, size: float = BODY, bold: bool = False) -> None:
        if s:
            self.pages[-1].ops.append(("t", x, y, bold, size, s))


def _para(st: _State, b: Block, x0: float, w: float, size: float, bold: bool = False) -> None:
    font = font_for(b.text, bold)
    lh = size * LEADING
    for line in wrap(b.text, font, size, w):
        st.need(lh)
        st.text(x0, st.y - size, line, size, bold)
        st.mark(b.facts)
        st.loc(b)
        st.y -= lh
    st.y -= size * 0.5


def _col_widths(b: Block, total: float) -> list[float]:
    ncols = max(len(r) for r in b.rows)
    if b.col_widths:
        s = sum(b.col_widths)
        return [total * c / s for c in b.col_widths]
    need = [0.0] * ncols
    for ri, r in enumerate(b.rows):
        for i, cell in enumerate(r):
            longest = max(cell.split("\n"), key=len) if cell else ""
            wd = width(longest, font_for(longest, ri < b.header_rows), BODY)
            need[i] = max(need[i], min(wd, 260.0) + 2 * CELL_PAD)
    s = sum(need) or 1.0
    widths = [total * n / s for n in need]
    # Never squeeze a column below its longest single word (a value such as "3.0x10^15" or
    # "2382±1.0"): hard-breaking a value inside a cell would corrupt the text layer.
    floor = [0.0] * ncols
    for ri, r in enumerate(b.rows):
        for i, cell in enumerate(r):
            for word in cell.replace("\n", " ").split(" "):
                # +1 pt: a column exactly one word wide would wrap on float rounding.
                wd = width(word, font_for(word, ri < b.header_rows), BODY) + 2 * CELL_PAD + 1.0
                floor[i] = max(floor[i], min(wd, 140.0))
    short = sum(max(0.0, f - w) for f, w in zip(floor, widths, strict=True))
    if short > 0:
        spare = [max(0.0, w - f) for f, w in zip(floor, widths, strict=True)]
        pool = sum(spare)
        if pool > 0:
            take = min(1.0, short / pool)
            widths = [max(f, w - sp * take) for f, w, sp in zip(floor, widths, spare, strict=True)]
    return widths


def _table(
    st: _State, b: Block, x0: float, total_w: float, side_chart: Block | None = None
) -> None:
    size = BODY - (1.0 if b.small else 0.0)
    lh = size * LEADING
    widths = _col_widths(b, total_w)
    covered: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    for c0, r0, c1, r1 in b.spans:
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                covered[(r, c)] = (c0, r0, c1, r1)
    wrapped: list[list[list[str]]] = []
    for ri, row in enumerate(b.rows):
        cells = []
        for ci, cell in enumerate(row):
            span = covered.get((ri, ci))
            cw = widths[ci]
            if span and span[0] == ci and span[1] == ri:
                cw = sum(widths[span[0] : span[2] + 1])
            cells.append(wrap(cell, font_for(cell, ri < b.header_rows), size, cw - 2 * CELL_PAD))
        wrapped.append(cells)
    heights = [max(len(c) for c in cells) * lh + 2 * CELL_PAD for cells in wrapped]
    xs = [x0]
    for cw in widths:
        xs.append(xs[-1] + cw)
    start_page = st.page_no
    chart_ticks: list[tuple[float, str]] = []

    def draw_row(ri: int) -> None:
        h = heights[ri]
        st.need(h)
        y_top = st.y
        for ci, lines in enumerate(wrapped[ri]):
            span = covered.get((ri, ci))
            if span and (span[0] != ci or span[1] != ri):
                continue
            x_right = xs[(span[2] if span else ci) + 1]
            # Rectangle height: own row only (a vertical merge drops the inner lines).
            st.pages[-1].ops.append(
                ("r", xs[ci], y_top - h, x_right - xs[ci], h, bool(span and span[3] > ri))
            )
            for li, line in enumerate(lines):
                st.text(
                    xs[ci] + CELL_PAD,
                    y_top - CELL_PAD - size - li * lh,
                    line,
                    size,
                    ri < b.header_rows,
                )
        st.mark(b.row_facts.get(ri, []))
        st.mark(b.facts)
        st.loc(b, ri)
        chart_ticks.append((y_top - h / 2, ""))
        st.y -= h

    for ri in range(len(b.rows)):
        if ri >= b.header_rows and st.y - heights[ri] < st.bottom and b.header_rows:
            st.new_page()
            for hr in range(b.header_rows):
                draw_row(hr)
        draw_row(ri)
    if st.page_no != start_page:
        st.split_tables += 1
    if side_chart is not None:
        _chart(st, side_chart, xs[-1] + 14, chart_ticks)
    st.y -= size


def _chart(st: _State, b: Block, x0: float, ticks: list[tuple[float, str]]) -> None:
    """A small line chart whose axis labels sit at the same heights as the table rows."""
    labels = b.text.split("|")
    ys = [y for y, _ in ticks][: len(labels)]
    if not ys:
        return
    st.pages[-1].ops.append(("l", x0 + 26, ys[-1] - 4, x0 + 26, ys[0] + 4))
    for y, lab in zip(ys, labels, strict=False):
        st.text(x0, y - 3, lab, BODY - 1.5)
        st.pages[-1].ops.append(("l", x0 + 24, y, x0 + 28, y))
    pts = [(x0 + 30 + i * 14, ys[min(i, len(ys) - 1)] + (i % 3) * 3) for i in range(len(ys))]
    for (xa, ya), (xb, yb) in itertools.pairwise(pts):
        st.pages[-1].ops.append(("l", xa, ya, xb, yb))


def _checklist(st: _State, b: Block, x0: float) -> None:
    lh = BODY * LEADING
    for question, opts in b.options:
        _para(st, Block("para", question, facts=b.facts), x0, st.w - 2 * MARGIN, BODY)
        line = "    ".join(("■ " if on else "□ ") + label for label, on in opts)
        st.need(lh)
        st.text(x0 + 12, st.y - BODY, line)
        st.mark(b.facts)
        st.y -= lh * 1.4


def _columns(st: _State, b: Block) -> None:
    gap = 18.0
    cw = (st.w - 2 * MARGIN - gap) / 2
    items: list[tuple[str, list[str], bool, Block | None]] = []
    for child in b.children:
        font = font_for(child.text, child.kind == "heading")
        size = BODY + (1.5 if child.kind == "heading" else 0)
        for line in wrap(child.text, font, size, cw):
            items.append((line, child.facts, child.kind == "heading", child))
        items.append(("", [], False, None))
    lh = BODY * LEADING
    col = 0
    st.need(lh * 3)
    y_start = st.y
    for line, facts, bold, owner in items:
        if st.y - lh < st.bottom:
            if col == 0:
                col, st.y = 1, y_start
            else:
                st.new_page()
                col, y_start = 0, st.y
        st.text(MARGIN + col * (cw + gap), st.y - BODY, line, BODY + (1.5 if bold else 0), bold)
        st.mark(facts)
        if owner is not None:
            st.loc(owner)
        st.y -= lh
    if col == 1:
        st.y = min(st.y, y_start - lh)


def _layout(doc: Doc) -> _State:
    _fonts()
    size = landscape(A4) if doc.layout == "landscape" else A4
    st = _State(doc, float(size[0]), float(size[1]))
    st.top = st.h - MARGIN - (HEADER_SPACE if doc.header_footer else 0)
    st.bottom = MARGIN + (FOOTER_SPACE if doc.header_footer else 10)
    st.new_page()
    body_w = st.w - 2 * MARGIN
    blocks = doc.blocks
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind == "heading":
            hsize = {1: 15.0, 2: 11.5, 3: 10.0}.get(b.level, 10.0)
            st.need(hsize * 3)
            st.y -= hsize * 0.4
            _para(st, b, MARGIN, body_w, hsize, bold=True)
        elif b.kind == "para":
            _para(st, b, MARGIN, body_w, BODY)
        elif b.kind == "footnote":
            _para(st, b, MARGIN, body_w, BODY - 2)
        elif b.kind == "table":
            _table(st, b, MARGIN, body_w)
        elif b.kind == "table_chart":
            _table(st, b, MARGIN, body_w * 0.68, side_chart=b.children[0])
        elif b.kind == "checklist":
            _checklist(st, b, MARGIN)
        elif b.kind == "columns":
            _columns(st, b)
        elif b.kind == "pagebreak":
            if st.y < st.top:
                st.new_page()
        elif b.kind == "spacer":
            st.y -= BODY * 2
        elif b.kind == "blankpage":
            st.new_page()
            st.text(st.w / 2 - 60, st.h / 2, b.text)
            st.new_page()
        else:
            raise RenderError(f"unknown block kind {b.kind}")
        i += 1
    if not st.pages[-1].ops and len(st.pages) > 1:
        st.pages.pop()
    return st


def _draw_drawing(c: canvas.Canvas, doc: Doc, w: float, h: float) -> None:
    """One landscape drawing sheet: border, part outline, dimensions, notes, title block."""
    d = doc.drawing or {}
    c.setLineWidth(1.2)
    c.rect(20, 20, w - 40, h - 40)
    c.setLineWidth(0.6)
    # Part outline and dimensions.
    px, py, pw, ph = 140.0, 220.0, 420.0, 150.0
    c.rect(px, py, pw, ph)
    for dim in d.get("dims", []):
        text = dim["text"]
        font = LATIN
        if dim.get("rotate"):
            c.saveState()
            c.translate(px - 18, py + ph / 2 - width(text, font, 9) / 2)
            c.rotate(90)
            draw(c, 0, 0, text, 9)
            c.restoreState()
            c.line(px - 10, py, px - 10, py + ph)
        else:
            yy = py + ph + 14 + 16 * dim.get("row", 0)
            draw(c, px + pw / 2 - width(text, font, 9) / 2, yy, text, 9)
            c.line(px, yy - 4, px + pw, yy - 4)
    # Dimension table (v3.1 DWG-TABLE): letters on the part, values listed bottom left.
    for k, row in enumerate(d.get("dim_table", [])):
        yy = 190.0 - 15 * k
        for x0, cw, cell in zip((40.0, 80.0, 250.0), (40.0, 170.0, 110.0), row, strict=True):
            c.rect(x0, yy, cw, 15)
            draw(c, x0 + 3, yy + 4.5, str(cell), 8, k == 0)
    # Notes.
    y = h - 60
    c.setFont(LATIN_BOLD, 9)
    c.drawString(40, y, "NOTES:")
    for note in d.get("notes", []):
        y -= 13
        draw(c, 40, y, note, 8.5)
    # Title block (bottom right).
    tx, ty, tw = w - 300, 30.0, 270.0
    rows = d.get("title_block", [])
    for k, (label, value) in enumerate(rows):
        yy = ty + 16 * (len(rows) - 1 - k)
        c.rect(tx, yy, tw, 16)
        c.line(tx + 80, yy, tx + 80, yy + 16)
        c.setFont(LATIN, 7.5)
        c.drawString(tx + 3, yy + 5, label)
        draw(c, tx + 84, yy + 5, value, 8)
    # Revision table (top right).
    ry = h - 40
    for rev in d.get("revisions", []):
        ry -= 14
        draw(c, w - 300, ry, rev, 7.5)


def render_pdf(doc: Doc) -> bytes:
    """Render a document; fills ``doc.pages`` and each fact's ``pages`` as a side effect."""
    _fonts()
    buf = io.BytesIO()
    if doc.genre == "DRAWING_SHEET":
        size = landscape(A4)
        c = canvas.Canvas(buf, pagesize=size, invariant=1, pageCompression=1)
        c.setTitle(doc.title)
        c.setAuthor("msa-synthetic-data (SYNTHETIC)")
        _draw_drawing(c, doc, float(size[0]), float(size[1]))
        c.showPage()
        c.save()
        doc.pages = 1
        for f in doc.facts.values():
            if f.status != "NOT_STATED":
                f.pages = [1]
        return buf.getvalue()
    st = _layout(doc)
    size = (st.w, st.h)
    c = canvas.Canvas(buf, pagesize=size, invariant=1, pageCompression=1)
    c.setTitle(doc.title)
    c.setAuthor("msa-synthetic-data (SYNTHETIC)")
    total = len(st.pages)
    for n, page in enumerate(st.pages, start=1):
        if doc.header_footer:
            left, right, foot = doc.header_footer
            draw(c, MARGIN, st.h - MARGIN + 6, left, 8)
            r = f"{right}  Page {n} of {total}"
            draw(c, st.w - MARGIN - width(r, LATIN, 8), st.h - MARGIN + 6, r, 8)
            c.line(MARGIN, st.h - MARGIN, st.w - MARGIN, st.h - MARGIN)
            draw(c, MARGIN, MARGIN - 4, foot, 7)
        for op in page.ops:
            kind = op[0]
            if kind == "t":
                _, x, y, bold, sz, s = op
                draw(c, float(x), float(y), str(s), float(sz), bool(bold))  # type: ignore[arg-type]
            elif kind == "r":
                _, x, y, rw, rh, open_bottom = op
                x, y, rw, rh = (float(v) for v in (x, y, rw, rh))  # type: ignore[arg-type]
                c.line(x, y + rh, x + rw, y + rh)
                c.line(x, y, x, y + rh)
                c.line(x + rw, y, x + rw, y + rh)
                if not open_bottom:
                    c.line(x, y, x + rw, y)
            elif kind == "l":
                _, x1, y1, x2, y2 = op
                c.line(float(x1), float(y1), float(x2), float(y2))  # type: ignore[arg-type]
        c.showPage()
    c.save()
    doc.pages = total
    if st.split_tables:
        doc.doc_nuisances.append("PAGE_SPANNING_TABLE")
    for fid, pages in st.fact_pages.items():
        if fid in doc.facts:
            doc.facts[fid].pages = sorted(pages)
    return buf.getvalue()
