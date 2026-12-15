"""Deterministic classification of MPB ship types and origin ports for profiling.

The groupings are this project's analytical choice, not part of the published dataset.
They are documented in the profile report and kept here so they are versioned and tested.
"""

from __future__ import annotations

from enum import StrEnum


class ShipGroup(StrEnum):
    CONTAINER = "CONTAINER"
    DRY_BULK = "DRY_BULK"
    GENERAL_CARGO = "GENERAL_CARGO"
    RO_RO = "RO_RO"
    TANKER = "TANKER"
    PASSENGER_LEISURE = "PASSENGER_LEISURE"
    SERVICE_OTHER = "SERVICE_OTHER"
    UNKNOWN = "UNKNOWN"


#: Groups that carry commercial cargo and can be relevant to inbound materials.
CARGO_GROUPS: tuple[ShipGroup, ...] = (
    ShipGroup.CONTAINER,
    ShipGroup.DRY_BULK,
    ShipGroup.GENERAL_CARGO,
    ShipGroup.RO_RO,
    ShipGroup.TANKER,
)

SHIP_TYPE_GROUPS: dict[str, ShipGroup] = {
    # Container (full and semi container ships)
    "全貨櫃船": ShipGroup.CONTAINER,
    "半貨櫃船": ShipGroup.CONTAINER,
    "貨櫃輪": ShipGroup.CONTAINER,
    "貨櫃輪(有導槽)": ShipGroup.CONTAINER,
    "貨櫃船": ShipGroup.CONTAINER,
    # Dry bulk
    "散裝船": ShipGroup.DRY_BULK,
    "水泥專用船": ShipGroup.DRY_BULK,
    "煤礦專用船": ShipGroup.DRY_BULK,
    "礦砂船": ShipGroup.DRY_BULK,
    "木屑船": ShipGroup.DRY_BULK,
    "硫磺船": ShipGroup.DRY_BULK,
    "砂石船": ShipGroup.DRY_BULK,
    # General cargo / multipurpose / reefer
    "雜貨船": ShipGroup.GENERAL_CARGO,
    "多用途船": ShipGroup.GENERAL_CARGO,
    "貨船": ShipGroup.GENERAL_CARGO,
    "冷藏船": ShipGroup.GENERAL_CARGO,
    "冷凍船": ShipGroup.GENERAL_CARGO,
    "木材船": ShipGroup.GENERAL_CARGO,
    # Ro-ro and vehicle carriers
    "汽車船": ShipGroup.RO_RO,
    "駛上駛下貨船": ShipGroup.RO_RO,
    # Tankers and gas carriers
    "油輪": ShipGroup.TANKER,
    "油化船": ShipGroup.TANKER,
    "油品船": ShipGroup.TANKER,
    "化學液體船": ShipGroup.TANKER,
    "液化氣體船": ShipGroup.TANKER,
    "液化天然氣船": ShipGroup.TANKER,
    "液化石油氣船": ShipGroup.TANKER,
    # Passenger, ferries, leisure
    "客船": ShipGroup.PASSENGER_LEISURE,
    "高速客船": ShipGroup.PASSENGER_LEISURE,
    "客貨船": ShipGroup.PASSENGER_LEISURE,
    "載客小船": ShipGroup.PASSENGER_LEISURE,
    "駛上駛下高速客貨船": ShipGroup.PASSENGER_LEISURE,
    "渡船": ShipGroup.PASSENGER_LEISURE,
    "車輛渡船": ShipGroup.PASSENGER_LEISURE,
    "遊艇": ShipGroup.PASSENGER_LEISURE,
    "自用遊艇": ShipGroup.PASSENGER_LEISURE,
    "非自用遊艇": ShipGroup.PASSENGER_LEISURE,
    "自用動力帆船": ShipGroup.PASSENGER_LEISURE,
    "非自用動力帆船": ShipGroup.PASSENGER_LEISURE,
}


def ship_group(ship_type: str | None) -> ShipGroup:
    """Map a published ship type to a group; unlisted non-empty types are SERVICE_OTHER."""
    if ship_type is None:
        return ShipGroup.UNKNOWN
    return SHIP_TYPE_GROUPS.get(ship_type, ShipGroup.SERVICE_OTHER)


class OriginKind(StrEnum):
    TAIWAN_DOMESTIC = "TAIWAN_DOMESTIC"
    FOREIGN_NAMED = "FOREIGN_NAMED"
    FOREIGN_UNSPECIFIED = "FOREIGN_UNSPECIFIED"  # '... 其他港口' style country buckets
    MISSING = "MISSING"


#: Name prefixes of Taiwan ports and harbour areas seen in the data (incl. outlying islands).
TAIWAN_PORT_PREFIXES: tuple[str, ...] = (
    "基隆",
    "臺北",
    "台北",
    "臺中",
    "台中",
    "高雄",
    "安平",
    "臺南",
    "台南",
    "布袋",
    "麥寮",
    "花蓮",
    "和平",
    "蘇澳",
    "澎湖",
    "馬公",
    "金門",
    "馬祖",
    "南竿",
    "北竿",
    "東引",
    "東莒",
    "西莒",
    "小琉球",
    "綠島",
    "蘭嶼",
    "觀塘",
    "永安",
    "臺灣",
    "台灣",
    "龍門尖山",  # Penghu harbour area, published without the 澎湖 prefix in bilingual labels
)


#: Separators of the bilingual 'English‧中文' port labels used in part of the files.
_BILINGUAL_SEPARATORS = ("\u2027", "\uff0e", "\u30fb", "\u00b7")  # ‧ fullwidth-stop ・ ·


def is_bilingual_port(port: str | None) -> bool:
    return port is not None and any(s in port for s in _BILINGUAL_SEPARATORS)


def normalize_port(port: str | None) -> str | None:
    """Analysis label for a port: the Chinese part of 'English‧中文' labels, else as is.

    The raw value is kept on the record; this only merges spelling variants for counting.
    """
    if port is None:
        return None
    label = port
    for sep in _BILINGUAL_SEPARATORS:
        if sep in label:
            label = label.rsplit(sep, 1)[1]
    label = label.strip()
    return label or port.strip() or None


def origin_kind(port: str | None) -> OriginKind:
    """Classify an origin port (raw or normalized label)."""
    port = normalize_port(port)
    if port is None:
        return OriginKind.MISSING
    if port.startswith(TAIWAN_PORT_PREFIXES):
        return OriginKind.TAIWAN_DOMESTIC
    if "其他港口" in port:
        return OriginKind.FOREIGN_UNSPECIFIED
    return OriginKind.FOREIGN_NAMED
