from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path

import pytest

from conftest import (
    HEADER,
    IMO_A,
    IMO_B,
    ods_cell,
    ods_row,
    pad,
    plain_cells,
    row,
    write_csv,
    write_ods,
)
from logistics_collector.providers.mpb.model import TAIWAN_TZ, FileIssueCode, IssueCode
from logistics_collector.providers.mpb.reader import (
    imo_check_digit_ok,
    month_from_name,
    parse_date,
    parse_time,
    read_mpb_file,
)

# ---------------------------------------------------------------- parsing primitives


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0830", time(8, 30)),
        ("2359", time(23, 59)),
        ("083015", time(8, 30, 15)),
        ("07:28", time(7, 28)),
        ("7:05", time(7, 5)),
        ("07:28:09", time(7, 28, 9)),
        ("2400", None),
        ("949", None),
        ("49", None),
        ("0860", None),
        ("ab12", None),
        ("", None),
    ],
)
def test_parse_time(text: str, expected: time | None) -> None:
    assert parse_time(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("20240110", date(2024, 1, 10)),
        ("20240229", date(2024, 2, 29)),
        ("20230229", None),
        ("2024011", None),
        ("2024-01-10", None),
        ("3-2月", None),
    ],
)
def test_parse_date(text: str, expected: date | None) -> None:
    assert parse_date(text) == expected


def test_imo_check_digit() -> None:
    assert imo_check_digit_ok(IMO_A)
    assert imo_check_digit_ok(IMO_B)
    assert not imo_check_digit_ok("9074728")
    assert not imo_check_digit_ok("#V18186")
    assert not imo_check_digit_ok("90747290")


def test_month_from_name() -> None:
    assert month_from_name("2021-08.csv") == "2021-08"
    with pytest.raises(ValueError):
        month_from_name("latest.csv")


# ---------------------------------------------------------------- CSV


def test_csv_cp950_padded_cells_keep_raw_and_parse(tmp_path: Path) -> None:
    r = row()
    r[0] = pad("BR3455")
    r[7] = pad("全貨櫃船")
    r[13], r[14] = pad("20240110"), pad("0830")
    path = write_csv(tmp_path / "2024-01.csv", [r])

    f = read_mpb_file(path)

    assert f.detected_format == "csv"
    assert f.encoding == "cp950"
    assert f.file_issues == []
    assert f.header == HEADER
    (call,) = f.calls
    assert call.raw_value("call_sign") == pad("BR3455")  # raw value kept verbatim
    assert call.call_sign == "BR3455"
    assert call.ship_type == "全貨櫃船"
    assert call.arrival == datetime(2024, 1, 10, 8, 30, tzinfo=TAIWAN_TZ)
    assert call.departure == datetime(2024, 1, 11, 10, 30, tzinfo=TAIWAN_TZ)
    assert call.arrival is not None and call.arrival.utcoffset() is not None
    assert call.stay_hours == pytest.approx(26.0)
    assert call.imo_valid and call.mmsi_valid
    assert call.issues == ()
    assert call.row_number == 2
    assert call.source_month == "2024-01"


def test_csv_reports_row_problems_without_fixing(tmp_path: Path) -> None:
    rows = [
        row(arr_time=""),  # missing arrival time
        row(dep_date="", dep_time=""),  # arrival only
        row(arr_time="949"),  # leading zero lost: not guessed
        row(arr_date="20240111", arr_time="1200", dep_date="20240111", dep_time="0800"),
        row(imo="9074728", mmsi="56444000"),  # bad IMO check digit, 8-digit MMSI
        row(imo="#V18186"),
        row(arr_date="20240230"),
    ]
    f = read_mpb_file(write_csv(tmp_path / "2024-01.csv", rows))
    codes = [{i.code for i in c.issues} for c in f.calls]

    assert codes[0] == {IssueCode.MISSING_ARRIVAL_TIME}
    assert f.calls[0].arrival is None and f.calls[0].raw_value("arrival_date") == "20240110"
    assert codes[1] == {IssueCode.MISSING_DEPARTURE_DATE, IssueCode.MISSING_DEPARTURE_TIME}
    assert codes[2] == {IssueCode.UNPARSEABLE_TIME}
    assert f.calls[2].raw_value("arrival_time") == "949"
    assert codes[3] == {IssueCode.DEPARTURE_BEFORE_ARRIVAL}
    assert f.calls[3].stay_hours == pytest.approx(-4.0)  # kept, flagged
    assert codes[4] == {IssueCode.INVALID_IMO, IssueCode.INVALID_MMSI}
    assert not f.calls[4].imo_valid and f.calls[4].imo == "9074728"
    assert codes[5] == {IssueCode.INVALID_IMO}
    assert codes[6] == {IssueCode.UNPARSEABLE_DATE}


def test_csv_decode_error_and_column_count(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "2024-01.csv",
        [row(), row()[:10]],
        raw_suffix=b"\xff\xfe," + ",".join(row()[1:]).encode("cp950") + b"\r\n",
    )
    f = read_mpb_file(path)
    assert len(f.calls) == 3
    assert IssueCode.COLUMN_COUNT in {i.code for i in f.calls[1].issues}
    assert IssueCode.DECODE_ERROR in {i.code for i in f.calls[2].issues}


def test_csv_utf8_bom_and_extension_mismatch(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "2026-09.ods", [row()], encoding="utf-8", bom=True)
    f = read_mpb_file(path)
    assert f.detected_format == "csv"
    assert f.encoding == "utf-8-sig"
    codes = {c for c, _ in f.file_issues}
    assert codes == {FileIssueCode.UTF8_BOM, FileIssueCode.EXTENSION_MISMATCH}
    assert f.header == HEADER  # BOM not glued to the first header cell
    assert f.calls[0].ship_type == "全貨櫃船"


