"""Reader for MPB dataset 99641 monthly files (CSV or ODS).

The file format is detected from the content, not the extension: the published files
include ``.csv`` files that are ODS workbooks, ``.ods`` files that are Big5 CSV, and one
UTF-8 CSV with BOM. Every such deviation is reported as a file issue.

CSV text is decoded as ``cp950`` (Microsoft's Big5 superset) unless it starts with a UTF-8
BOM. Cells are padded with spaces: raw values are kept, parsed values are stripped.
Dates are ``YYYYMMDD``; times are ``HHMM`` (CSV and most ODS), ``HHMMSS`` (2020-11 and
2020-12) or ``HH:MM`` (2020 ODS time cells). The reader uses a UTC+08 assumption for
historical profiling; the shared-event adapter retains raw values until the source time
basis is verified. Nothing is silently repaired: problems become ``RowIssue`` entries.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time
from pathlib import Path

from logistics_collector.providers.mpb.model import (
    COLUMNS,
    FIELDS,
    TAIWAN_TZ,
    FileIssueCode,
    IssueCode,
    MpbFile,
    MpbPortCall,
    RowIssue,
)
from logistics_collector.providers.mpb.ods import OdsCell, OdsError, iter_first_table

_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_HHMM_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})?$")
_COLON_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")
_DIGITS7 = re.compile(r"^\d{7}$")
_DIGITS9 = re.compile(r"^\d{9}$")

_BENIGN_FLOAT_FIELDS = frozenset({"imo", "mmsi", "arrival_date", "departure_date"})
_TIME_FIELDS = frozenset({"arrival_time", "departure_time"})
_MONTH_RE = re.compile(r"(\d{4})-(\d{2})")


def detect_format(path: Path) -> str:
    return "ods" if zipfile.is_zipfile(path) else "csv"


def parse_date(text: str) -> date | None:
    """``YYYYMMDD`` -> date; None if the pattern or the calendar date is invalid."""
    m = _DATE_RE.match(text)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


def parse_time(text: str) -> time | None:
    """``HHMM``, ``HHMMSS`` or ``H:MM[:SS]`` -> time; None otherwise.

    ``2400`` and 3-digit values such as ``949`` (a lost leading zero) are not accepted:
    they are reported as unparseable rather than guessed.
    """
    m = _HHMM_RE.match(text) or _COLON_RE.match(text)
    if not m:
        return None
    hour, minute = int(m[1]), int(m[2])
    second = int(m[3]) if m.lastindex and m.lastindex >= 3 and m[3] else 0
    if hour > 23 or minute > 59 or second > 59:
        return None
    return time(hour, minute, second)


def imo_check_digit_ok(imo: str) -> bool:
    """IMO ship number: 7 digits, last digit = sum(d_i * (7 - i), i = 0..5) mod 10."""
    if not _DIGITS7.match(imo):
        return False
    digits = [int(c) for c in imo]
    return sum(d * (7 - i) for i, d in enumerate(digits[:6])) % 10 == digits[6]


def _clean(value: str) -> str | None:
    stripped = value.strip()
    return stripped or None


def _combine(
    field_prefix: str,
    date_text: str | None,
    time_text: str | None,
    issues: list[RowIssue],
) -> datetime | None:
    missing_date = (
        IssueCode.MISSING_ARRIVAL_DATE
        if field_prefix == "arrival"
        else IssueCode.MISSING_DEPARTURE_DATE
    )
    missing_time = (
        IssueCode.MISSING_ARRIVAL_TIME
        if field_prefix == "arrival"
        else IssueCode.MISSING_DEPARTURE_TIME
    )
    d: date | None = None
    t: time | None = None
    if date_text is None:
        issues.append(RowIssue(missing_date, f"{field_prefix}_date"))
    else:
        d = parse_date(date_text)
        if d is None:
            issues.append(RowIssue(IssueCode.UNPARSEABLE_DATE, f"{field_prefix}_date", date_text))
    if time_text is None:
        issues.append(RowIssue(missing_time, f"{field_prefix}_time"))
    else:
        t = parse_time(time_text)
        if t is None:
            issues.append(RowIssue(IssueCode.UNPARSEABLE_TIME, f"{field_prefix}_time", time_text))
    if d is None or t is None:
        return None
    return datetime.combine(d, t, tzinfo=TAIWAN_TZ)


def _coerced(field: str, cell: OdsCell) -> bool:
    vt = cell.value_type
    if vt is None or vt == "string":
        return False
    if vt == "time":
        return field not in _TIME_FIELDS
    if vt in ("float", "percentage", "currency"):
        return field not in _BENIGN_FLOAT_FIELDS
    return True  # 'date', 'boolean', anything else in a text column


def build_call(
    *,
    source_file: str,
    source_month: str,
    row_number: int,
    header_fields: Sequence[str | None],
    cells: Sequence[OdsCell],
    decode_error: bool = False,
) -> MpbPortCall:
    """Turn one row (cells aligned to ``header_fields``) into an ``MpbPortCall``."""
    issues: list[RowIssue] = []
    if decode_error:
        issues.append(
            RowIssue(IssueCode.DECODE_ERROR, None, "undecodable bytes replaced by U+FFFD")
        )
    if len(cells) != len(header_fields):
        issues.append(
            RowIssue(
                IssueCode.COLUMN_COUNT, None, f"{len(cells)} cells for {len(header_fields)} columns"
            )
        )
    raw: dict[str, str] = {}
    for name, cell in zip(header_fields, cells, strict=False):
        if name is None:
            continue
        raw[name] = cell.text
        if _coerced(name, cell):
            issues.append(
                RowIssue(IssueCode.SPREADSHEET_COERCED, name, f"{cell.value_type}={cell.value}")
            )
    val = {f: _clean(raw[f]) if f in raw else None for f in FIELDS}

    arrival = _combine("arrival", val["arrival_date"], val["arrival_time"], issues)
    departure = _combine("departure", val["departure_date"], val["departure_time"], issues)
    if arrival is not None and departure is not None and departure < arrival:
        issues.append(
            RowIssue(
                IssueCode.DEPARTURE_BEFORE_ARRIVAL,
                None,
                f"{departure.isoformat()} < {arrival.isoformat()}",
            )
        )
    imo = val["imo"]
    imo_valid = imo is not None and imo_check_digit_ok(imo)
    if imo is not None and not imo_valid:
        issues.append(RowIssue(IssueCode.INVALID_IMO, "imo", imo))
    mmsi = val["mmsi"]
    mmsi_valid = mmsi is not None and bool(_DIGITS9.match(mmsi))
    if mmsi is not None and not mmsi_valid:
        issues.append(RowIssue(IssueCode.INVALID_MMSI, "mmsi", mmsi))

    return MpbPortCall(
        source_file=source_file,
        source_month=source_month,
        row_number=row_number,
        raw=tuple((f, raw[f]) for f in FIELDS if f in raw),
        call_sign=val["call_sign"],
        name_en=val["name_en"],
        name_zh=val["name_zh"],
        imo=imo,
        mmsi=mmsi,
        owner=val["owner"],
        port_of_registry=val["port_of_registry"],
        ship_type=val["ship_type"],
        flag=val["flag"],
        dangerous_goods=val["dangerous_goods"],
        route=val["route"],
        origin_port=val["origin_port"],
        destination_port=val["destination_port"],
        arrival=arrival,
        departure=departure,
        issues=tuple(issues),
        imo_valid=imo_valid,
        mmsi_valid=mmsi_valid,
    )


def _decode_csv(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    return data.decode("cp950", errors="replace"), "cp950"


def _rows_csv(path: Path, result: MpbFile) -> Iterable[tuple[int, list[OdsCell], bool]]:
    text, encoding = _decode_csv(path.read_bytes())
    result.encoding = encoding
    if encoding == "utf-8-sig":
        result.file_issues.append((FileIssueCode.UTF8_BOM, "UTF-8 with BOM instead of Big5"))
    for number, row in enumerate(csv.reader(io.StringIO(text, newline="")), start=1):
        if not any(c.strip() for c in row):
            result.blank_rows += 1
            continue
        yield number, [OdsCell(c) for c in row], any("�" in c for c in row)


def _rows_ods(path: Path, result: MpbFile) -> Iterable[tuple[int, list[OdsCell], bool]]:
    with zipfile.ZipFile(path) as zf:
        if "mimetype" not in zf.namelist():
            result.file_issues.append((FileIssueCode.NO_MIMETYPE, "zip has no 'mimetype' member"))
    for row in iter_first_table(path):
        yield row.row_number, list(row.cells), False


def month_from_name(name: str) -> str:
    m = _MONTH_RE.search(name)
    if not m:
        raise ValueError(f"cannot infer YYYY-MM from file name {name!r}")
    return f"{m[1]}-{m[2]}"


def read_mpb_file(path: Path, source_month: str | None = None) -> MpbFile:
    """Read one monthly file. Never raises on bad rows; raises only if unreadable."""
    month = source_month or month_from_name(path.name)
    fmt = detect_format(path)
    result = MpbFile(
        source_file=path.name, source_month=month, detected_format=fmt, encoding=None, header=()
    )
    ext = path.suffix.lower().lstrip(".")
    if ext != fmt:
        result.file_issues.append(
            (FileIssueCode.EXTENSION_MISMATCH, f"extension .{ext} but content is {fmt}")
        )
    rows: Iterable[tuple[int, list[OdsCell], bool]]
    try:
        rows = _rows_csv(path, result) if fmt == "csv" else _rows_ods(path, result)
        header_fields: list[str | None] | None = None
        for number, cells, decode_error in rows:
            if header_fields is None:
                result.header = tuple(c.text.strip() for c in cells)
                header_fields = [COLUMNS.get(h) for h in result.header]
                if list(result.header) != list(COLUMNS):
                    missing = [h for h in COLUMNS if h not in result.header]
                    extra = [h for h in result.header if h not in COLUMNS]
                    result.file_issues.append(
                        (FileIssueCode.HEADER_MISMATCH, f"missing={missing} extra={extra}")
                    )
                continue
            if fmt == "ods" and len(cells) < len(header_fields):
                # ODS stores no trailing empty cells; they are empty, not missing columns.
                cells = cells + [OdsCell("")] * (len(header_fields) - len(cells))
            result.calls.append(
                build_call(
                    source_file=path.name,
                    source_month=month,
                    row_number=number,
                    header_fields=header_fields,
                    cells=cells,
                    decode_error=decode_error,
                )
            )
    except (OdsError, zipfile.BadZipFile) as exc:
        result.file_issues.append((FileIssueCode.UNREADABLE, str(exc)))
    return result
