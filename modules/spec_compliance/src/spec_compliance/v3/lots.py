"""Find lots on a certificate and the lot the buyer received (multi-lot guard, extractor 0.2.0).

A certificate of analysis may report several production lots. Only the delivered lot's result
is evidence for the delivery being checked, so the extractor must know which lot that is.
This module scans a document for lot identifiers and for a *delivered-lot selection*:

* the buyer's own delivered lot number (``Query.lot``, e.g. from the delivery note);
* a delivered-lot marker in the document: a lot number on the same row as words such as
  "delivered", "shipped", "this consignment" or 交货 / 发货; or a symbol after a lot number
  (``*``, ``★``, ``✓``) explained by a legend row that uses those words.

When a certificate lists two or more lots and nothing selects one, the extractor must not
report any result as STATED (``NEEDS_REVIEW``, reason ``MULTI_LOT``). When one lot is
selected, rows, columns and blocks that belong to the other lots are ignored.

Rules only; generic forms (lots as columns, lots as rows, one block per lot, lot lists in a
header field). Developed on hand-made fixtures, not on the holdout layouts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from spec_compliance.v3.reader import Document, Row

LOT_LABEL = re.compile(
    r"(?:\b(?:production\s+|manufacturing\s+)?(?:lots?|batch(?:es)?)(?:\s*/\s*batch(?:es)?)?"
    r"(?:\s*(?:no\.?|number|nr\.?|#|id|code))?\b|生产批号|批号|批次号?)",
    re.I,
)
LOT_ID = re.compile(r"(?<![A-Za-z0-9-])(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{3,}(?![A-Za-z0-9-])")
DELIVERED = re.compile(
    r"deliver|shipped|shipment|dispatch|consignment|supplied (?:lot|batch|under|with|to)"
    r"|this (?:order|delivery)|交货|交付|发货|出货|本批",
    re.I,
)
MARK = re.compile(r"(\*|★|✓|✔|†)")
NOT_LOT = re.compile(r"^(?:PO|SO|DN|INV|COA|CERT|REP|RPT|SPEC|DOC|ECN)\b|^\d{4}-\d{2}-\d{2}$", re.I)


@dataclass(slots=True)
class LotScan:
    """Lots found on one document and the delivered-lot selection, if any."""

    ids: list[str] = field(default_factory=list)  # distinct, in reading order
    selected: str | None = None
    how: str = ""  # QUERY | MARKER | SINGLE | ""
    mismatch: bool = False  # the buyer's lot is not on the certificate
    row_lot: dict[int, str] = field(default_factory=dict)  # row index -> lot of that row / block
    lot_tables: dict[int, int] = field(default_factory=dict)  # table -> lot column (lots as rows)
    lot_columns: dict[int, dict[int, str]] = field(default_factory=dict)  # table -> col -> lot

    @property
    def multi(self) -> bool:
        return len(self.ids) > 1


def _ids(text: str) -> list[str]:
    return [m.group(0) for m in LOT_ID.finditer(text) if not NOT_LOT.match(m.group(0))]


# "lot L1 of SG-311AR", "lot L1, grade SG-311AR, issued ...": not further lots.
_OTHER_NUMBER = re.compile(
    r"\b(?:of|grade|type|model|product|article|item|record|report|certificate|order|invoice"
    r"|drawing|standard|issued|dated?)\s*(?:no\.?|number)?\s*[:.]?\s*$",
    re.I,
)


def _lots_after(text: str) -> list[str]:
    """Lot numbers after the first lot label in ``text``."""
    before, *_, text = LOT_LABEL.split(text, maxsplit=1)
    if re.search(r"\bthe\s*$", before, re.I) and re.match(r"\s*[:：]", text):  # noqa: RUF001
        return []  # "established on the lot: 6063-T5"
    out = []
    for n, m in enumerate(LOT_ID.finditer(text)):
        direct = n == 0 and not re.search(r"[A-Za-z]", text[: m.start()])
        listed = bool(re.search(r"[\d-]\s*(?:,|;|/|&|and|to)\s*$", text[: m.start()]))
        if NOT_LOT.match(m[0]) or _OTHER_NUMBER.search(text[: m.start()]):
            continue
        if m[0].isdigit() and not (direct or listed):
            continue  # "the lot gave 2382 mm"
        out.append(m[0])
    return out


def _norm(lot: str) -> str:
    return re.sub(r"[\s-]", "", lot).upper()


def scan_lots(doc: Document, buyer_lot: str | None = None) -> LotScan:
    scan = LotScan()
    seen: dict[str, str] = {}

    def add(lot: str) -> str:
        key = _norm(lot)
        if key not in seen:
            seen[key] = lot
            scan.ids.append(lot)
        return seen[key]

    rows = doc.rows
    block: str | None = None
    for row in rows:
        cells = row.cells
        # Lot blocks: a heading, caption or one-cell line that names one lot.
        if (row.kind == "heading" or (row.kind == "text" and len(cells) == 1)) and LOT_LABEL.search(
            row.text
        ):
            found = _lots_after(row.text)
            if len(found) == 1 and len(row.text) <= 80:
                block = add(found[0])
                scan.row_lot[row.index] = block
                continue
            for lot in found:
                add(lot)
        if row.kind == "table" and row.is_header:
            label_cols = [i for i, c in enumerate(cells) if LOT_LABEL.search(c)]
            cols: dict[int, str] = {}
            for i, c in enumerate(cells):
                found = _ids(LOT_LABEL.sub(" ", c))
                known = bool(found) and _norm(found[0]) in seen
                if len(found) == 1 and (
                    LOT_LABEL.search(c) or known or (label_cols and i not in label_cols)
                ):
                    cols[i] = add(found[0])
            if len(cols) >= 2 or (cols and label_cols):
                if row.table is not None:
                    scan.lot_columns[row.table] = cols
            elif label_cols and row.table is not None and not cols:
                scan.lot_tables[row.table] = label_cols[0]
            continue
        if row.kind == "table" and row.table in scan.lot_tables:
            col = scan.lot_tables[row.table]
            if col < len(cells):
                found = _ids(cells[col])
                if len(found) == 1:
                    scan.row_lot[row.index] = add(found[0])
                    continue
        # Header fields: "Lot / batch | L1" or "Lot No.: L1, L2, L3".
        for i, c in enumerate(cells):
            if not LOT_LABEL.search(c):
                continue
            values = _lots_after(c) or (
                _ids(" ".join(cells[i + 1 : i + 2])) if i + 1 < len(cells) else []
            )
            for lot in values:
                add(lot)
            break
        if block is not None and row.index not in scan.row_lot:
            scan.row_lot[row.index] = block
    _select(scan, rows, buyer_lot)
    return scan


def _named(scan: LotScan, text: str) -> list[str]:
    """Known lots named in ``text``. Whole numbers first: "L2601" is not named by "L2601-B"."""
    whole = {_norm(x) for x in _ids(text)}
    exact = [lot for lot in scan.ids if _norm(lot) in whole]
    return exact or [lot for lot in scan.ids if _norm(lot) in _norm(text)]


def _select(scan: LotScan, rows: list[Row], buyer_lot: str | None) -> None:
    if buyer_lot:
        want = _norm(buyer_lot)
        hit = next((lot for lot in scan.ids if _norm(lot) == want), None)
        if hit is not None:
            scan.selected, scan.how = hit, "QUERY"
        elif scan.ids:
            scan.mismatch = True
        return
    if len(scan.ids) == 1:
        scan.selected, scan.how = scan.ids[0], "SINGLE"
        return
    marked: set[str] = set()
    legend = any(
        MARK.search(r.text) and DELIVERED.search(r.text) and not _ids(r.text) for r in rows
    )
    for r in rows:
        for c in r.cells or [r.text]:
            lots = _named(scan, c)
            if len(lots) != 1:
                continue
            if DELIVERED.search(c) or (
                legend and re.search(rf"{re.escape(lots[0])}\s*{MARK.pattern}", c)
            ):
                marked.add(lots[0])
        lots = _named(scan, r.text)
        if len(lots) == 1 and DELIVERED.search(r.text) and len(r.cells) <= 3:
            marked.add(lots[0])
    if len(marked) == 1:
        scan.selected, scan.how = marked.pop(), "MARKER"


def other_lot(scan: LotScan, row: Row) -> bool:
    """The row belongs to a lot other than the selected one."""
    if scan.selected is None:
        return False
    lot = scan.row_lot.get(row.index)
    return lot is not None and _norm(lot) != _norm(scan.selected)


def lot_columns(scan: LotScan, row: Row) -> tuple[bool, list[int]]:
    """For a table whose columns are lots: (is a lot table, the selected lot's columns)."""
    if row.table is None or row.table not in scan.lot_columns:
        return False, []
    cols = scan.lot_columns[row.table]
    if scan.selected is None:
        return True, sorted(cols)
    return True, [i for i, lot in sorted(cols.items()) if _norm(lot) == _norm(scan.selected)]
