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
from collections.abc import Mapping, Sequence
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


_CODE = re.compile(r"\b([A-Z]{1,5})-?\d[A-Z0-9]*(?:[-/][A-Z0-9]+)*")


def other_product(section: Sequence[str], target: str | None) -> str | None:
    """A sibling product code named by the heading path instead of the target product.

    Siblings share the letter prefix of the target ("SG-211AR" for "SG-221AR"). The innermost
    heading that names a sibling or the target decides, so a series title above the target's
    own card does no harm. Standards such as "IEC 62790" have another prefix and are ignored.
    """
    if not target:
        return None
    want = unicodedata.normalize("NFKC", target).upper()
    prefix = _CODE.match(want)
    if prefix is None:
        return None
    for heading in reversed(section):
        text = unicodedata.normalize("NFKC", heading).upper()
        if want in text:
            return None
        for m in _CODE.finditer(text):
            if m.group(1) == prefix.group(1):
                return m.group(0)
    return None
