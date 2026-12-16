"""Labelled stage-duration and scenario assumptions (P2-WP4).

Every parameter carries a basis label. Almost all are ASSUMPTION: the Stage 1 research
(docs/validation/TECHNICAL_FEASIBILITY_REPORT.md §4) found no public shipment-level duration
data for any stage, only aggregate proxies. Where a proxy informed the chosen range it is listed
in ``informed_by``; that does not make the parameter observed.

PUBLIC_PROXY (generator 0.2.0, T2b): ``scenario.port_disruption_length`` only, from the MPB 99641
vessel-arrival history (docs/research/logistics/MPB_99641_CALIBRATION.md). Not calibrated, with
reasons: the Lunar New Year closure (origin-side factory closure, not observed in Taiwan arrival
data; only 2 usable years after the ADR-026 low-volume exclusion) and vessel port stay (not
modelled by the generator).

No correlation coefficients are used. Dependence between shipments is produced only by explicit
shared drivers (origin holiday closures, port-disruption windows), as recommended in TFR §4.3.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import StrEnum

from domain_contracts.logistics import TransportMode
from domain_contracts.master import MaterialFamily

TFR = "docs/validation/TECHNICAL_FEASIBILITY_REPORT.md"


class Basis(StrEnum):
    ASSUMPTION = "ASSUMPTION"
    PUBLIC_PROXY = "PUBLIC_PROXY"


@dataclass(frozen=True, slots=True)
class Triangular:
    """Triangular(low, mode, high). Unit is days unless stated (fraction / multiplier)."""

    key: str
    low: float
    mode: float
    high: float
    rationale: str
    unit: str = "days"
    basis: Basis = Basis.ASSUMPTION
    informed_by: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not 0 <= self.low <= self.mode <= self.high:
            raise ValueError(f"{self.key}: need 0 <= low <= mode <= high")
        if not self.rationale.strip():
            raise ValueError(f"{self.key}: rationale required")
        if self.basis is Basis.PUBLIC_PROXY and not self.informed_by:
            raise ValueError(f"{self.key}: PUBLIC_PROXY parameter needs a source")

    def sample(self, rng: random.Random) -> float:
        if self.low == self.high:
            return self.low
        return rng.triangular(self.low, self.high, self.mode)


def _t(
    key: str, low: float, mode: float, high: float, why: str, *src: str, unit: str = "days"
) -> Triangular:
    return Triangular(key, low, mode, high, why, unit=unit, informed_by=tuple(src))


_NO_DATA = "no public shipment-level data found (TFR §4.2); assumed range"

# Lanes: origin country -> (ocean ports of loading, airport city code, ocean transit to Taiwan).
ORIGIN_LANES: dict[str, tuple[tuple[str, ...], str]] = {
    "CN": (("CNSHA", "CNNGB", "CNSZX", "CNXMN"), "CNSHA"),
    "VN": (("VNSGN", "VNHPH"), "VNSGN"),
    "MY": (("MYPKG", "MYTPP"), "MYKUL"),
    "TH": (("THLCH",), "THBKK"),
}
# Taiwan discharge ports (UN/LOCODE) and the air gateway.
TW_OCEAN_PORTS: tuple[str, ...] = ("TWKHH", "TWTXG", "TWKEL")
TW_AIR_GATEWAY = "TWTPE"

_ASSUMPTIONS: tuple[Triangular, ...] = (
    # Stage 1 — supplier manufacturing, by family
    _t("mfg.SOLAR_GLASS", 10, 14, 28, _NO_DATA + "; tempering/coating batch cycle"),
    _t("mfg.ENCAPSULANT_FILM", 6, 10, 21, _NO_DATA + "; extrusion campaign cycle"),
    _t("mfg.ALUMINUM_FRAME", 10, 15, 30, _NO_DATA + "; extrusion + anodising"),
    _t("mfg.TOPCON_CELL", 7, 12, 25, _NO_DATA + "; cell line allocation"),
    _t("mfg.JUNCTION_BOX", 8, 14, 25, _NO_DATA + "; assembly + potting"),
    _t(
        "supplier.reliability_factor",
        0.85,
        1.0,
        1.45,
        "per-supplier multiplier on manufacturing time; supplier heterogeneity is assumed",
        unit="multiplier",
    ),
    _t("booking_lead", 2, 3, 6, "booking made this many days before cargo ready; assumed"),
    # Stage 2 — origin inland
    _t("origin_inland", 0.5, 1.5, 4, "no official China/SEA trucking transit dataset (TFR §4.1)"),
    # Stage 3 — export customs (incl. waiting for CY cut-off)
    _t(
        "export_customs.OCEAN",
        0.5,
        1.5,
        4,
        "includes CY cut-off wait; national aggregate is far shorter and not comparable",
        "GACC overall export clearance 1.83 h (2021, via People's Daily) — TFR §4.1",
    ),
    _t("export_customs.AIR", 0.2, 0.5, 1.5, _NO_DATA),
    # Stage 4 — main carriage
    _t("main_carriage.OCEAN.CN", 2.5, 4, 8, "intra-Asia short sea; carrier schedules UNVERIFIED"),
    _t("main_carriage.OCEAN.VN", 4, 6, 11, "intra-Asia; carrier schedules UNVERIFIED"),
    _t("main_carriage.OCEAN.MY", 5, 7, 13, "intra-Asia; carrier schedules UNVERIFIED"),
    _t("main_carriage.OCEAN.TH", 5, 8, 14, "intra-Asia; carrier schedules UNVERIFIED"),
    _t("main_carriage.AIR", 0.5, 1.2, 3, "schedule + handling buffer; no public transit data"),
    # Stage 5 — import customs (Taiwan)
    _t(
        "import_customs.OCEAN",
        0.5,
        1.5,
        5,
        "no Taiwan clearance-time statistic or C1/C2/C3 share found (TFR §4.2); mixture assumed",
        "Taiwan Customs C1/C2/C3 channel definitions — TFR §4.1",
    ),
    _t("import_customs.AIR", 0.2, 0.7, 3, "as ocean; air clearance assumed faster"),
    # Stage 6 — destination inland (port dwell + haul)
    _t(
        "destination_inland.OCEAN",
        1,
        2.5,
        7.5,
        "port dwell bounded by carrier free time + short haul",
        "Maersk Taiwan import free time 8 days (dry) — TFR §4.1",
        "MOTC Motor Freight Survey 2023 avg haul 65.8 km — TFR §4.1",
    ),
    _t("destination_inland.AIR", 0.2, 0.5, 1.5, "airport to plant; assumed"),
    # Available-to-Use: IQC and QA (no public data at all)
    _t("iqc.SOLAR_GLASS", 0.5, 1, 3, "synthetic / expert-assumption only (TFR §4.1)"),
    _t("iqc.ENCAPSULANT_FILM", 0.5, 1.5, 4, "synthetic; lab tests (e.g. gel content) assumed"),
    _t("iqc.ALUMINUM_FRAME", 0.3, 0.8, 2, "synthetic / expert-assumption only"),
    _t("iqc.TOPCON_CELL", 0.5, 1.5, 4, "synthetic; electrical binning check assumed"),
    _t("iqc.JUNCTION_BOX", 0.3, 0.8, 2.5, "synthetic / expert-assumption only"),
    _t("qa_release", 0.1, 0.5, 2, "synthetic / expert-assumption only"),
    # Scenario magnitudes (injected exceptions)
    _t("scenario.supplier_delay", 3, 7, 21, "injected manufacturing delay; assumed"),
    _t("scenario.partial_shipment_remainder", 5, 10, 21, "remainder ready later; assumed"),
    _t("scenario.shipment_delay", 2, 4, 10, "rollover / blank sailing / weather; assumed"),
    _t("scenario.customs_hold", 2, 4, 12, "document or inspection hold; assumed"),
    Triangular(
        "scenario.port_disruption_length",
        1,
        2,
        4,
        "window length from national container-arrival dip episodes 2020-2026 (low-volume "
        "months excluded, ADR-026); vessel arrivals proxy port conditions, not cargo delay. "
        "Was ASSUMPTION 2-4-9 in generator 0.1.0",
        basis=Basis.PUBLIC_PROXY,
        informed_by=(
            "MPB dataset 99641 (data.gov.tw), docs/research/logistics/MPB_99641_CALIBRATION.md "
            "§1: 18 episodes at threshold 0.6, length 1/2/3 d (min/P50/max), 1-4 d over "
            "thresholds 0.5-0.7",
        ),
    ),
    _t("scenario.partial_receipt_gap", 0.5, 2, 6, "second delivery of the same line; assumed"),
    _t("scenario.iqc_retest_gap", 1, 2, 5, "re-sampling and retest; assumed"),
    _t("scenario.qa_release_delay", 2, 5, 14, "release held for review; assumed"),
    # Fractions / multipliers
    _t(
        "fraction.partial_shipment_first",
        0.4,
        0.6,
        0.85,
        "share shipped first; assumed",
        unit="fraction",
    ),
    _t(
        "fraction.partial_receipt_first",
        0.5,
        0.7,
        0.9,
        "share received first; assumed",
        unit="fraction",
    ),
    _t(
        "fraction.nonconformance_reject",
        0.03,
        0.1,
        0.3,
        "rejected share at IQC; assumed",
        unit="fraction",
    ),
    _t(
        "order.quantity_factor",
        0.95,
        1.05,
        1.2,
        "order quantity relative to demand over the order interval; assumed",
        unit="multiplier",
    ),
)


class AssumptionSet:
    def __init__(self, items: tuple[Triangular, ...] = _ASSUMPTIONS) -> None:
        keys = [a.key for a in items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate assumption keys")
        self._items = {a.key: a for a in items}

    def __getitem__(self, key: str) -> Triangular:
        return self._items[key]

    def items(self) -> tuple[Triangular, ...]:
        return tuple(self._items[k] for k in sorted(self._items))

    def mfg(self, family: MaterialFamily) -> Triangular:
        return self[f"mfg.{family.value}"]

    def iqc(self, family: MaterialFamily) -> Triangular:
        return self[f"iqc.{family.value}"]

    def main_carriage(self, mode: TransportMode, country: str) -> Triangular:
        if mode is TransportMode.AIR:
            return self["main_carriage.AIR"]
        return self[f"main_carriage.OCEAN.{country}"]

    def by_mode(self, prefix: str, mode: TransportMode) -> Triangular:
        return self[f"{prefix}.{mode.value}"]


DEFAULT_ASSUMPTIONS = AssumptionSet()
