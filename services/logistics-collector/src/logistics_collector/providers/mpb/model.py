"""Internal raw-record model for MPB dataset 99641 (monthly international commercial port calls).

This is **not** a shared contract. ``packages/logistics-contracts`` now defines shared
events (P5-WP1); nothing here may be consumed by another component. Records are vessel-level
port calls: a call says nothing about which shipment, if any, was aboard (Vessel != Shipment).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import StrEnum

#: UTC+08 assumption used by the historical MPB profile; the source time basis is VERIFY.
TAIWAN_TZ = timezone(timedelta(hours=8), "UTC+08:00")

PROVIDER = "mpb_99641"
EVIDENCE_CLASS = "REAL_OBSERVED"
LICENCE = "Open Government Data License v1 (attribution required)"

#: Source column headers (Traditional Chinese, as published) -> internal field name.
COLUMNS: dict[str, str] = {
    "船舶呼號": "call_sign",
    "英文名稱": "name_en",
    "中文名稱": "name_zh",
    "IMO號": "imo",
    "MMSI號": "mmsi",
    "船東": "owner",
    "船籍港": "port_of_registry",
    "船種": "ship_type",
    "船舶國籍": "flag",
    "危險品": "dangerous_goods",
    "航線": "route",
    "出發港": "origin_port",
    "目的港": "destination_port",
    "實際進港日": "arrival_date",
    "實際進港時間": "arrival_time",
    "實際出港日": "departure_date",
    "實際出港時間": "departure_time",
}
FIELDS: tuple[str, ...] = tuple(COLUMNS.values())


class IssueCode(StrEnum):
    """Row-level problems. Reported, never silently repaired."""

    DECODE_ERROR = "DECODE_ERROR"  # bytes not decodable in the detected encoding
    COLUMN_COUNT = "COLUMN_COUNT"  # row has more / fewer cells than the header
    MISSING_ARRIVAL_DATE = "MISSING_ARRIVAL_DATE"
    MISSING_ARRIVAL_TIME = "MISSING_ARRIVAL_TIME"
    MISSING_DEPARTURE_DATE = "MISSING_DEPARTURE_DATE"
    MISSING_DEPARTURE_TIME = "MISSING_DEPARTURE_TIME"
    UNPARSEABLE_DATE = "UNPARSEABLE_DATE"
    UNPARSEABLE_TIME = "UNPARSEABLE_TIME"
    DEPARTURE_BEFORE_ARRIVAL = "DEPARTURE_BEFORE_ARRIVAL"
    INVALID_IMO = "INVALID_IMO"  # not 7 digits, or IMO check digit fails
    INVALID_MMSI = "INVALID_MMSI"  # not 9 digits
    SPREADSHEET_COERCED = "SPREADSHEET_COERCED"  # ODS typed a text cell as date / number
    DUPLICATE_CALL = "DUPLICATE_CALL"  # set by dedup analysis, not by the reader


class FileIssueCode(StrEnum):
    EXTENSION_MISMATCH = "EXTENSION_MISMATCH"  # e.g. '.csv' file that is really ODS
    UTF8_BOM = "UTF8_BOM"  # CSV is UTF-8 with BOM instead of Big5 / cp950
    HEADER_MISMATCH = "HEADER_MISMATCH"  # header differs from the 17 published columns
    NO_MIMETYPE = "NO_MIMETYPE"  # ODS zip without the 'mimetype' member
    UNREADABLE = "UNREADABLE"


@dataclass(frozen=True, slots=True)
class RowIssue:
    code: IssueCode
    field: str | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class MpbPortCall:
    """One row of a 99641 monthly file: raw cell values plus parsed fields.

    ``raw`` keeps every cell exactly as read (padding included). Parsed text fields are
    stripped, with empty cells as ``None``. Datetimes are timezone-aware Taiwan local time.
    """

    source_file: str
    source_month: str  # 'YYYY-MM' of the monthly file, from the manifest / file name
    row_number: int  # 1-based physical row in the file (header = 1)
    raw: tuple[tuple[str, str], ...]  # (internal field name, raw cell text)
    call_sign: str | None
    name_en: str | None
    name_zh: str | None
    imo: str | None
    mmsi: str | None
    owner: str | None
    port_of_registry: str | None
    ship_type: str | None
    flag: str | None
    dangerous_goods: str | None
    route: str | None
    origin_port: str | None
    destination_port: str | None
    arrival: datetime | None
    departure: datetime | None
    issues: tuple[RowIssue, ...] = ()
    imo_valid: bool = False
    mmsi_valid: bool = False

    def raw_value(self, name: str) -> str | None:
        for key, value in self.raw:
            if key == name:
                return value
        return None

    def has(self, code: IssueCode) -> bool:
        return any(i.code is code for i in self.issues)

    @property
    def stay_hours(self) -> float | None:
        """Port stay (actual out - actual in) in hours, or None if either is missing."""
        if self.arrival is None or self.departure is None:
            return None
        return (self.departure - self.arrival).total_seconds() / 3600.0

    @property
    def vessel_key(self) -> str | None:
        """Identity used for duplicate detection: call sign, else valid IMO, else MMSI."""
        if self.call_sign:
            return "CS:" + self.call_sign.upper()
        if self.imo and self.imo_valid:
            return "IMO:" + self.imo
        if self.mmsi:
            return "MMSI:" + self.mmsi
        return None


@dataclass(slots=True)
class MpbFile:
    """Result of reading one monthly file."""

    source_file: str
    source_month: str
    detected_format: str  # 'csv' | 'ods'
    encoding: str | None  # CSV only: 'cp950' or 'utf-8-sig'
    header: tuple[str, ...]
    calls: list[MpbPortCall] = field(default_factory=list)
    file_issues: list[tuple[FileIssueCode, str]] = field(default_factory=list)
    blank_rows: int = 0
