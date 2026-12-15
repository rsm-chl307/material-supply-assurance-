"""Shipments and shipment lines: the logistics tracking core (PROJECT_SCOPE.md §4, §6).

Detailed logistics *events* are defined later in ``packages/logistics-contracts`` (P5).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from domain_contracts.base import EntityId, Quantity, Record, UnLocode

ImoNumber = Annotated[str, StringConstraints(pattern=r"^[0-9]{7}$")]


class TransportMode(StrEnum):
    OCEAN = "OCEAN"
    AIR = "AIR"
    TRUCK = "TRUCK"


class EtaStage(StrEnum):
    """The six ETA stages (PROJECT_SCOPE.md §6.2)."""

    SUPPLIER_MANUFACTURING = "SUPPLIER_MANUFACTURING"
    ORIGIN_INLAND = "ORIGIN_INLAND"
    EXPORT_CUSTOMS = "EXPORT_CUSTOMS"
    MAIN_CARRIAGE = "MAIN_CARRIAGE"
    IMPORT_CUSTOMS = "IMPORT_CUSTOMS"
    DESTINATION_INLAND = "DESTINATION_INLAND"


class ShipmentStatus(StrEnum):
    PLANNED = "PLANNED"
    BOOKED = "BOOKED"
    DEPARTED_ORIGIN = "DEPARTED_ORIGIN"
    ARRIVED_DISCHARGE_PORT = "ARRIVED_DISCHARGE_PORT"
    IMPORT_CLEARED = "IMPORT_CLEARED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class Shipment(Record):
    """A shipment. A vessel link is allowed only with a document-backed reference:
    a vessel track is not proof that this shipment was aboard (Vessel != Shipment)."""

    shipment_id: EntityId
    supplier_id: EntityId
    destination_plant_id: EntityId
    mode: TransportMode
    status: ShipmentStatus
    port_of_loading: UnLocode | None = None
    port_of_discharge: UnLocode | None = None
    bill_of_lading_no: str | None = Field(default=None, min_length=1)
    booking_no: str | None = Field(default=None, min_length=1)
    vessel_imo: ImoNumber | None = None
    voyage_no: str | None = Field(default=None, min_length=1)
    vessel_link_reference: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _vessel_link_needs_document(self) -> Self:
        if self.vessel_imo is not None:
            if self.mode is not TransportMode.OCEAN:
                raise ValueError("vessel_imo is only valid for OCEAN shipments")
            if self.vessel_link_reference is None:
                raise ValueError(
                    "vessel_imo needs vessel_link_reference (B/L, booking or carrier event); "
                    "vessel data alone does not link a shipment"
                )
        return self


class ShipmentLine(Record):
    """One PO line may be split across several shipment lines (partial deliveries)."""

    shipment_line_id: EntityId
    shipment_id: EntityId
    po_line_id: EntityId
    shipped: Quantity
