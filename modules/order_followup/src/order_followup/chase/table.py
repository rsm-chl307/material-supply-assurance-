"""An uploaded CSV or XLSX file as rows of text. It is untrusted: size and rows are bounded."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from openpyxl import load_workbook

from followup_contracts import ImportProblem
from order_followup.chase.fields import KNOWN_HEADERS, Kind, normal

MAX_BYTES = 10 * 1024 * 1024
MAX_UNPACKED_BYTES = 150 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 200
HEADER_WITHIN = 30  # the header row is one of the first rows
TAIPEI = timezone(timedelta(hours=8))


class ImportRefused(Exception):
    """The file or the mapping cannot be used at all."""

    def __init__(self, code: str, message: str, names: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.names = names or []


@dataclass(frozen=True)
class Table:
    columns: list[str]
    rows: list[tuple[int, list[str]]]  # row number in the file, cells; as long as columns
    exported_at: datetime | None
    # The sheet of each row; empty names if the rows come from one sheet.
    sheets: list[str]
    problems: list[ImportProblem]


def read_table(kind: Kind, data: bytes, remembered_columns: list[str] | None = None) -> Table:
    if len(data) > MAX_BYTES:
        raise ImportRefused("file_too_large", "The file is larger than 10 MB")
    known = set(KNOWN_HEADERS[kind])
    for column in remembered_columns or []:
        known.add(normal(column))
    sheets: list[tuple[str, list[list[str]]]]
    if data.startswith(b"PK"):
        sheets = _read_xlsx(data)
    elif data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ImportRefused("old_excel_format", "Save the file as .xlsx or .csv")
    else:
        sheets = [("", _read_csv(data, known))]

    # The header is the row with the most known column names; titles stand above it.
    best_score = (0, 0)
    best_sheet: list[list[str]] = []
    header_at = 0
    for _, sheet in sheets:
        for index, cells in enumerate(sheet[:HEADER_WITHIN]):
            matches = len({normal(c) for c in cells} & known)
            filled = len([c for c in cells if c])
            # One known word can be chance; without known names the fullest row is the header.
            score = (matches if matches >= 2 else 0, filled)
            if score > best_score:
                best_score, best_sheet, header_at = score, sheet, index
    if best_score[1] < 2:
        raise ImportRefused("no_table", "No table with a header row was found")

    # Every column gets a name of its own, so that a mapping by name is certain.
    header = best_sheet[header_at]
    columns: list[str] = []
    for number, name in enumerate(header, start=1):
        unique = name or f"#{number}"
        copy = 2
        while unique in columns:
            unique = f"{name} ({copy})"
            copy += 1
        columns.append(unique)

    # Sheets with the same header are parts of one table. Another table is not read, but named.
    rows: list[tuple[int, list[str]]] = []
    row_sheets: list[str] = []
    problems: list[ImportProblem] = []
    same_header = [normal(c) for c in header]
    for title, sheet in sheets:
        start: int | None = None
        for index, cells in enumerate(sheet[:HEADER_WITHIN]):
            if start is None and [normal(c) for c in cells] == same_header:
                start = index
        if start is None:
            if len([cells for cells in sheet if len([c for c in cells if c]) >= 2]) >= 2:
                problems.append(
                    ImportProblem(file=kind, row=None, code="OTHER_SHEET", detail=title)
                )
            continue
        for index, cells in enumerate(sheet[start + 1 :], start=start + 2):
            # Empty rows and the header repeated on every printed page hold no data.
            if not any(cells) or cells == header:
                continue
            padded = cells + [""] * (len(columns) - len(cells))
            rows.append((index, padded[: len(columns)]))
            row_sheets.append(title)
    if len(set(row_sheets)) <= 1:
        row_sheets = [""] * len(rows)
    if len(rows) > MAX_ROWS:
        raise ImportRefused("too_many_rows", f"The file has more than {MAX_ROWS} rows")

    exported_at = None
    for cells in best_sheet[:header_at]:
        exported_at = exported_at or _export_time(" ".join(cells))
    return Table(columns, rows, exported_at, row_sheets, problems)


def _read_csv(data: bytes, known: set[str]) -> list[list[str]]:
    texts: list[str] = []
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp950", "big5hkscs", "gb18030"]
    for encoding in encodings:
        try:
            texts.append(data.decode(encoding))
        except UnicodeDecodeError:
            continue
        if encoding == "utf-8-sig":
            break
    if not texts:
        raise ImportRefused("unknown_encoding", "The text is neither UTF-8, Big5 nor GB18030")

    # Big5 and GB18030 share most byte pairs; the right one shows known column names.
    text = texts[0]
    most_names = -1
    for candidate in texts:
        names = 0
        for line in candidate.splitlines()[:HEADER_WITHIN]:
            names = max(names, len({normal(c) for c in re.split(r"[,;\t]", line)} & known))
        if names > most_names:
            text, most_names = candidate, names

    beginning = "\n".join(text.splitlines()[:HEADER_WITHIN])
    delimiter = max(",;\t", key=beginning.count)
    rows: list[list[str]] = []
    try:
        for cells in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            rows.append(_clean_row(cells[:MAX_COLUMNS]))
            if len(rows) > 2 * MAX_ROWS:
                raise ImportRefused("too_many_rows", f"The file has more than {MAX_ROWS} rows")
    except csv.Error as error:
        raise ImportRefused("not_readable", "The file is not a readable CSV file") from error
    return rows


def _read_xlsx(data: bytes) -> list[tuple[str, list[list[str]]]]:
    # A small file that unpacks to a huge one is refused before anything is unpacked.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            unpacked = sum(entry.file_size for entry in archive.infolist())
    except zipfile.BadZipFile as error:
        raise ImportRefused("not_readable", "The file is not a readable Excel file") from error
    if unpacked > MAX_UNPACKED_BYTES:
        raise ImportRefused("file_too_large", "The unpacked Excel file is too large")

    sheets: list[tuple[str, list[list[str]]]] = []
    filled_rows = 0
    try:
        # data_only: the stored results of formulas; nothing is calculated here.
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        for sheet in book.worksheets:
            sheet.reset_dimensions()  # the size a file claims is not trusted
            rows: list[list[str]] = []
            for cells in sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True):
                row = _clean_row([_excel_text(value) for value in cells])
                rows.append(row)
                if row:
                    filled_rows += 1
                if filled_rows > MAX_ROWS + HEADER_WITHIN:
                    raise ImportRefused("too_many_rows", f"The file has more than {MAX_ROWS} rows")
            sheets.append((sheet.title, rows))
        book.close()
    except ImportRefused:
        raise
    except Exception as error:  # openpyxl raises many kinds of errors for a broken file
        raise ImportRefused("not_readable", "The file is not a readable Excel file") from error
    return sheets


def _excel_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.hour or value.minute:
            return value.strftime("%Y-%m-%d %H:%M")
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        # Excel keeps 15 digits; more of them are noise such as 0.30000000000000004.
        return format(Decimal(format(value, ".15g")), "f")
    return str(value)


def _clean_row(cells: list[str]) -> list[str]:
    row: list[str] = []
    for cell in cells:
        text = unicodedata.normalize("NFKC", cell).strip()
        # ="0012" is how exports keep Excel from dropping zeros; it is taken as text.
        protected = re.fullmatch(r'="([^"]*)"', text)
        if protected:
            text = protected.group(1).strip()
        row.append(text)
    while row and not row[-1]:
        row.pop()
    return row


def parse_date(text: str) -> date | None:
    """2027/1/8, 2027-01-08, 20270108, 116/01/08 or 1160108 (ROC). None: not certain."""
    text = re.sub(r"[ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?$", "", text.strip())
    text = re.sub(r"^民[國国]\s*", "", text)
    match = re.fullmatch(r"([0-9]{3,4})([/.-])([0-9]{1,2})\2([0-9]{1,2})", text)
    if match:
        year, month, day = match.group(1), match.group(3), match.group(4)
    else:
        match = re.fullmatch(r"([0-9]{3,4})\s*年\s*([0-9]{1,2})\s*月\s*([0-9]{1,2})\s*日", text)
        if not match:
            match = re.fullmatch(r"([0-9]{4}|1[0-9]{2})([0-9]{2})([0-9]{2})", text)
        if not match:
            return None
        year, month, day = match.group(1), match.group(2), match.group(3)
    full_year = int(year)
    if len(year) == 3:
        full_year += 1911
    if not 2000 <= full_year <= 2100:  # 1900 and 9999 stand for "no date" in many systems
        return None
    try:
        return date(full_year, int(month), int(day))
    except ValueError:
        return None


def parse_number(text: str) -> Decimal | None:
    """1100, 1,100.5, -3 or 3- (a minus behind the number). Six decimals are kept."""
    match = re.fullmatch(r"([+-]?)([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(\.[0-9]+)?(-?)", text)
    if not match or (match.group(1) and match.group(4)):
        return None
    number = Decimal(match.group(2).replace(",", "") + (match.group(3) or ""))
    if match.group(1) == "-" or match.group(4) == "-":
        number = -number
    if number != round(number, 6):
        number = round(number, 6)
    return number


def _export_time(title: str) -> datetime | None:
    found = re.search(
        r"(?:列印|匯出|製表|產生|轉出|打印|导出|制表|生成|print|export|created)\D*"
        r"([0-9]{3,4}[/.-][0-9]{1,2}[/.-][0-9]{1,2}|[0-9]{3,4}年[0-9]{1,2}月[0-9]{1,2}日)"
        r"\D{0,8}(?:([0-9]{1,2}):([0-9]{2}))?",
        title,
        re.IGNORECASE,
    )
    if not found:
        return None
    day = parse_date(found.group(1))
    if day is None or not found.group(2):  # a day without a time is not an export time
        return None
    hour, minute = int(found.group(2)), int(found.group(3))
    if hour > 23 or minute > 59:
        return None
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TAIPEI)
