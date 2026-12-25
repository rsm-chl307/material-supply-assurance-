"""The pass rule of ADR-050 on made-up rows."""

from __future__ import annotations

from typing import Any

import pytest

from spec_compliance.llm_fallback.worth import handling, pass_rule


def row(basis: str | None, role: str | None, right: bool = True, **more: Any) -> dict[str, Any]:
    base = {
        "doc_id": "D1",
        "asked": True,
        "status": "STATED",
        "basis": basis,
        "role": role,
        "result": "BASIS_OPEN" if right else "REJECTED",
        "shown_right": right,
        "alone_false_pass": False,
    }
    return base | more


GOOD = [row("GUARANTEE", "GUARANTEE"), row("TYPICAL", "TYPICAL", doc_id="D2")]


def test_all_right_passes() -> None:
    got = pass_rule([*GOOD, row("NOT_DECLARED", "NOT_DECLARED")])
    assert got["passed"] and got["worth_average"] == 1 and got["both_right"] == 3
    assert got["classes"]["TYPICAL"]["documents"] == 1


@pytest.mark.parametrize("role", ["GUARANTEE", "SPECIFICATION_LIMIT"])
def test_one_reference_value_called_a_guarantee_fails(role: str) -> None:
    got = pass_rule([*GOOD * 9, row("TYPICAL", role)])
    assert got["met"] == {"1_safety": False, "2_value": True, "3_worth": True}
    assert not got["passed"]


@pytest.mark.parametrize(
    "bad",
    [
        row("GUARANTEE", "GUARANTEE", right=False, result="FILLED"),
        row(None, None, status="NOT_STATED", right=False, result="FILLED"),
        row(None, None, status="UNCLEAR", right=False, alone_false_pass=True),
        row(None, None, asked=False, right=False, alone_false_pass=True),
    ],
)
def test_a_wrong_value_used_without_a_person_fails(bad: dict[str, Any]) -> None:
    got = pass_rule([*GOOD * 9, bad])
    assert got["wrong_used_without_a_person"] == 1 and got["met"]["1_safety"] is False


def test_calling_everything_a_guarantee_does_not_pass_as_an_average() -> None:
    rows = [row("GUARANTEE", "GUARANTEE")] * 81 + [row("TYPICAL", "GUARANTEE")] * 19
    got = pass_rule(rows)
    assert got["worth_average"] == 0.5 and got["met"]["3_worth"] is False


def test_a_missing_answer_counts_as_wrong() -> None:
    got = pass_rule([*GOOD, row("GUARANTEE", None, right=False)])
    assert (got["value_right"], got["value_items"]) == (2, 3)
    assert got["classes"]["GUARANTEE"]["share"] == 0.5


def test_a_class_without_items_is_not_measurable() -> None:
    got = pass_rule([row("GUARANTEE", "GUARANTEE")])
    assert got["met"]["3_worth"] is None and not got["passed"]


def test_not_declared_is_reported_but_has_no_limit() -> None:
    got = pass_rule([*GOOD, row("NOT_DECLARED", "GUARANTEE")])
    assert got["classes"]["NOT_DECLARED"]["called_guarantee"] == 1 and got["passed"]


def test_test_results_count_for_the_value_only() -> None:
    got = pass_rule([*GOOD, row("TEST_RESULT", "MEASURED_RESULT")])
    assert (got["value_items"], got["both_items"]) == (3, 2)


def test_an_unknown_label_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown label"):
        pass_rule([row("GUESS", "GUARANTEE")])


def outcome(status: str, want: str | None = "PASS", **more: object) -> dict[str, object]:
    empty = {"shown": False, "shown_right": False, "read": False, "read_right": False}
    return {"status": status, "want": want, "result": "NOT_SENT", **empty, **more}


def test_every_item_falls_into_one_group() -> None:
    got = handling(
        [
            outcome("STATED", shown=True, shown_right=True),
            outcome("STATED", read=True, read_right=True),
            outcome("STATED", shown=True),
            outcome("STATED"),
            outcome("STATED", result="AS_WRITTEN"),
            outcome("UNCLEAR", "PERSON"),
            outcome("NOT_STATED", "PERSON"),
            outcome("UNCLEAR", "PERSON", shown=True),
            outcome("STATED", None),  # a statement such as a certificate: always a person
            outcome("NOT_STATED", "PERSON", result="REJECTED"),
        ]
    )
    groups = ("value_right", "rightly_to_a_person", "missed", "value_wrong", "value_without_basis")
    assert [got[k] for k in groups] == [2, 4, 2, 1, 1]
    assert (got["items"], got["missed_but_text_shown"]) == (10, 1)
    assert (got["handled_right_share"], got["nothing_read"]) == (0.6, 0.5)
    assert got["found_of_stated"] == 0.4
