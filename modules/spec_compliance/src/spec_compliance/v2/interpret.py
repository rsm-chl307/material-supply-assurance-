"""Deterministic interpretation of a v2 control-row requirement into structured requirements.

Rules, in order (documented in docs/development/25_SPEC_V2_COA_BENCHMARK_P3.md):

1. INFORMATIONAL criticality -> one INFORMATIONAL requirement (never judged).
2. A requirement that depends on a controlled reference the fixture does not supply
   (visual atlas, model table, master sample, bin table, "await") -> one HOLD requirement.
3. Otherwise split on ";" and read each segment:
   * "A +/- a unit x B +/- b unit"            -> two NOMINAL_TOL requirements;
   * a bound / tolerance / range the value parser understands (after removing a trailing
     location qualifier and a leading "Synthetic bin") -> NUMERIC;
   * "+/- t unit" relative to a drawing nominal -> NUMERIC deviation range [-t, +t];
   * "Synthetic <grade>"                     -> CATEGORICAL;
   * "<number> <unit> nominal"               -> ATTESTATION (declared value without tolerance);
   * other text: kept as ATTESTATION when no numeric segment exists, or when it states a
     requirement ("no", "not", "only", "exact", "match", "without") next to a numeric one;
     otherwise it is a reference note and ignored.
4. Anything that cannot be read safely becomes HOLD ("unparsed requirement"): fail safe.

A requirement needs the controlled drawing when "drawing" occurs in its requirement or
evidence text; a drawing-revision mismatch then blocks automatic judgement.
"""

from __future__ import annotations

import re
from decimal import Decimal

from domain_contracts.spec import ValueKind
from spec_compliance.units import UnitError, parse_unit
from spec_compliance.v2.model import ControlRow, Kind, StructuredRequirement
from spec_compliance.values import Shape, ValueParseError, parse_value

_NUM = r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
_UNIT = r"[A-Za-z%/*0-9^µμ°]+"
_HOLD = (
    ("visual atlas", "approved visual atlas"),
    ("model table", "approved model table"),
    ("master sample", "approved master sample"),
    ("bin table", "approved bin table"),
    ("await", "awaited controlled reference"),
)
_SUFFIX = re.compile(
    r"\s+(?:at drawing control points|at measured locations|of measured edge length|"
    r"at control points)$",
    re.IGNORECASE,
)
_DUAL = re.compile(
    rf"^(?P<n1>{_NUM})\s*\+/-\s*(?P<t1>{_NUM})\s*(?P<u1>{_UNIT})\s+x\s+"
    rf"(?P<n2>{_NUM})\s*\+/-\s*(?P<t2>{_NUM})\s*(?P<u2>{_UNIT})$"
)
_DEVIATION = re.compile(rf"(?:^|\s)\+/-\s*(?P<t>{_NUM})\s*(?P<u>{_UNIT})$")
_CATEGORICAL = re.compile(r"^Synthetic\s+(?P<g>[A-Za-z0-9]+-[A-Za-z0-9]+)$")
_NOMINAL_ONLY = re.compile(rf"^{_NUM}\s*{_UNIT}\s+nominal$", re.IGNORECASE)
_STATES = re.compile(r"\b(no|not|only|exact|match|without)\b", re.IGNORECASE)
_SHAPES = {
    Shape.MIN: ValueKind.MIN,
    Shape.MAX: ValueKind.MAX,
    Shape.NOMINAL_TOL: ValueKind.NOMINAL_TOL,
    Shape.RANGE: ValueKind.RANGE,
}


class _Unreadable(ValueError):
    pass


def _numeric(segment: str) -> dict[str, object] | None:
    text = _SUFFIX.sub("", segment.strip())
    text = re.sub(r"^Synthetic bin\s+", "", text, flags=re.IGNORECASE)
    try:
        parsed = parse_value(text)
    except ValueParseError:
        return None
    kind = _SHAPES.get(parsed.shape)
    if kind is None or parsed.unit_text is None:
        return None
    try:
        unit = parse_unit(parsed.unit_text)
    except UnitError as exc:
        raise _Unreadable(f"unit '{parsed.unit_text}'") from exc
    return {
        "value_kind": kind,
        "unit": unit,
        "lower": parsed.lower,
        "upper": parsed.upper,
        "nominal": parsed.nominal,
        "tol_minus": parsed.tol_minus,
        "tol_plus": parsed.tol_plus,
    }


