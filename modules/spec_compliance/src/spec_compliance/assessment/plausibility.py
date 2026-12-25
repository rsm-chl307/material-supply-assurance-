"""Checks that detect misread values. They never judge conformity.

* plausible physical ranges per CTQ;
* values taken from the test condition;
* values taken from the section of another product.

The ranges are assumptions and deliberately much wider than any acceptance limit. A value
outside its range was probably misread (another unit, a lost decimal point, a neighbouring row),
so a person must look at the source. Nothing is corrected automatically.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from importlib import resources
from pathlib import Path
from typing import Any

from spec_compliance.v3.layouts import other_product

__all__ = [
    "PlausibleRange",
    "from_condition",
    "implausible",
    "listed_categories",
    "load_category_forms",
    "load_ranges",
    "other_product",
    "register_ranges",
]

_VALUE_KEYS = ("value", "nominal", "lower", "upper")


@dataclass(frozen=True, slots=True)
class PlausibleRange:
    unit: str
    lower: Decimal
    upper: Decimal


def _load(path: Path | None) -> dict[str, Any]:
    source = path or resources.files(__package__) / "plausible_ranges.json"
    data: dict[str, Any] = json.loads(source.read_text("utf-8"))
    return data


def load_category_forms(path: Path | None = None) -> dict[str, re.Pattern[str]]:
    return {k: re.compile(v) for k, v in _load(path)["category_forms"].items()}


def load_ranges(path: Path | None = None) -> dict[str, PlausibleRange]:
    out = {}
    for ctq_id, r in _load(path)["ranges"].items():
        rng = PlausibleRange(r["unit"], Decimal(r["lower"]), Decimal(r["upper"]))
        if rng.lower >= rng.upper:
            raise ValueError(f"{ctq_id}: empty plausible range")
        out[ctq_id] = rng
    return out


def listed_categories(register: Path) -> dict[str, tuple[str, ...]]:
    """Accepted values of the items without a shipped form (added by an administrator)."""
    shipped, out = load_category_forms(), {}
    for family in json.loads(register.read_text("utf-8"))["families"].values():
        for c in family["ctqs"]:
            if c["kind"] == "CATEGORICAL" and c["ctq_id"] not in shipped:
                own = [c["requirement"], *c.get("variant_requirements", {}).values()]
                values = [a for r in own if r for a in r.get("allowed", ())]
                out[c["ctq_id"]] = tuple(dict.fromkeys(values))
    return out


def register_ranges(register: Path) -> dict[str, PlausibleRange]:
    """The shipped ranges, and those stored with items an administrator added (ADR-046)."""
    out = load_ranges()
    for family in json.loads(register.read_text("utf-8"))["families"].values():
        for c in family["ctqs"]:
            if r := c.get("plausible"):
                out[c["ctq_id"]] = PlausibleRange(
                    c["unit"], Decimal(r["lower"]), Decimal(r["upper"])
                )
    return out


def implausible(value: Mapping[str, Any], rng: PlausibleRange) -> str | None:
    """Why an extracted value (canonical unit) is implausible, or None."""
    for key in _VALUE_KEYS:
        raw = value.get(key)
        if raw is None:
            continue
        v = Decimal(str(raw))
        if not rng.lower <= v <= rng.upper:
            return f"{key} {raw} {rng.unit} outside {rng.lower}..{rng.upper}"
    return None


_UNIT_FACTORS = tuple(Decimal(f) for f in ("0.0001", "0.001", "1000", "10000"))
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _numbers(text: str) -> set[Decimal]:
    return {Decimal(n) for n in _NUMBER.findall(unicodedata.normalize("NFKC", text))}


def from_condition(value: Mapping[str, Any], quote: str, context: str) -> str | None:
    """Why a value seems to be read from the test condition ("100 mm/min" -> "min 100").

    Reported only when a number of the value occurs in the condition text and nowhere else in
    the quoted source; converted units therefore never trigger it.
    """
    if not context:
        return None
    rest = unicodedata.normalize("NFKC", quote)
    parts = [p.strip() for p in unicodedata.normalize("NFKC", context).split(";") if p.strip()]
    for part in parts:
        rest = rest.replace(part, " ")
    inside, outside = _numbers(" ".join(parts)), _numbers(rest)
    for key in _VALUE_KEYS:
        raw = value.get(key)
        if raw is None:
            continue
        v = abs(Decimal(str(raw)))
        # "2000 ± 130 um" read as 2.0 mm: the value is outside the condition, in another unit.
        converted = any(v * f in outside for f in _UNIT_FACTORS)
        if v in inside - outside and not converted:
            return f"{key} {raw} occurs only in the test condition"
    return None
