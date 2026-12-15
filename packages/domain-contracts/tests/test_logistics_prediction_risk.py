from __future__ import annotations

import itertools
from datetime import date, datetime, timedelta

import pytest
from pydantic import ValidationError

from conftest import T0, synthetic
from domain_contracts.logistics import EtaStage, Shipment, ShipmentStatus, TransportMode
from domain_contracts.prediction import (
    QUANTILE_LEVELS,
    BorrowingLevel,
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.risk import (
    ActionRecommendation,
    ActionType,
    RecommendationStatus,
    RiskEvent,
    RiskEventStatus,
)
from domain_contracts.transitions import (
    RECOMMENDATION_TRANSITIONS,
    RISK_EVENT_TRANSITIONS,
    SHIPMENT_TRANSITIONS,
    InvalidTransitionError,
    check_transition,
)


def _shipment(prov: Provenance, **kw: object) -> Shipment:
    base: dict[str, object] = dict(
        shipment_id="SH1",
        supplier_id="SUP1",
        destination_plant_id="TW01",
        mode=TransportMode.OCEAN,
        status=ShipmentStatus.BOOKED,
        port_of_loading="CNSHA",
        port_of_discharge="TWKHH",
        provenance=prov,
    )
    base.update(kw)
    return Shipment.model_validate(base)


class TestShipment:
    def test_vessel_without_document_reference_rejected(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="vessel_link_reference"):
            _shipment(prov, vessel_imo="9811000")

    def test_vessel_with_document_reference_accepted(self, prov: Provenance) -> None:
        s = _shipment(prov, vessel_imo="9811000", voyage_no="012E", vessel_link_reference="BL-123")
        assert s.vessel_imo == "9811000"

    def test_vessel_on_air_shipment_rejected(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="only valid for OCEAN"):
            _shipment(prov, mode=TransportMode.AIR, vessel_imo="9811000", vessel_link_reference="X")

    @pytest.mark.parametrize("bad", ["KHH", "twkhh", "TW-KHH", "TWKHH1"])
    def test_invalid_unlocode_rejected(self, prov: Provenance, bad: str) -> None:
        with pytest.raises(ValidationError):
            _shipment(prov, port_of_discharge=bad)

    @pytest.mark.parametrize("bad", ["123456", "98110000", "IMO9811000"])
    def test_invalid_imo_rejected(self, prov: Provenance, bad: str) -> None:
        with pytest.raises(ValidationError):
            _shipment(prov, vessel_imo=bad, vessel_link_reference="BL")


def _prediction(**kw: object) -> EtaPrediction:
    base: dict[str, object] = dict(
        prediction_id="PR1",
        target=PredictionTarget.AVAILABLE_TO_USE,
        shipment_line_id="SL1",
        predicted_at=T0,
        availability=PredictionAvailability.AVAILABLE,
        p50=T0 + timedelta(days=10),
        p80=T0 + timedelta(days=13),
        p90=T0 + timedelta(days=15),
        required_date=date(2026, 12, 14),
        prob_by_required_date=0.62,
        evidence_origin=DataOrigin.SYNTHETIC,
        borrowing_levels={EtaStage.MAIN_CARRIAGE: BorrowingLevel.PROXY_OR_SYNTHETIC},
        model_version="baseline-0",
        config_version="cfg-0",
        input_version="in-0",
        random_seed=7,
        simulation_count=10_000,
        provenance=synthetic(),
    )
    base.update(kw)
    return EtaPrediction.model_validate(base)


class TestPrediction:
    def test_valid_prediction(self) -> None:
        assert _prediction().p80 is not None

    def test_quantiles_must_be_monotonic(self) -> None:
        with pytest.raises(ValidationError, match="p50 <= p80 <= p90"):
            _prediction(p80=T0 + timedelta(days=20))

    def test_unknown_must_not_carry_numbers(self) -> None:
        with pytest.raises(ValidationError, match="must not carry numeric outputs"):
            _prediction(availability=PredictionAvailability.UNKNOWN, unknown_reason="no basis")

    def test_unknown_without_numbers_is_valid(self) -> None:
        p = _prediction(
            availability=PredictionAvailability.UNKNOWN,
            unknown_reason="no defensible evidence for IMPORT_CUSTOMS",
            p50=None,
            p80=None,
            p90=None,
            required_date=None,
            prob_by_required_date=None,
        )
        assert p.p50 is None

    def test_exactly_one_subject(self) -> None:
        with pytest.raises(ValidationError, match="exactly one"):
            _prediction(po_line_id="PL1")
        with pytest.raises(ValidationError, match="exactly one"):
            _prediction(shipment_line_id=None)

    def test_reproducibility_fields_required(self) -> None:
        with pytest.raises(ValidationError, match="random_seed"):
            _prediction(random_seed=None)

    def test_probability_bounds(self) -> None:
        with pytest.raises(ValidationError):
            _prediction(prob_by_required_date=1.2)

    @staticmethod
    def _grid() -> tuple[datetime, ...]:
        # p50/p80/p90 of _prediction() sit at grid positions 10, 16 and 18.
        values = [T0 + timedelta(days=5 + i * 0.5) for i in range(len(QUANTILE_LEVELS))]
        values[10] = T0 + timedelta(days=10)
        values[16] = T0 + timedelta(days=13)
        values[18] = T0 + timedelta(days=15)
        for i in range(11, 16):
            values[i] = T0 + timedelta(days=10 + (i - 10) * 0.5)
        values[17] = T0 + timedelta(days=14)
        values[19] = T0 + timedelta(days=16)
        values[20] = T0 + timedelta(days=20)
        return tuple(values)

    def test_quantile_grid_round_trips(self) -> None:
        p = _prediction(quantiles=self._grid(), quality_borrowing_level=BorrowingLevel.ROUTE_MODE)
        assert EtaPrediction.model_validate_json(p.model_dump_json()) == p

    def test_quantile_grid_rules(self) -> None:
        grid = self._grid()
        with pytest.raises(ValidationError, match="needs 21 values"):
            _prediction(quantiles=grid[:-1])
        with pytest.raises(ValidationError, match="non-decreasing"):
            _prediction(quantiles=(grid[1], grid[0], *grid[2:]))
        shifted = list(grid)
        shifted[16] = grid[16] - timedelta(hours=1)
        with pytest.raises(ValidationError, match="agree with p50"):
            _prediction(quantiles=tuple(shifted))
        with pytest.raises(ValidationError, match="must not carry numeric outputs"):
            _prediction(
                availability=PredictionAvailability.UNKNOWN,
                unknown_reason="none",
                p50=None,
                p80=None,
                p90=None,
                required_date=None,
                prob_by_required_date=None,
                quantiles=grid,
            )

    def test_quality_level_only_for_available_to_use(self) -> None:
        with pytest.raises(ValidationError, match="quality_borrowing_level"):
            _prediction(
                target=PredictionTarget.PHYSICAL_ARRIVAL,
                quality_borrowing_level=BorrowingLevel.ROUTE_MODE,
            )


class TestRiskAndRecommendation:
    def test_risk_event_needs_evidence(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError):
            RiskEvent(
                risk_event_id="RE1",
                title="Port congestion",
                status=RiskEventStatus.POTENTIAL,
                detected_at=T0,
                evidence_references=(),
                provenance=prov,
            )

    def test_commercial_action_needs_human_approval(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="commercial action"):
            ActionRecommendation(
                recommendation_id="AR1",
                action_type=ActionType.ASSESS_ALTERNATE_SOURCE,
                status=RecommendationStatus.DRAFT,
                rationale="shortage risk",
                requires_human_approval=False,
                provenance=prov,
            )

    def test_approved_needs_decider(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="decided_by"):
            ActionRecommendation(
                recommendation_id="AR1",
                action_type=ActionType.SUPPLIER_FOLLOW_UP,
                status=RecommendationStatus.APPROVED,
                rationale="late",
                requires_human_approval=True,
                provenance=prov,
            )

    def test_rejected_needs_reason(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="decision_reason"):
            ActionRecommendation(
                recommendation_id="AR1",
                action_type=ActionType.SUPPLIER_FOLLOW_UP,
                status=RecommendationStatus.REJECTED,
                rationale="late",
                requires_human_approval=True,
                decided_by="qa.lead",
                decided_at=T0,
                provenance=prov,
            )


class TestTransitions:
    def test_shipment_happy_path(self) -> None:
        path = [
            ShipmentStatus.PLANNED,
            ShipmentStatus.BOOKED,
            ShipmentStatus.DEPARTED_ORIGIN,
            ShipmentStatus.ARRIVED_DISCHARGE_PORT,
            ShipmentStatus.IMPORT_CLEARED,
            ShipmentStatus.DELIVERED,
        ]
        for a, b in itertools.pairwise(path):
            check_transition("shipment", SHIPMENT_TRANSITIONS, a, b)

    @pytest.mark.parametrize(
        ("a", "b"),
        [
            (ShipmentStatus.DELIVERED, ShipmentStatus.BOOKED),
            (ShipmentStatus.DEPARTED_ORIGIN, ShipmentStatus.CANCELLED),
            (ShipmentStatus.BOOKED, ShipmentStatus.BOOKED),
            (ShipmentStatus.PLANNED, ShipmentStatus.DELIVERED),
        ],
    )
    def test_invalid_shipment_transitions(self, a: ShipmentStatus, b: ShipmentStatus) -> None:
        with pytest.raises(InvalidTransitionError):
            check_transition("shipment", SHIPMENT_TRANSITIONS, a, b)

    def test_recommendation_cannot_skip_approval(self) -> None:
        with pytest.raises(InvalidTransitionError):
            check_transition(
                "recommendation",
                RECOMMENDATION_TRANSITIONS,
                RecommendationStatus.DRAFT,
                RecommendationStatus.APPROVED,
            )

    def test_dismissed_event_is_terminal(self) -> None:
        with pytest.raises(InvalidTransitionError):
            check_transition(
                "risk_event",
                RISK_EVENT_TRANSITIONS,
                RiskEventStatus.DISMISSED,
                RiskEventStatus.CONFIRMED,
            )

    def test_every_state_has_entry(self) -> None:
        assert set(SHIPMENT_TRANSITIONS) == set(ShipmentStatus)
        assert set(RECOMMENDATION_TRANSITIONS) == set(RecommendationStatus)
        assert set(RISK_EVENT_TRANSITIONS) == set(RiskEventStatus)


def test_recommendation_traceability_fields() -> None:
    from domain_contracts.risk import (
        ActionRecommendation,
        ActionType,
        RecommendationStatus,
        RecommendationTarget,
    )

    rec = ActionRecommendation(
        recommendation_id="REC-1",
        action_type=ActionType.CHANGE_IQC_PRIORITY,
        status=RecommendationStatus.DRAFT,
        rationale="receipt pending while shortage risk high",
        requires_human_approval=False,
        target=RecommendationTarget(plant_id="P01", material_id="MAT-1", receipt_line_id="RL-1"),
        priority=1,
        rule_id="IQC_PRIORITY",
        rule_version="0.1.0",
        evidence_ids=("SHF-abc",),
        created_at=T0,
        provenance=synthetic(),
    )
    assert ActionRecommendation.model_validate_json(rec.model_dump_json()) == rec
    with pytest.raises(ValidationError):
        ActionRecommendation(**(rec.model_dump() | {"priority": 0}))
