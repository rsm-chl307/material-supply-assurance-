"""Plausible physical ranges per CTQ: detect misread values, never judge conformity.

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
        if raw is not None and abs(Decimal(str(raw))) in inside - outside:
            return f"{key} {raw} occurs only in the test condition"
    return None
