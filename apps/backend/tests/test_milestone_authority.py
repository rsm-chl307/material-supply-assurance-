"""P5-WP4 formal intake: fail-closed route and synthetic local persistence."""

from __future__ import annotations

import os
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from domain_contracts.base import Quantity, Unit
from domain_contracts.logistics import Shipment, ShipmentLine, ShipmentStatus, TransportMode
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import ActorKind
from msa_backend.factory import create_app
from msa_backend.milestone_authority import TrustedMilestoneContext, persist_milestones
from msa_backend.milestones import IntakeResult
from msa_backend.settings import Settings
from msa_backend.spec_authority import AuthorityError, Principal

APP_URL = os.environ.get("MSA_DATABASE_URL")
OWNER_URL = os.environ.get("MSA_MIGRATOR_DATABASE_URL")
needs_db = pytest.mark.skipif(not (APP_URL and OWNER_URL), reason="local DB opt-in")
NOW = datetime(2026, 12, 17, tzinfo=UTC)
EDITOR = Principal("editor-test", ActorKind.HUMAN, frozenset({"LOGISTICS_EDITOR"}))


def _fixture() -> tuple[TrustedMilestoneContext, dict[str, str]]:
    suffix = uuid4().hex[:12]
    shipment_id = f"SHIP-{suffix}"
    line_id = f"LINE-{suffix}"
    document_id = f"DOC-{suffix}"
    provenance = Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by="milestone-test",
        generator_version="1",
        recorded_at=NOW,
    )
    shipment = Shipment(
        shipment_id=shipment_id,
        supplier_id="SUP-TEST",
        destination_plant_id="PLANT-TEST",
        mode=TransportMode.OCEAN,
        status=ShipmentStatus.BOOKED,
        provenance=provenance,
    )
    line = ShipmentLine(
        shipment_line_id=line_id,
        shipment_id=shipment_id,
        po_line_id="POL-TEST",
        shipped=Quantity(value=Decimal("5"), unit=Unit.PIECE),
        provenance=provenance,
    )
    context = TrustedMilestoneContext(
        shipments={shipment_id: shipment},
        shipment_lines={line_id: line},
        verified_evidence={document_id: shipment_id},
    )
    row = {
        "source_record_id": f"EVENT-{suffix}",
        "shipment_id": shipment_id,
        "shipment_line_id": line_id,
        "source_event_code": "FORWARDER_DEPARTURE",
        "normalized_type": "OTHER",
        "time_type": "ACT",
        "raw_time": "2026-12-17T08:00:00+08:00",
        "event_at": "2026-12-17T08:00:00+08:00",
        "source_reference": document_id,
    }
    return context, row


def test_route_is_closed_without_trusted_providers() -> None:
    response = TestClient(create_app(Settings())).post(
        "/milestones/intake",
        json={"rows": [], "data_origin": "SYNTHETIC"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "milestone_intake_unavailable"


def test_service_rejects_agent_without_database() -> None:
    context, row = _fixture()
    with pytest.raises(AuthorityError, match="logistics editor human"):
        persist_milestones(
            None,  # type: ignore[arg-type]
            [row],
            context=context,
            principal=Principal("agent", ActorKind.AGENT),
            data_origin=DataOrigin.SYNTHETIC,
            received_at=NOW,
            generated_by="test",
            generator_version="1",
        )


@needs_db
def test_local_db_formal_intake_dedup_correction_and_rollback() -> None:
    assert APP_URL
    context, row = _fixture()
    with psycopg.connect(APP_URL, connect_timeout=3) as conn:
        conn.execute("SELECT 1")
        try:

            def submit(rows: list[dict[str, str]], at: datetime) -> IntakeResult:
                return persist_milestones(
                    conn,
                    rows,
                    context=context,
                    principal=EDITOR,
                    data_origin=DataOrigin.SYNTHETIC,
                    received_at=at,
                    generated_by="milestone-test",
                    generator_version="1",
                )

            first = submit([row], NOW)
            assert len(first.candidates) == 1
            repeated = submit([row], NOW)
            assert not repeated.candidates
            assert repeated.issues[0].code == "DUPLICATE_EVENT"
            corrected = {
                **row,
                "raw_time": "2026-12-17T09:00:00+08:00",
                "event_at": "2026-12-17T09:00:00+08:00",
            }
            second = submit([corrected], NOW + timedelta(hours=1))
            assert second.candidates[0].revision == 2
            assert conn.execute(
                "SELECT count(*) FROM core.milestone_event WHERE shipment_id=%s",
                (row["shipment_id"],),
            ).fetchone() == (2,)
            assert conn.execute(
                "SELECT count(*) FROM audit.event WHERE entity_type='milestone_event' "
                "AND entity_id LIKE %s",
                (f"{first.candidates[0].idempotency_key}:%",),
            ).fetchone() == (2,)
        finally:
            conn.rollback()


@needs_db
def test_http_intake_uses_server_owned_context_and_rollback() -> None:
    assert APP_URL
    context, row = _fixture()
    with psycopg.connect(APP_URL, connect_timeout=3) as conn:
        conn.execute("SELECT 1")
        try:
            app = create_app(
                Settings(database_url=APP_URL),
                milestone_principal_provider=lambda: EDITOR,
                milestone_context_provider=lambda: context,
                milestone_connection_factory=lambda _url: nullcontext(conn),
            )
            client = TestClient(app)
            body = {
                "rows": [row],
                "data_origin": "SYNTHETIC",
                "generated_by": "milestone-test",
                "generator_version": "1",
            }
            response = client.post("/milestones/intake", json=body)
            assert response.status_code == 200
            assert response.json() == {"accepted": 1, "issues": []}
            # A client cannot replace trusted document ownership via request fields.
            body["rows"] = [{**row, "source_reference": "FORGED"}]
            rejected = client.post("/milestones/intake", json=body)
            assert rejected.status_code == 200
            assert rejected.json()["issues"][0]["code"] == "UNVERIFIED_SOURCE"
        finally:
            conn.rollback()


@needs_db
def test_agent_role_cannot_write_formal_milestone_table() -> None:
    assert OWNER_URL
    with psycopg.connect(OWNER_URL, connect_timeout=3) as conn:
        assert conn.execute(
            "SELECT has_table_privilege('msa_agent_rw','core.milestone_event','INSERT')"
        ).fetchone() == (False,)
