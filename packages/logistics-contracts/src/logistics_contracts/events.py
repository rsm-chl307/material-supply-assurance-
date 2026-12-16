"""Source-preserving event envelope; no provider parsing or ETA logic lives here."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from domain_contracts.base import ContractModel, EntityId, UnLocode
from domain_contracts.logistics import ImoNumber
from domain_contracts.provenance import Provenance

SCHEMA_VERSION = "0.1.0"
SourceToken = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class SubjectScope(StrEnum):
    VESSEL_CALL = "VESSEL_CALL"
    SHIPMENT = "SHIPMENT"
    SHIPMENT_LINE = "SHIPMENT_LINE"


class EventTimeType(StrEnum):
    PLN = "PLN"
    EST = "EST"
    ACT = "ACT"


class NormalizedEventType(StrEnum):
    PORT_SIGNAL = "PORT_SIGNAL"
    PORT_BERTH = "PORT_BERTH"
    PORT_ENTRY_REPORTED = "PORT_ENTRY_REPORTED"
    PORT_EXIT_REPORTED = "PORT_EXIT_REPORTED"
    GOODS_RECEIPT = "GOODS_RECEIPT"
    QA_RELEASE = "QA_RELEASE"
    OTHER = "OTHER"


class EventSubject(ContractModel):
    """A public vessel call is not evidence of a shipment relationship."""

    scope: SubjectScope
    vessel_call_id: SourceToken | None = None
    vessel_imo: ImoNumber | None = None
    shipment_id: EntityId | None = None
    shipment_line_id: EntityId | None = None
    vessel_link_reference: SourceToken | None = None

    @model_validator(mode="after")
    def _check_scope(self) -> Self:
        if self.scope is SubjectScope.VESSEL_CALL:
            if self.vessel_call_id is None:
                raise ValueError("VESSEL_CALL needs vessel_call_id")
            if self.shipment_id or self.shipment_line_id or self.vessel_link_reference:
                raise ValueError("vessel event cannot assert a shipment link")
        elif self.scope is SubjectScope.SHIPMENT:
            if self.shipment_id is None or self.shipment_line_id is not None:
                raise ValueError("SHIPMENT needs shipment_id and no shipment_line_id")
            if (self.vessel_call_id or self.vessel_imo) and self.vessel_link_reference is None:
                raise ValueError("shipment vessel link needs vessel_link_reference")
        else:
            if self.shipment_id is None or self.shipment_line_id is None:
                raise ValueError("SHIPMENT_LINE needs shipment_id and shipment_line_id")
            if (self.vessel_call_id or self.vessel_imo) and self.vessel_link_reference is None:
                raise ValueError("shipment-line vessel link needs vessel_link_reference")
        if (
            self.scope is not SubjectScope.VESSEL_CALL
            and self.vessel_link_reference
            and self.vessel_call_id is None
            and self.vessel_imo is None
        ):
            raise ValueError("vessel_link_reference needs vessel_call_id or vessel_imo")
        return self


class LogisticsEvent(ContractModel):
    """One source event revision. ``event_at`` exists only with an explicit time basis."""

    schema_version: Literal["0.1.0"] = "0.1.0"
    provider_id: SourceToken
    dataset_id: SourceToken
    source_record_id: SourceToken
    source_event_code: SourceToken
    normalized_type: NormalizedEventType
    time_type: EventTimeType
    subject: EventSubject
    raw_time: SourceToken
    event_at: AwareDatetime | None = None
    time_basis: SourceToken | None = None
    location: UnLocode | None = None
    revision: int = Field(default=1, ge=1)
    provenance: Provenance

    @model_validator(mode="after")
    def _check_semantics(self) -> Self:
        if (self.event_at is None) != (self.time_basis is None):
            raise ValueError("event_at and time_basis must be supplied together")
        if self.subject.scope is SubjectScope.VESSEL_CALL and self.normalized_type in {
            NormalizedEventType.GOODS_RECEIPT,
            NormalizedEventType.QA_RELEASE,
        }:
            raise ValueError("facility receipt and QA release need a shipment subject")
        if (
            self.subject.scope is not SubjectScope.VESSEL_CALL
            and self.normalized_type
            in {
                NormalizedEventType.PORT_SIGNAL,
                NormalizedEventType.PORT_BERTH,
                NormalizedEventType.PORT_ENTRY_REPORTED,
                NormalizedEventType.PORT_EXIT_REPORTED,
            }
            and self.subject.vessel_link_reference is None
        ):
            raise ValueError("shipment port event needs document-backed vessel link")
        if self.provenance.source_reference is None and self.provenance.generated_by is None:
            raise ValueError("event needs provenance source or generator")
        if self.provenance.lineage_for("raw_time") is None:
            raise ValueError("raw_time needs field lineage")
        if self.event_at is not None and self.provenance.lineage_for("event_at") is None:
            raise ValueError("event_at needs field lineage")
        return self

    @property
    def idempotency_key(self) -> str:
        """Stable across time corrections; revision is checked separately."""

        identity = [
            self.provider_id,
            self.dataset_id,
            self.source_record_id,
            self.source_event_code,
            self.time_type.value,
            self.subject.scope.value,
            self.subject.vessel_call_id,
            self.subject.shipment_id,
            self.subject.shipment_line_id,
        ]
        encoded = json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


def validate_event_batch(events: list[LogisticsEvent]) -> None:
    """Reject duplicate revisions; prior revisions may have arrived in earlier batches."""

    seen: dict[tuple[str, int], LogisticsEvent] = {}
    for event in events:
        key = (event.idempotency_key, event.revision)
        if key in seen:
            raise ValueError(f"duplicate event revision: {key[0]} revision {key[1]}")
        seen[key] = event
