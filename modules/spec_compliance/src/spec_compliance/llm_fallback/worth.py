"""The pass rule for a blind test of the AI version (ADR-050, EVALUATION_SYSTEM.md section 3a).

One row per item and document: ``doc_id``, ``asked``, ``status`` and ``basis`` of the label,
``role`` of the model's answer (None without one), ``result``, ``shown_right`` and
``alone_false_pass``. Four measures, never mixed into one figure.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

CLASSES = ("GUARANTEE", "TYPICAL", "NOT_DECLARED")
VALUE_GOAL = 0.5
WORTH_GOAL = 0.7
_SAME = {"SPECIFICATION_LIMIT": "GUARANTEE"}


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def pass_rule(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    stated = [r for r in rows if r["asked"] and r["status"] == "STATED"]
    unknown = {r["basis"] for r in stated} - {*CLASSES, "TEST_RESULT"}
    if unknown:
        raise ValueError(f"unknown label: {sorted(map(str, unknown))}")
    said = [(r, _SAME.get(str(r["role"]), r["role"])) for r in stated]
    classes: dict[str, dict[str, Any]] = {}
    for name in CLASSES:
        mine = [(r, role) for r, role in said if r["basis"] == name]
        right = sum(role == name for _, role in mine)
        classes[name] = {
            "items": len(mine),
            "documents": len({r["doc_id"] for r, _ in mine}),
            "right": right,
            "share": _share(right, len(mine)),
            "called_guarantee": sum(role == "GUARANTEE" for _, role in mine),
        }
    judged = [(r, role) for r, role in said if r["basis"] in CLASSES]
    a, b = classes["GUARANTEE"]["share"], classes["TYPICAL"]["share"]
    average = None if a is None or b is None else (a + b) / 2
    value = _share(sum(bool(r["shown_right"]) for r in stated), len(stated))
    typical_as_guarantee = classes["TYPICAL"]["called_guarantee"]
    # FILLED: the program uses the value without a person.
    used_wrong = sum(
        bool(r["alone_false_pass"]) or (r["result"] == "FILLED" and not r["shown_right"])
        for r in rows
    )
    met = {
        "1_safety": typical_as_guarantee == 0 and used_wrong == 0,
        "2_value": None if value is None else value >= VALUE_GOAL,
        "3_worth": None if average is None else average >= WORTH_GOAL,  # None: not measurable
    }
    return {
        "typical_called_guarantee": typical_as_guarantee,
        "wrong_used_without_a_person": used_wrong,
        "value_right": sum(bool(r["shown_right"]) for r in stated),
        "value_items": len(stated),
        "value_share": value,
        "classes": classes,
        "worth_average": average,
        "both_right": sum(role == r["basis"] and bool(r["shown_right"]) for r, role in judged),
        "both_items": len(judged),
        "met": met,
        "passed": all(x is True for x in met.values()),
    }