def test_csv_header_mismatch_and_blank_rows(tmp_path: Path) -> None:
    header = list(HEADER)
    header[10] = "航線名稱"
    path = write_csv(tmp_path / "2024-01.csv", [row(), [""] * 17, [" "] * 17], header=header)
    f = read_mpb_file(path)
    assert {c for c, _ in f.file_issues} == {FileIssueCode.HEADER_MISMATCH}
    assert f.blank_rows == 2
    assert len(f.calls) == 1
    assert f.calls[0].route is None
    assert f.calls[0].raw_value("route") is None  # unknown column not mapped


# ---------------------------------------------------------------- ODS


def test_ods_cells_spaces_repeats_and_time_cells(tmp_path: Path) -> None:
    values = row(call_sign="X", dep_time="")
    cells = plain_cells(values)
    cells[0] = (
        '<table:table-cell office:value-type="string"><text:p>BR3455<text:s text:c="4"/></text:p></table:table-cell>'  # noqa: E501
    )
    cells[3] = ods_cell(IMO_B, "float", f' office:value="{IMO_B}"')
    cells[14] = ods_cell("07:28", "time", ' office:time-value="PT07H28M00S"')
    cells = cells[:16]  # departure time empty and trailing: ODS stores nothing
    repeated = ods_row(cells).replace(
        "<table:table-row>", '<table:table-row table:number-rows-repeated="2">'
    )
    path = write_ods(tmp_path / "2020-01.ods", [repeated])

    f = read_mpb_file(path)

    assert f.detected_format == "ods" and f.file_issues == []
    assert len(f.calls) == 2  # non-empty repeated row expanded; filler rows skipped
    assert [c.row_number for c in f.calls] == [2, 3]
    call = f.calls[0]
    assert call.raw_value("call_sign") == "BR3455    "
    assert call.call_sign == "BR3455"
    assert call.imo == IMO_B and call.imo_valid
    assert call.arrival == datetime(2024, 1, 10, 7, 28, tzinfo=TAIWAN_TZ)
    assert call.departure is None
    assert {i.code for i in call.issues} == {IssueCode.MISSING_DEPARTURE_TIME}  # no COLUMN_COUNT


def test_ods_interior_blank_and_hhmmss(tmp_path: Path) -> None:
    values = row(imo="", arr_time="083015", dep_time="101500")
    path = write_ods(tmp_path / "2020-11.ods", [ods_row(plain_cells(values))])
    (call,) = read_mpb_file(path).calls
    assert call.imo is None
    assert call.origin_port == "上海"  # columns after the blank stay aligned
    assert call.arrival == datetime(2024, 1, 10, 8, 30, 15, tzinfo=TAIWAN_TZ)
    assert call.issues == ()


def test_ods_spreadsheet_date_coercion_reported(tmp_path: Path) -> None:
    cells = plain_cells(row())
    cells[0] = ods_cell("3-2月", "date", ' office:date-value="2021-02-03"')
    path = write_ods(tmp_path / "2021-02.ods", [ods_row(cells)])
    (call,) = read_mpb_file(path).calls
    assert call.call_sign == "3-2月"
    (issue,) = call.issues
    assert issue.code is IssueCode.SPREADSHEET_COERCED and issue.field == "call_sign"


def test_ods_named_csv_without_mimetype(tmp_path: Path) -> None:
    path = write_ods(tmp_path / "2023-05.csv", [ods_row(plain_cells(row()))], mimetype=False)
    f = read_mpb_file(path)
    assert f.detected_format == "ods"
    assert {c for c, _ in f.file_issues} == {
        FileIssueCode.EXTENSION_MISMATCH,
        FileIssueCode.NO_MIMETYPE,
    }
    assert len(f.calls) == 1


def test_ods_only_first_table_is_read(tmp_path: Path) -> None:
    path = write_ods(tmp_path / "2020-01.ods", [ods_row(plain_cells(row()))])
    f = read_mpb_file(path)
    assert all(c.call_sign != "ignored" for c in f.calls)
    assert len(f.calls) == 1


def test_unreadable_zip_reported(tmp_path: Path) -> None:
    import zipfile

    path = tmp_path / "2020-01.ods"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
    f = read_mpb_file(path)
    assert {c for c, _ in f.file_issues} == {FileIssueCode.UNREADABLE}
    assert f.calls == []


def _raw_ods(path: Path, content: str) -> Path:
    import zipfile

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        zf.writestr("content.xml", content)
    return path


def test_ods_entity_expansion_rejected(tmp_path: Path) -> None:
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaaaaaaaa">'
        '<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]><d>&b;</d>'
    )
    f = read_mpb_file(_raw_ods(tmp_path / "2020-01.ods", bomb))
    assert {c for c, _ in f.file_issues} == {FileIssueCode.UNREADABLE}
    assert f.calls == []


def test_ods_malformed_xml_rejected(tmp_path: Path) -> None:
    f = read_mpb_file(_raw_ods(tmp_path / "2020-01.ods", "<not-closed>"))
    assert {c for c, _ in f.file_issues} == {FileIssueCode.UNREADABLE}


def test_ods_huge_non_empty_repeat_rejected(tmp_path: Path) -> None:
    cells = plain_cells(row())
    big = ods_row(cells).replace(
        "<table:table-row>", '<table:table-row table:number-rows-repeated="1000000">'
    )
    f = read_mpb_file(write_ods(tmp_path / "2020-01.ods", [big]))
    assert {c for c, _ in f.file_issues} == {FileIssueCode.UNREADABLE}
    assert f.calls == []
