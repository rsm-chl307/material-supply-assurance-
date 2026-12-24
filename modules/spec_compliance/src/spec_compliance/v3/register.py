"""The buyer CTQ register as the extractor sees it: names, aliases, units and variants.

The register is buyer configuration passed in by path (the synthetic corpus ships one at
``packages/synthetic-data/src/synthetic_data/spec_v3/ctq_register.json``); this module never
imports the generator. Labels are matched on a *skeleton* that folds common print and OCR
confusions (``l``/``i``, ``c``/``e``, ``0``/``o``, ``rn``/``m``) and punctuation, so a typo in a
label still matches while numbers and units are left to the value parser.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CtqSpec:
    ctq_id: str
    family: str
    name: str
    aliases: tuple[str, ...]
    kind: str
    comparator: str
    unit: str
    excluded_variants: frozenset[str]
    reference: Decimal | None = None  # register nominal / limit: breaks ties between shared labels

    def applies_to(self, variant: str | None) -> bool:
        return variant is None or variant not in self.excluded_variants


@dataclass(frozen=True, slots=True)
class FamilySpec:
    code: str
    prefix: str
    label: str
    label_zh: str
    variants: dict[str, str]
    ctqs: tuple[CtqSpec, ...]


_FOLD = str.maketrans("lc0", "ieo")
_CJK = r"[\u3400-\u9fff]"
# "拉伸强度Tensile strength": the names in two languages touch (0.5.0).
SCRIPT_CHANGE = re.compile(rf"(?<={_CJK})(?=[A-Za-z])|(?<=[A-Za-z])(?={_CJK})")


def skeleton(text: str) -> str:
    """Comparison key folding common OCR confusions (l/i, c/e, 0/o, rn/m) and punctuation."""
    t = SCRIPT_CHANGE.sub(" ", unicodedata.normalize("NFKC", text)).lower()
    t = t.replace("rn", "m").translate(_FOLD)
    t = re.sub(r"[\s\-_.:;,()/\[\]]+", " ", t)
    return t.strip()


def load_register(path: Path | str) -> dict[str, FamilySpec]:
    data = json.loads(Path(path).read_text("utf-8"))
    out: dict[str, FamilySpec] = {}
    for code, fam in data["families"].items():
        ctqs = []
        for c in fam["ctqs"]:
            aliases = tuple(dict.fromkeys([c["name"], *c["aliases"]["en"], *c["aliases"]["zh"]]))
            excluded = frozenset(
                k for k, v in c.get("variant_requirements", {}).items() if v is None
            )
            req = c.get("requirement", {})
            ref = next((req[k] for k in ("nominal", "lower", "upper") if req.get(k)), None)
            try:
                reference = Decimal(ref) if ref is not None else None
            except InvalidOperation:
                reference = None
            ctqs.append(
                CtqSpec(
                    c["ctq_id"],
                    code,
                    c["name"],
                    aliases,
                    c["kind"],
                    c["comparator"],
                    c["unit"],
                    excluded,
                    reference,
                )
            )
        out[code] = FamilySpec(
            code,
            fam["prefix"],
            fam["label"],
            fam.get("label_zh", ""),
            dict(fam["variants"]),
            tuple(ctqs),
        )
    return out
