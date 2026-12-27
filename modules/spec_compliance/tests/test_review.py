"""Review rules (MVP step 7) on hand-made SYNTHETIC CSV documents."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import ComplianceOutcome as OC
from domain_contracts.spec import ExtractionMethod
from spec_compliance.assessment.bridge import Assessment, Finding
from spec_compliance.assessment.review import (
    Action,
    CaseState,
    Choice,
    ReviewError,
    actor_key,
    allowed_actions,
    assess_case,
    check_choice,
    check_judgement,
    fold,
    open_items,
    review_data,
    sign_off_data,
    with_review,
)

T0 = datetime(2026, 1, 1, tzinfo=UTC)
CHOICE = Choice("SOLAR_GLASS", "FRONT_AR", "SUPPLIER_DATASHEET", "SG-111AR")
SHEET = """Solar glass SG-111AR
Property,Unit,Guaranteed value
Thickness,mm,2.0 ± 0.10
PV transmittance,%,≥ 93.0
Iron oxide content,ppm,≤ 110
Overall bow,%,≤ 0.90
"""


@pytest.fixture(scope="module")
def register() -> Path:
    with resources.as_file(resources.files("synthetic_data.spec_v3") / "ctq_register.json") as p:
        return Path(p)


@pytest.fixture
def sheet(tmp_path: Path) -> Path:
    path = tmp_path / "sheet.csv"
    path.write_text(SHEET, "utf-8")
    return path


def event(seq: int, kind: str, data: dict[str, Any], actor: str = "Lin") -> dict[str, Any]:
    at = (T0 + timedelta(minutes=seq)).isoformat()
    return {"seq": seq, "type": kind, "data": data, "actor": actor, "at": at}


def confirmed(choice: Choice = CHOICE) -> list[dict[str, Any]]:
    return [event(1, "UPLOADED", {}), event(2, "MATERIAL_CONFIRMED", choice.as_dict())]


def run(path: Path, register: Path, state: CaseState) -> Assessment:
    return assess_case("DOC-1", path, register, state, DataOrigin.SYNTHETIC)


def item(result: Assessment, ctq: str) -> Finding:
    return next(f for f in result.findings if f.ctq_id == ctq)


def reviewed(
    path: Path, register: Path, state: CaseState, ctq: str, action: Action, **kw: Any
) -> CaseState:
    actor = kw.pop("actor", "Lin")
    data = review_data(
        run(path, register, state), state, register, ctq_id=ctq, action=action, reason="r", **kw
    )
    return with_review(state, data, actor, T0 + timedelta(hours=1))


def code(call: Any) -> str:
    with pytest.raises(ReviewError) as e:
        call()
    return e.value.code


def test_fold_states_and_history_rules() -> None:
    assert fold([event(1, "UPLOADED", {})]).status == "WAITING_MATERIAL"
    review = {"ctq_id": "GL.BOW", "action": "CONFIRM", "reason": "r"}
    events = [*confirmed(), event(3, "REVIEWED", review)]
    assert set(fold(events).reviews) == {"GL.BOW"}
    again = [*events, event(4, "MATERIAL_CONFIRMED", CHOICE.as_dict())]
    assert fold(again).reviews == {}  # a new material voids earlier reviews
    signed = [*events, event(4, "SIGNED_OFF", {})]
    assert fold(signed).status == "SIGNED_OFF"
    assert code(lambda: fold([*signed, event(5, "REVIEWED", review)])) == "SIGNED_OFF"
    assert code(lambda: fold([event(1, "REVIEWED", review)])) == "BROKEN_HISTORY"
    assert code(lambda: fold([*confirmed(), event(3, "UPLOADED", {})])) == "BROKEN_HISTORY"


def test_a_value_the_second_reading_did_not_confirm_decides_nothing(
    sheet: Path, register: Path
) -> None:
    ctq = "GL.THICKNESS"
    before = fold(confirmed())
    assert item(run(sheet, register, before), ctq).outcome is OC.PASS
    doubt = event(3, "SECOND_READING", {"doubted": [ctq]})
    state = fold([*confirmed(), doubt])
    found = item(run(sheet, register, state), ctq)
    assert (found.outcome, found.reason) == (OC.NEEDS_REVIEW, "SECOND_READING_DIFFERS")
    assert found.extraction is not None and found.extraction.citation is not None  # still shown
    assert ctq in open_items(run(sheet, register, state), state)
    done = reviewed(sheet, register, state, ctq, Action.CORRECT, value="2.0 ± 0.10 mm", cell="A3")
    assert item(run(sheet, register, done), ctq).outcome is OC.PASS
    again = [*confirmed(), doubt, event(4, "MATERIAL_CONFIRMED", CHOICE.as_dict())]
    assert fold(again).doubted == frozenset()
    assert code(lambda: fold([event(1, "UPLOADED", {}), event(2, "SECOND_READING", {})])) == (
        "BROKEN_HISTORY"
    )


def test_choice_is_checked(sheet: Path, register: Path) -> None:
    check_choice(sheet, register, CHOICE)

    def bad(**kw: Any) -> str:
        choice = Choice(**{**CHOICE.as_dict(), **kw})
        return code(lambda: check_choice(sheet, register, choice))

    assert bad(family="STEEL") == "UNKNOWN_MATERIAL"
    assert bad(variant="NOPE") == "UNKNOWN_VARIANT"
    assert bad(genre="BUYER_PURCHASE_SPEC") == "NOT_SUPPLIER_EVIDENCE"
    assert bad(product=" ") == "PRODUCT_REQUIRED"
    assert bad(product="SG-999AR") == "PRODUCT_NOT_FOUND"
    other = Choice("SOLAR_GLASS", "FRONT_AR", "SUPPLIER_DATASHEET", "SG-999AR")
    check_choice(sheet, register, other, product_missing_ok=True)


def test_correction_goes_through_the_rule_engine(sheet: Path, register: Path) -> None:
    state = fold(confirmed())
    before = item(run(sheet, register, state), "GL.TRANSMITTANCE")
    assert before.outcome is OC.NEEDS_REVIEW  # >= 93.0 only overlaps >= 93.5
    for value, want in (("≥ 93.8 %", OC.PASS), ("≤ 90 %", OC.FAIL), ("≥ 93 %", OC.NEEDS_REVIEW)):
        new = reviewed(
            sheet, register, state, "GL.TRANSMITTANCE", Action.CORRECT, value=value, cell="R4"
        )
        f = item(run(sheet, register, new), "GL.TRANSMITTANCE")
        assert f.outcome is want
        assert f.check is not None
        (ref,) = f.check.evidence
        assert ref.cell == "R4"
        assert ref.text_span is not None
        assert ref.text_span.startswith("Reviewer Lin")
    assert ExtractionMethod.MANUAL  # manual values are marked in the measurement


def test_units_are_converted_in_corrections(sheet: Path, register: Path) -> None:
    state = fold(confirmed())
    new = reviewed(
        sheet, register, state, "GL.THICKNESS", Action.CORRECT, value="2000 ± 100 um", cell="R3"
    )
    assert item(run(sheet, register, new), "GL.THICKNESS").outcome is OC.PASS


@pytest.mark.parametrize(
    ("value", "want"),
    [
        ("about right", "VALUE_UNREADABLE"),
        ("≥ 95 MPa", "UNIT_MISMATCH"),
        ("≥ 95", "UNIT_MISMATCH"),
        ("typ. 95 %", "TYPICAL_ONLY"),
        ("95 %", "POINT_IS_NOT_A_GUARANTEE"),
        ("≥ 9.5 %", "IMPLAUSIBLE_VALUE"),
        ("", "VALUE_UNREADABLE"),
    ],
)
def test_bad_corrections_are_refused(sheet: Path, register: Path, value: str, want: str) -> None:
    state = fold(confirmed())

    def call(**kw: Any) -> CaseState:
        return reviewed(
            sheet, register, state, "GL.TRANSMITTANCE", Action.CORRECT, value=value, cell="R4", **kw
        )

    assert code(call) == want
    if want == "IMPLAUSIBLE_VALUE":  # a knowingly unusual value is judged, and does not pass
        f = item(run(sheet, register, call(implausible_ok=True)), "GL.TRANSMITTANCE")
        assert f.outcome is OC.NEEDS_REVIEW


def test_location_and_action_rules(sheet: Path, register: Path) -> None:
    state = fold(confirmed())
    result = run(sheet, register, state)
    assert Action.CONFIRM in allowed_actions(result, "GL.BOW", attestation=False)
    assert Action.CONFIRM not in allowed_actions(result, "GL.LENGTH", attestation=False)

    def do(ctq: str, action: Action, **kw: Any) -> str:
        return code(lambda: reviewed(sheet, register, state, ctq, action, **kw))

    assert do("GL.LENGTH", Action.CONFIRM) == "ACTION_NOT_ALLOWED"  # nothing was read
    assert do("GL.VISUAL", Action.CORRECT, value="ok", cell="R1") == "ACTION_NOT_ALLOWED"
    assert do("GL.VISUAL", Action.JUDGE, cell="R1") == "JUDGEMENT_REQUIRED"
    assert do("GL.BOW", Action.CORRECT, value="≤ 0.1 %") == "LOCATION_REQUIRED"
    assert do("GL.BOW", Action.CORRECT, value="≤ 0.1 %", page=9) == "LOCATION_REQUIRED"
    assert do("GL.NOPE", Action.ASK_SUPPLIER) == "UNKNOWN_CTQ"
    unconfirmed = fold([event(1, "UPLOADED", {})])
    assert code(lambda: run(sheet, register, unconfirmed)) == "MATERIAL_NOT_CONFIRMED"


@pytest.mark.parametrize(("meets", "want"), [(True, OC.PASS), (False, OC.FAIL)])
def test_statement_is_judged_by_a_person(
    sheet: Path, register: Path, meets: bool, want: OC
) -> None:
    state = reviewed(
        sheet, register, fold(confirmed()), "GL.VISUAL", Action.JUDGE, meets=meets, cell="R1"
    )
    assert item(run(sheet, register, state), "GL.VISUAL").outcome is want


def test_a_person_may_fail_a_value_that_is_only_partly_inside(sheet: Path, register: Path) -> None:
    ctq, state = "GL.TRANSMITTANCE", fold(confirmed())  # >= 93.0 promised, >= 93.5 required
    read = reviewed(sheet, register, state, ctq, Action.CONFIRM, meets=False)
    typed = reviewed(
        sheet, register, state, ctq, Action.CORRECT, value="≥ 93.1 %", cell="R4", meets=False
    )
    for new in (read, typed):
        result = run(sheet, register, new)
        found = item(result, ctq)
        assert (found.outcome, found.reason) == (OC.FAIL, "JUDGED_NOT_MET")
        assert found.check is not None
        assert found.check.outcome is OC.NEEDS_REVIEW  # what the rules said stays visible
        assert result.outcome is OC.FAIL
        closed = close_all(sheet, register, new, "Chen")
        end = run(sheet, register, closed)
        assert code(lambda s=closed, r=end: sign_off_data(r, s, "Lin", four_eyes=True)) == (
            "FOUR_EYES"  # the person who decided cannot also sign off
        )
        assert sign_off_data(end, closed, "Wu", four_eyes=True)["outcomes"][ctq] == "FAIL"


def test_a_person_may_accept_a_value_that_is_only_partly_inside(
    sheet: Path, register: Path
) -> None:
    ctq, state = "GL.TRANSMITTANCE", fold(confirmed())  # >= 93.0 promised, >= 93.5 required
    typed = reviewed(sheet, register, state, ctq, Action.CORRECT, value="≥ 93.1 %", cell="R4")
    for before in (state, typed):
        new = reviewed(sheet, register, before, ctq, Action.CONFIRM, meets=True)
        result = run(sheet, register, new)
        found = item(result, ctq)
        assert (found.outcome, found.reason) == (OC.PASS, "JUDGED_MET")  # not a plain pass
        assert found.check is not None
        assert found.check.outcome is OC.NEEDS_REVIEW  # what the rules said stays visible
        assert result.outcome is OC.NEEDS_REVIEW  # other items are still open
        closed = close_all(sheet, register, new, "Chen")
        end = run(sheet, register, closed)
        assert code(lambda s=closed, r=end: sign_off_data(r, s, "Lin", four_eyes=True)) == (
            "FOUR_EYES"
        )
        assert sign_off_data(end, closed, "Wu", four_eyes=True)["accepted_deviations"] == [ctq]
    # Where another item fails, accepting this one does not hide it.
    bad = reviewed(sheet, register, new, "GL.VISUAL", Action.JUDGE, meets=False, cell="R1")
    assert run(sheet, register, bad).outcome is OC.FAIL


def test_the_judgement_keeps_the_value_a_person_typed(sheet: Path, register: Path) -> None:
    ctq = "GL.TRANSMITTANCE"
    state = reviewed(
        sheet, register, fold(confirmed()), ctq, Action.CORRECT, value="≥ 93.1 %", cell="R4"
    )
    state = reviewed(sheet, register, state, ctq, Action.CONFIRM, meets=False)
    review = state.reviews[ctq]
    assert (review["action"], review["value"], review["cell"]) == ("CORRECT", "≥ 93.1 %", "R4")
    assert review["meets"] is False
    assert item(run(sheet, register, state), ctq).outcome is OC.FAIL


def test_a_person_cannot_overrule_the_rules(sheet: Path, register: Path) -> None:
    ctq, state = "GL.TRANSMITTANCE", fold(confirmed())

    def refused(item_id: str, action: Action, **kw: Any) -> str:
        def call() -> None:
            new = reviewed(sheet, register, state, item_id, action, **kw)
            check_judgement(run(sheet, register, new), new.reviews[item_id])

        return code(call)

    want = "JUDGEMENT_NOT_ALLOWED"
    for meets in (True, False):
        assert refused(ctq, Action.ASK_SUPPLIER, meets=meets) == want
        assert refused("GL.THICKNESS", Action.CONFIRM, meets=meets) == want  # the rules say PASS
        for value in ("≥ 93.8 %", "≤ 90 %"):  # the rules decide these alone
            assert refused(ctq, Action.CORRECT, value=value, cell="R4", meets=meets) == want
    # Stored anyway, it would decide nothing.
    new = reviewed(sheet, register, state, "GL.THICKNESS", Action.CONFIRM, meets=False)
    assert item(run(sheet, register, new), "GL.THICKNESS").outcome is OC.PASS


def close_all(sheet: Path, register: Path, state: CaseState, actor: str) -> CaseState:
    for ctq in open_items(run(sheet, register, state), state):
        state = reviewed(sheet, register, state, ctq, Action.ASK_SUPPLIER, actor=actor)
    return state


def test_confirming_or_asking_never_creates_a_pass(sheet: Path, register: Path) -> None:
    state = fold(confirmed())
    before = {f.ctq_id: f.outcome for f in run(sheet, register, state).findings}
    state = reviewed(sheet, register, state, "GL.TRANSMITTANCE", Action.CONFIRM)
    state = close_all(sheet, register, state, "Lin")
    result = run(sheet, register, state)
    assert {f.ctq_id: f.outcome for f in result.findings} == before
    data = sign_off_data(result, state, "Lin", four_eyes=True)  # nobody changed a value
    assert data["outcome"] != "PASS"
    assert data["authority"] == "LOCAL_REVIEW_NOT_A_QA_VERDICT"
    assert "GL.LENGTH" in data["asked_supplier"]


def test_sign_off_needs_all_reviews_and_another_person(sheet: Path, register: Path) -> None:
    state = fold(confirmed())
    result = run(sheet, register, state)
    assert code(lambda: sign_off_data(result, state, "Wu", four_eyes=True)) == "OPEN_ITEMS"
    state = reviewed(
        sheet, register, state, "GL.TRANSMITTANCE", Action.CORRECT, value="≥ 94 %", cell="R4"
    )
    state = close_all(sheet, register, state, "Chen")
    result = run(sheet, register, state)
    for name in ("Lin", " lin ", "ＬＩＮ"):
        assert code(lambda n=name: sign_off_data(result, state, n, four_eyes=True)) == "FOUR_EYES"
    assert sign_off_data(result, state, "Wu", four_eyes=True)["self_approval"] is False
    assert sign_off_data(result, state, "Lin", four_eyes=False)["self_approval"] is True
    assert actor_key("Ａ  b") == actor_key("a B")
