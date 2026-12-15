"""Minimal OpenDocument Spreadsheet (ODS) reader for the first table of a workbook.

Why not pandas + odfpy: the MPB files are simple 17-column tables, and a stdlib ``zipfile``
reader plus ``defusedxml`` (PSF-2.0) streams ``content.xml`` without loading a DataFrame
stack. Untrusted XML is parsed with ``defusedxml`` (no DTD / entity expansion).

Supported: ``table:number-columns-repeated``, ``table:number-rows-repeated``, ``text:s``
(runs of spaces), ``text:tab``, ``text:line-break``, nested ``text:span``, several
``text:p`` per cell (joined with ``\\n``), covered cells. Each cell keeps its displayed text
and its ``office:value-type`` so that callers can detect spreadsheet type coercion.
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO
from xml.etree.ElementTree import Element

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, iterparse

_TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
_OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"

_T_TABLE = f"{{{_TABLE}}}table"
_T_ROW = f"{{{_TABLE}}}table-row"
_T_CELL = f"{{{_TABLE}}}table-cell"
_T_COVERED = f"{{{_TABLE}}}covered-table-cell"
_COLS_REP = f"{{{_TABLE}}}number-columns-repeated"
_ROWS_REP = f"{{{_TABLE}}}number-rows-repeated"
_X_P = f"{{{_TEXT}}}p"
_X_H = f"{{{_TEXT}}}h"
_X_S = f"{{{_TEXT}}}s"
_X_C = f"{{{_TEXT}}}c"
_X_TAB = f"{{{_TEXT}}}tab"
_X_BR = f"{{{_TEXT}}}line-break"
_O_TYPE = f"{{{_OFFICE}}}value-type"
_O_VALUE = f"{{{_OFFICE}}}value"
_O_DATE = f"{{{_OFFICE}}}date-value"
_O_TIME = f"{{{_OFFICE}}}time-value"

#: Upper bound on expanding a repeated non-empty row / cell (guards malformed files).
MAX_REPEAT = 10_000


class OdsError(ValueError):
    """The file is not a readable ODS spreadsheet."""


@dataclass(frozen=True, slots=True)
class OdsCell:
    text: str
    value_type: str | None = None
    value: str | None = None


@dataclass(frozen=True, slots=True)
class OdsRow:
    #: 1-based row index in the sheet (repeated rows each get their own index).
    row_number: int
    cells: tuple[OdsCell, ...]


def is_zip(path: Path) -> bool:
    return zipfile.is_zipfile(path)


def _inline_text(el: Element) -> str:
    out = [el.text or ""]
    for child in el:
        if child.tag == _X_S:
            out.append(" " * int(child.get(_X_C, "1")))
        elif child.tag == _X_TAB:
            out.append("\t")
        elif child.tag == _X_BR:
            out.append("\n")
        else:
            out.append(_inline_text(child))
        out.append(child.tail or "")
    return "".join(out)


def _cell(el: Element) -> OdsCell:
    paragraphs = [_inline_text(c) for c in el if c.tag in (_X_P, _X_H)]
    value_type = el.get(_O_TYPE)
    value = el.get(_O_VALUE) or el.get(_O_DATE) or el.get(_O_TIME)
    text = "\n".join(paragraphs) if paragraphs else (value or "")
    return OdsCell(text=text, value_type=value_type, value=value)


def _row_cells(row: Element) -> list[OdsCell]:
    cells: list[OdsCell] = []
    pending_empty = 0
    for el in row:
        if el.tag not in (_T_CELL, _T_COVERED):
            continue
        rep = int(el.get(_COLS_REP, "1"))
        cell = _cell(el)
        if cell.text == "" and cell.value_type is None:
            # Trailing empty filler cells are dropped; interior blanks are kept.
            pending_empty += rep
            continue
        if pending_empty:
            if pending_empty > MAX_REPEAT:
                raise OdsError(f"{pending_empty} empty cells before a non-empty cell")
            cells.extend(OdsCell("") for _ in range(pending_empty))
            pending_empty = 0
        if rep > MAX_REPEAT:
            raise OdsError(f"non-empty cell repeated {rep} times")
        cells.extend(cell for _ in range(rep))
    return cells


def iter_first_table(path: Path) -> Iterator[OdsRow]:
    """Yield the rows of the first table, trailing empty cells removed, empty rows skipped.

    Row numbers count every sheet row, including skipped empty ones, so they match what a
    spreadsheet application shows.
    """
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise OdsError(f"{path.name}: not a zip container") from exc
    with zf:
        if "content.xml" not in zf.namelist():
            raise OdsError(f"{path.name}: no content.xml")
        with zf.open("content.xml") as fh:
            try:
                yield from _rows(fh)
            except (DefusedXmlException, ParseError) as exc:
                raise OdsError(f"{path.name}: content.xml rejected: {exc}") from exc


def _rows(fh: IO[bytes]) -> Iterator[OdsRow]:
    row_number = 0
    depth = 0
    for event, el in iterparse(fh, events=("start", "end")):
        if el.tag == _T_TABLE:
            if event == "start":
                depth += 1
                continue
            return  # only the first table is read
        if event != "end" or el.tag != _T_ROW or depth != 1:
            continue
        rep = int(el.get(_ROWS_REP, "1"))
        cells = _row_cells(el)
        el.clear()
        if not cells:
            row_number += rep
            continue
        if rep > MAX_REPEAT:
            raise OdsError(f"non-empty row repeated {rep} times")
        for _ in range(rep):
            row_number += 1
            yield OdsRow(row_number=row_number, cells=tuple(cells))
