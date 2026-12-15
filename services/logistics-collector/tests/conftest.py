"""Hand-made MPB 99641 fixtures, written at test time (no real data files are committed).

All vessel identifiers, names and values below are invented for tests; the IMO numbers
are syntactically valid examples only.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from collections.abc import Sequence
from pathlib import Path
from xml.sax.saxutils import escape

HEADER: tuple[str, ...] = (
    "船舶呼號",
    "英文名稱",
    "中文名稱",
    "IMO號",
    "MMSI號",
    "船東",
    "船籍港",
    "船種",
    "船舶國籍",
    "危險品",
    "航線",
    "出發港",
    "目的港",
    "實際進港日",
    "實際進港時間",
    "實際出港日",
    "實際出港時間",
)

#: Valid IMO check digits: 9074729 and 9301263.
IMO_A = "9074729"
IMO_B = "9301263"


def row(
    call_sign: str = "TEST1",
    ship_type: str = "全貨櫃船",
    imo: str = IMO_A,
    mmsi: str = "416000001",
    origin: str = "上海",
    arr_date: str = "20240110",
    arr_time: str = "0830",
    dep_date: str = "20240111",
    dep_time: str = "1030",
) -> list[str]:
    return [
        call_sign,
        "TEST VESSEL",
        "測試輪",
        imo,
        mmsi,
        "TEST OWNER",
        "高雄港",
        ship_type,
        "中華民國",
        "無危險品",
        "",
        origin,
        "香港",
        arr_date,
        arr_time,
        dep_date,
        dep_time,
    ]


def pad(value: str, width: int = 50) -> str:
    """Mimic the published CSV padding for some columns."""
    return value.ljust(width)


def write_csv(
    path: Path,
    rows: Sequence[Sequence[str]],
    *,
    encoding: str = "cp950",
    bom: bool = False,
    header: Sequence[str] = HEADER,
    raw_suffix: bytes = b"",
) -> Path:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(rows)
    data = buf.getvalue().encode(encoding)
    if bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data + raw_suffix)
    return path


_NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
)


def ods_cell(text: str, value_type: str = "string", extra: str = "") -> str:
    if text == "":
        return "<table:table-cell/>"
    return (
        f'<table:table-cell office:value-type="{value_type}"{extra}>'
        f"<text:p>{text}</text:p></table:table-cell>"
    )


def ods_row(cells: Sequence[str], trailing_empty: int = 3) -> str:
    """A row of pre-rendered cells, plus a repeated empty filler like real files."""
    body = "".join(cells)
    filler = f'<table:table-cell table:number-columns-repeated="{trailing_empty}"/>'
    return f"<table:table-row>{body}{filler}</table:table-row>"


def plain_cells(values: Sequence[str]) -> list[str]:
    return [ods_cell(escape(v)) for v in values]


def write_ods(path: Path, rows_xml: Sequence[str], *, mimetype: bool = True) -> Path:
    header = ods_row(plain_cells(HEADER))
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<office:document-content {_NS}><office:body><office:spreadsheet>"
        '<table:table table:name="T">'
        f"{header}{''.join(rows_xml)}"
        '<table:table-row table:number-rows-repeated="1048000">'
        '<table:table-cell table:number-columns-repeated="1024"/></table:table-row>'
        "</table:table>"
        '<table:table table:name="Second"><table:table-row>'
        '<table:table-cell office:value-type="string"><text:p>ignored</text:p></table:table-cell>'
        "</table:table-row></table:table>"
        "</office:spreadsheet></office:body></office:document-content>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        if mimetype:
            zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        zf.writestr("content.xml", content)
    return path


def write_manifest(raw: Path, path: Path, months: dict[str, str]) -> Path:
    """months: month -> file name in ``raw``."""
    files = []
    for month, name in sorted(months.items()):
        data = (raw / name).read_bytes()
        files.append(
            {
                "month": month,
                "format": name.rsplit(".", 1)[1],
                "file": name,
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    manifest = {
        "dataset": "data.gov.tw/dataset/99641",
        "publisher": "MOTC Maritime and Port Bureau",
        "licence": "Open Government Data License v1 (attribution required)",
        "retrieved_at": "2026-12-15T00:00:00+00:00",
        "evidence_class": "REAL_OBSERVED (vessel level)",
        "files": files,
    }
    path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return path
