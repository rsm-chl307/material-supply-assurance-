from __future__ import annotations

import pytest

from logistics_collector.providers.mpb.classify import (
    CARGO_GROUPS,
    OriginKind,
    ShipGroup,
    is_bilingual_port,
    normalize_port,
    origin_kind,
    ship_group,
)


@pytest.mark.parametrize(
    ("ship_type", "group"),
    [
        ("全貨櫃船", ShipGroup.CONTAINER),
        ("貨櫃輪(有導槽)", ShipGroup.CONTAINER),
        ("散裝船", ShipGroup.DRY_BULK),
        ("雜貨船", ShipGroup.GENERAL_CARGO),
        ("汽車船", ShipGroup.RO_RO),
        ("油化船", ShipGroup.TANKER),
        ("客船", ShipGroup.PASSENGER_LEISURE),
        ("運輸補給船", ShipGroup.SERVICE_OTHER),  # unlisted -> service/other
        (None, ShipGroup.UNKNOWN),
    ],
)
def test_ship_group(ship_type: str | None, group: ShipGroup) -> None:
    assert ship_group(ship_type) is group


def test_cargo_groups_exclude_non_cargo() -> None:
    assert ShipGroup.PASSENGER_LEISURE not in CARGO_GROUPS
    assert ShipGroup.SERVICE_OTHER not in CARGO_GROUPS


@pytest.mark.parametrize(
    ("port", "label", "kind"),
    [
        ("上海", "上海", OriginKind.FOREIGN_NAMED),
        ("Shanghai‧上海", "上海", OriginKind.FOREIGN_NAMED),
        ("Kaohsiung Harbor‧高雄港", "高雄港", OriginKind.TAIWAN_DOMESTIC),
        ("Lung-men\uff0e龍門尖山碼頭區", "龍門尖山碼頭區", OriginKind.TAIWAN_DOMESTIC),
        ("澎湖港龍門尖山碼頭區", "澎湖港龍門尖山碼頭區", OriginKind.TAIWAN_DOMESTIC),
        ("日本其他港口", "日本其他港口", OriginKind.FOREIGN_UNSPECIFIED),
        ("中華民國以外其他港口", "中華民國以外其他港口", OriginKind.FOREIGN_UNSPECIFIED),
        (None, None, OriginKind.MISSING),
    ],
)
def test_origin_normalization_and_kind(
    port: str | None, label: str | None, kind: OriginKind
) -> None:
    assert normalize_port(port) == label
    assert origin_kind(port) is kind


def test_bilingual_detection() -> None:
    assert is_bilingual_port("Hong Kong‧香港")
    assert not is_bilingual_port("香港")
    assert not is_bilingual_port(None)