def _deviation(segment: str, drawing_context: bool) -> dict[str, object] | None:
    text = _SUFFIX.sub("", segment.strip())
    match = _DEVIATION.search(text)
    if match is None or not (drawing_context or "nominal" in text.lower()):
        return None
    head = text[: match.start()].strip()
    if re.search(r"\d", head):  # "2.0 +/- 0.1 mm" is a nominal tolerance, not a deviation
        return None
    try:
        unit = parse_unit(match["u"])
    except UnitError as exc:
        raise _Unreadable(f"unit '{match['u']}'") from exc
    tol = Decimal(match["t"])
    return {
        "value_kind": ValueKind.RANGE,
        "unit": unit,
        "lower": -tol,
        "upper": tol,
        "drawing_relative": True,
    }


def _segment(segment: str, drawing_context: bool) -> list[dict[str, object]] | str:
    """Structured entries for one segment, or the segment text when it is qualitative."""
    text = segment.strip()
    dual = _DUAL.match(text)
    if dual:
        entries = []
        for n, t, u in (("n1", "t1", "u1"), ("n2", "t2", "u2")):
            try:
                unit = parse_unit(dual[u])
            except UnitError as exc:
                raise _Unreadable(f"unit '{dual[u]}'") from exc
            tol = Decimal(dual[t])
            entries.append(
                {
                    "kind": Kind.NUMERIC,
                    "value_kind": ValueKind.NOMINAL_TOL,
                    "unit": unit,
                    "nominal": Decimal(dual[n]),
                    "tol_minus": tol,
                    "tol_plus": tol,
                }
            )
        return entries
    for reader in (_numeric, lambda s: _deviation(s, drawing_context)):
        got = reader(text)
        if got is not None:
            return [{"kind": Kind.NUMERIC, **got}]
    categorical = _CATEGORICAL.match(text)
    if categorical:
        return [
            {
                "kind": Kind.CATEGORICAL,
                "value_kind": ValueKind.CATEGORICAL,
                "allowed_values": (categorical["g"],),
            }
        ]
    if _NOMINAL_ONLY.match(text):
        return [{"kind": Kind.ATTESTATION}]
    return text


def interpret(row: ControlRow, profile: str) -> list[StructuredRequirement]:
    requirement = " ".join(row.requirement.split())
    low = requirement.lower()
    requires_drawing = "drawing" in low or "drawing" in row.evidence.lower()
    base = {
        "clause": row.clause,
        "criticality": row.criticality,
        "method": row.method,
        "requires_drawing": requires_drawing,
    }
    entries: list[dict[str, object]]
    if row.criticality == "INFORMATIONAL":
        entries = [{"kind": Kind.INFORMATIONAL}]
    else:
        hold = next((reason for word, reason in _HOLD if word in low), None)
        if hold is not None:
            entries = [{"kind": Kind.HOLD, "hold_reason": hold}]
        else:
            try:
                entries = _structured(requirement, "drawing" in low)
            except _Unreadable as exc:
                entries = [{"kind": Kind.HOLD, "hold_reason": f"unparsed requirement: {exc}"}]
    out: list[StructuredRequirement] = []
    for index, entry in enumerate(entries):
        key = row.clause + ("abcdefgh"[index] if len(entries) > 1 else "")
        out.append(
            StructuredRequirement(
                key=key,
                parameter=f"{profile}.{key}",
                **base,  # type: ignore[arg-type]
                **entry,  # type: ignore[arg-type]
            )
        )
    return out


def _structured(requirement: str, drawing_context: bool) -> list[dict[str, object]]:
    parts = [p.strip() for p in requirement.split(";") if p.strip()]
    read = [_segment(p, drawing_context) for p in parts]
    if not any(isinstance(r, list) for r in read):
        return [{"kind": Kind.ATTESTATION}]
    entries: list[dict[str, object]] = []
    for item in read:
        if isinstance(item, list):
            entries.extend(item)
        elif _STATES.search(item):
            entries.append({"kind": Kind.ATTESTATION})
    return entries
