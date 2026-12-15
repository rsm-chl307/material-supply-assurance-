"""Rule-level tests on hand-built SYNTHETIC contract records (positive and negative per rule)."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from action_recommendation.evaluation import governance_violations, input_record_ids
from action_recommendation.rules import (
    COST_NOTE,
    RULES,
    GenerationResult,
    RuleConfig,
    generate,
)
from action_recommendation.supply import LeadTime, observed_lead_times
from conftest import T0, Scenario, at, forecast, prediction, released, synthetic
from domain_contracts.base import Unit
from domain_contracts.master import SupplierMaterial
from domain_contracts.prediction import EtaPrediction, PredictionTarget
from domain_contracts.provenance import DataOrigin
from domain_contracts.risk import (
    COMMERCIAL_ACTIONS,
    ActionRecommendation,
    ActionType,
    RecommendationStatus,
)
from domain_contracts.shortage import RiskBand

AU = PredictionTarget.AVAILABLE_TO_USE
PA = PredictionTarget.PHYSICAL_ARRIVAL


def run(sc: Scenario, cfg: RuleConfig | None = None) -> GenerationResult:
    return generate(sc.inputs(), cfg)


def by_rule(result: GenerationResult, rule_id: str) -> list[ActionRecommendation]:
    return [r for r in result.recommendations if r.rule_id == rule_id]


def preds(**overrides: int | None) -> list[EtaPrediction]:
    """Default predictions with selected AU / PA P50 offsets replaced (None = UNKNOWN)."""
    base: dict[str, int | None] = {"PL1": 5, "SL2": 6, "SL2_PA": 3, "SL3": 2}
    base.update(overrides)
    out = [prediction("PL1", p50=base["PL1"])]
    out.append(prediction("SL2", p50=base["SL2"], shipment=True))
    out.append(prediction("SL2", PA, p50=base["SL2_PA"], shipment=True))
    out.append(prediction("SL3", p50=base["SL3"], shipment=True))
    return out


# --- baseline: everything on time ----------------------------------------------------------


def test_on_time_supply_gets_only_operational_priorities() -> None:
    res = run(Scenario())
    assert res.problems == []
    rules = sorted(r.rule_id or "" for r in res.recommendations)
    # SL2 arrives (PA day 3) before the shortage (day 10); RL3 is waiting for IQC.
    assert rules == ["AR-IQC-PRIORITY", "AR-RECEIVING-PRIORITY"]


# --- SUPPLIER_FOLLOW_UP ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("predictions", "reason"),
    [
        (preds(PL1=None), "ETA UNKNOWN"),
        ([p for p in preds() if p.po_line_id != "PL1"], "no ETA prediction"),
        (
            [prediction("PL1", p50=5, predicted_at=at(-1)), *preds()[1:]],
            "stale ETA",
        ),
    ],
)
def test_follow_up_for_unusable_eta(predictions: list[EtaPrediction], reason: str) -> None:
    res = run(Scenario(predictions=predictions))
    recs = by_rule(res, "AR-FOLLOW-UP-UNKNOWN-ETA")
    assert len(recs) == 1
    r = recs[0]
    assert r.action_type is ActionType.SUPPLIER_FOLLOW_UP
    assert r.target is not None and r.target.po_line_id == "PL1" and r.target.supplier_id == "S1"
    assert r.target.shipment_line_id is None
    assert reason in r.rationale
    assert "PL1" in r.evidence_ids and "PO1" in r.evidence_ids
    # no expedite without a usable ETA
    assert not [x for x in res.recommendations if x.action_type is ActionType.EXPEDITE]


def test_follow_up_and_expedite_for_late_eta() -> None:
    res = run(Scenario(predictions=preds(PL1=15)))
    late = by_rule(res, "AR-FOLLOW-UP-LATE-ETA")
    exp = by_rule(res, "AR-EXPEDITE-LATE-SUPPLY")
    assert [r.target.po_line_id for r in late if r.target] == ["PL1"]
    assert [r.target.po_line_id for r in exp if r.target] == ["PL1"]
    assert "5 day(s) after the first-shortage P50" in late[0].rationale
    assert "ETA-AV-PL1" in exp[0].evidence_ids


def test_late_tolerance_suppresses_follow_up() -> None:
    sc = Scenario(predictions=preds(PL1=12))
    assert by_rule(run(sc), "AR-FOLLOW-UP-LATE-ETA")
    assert not by_rule(run(sc, RuleConfig(late_tolerance_days=2)), "AR-FOLLOW-UP-LATE-ETA")


def test_on_time_eta_gets_no_follow_up() -> None:
    res = run(Scenario(predictions=preds(PL1=10)))  # exactly on the first-shortage date
    assert not by_rule(res, "AR-FOLLOW-UP-LATE-ETA")
    assert not by_rule(res, "AR-EXPEDITE-LATE-SUPPLY")


def test_probability_gap_pair_level_follow_up() -> None:
    f = forecast(prob=0.6, opt=0.3, opt_band=RiskBand.MEDIUM, unknown_lines=2, unknown_qty=70)
    res = run(Scenario(forecasts=[f]))
    gap = by_rule(res, "AR-FOLLOW-UP-PROBABILITY-GAP")
    assert len(gap) == 1
    assert gap[0].target is not None and gap[0].target.supplier_id is None
    assert gap[0].evidence_ids == (f.forecast_id,)
    assert "0.30" in gap[0].rationale


def test_probability_gap_negative_cases() -> None:
    small_gap = forecast(prob=0.6, opt=0.5, unknown_lines=1, unknown_qty=10)
    assert not by_rule(run(Scenario(forecasts=[small_gap])), "AR-FOLLOW-UP-PROBABILITY-GAP")
    # an item-level follow-up already covers the unresolved supply
    big_gap = forecast(
        prob=0.6, opt=0.3, opt_band=RiskBand.MEDIUM, unknown_lines=1, unknown_qty=100
    )
    res = run(Scenario(forecasts=[big_gap], predictions=preds(PL1=None)))
    assert not by_rule(res, "AR-FOLLOW-UP-PROBABILITY-GAP")
    unknown = by_rule(res, "AR-FOLLOW-UP-UNKNOWN-ETA")
    assert unknown and "gap 0.30 >= 0.2" in unknown[0].rationale


# --- CHANGE_RECEIVING_PRIORITY / CHANGE_IQC_PRIORITY ---------------------------------------


def test_receiving_priority_positive_and_negative() -> None:
    rec = by_rule(run(Scenario()), "AR-RECEIVING-PRIORITY")
    assert len(rec) == 1 and rec[0].target is not None
    assert rec[0].target.shipment_line_id == "SL2" and rec[0].target.supplier_id == "S2"
    assert {"ETA-PH-SL2", "SL2", "SH2", "PL2"} <= set(rec[0].evidence_ids)
    assert not by_rule(run(Scenario(predictions=preds(SL2_PA=11))), "AR-RECEIVING-PRIORITY")
    no_pa = [p for p in preds() if p.target is not PA]
    assert not by_rule(run(Scenario(predictions=no_pa)), "AR-RECEIVING-PRIORITY")


def test_iqc_priority_for_pending_inspection() -> None:
    rec = by_rule(run(Scenario()), "AR-IQC-PRIORITY")
    assert len(rec) == 1 and rec[0].target is not None
    assert rec[0].action_type is ActionType.CHANGE_IQC_PRIORITY
    assert rec[0].target.receipt_line_id == "RL3"
    assert {"RL3", "SL3", "IQC3", "ETA-AV-SL3"} <= set(rec[0].evidence_ids)
    assert "IQC pending" in rec[0].rationale


def test_iqc_priority_for_qa_hold_and_none_when_released() -> None:
    insp, hold = released(qty_=0)
    hold_rec = by_rule(run(Scenario(inspections=insp, releases=hold)), "AR-IQC-PRIORITY")
    assert len(hold_rec) == 1 and "QA on hold" in hold_rec[0].rationale
    assert "QA3" in hold_rec[0].evidence_ids
    insp, rel = released(qty_=40)
    assert not by_rule(run(Scenario(inspections=insp, releases=rel)), "AR-IQC-PRIORITY")


# --- commercial actions ------------------------------------------------------------------------


def test_expedite_needs_commercial_band() -> None:
    medium = forecast(prob=0.3, band=RiskBand.MEDIUM)
    res = run(Scenario(forecasts=[medium], predictions=preds(PL1=15)))
    assert by_rule(res, "AR-FOLLOW-UP-LATE-ETA")
    assert not by_rule(res, "AR-EXPEDITE-LATE-SUPPLY")


def test_alternate_source_only_with_other_approved_supplier() -> None:
    # S1 and S2 both have open supply; S3 is not approved -> no alternate
    assert not by_rule(run(Scenario()), "AR-ASSESS-ALTERNATE-SOURCE")
    extra = SupplierMaterial(
        supplier_id="S4", material_id="M1", approved=True, provenance=synthetic()
    )
    sc = Scenario()
    sc = replace(sc, supplier_materials=[*sc.supplier_materials, extra])
    alt = by_rule(run(sc), "AR-ASSESS-ALTERNATE-SOURCE")
    assert [r.target.supplier_id for r in alt if r.target] == ["S4"]
    assert "no observed lead time" in alt[0].rationale


def test_alternate_source_excludes_only_flagged_suppliers() -> None:
    # PL1 (S1) is late -> S1 is flagged; S2 is approved and on time -> S2 is the alternate
    alt = by_rule(run(Scenario(predictions=preds(PL1=15))), "AR-ASSESS-ALTERNATE-SOURCE")
    assert [r.target.supplier_id for r in alt if r.target] == ["S2"]


def test_alternate_source_quotes_observed_history_only() -> None:
    insp, rel = released(qty_=40)  # PL3 (S1) released 59 days after its order date
    lead = observed_lead_times(Scenario(inspections=insp, releases=rel).inputs())
    assert lead[("S1", "M1")] == LeadTime(59.0, 1)
    sc = Scenario(inspections=insp, releases=rel, predictions=preds(SL2=15))  # S2 flagged
    alt = by_rule(run(sc), "AR-ASSESS-ALTERNATE-SOURCE")
    assert [r.target.supplier_id for r in alt if r.target] == ["S1"]
    assert "median 59 day(s) over 1 PO line(s) (history, not a quotation)" in alt[0].rationale


def test_alternate_source_negative_when_optimistic_low_or_band_medium() -> None:
    low_opt = forecast(prob=0.6, opt=0.1, opt_band=RiskBand.LOW, unknown_lines=1, unknown_qty=5)
    sc = Scenario(forecasts=[low_opt], predictions=preds(PL1=15))
    assert not by_rule(run(sc), "AR-ASSESS-ALTERNATE-SOURCE")
    medium = forecast(prob=0.3, band=RiskBand.MEDIUM)
    sc = Scenario(forecasts=[medium], predictions=preds(PL1=15))
    assert not by_rule(run(sc), "AR-ASSESS-ALTERNATE-SOURCE")


def test_commercial_actions_are_gated_and_cost_is_never_invented() -> None:
    res = run(Scenario(predictions=preds(PL1=15)))
    commercial = [r for r in res.recommendations if r.action_type in COMMERCIAL_ACTIONS]
    assert {r.action_type for r in commercial} == {
        ActionType.EXPEDITE,
        ActionType.ASSESS_ALTERNATE_SOURCE,
    }
    for r in commercial:
        assert r.requires_human_approval
        assert r.status is RecommendationStatus.PENDING_APPROVAL
        assert COST_NOTE in r.rationale
        assert "$" not in r.rationale and "USD" not in r.rationale
        assert r.decided_by is None and r.decided_at is None
    for r in res.recommendations:
        if r.action_type not in COMMERCIAL_ACTIONS:
            assert r.status is RecommendationStatus.DRAFT and not r.requires_human_approval
    assert governance_violations(res.recommendations) == []


def test_governance_check_flags_engine_decided_status() -> None:
    rec = run(Scenario(predictions=preds(PL1=15))).recommendations[0]
    decided = rec.model_copy(
        update={"status": RecommendationStatus.APPROVED, "decided_by": "x", "decided_at": T0}
    )
    assert governance_violations([decided])


# --- risk filter -------------------------------------------------------------------------------


def test_low_risk_pair_gets_no_recommendation() -> None:
    low = forecast(prob=0.1, band=RiskBand.LOW)
    sc = Scenario(forecasts=[low], predictions=preds(PL1=None))
    res = run(sc)
    assert res.recommendations == [] and res.pairs_at_risk == 0
    configured = run(sc, RuleConfig(min_band=RiskBand.LOW, commercial_min_band=RiskBand.HIGH))
    assert configured.recommendations


def test_zero_probability_pair_has_no_shortage_date_and_no_recommendation() -> None:
    none = forecast(prob=0.0, band=RiskBand.LOW, first=None)
    assert run(Scenario(forecasts=[none])).recommendations == []


def test_rule_config_validation() -> None:
    with pytest.raises(ValueError):
        RuleConfig(probability_gap_threshold=0)
    with pytest.raises(ValueError):
        RuleConfig(late_tolerance_days=-1)
    with pytest.raises(ValueError):
        RuleConfig(min_band=RiskBand.HIGH, commercial_min_band=RiskBand.MEDIUM)
    assert RuleConfig().version == RuleConfig().version
    assert RuleConfig().version != RuleConfig(late_tolerance_days=1).version


# --- traceability, determinism, priority ------------------------------------------------------


def test_traceability_every_recommendation() -> None:
    sc = Scenario(predictions=preds(PL1=15))
    inp = sc.inputs()
    res = generate(inp)
    known = input_record_ids(inp)
    rule_ids = {r.rule_id: r.rule_version for r in RULES}
    assert res.recommendations
    for r in res.recommendations:
        assert r.target is not None and (r.target.plant_id, r.target.material_id) == ("P1", "M1")
        assert r.evidence_ids[0] == "SHF-P1-M1"
        assert set(r.evidence_ids) <= known
        assert r.rule_id in rule_ids and r.rule_version == rule_ids[r.rule_id]
        assert r.rationale.startswith(f"[{r.rule_id} v{r.rule_version}]")
        assert r.created_at == T0
        assert r.provenance.data_origin is DataOrigin.SYNTHETIC
        assert r.provenance.source_reference == "forecast:SHF-P1-M1"
        assert r.recommendation_id.startswith("REC-")
    assert len({r.recommendation_id for r in res.recommendations}) == len(res.recommendations)


def test_deterministic_and_order_independent() -> None:
    sc = Scenario(predictions=preds(PL1=15))
    a = [r.model_dump_json() for r in run(sc).recommendations]
    shuffled = list(sc.predictions)
    random.Random(7).shuffle(shuffled)
    b = [r.model_dump_json() for r in run(replace(sc, predictions=shuffled)).recommendations]
    assert a == b


def test_recommendation_id_depends_on_as_of() -> None:
    sc = Scenario()
    later = T0.replace(hour=9)
    moved = replace(
        sc,
        as_of=later,
        forecasts=[forecast(as_of=later)],
        predictions=[p.model_copy(update={"predicted_at": later}) for p in sc.predictions],
    )
    a = {r.rule_id: r.recommendation_id for r in run(sc).recommendations}
    b = {r.rule_id: r.recommendation_id for r in run(moved).recommendations}
    assert a.keys() == b.keys() and all(a[k] != b[k] for k in a)


def test_priority_ranks_by_first_shortage_then_quantity() -> None:
    early = forecast("P1", "M1", first=4)
    later = forecast(
        "P1", "M2", first=20, opt=0.3, opt_band=RiskBand.MEDIUM, unknown_lines=1, unknown_qty=10
    )
    res = run(Scenario(forecasts=[later, early], predictions=preds(PL1=None)))
    prios = [r.priority for r in res.recommendations]
    assert prios == list(range(1, len(prios) + 1))
    first = res.recommendations[0]
    assert first.target is not None and first.target.material_id == "M1"
    # every item covers the full 30 PCS gap here, so ties fall back to rule order
    assert first.rule_id == "AR-FOLLOW-UP-UNKNOWN-ETA"
    last = res.recommendations[-1]
    assert last.target is not None and last.target.material_id == "M2"
    assert last.rule_id == "AR-FOLLOW-UP-PROBABILITY-GAP"


def test_priority_prefers_larger_covering_quantity() -> None:
    f = forecast(shortfall=200.0)
    res = run(Scenario(forecasts=[f], predictions=preds(PL1=None, SL2=None)))
    follow = by_rule(res, "AR-FOLLOW-UP-UNKNOWN-ETA")
    # PL1 (100 PCS) covers more of the 200 PCS gap than SL2 (50 PCS)
    assert [r.target.po_line_id for r in follow if r.target] == ["PL1", "PL2"]
    assert follow[0].priority is not None and follow[1].priority is not None
    assert follow[0].priority < follow[1].priority


# --- input problems ----------------------------------------------------------------------------


def test_as_of_mismatch_is_reported_and_skipped() -> None:
    stale = forecast(as_of=T0.replace(hour=7))
    res = run(Scenario(forecasts=[stale]))
    assert res.recommendations == []
    assert any(p.startswith("AS_OF_MISMATCH") for p in res.problems)


def test_unit_mismatch_is_reported_not_converted() -> None:
    res = run(Scenario(po_line_unit=Unit.KILOGRAM, predictions=preds(PL1=None)))
    assert any(p.startswith("UNIT_MISMATCH po_line PL1") for p in res.problems)
    assert not by_rule(res, "AR-FOLLOW-UP-UNKNOWN-ETA")


def test_forecast_without_unit_skips_items() -> None:
    res = run(Scenario(forecasts=[forecast(unit=None)]))
    assert any(p.startswith("UNIT_MISMATCH") for p in res.problems)
    assert not [r for r in res.recommendations if r.target and r.target.po_line_id]


def test_duplicates_are_reported() -> None:
    sc = Scenario()
    res = run(
        replace(sc, forecasts=[*sc.forecasts, *sc.forecasts], predictions=[*preds(), *preds()])
    )
    assert any(p.startswith("DUPLICATE_FORECAST") for p in res.problems)
    assert any(p.startswith("DUPLICATE_PREDICTION") for p in res.problems)
    assert len(res.recommendations) == len(run(sc).recommendations)


def test_origin_mismatch_is_reported() -> None:
    f = forecast()
    real = f.model_copy(
        update={
            "provenance": f.provenance.model_copy(
                update={"data_origin": DataOrigin.PUBLIC_PROXY, "source_reference": "x"}
            )
        }
    )
    res = run(Scenario(forecasts=[real]))
    assert res.recommendations == [] and any("ORIGIN_MISMATCH" in p for p in res.problems)
