# ruff: noqa: E501 - template sentences are kept whole for readability.
"""Varied non-CTQ clause text for long documents (v3.1).

v3.0 padded long documents with recombinations of twelve fixed sentences. v3.1 draws clauses
from topic templates whose numeric slots have plausible, slot-specific ranges, and groups them
into numbered subsections (``1.3 Packaging`` -> ``1.3.1``, ``1.3.2``) as real tenders do.

The slots are **distractor numbers**: values with units (mm, %, °C, V, days, months, pieces)
that look like specification limits but are commercial, packaging, sampling or test-environment
figures, not CTQs. A reader that grabs "the first number with mm" fails here, as it would on a
real tender.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

# Slot name -> plausible values.
SLOTS: dict[str, tuple[object, ...]] = {
    "days": (5, 7, 10, 14, 15, 21, 30, 45, 60, 90),
    "wdays": (2, 3, 5, 7, 10),
    "notice": (30, 60, 90, 180),
    "months": (3, 6, 12, 18, 24),
    "warranty": (12, 24, 36, 60),
    "years": (3, 5, 7, 10, 15),
    "ld": (0.5, 1, 2),
    "cap": (5, 10, 15),
    "retention": (5, 10),
    "rh": (40, 50, 60, 65),
    "moist": (0.5, 1, 2),
    "tmin": (5, 10, 15),
    "tmax": (30, 35, 40),
    "tlab": (23, 25),
    "layers": (2, 3, 4, 5),
    "pcs": (20, 25, 30, 40, 50),
    "pallet_mm": (1150, 1200, 1250, 1300),
    "pallet_kg": (800, 1000, 1200, 1500),
    "edge_mm": (50, 100, 150),
    "copies": (2, 3, 4),
    "lots": (3, 5),
    "skip": (5, 10, 20),
    "aql": ("0.65", "1.0", "1.5", "2.5"),
    "level": ("I", "II", "III"),
    "sample": (5, 8, 13, 20, 32, 50, 80, 125),
    "hours": (2, 4, 24, 48),
    "salt": (48, 96, 240),
    "ppm": (100, 500, 1000),
    "score": (70, 80, 85),
    "volts": (1000, 2500, 5000),
    "db": (75, 80, 85),
    "partial": (2, 3),
    "price_m": (3, 6, 12),
}

TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Delivery", (
        "Delivery shall be completed within {days} days of the purchase order date.",
        "Partial shipments require written consent and are limited to {partial} per order.",
        "The supplier shall confirm the delivery schedule within {wdays} working days.",
        "Late delivery incurs liquidated damages of {ld} % of the order value per week, capped at {cap} %.",
        "Delivery terms are DAP Taichung port unless the purchase order states otherwise.",
    )),
    ("Packaging", (
        "Pallet height shall not exceed {pallet_mm} mm and gross weight shall not exceed {pallet_kg} kg.",
        "Each crate shall carry at most {pcs} pieces separated by interleaving material.",
        "Desiccant shall keep relative humidity inside the package below {rh} %.",
        "Stacking is limited to {layers} layers during sea transport.",
        "Packaging moisture content shall not exceed {moist} % at dispatch.",
        "Labels shall be placed {edge_mm} mm from the pallet corner and remain legible after {salt} h of salt mist.",
    )),
    ("Storage", (
        "Goods shall be stored indoors between {tmin} °C and {tmax} °C away from direct sunlight.",
        "Opened packages shall be used within {days} days.",
        "Stock is rotated first-in first-out; material older than {months} months requires re-test.",
        "Storage humidity shall not exceed {rh} % relative humidity.",
    )),
    ("Warranty", (
        "The supplier warrants conformity for {warranty} months from delivery.",
        "Defects reported within {days} days of receipt shall be replaced free of charge.",
        "Warranty claims shall be answered within {wdays} working days.",
    )),
    ("Payment and prices", (
        "Payment terms are {days} days net from receipt of a correct invoice.",
        "A retention of {retention} % applies until acceptance of the final lot.",
        "Prices remain fixed for {price_m} months from the date of order.",
    )),
    ("Documentation", (
        "Each lot shall be accompanied by a certificate of analysis within {days} days of shipment.",
        "Type-test reports older than {years} years are not accepted.",
        "Drawings and data sheets shall be submitted in {copies} copies for approval.",
        "Records shall be retained for {years} years after the last delivery.",
    )),
    ("Change control", (
        "Process or material changes require notification at least {notice} days in advance.",
        "A change of production site requires re-qualification of {lots} consecutive lots.",
        "The buyer will respond to a change request within {wdays} working days.",
    )),
    ("Audit", (
        "The buyer may audit the supplier with {days} days' notice.",
        "Major audit findings shall be closed within {days} days.",
        "The supplier shall achieve an audit score of at least {score} % to remain approved.",
    )),
    ("Sampling", (
        "Incoming inspection uses general inspection level {level}, AQL {aql}.",
        "The sample size is {sample} pieces per lot unless the IQC standard states otherwise.",
        "Skip-lot inspection may apply after {skip} consecutive accepted lots.",
        "Reference samples of each lot shall be retained for {months} months.",
    )),
    ("Test conditions", (
        "Unless otherwise stated, tests are performed at {tlab} ± 2 °C and {rh} ± 5 % relative humidity.",
        "Specimens shall be conditioned for {hours} hours before testing.",
        "Measuring instruments shall be calibrated at intervals not exceeding {months} months.",
        "Insulation test equipment shall be rated for at least {volts} V.",
    )),
    ("Health, safety and environment", (
        "Materials shall comply with RoHS; restricted substances shall not exceed {ppm} ppm in homogeneous parts.",
        "Safety data sheets shall be reviewed every {years} years.",
        "Noise at the loading bay shall not exceed {db} dB(A).",
    )),
    ("Non-conformance", (
        "Rejected lots shall be collected within {days} days at the supplier's expense.",
        "A corrective-action report (8D) is due within {days} days of a complaint.",
        "Repeated non-conformance in {lots} lots within {months} months may lead to disqualification.",
    )),
)  # fmt: skip


def _fill(template: str, rng: random.Random) -> str:
    values = {k: v[rng.randrange(len(v))] for k, v in SLOTS.items()}
    return template.format(**values)


def _clause(rng: random.Random, templates: tuple[str, ...]) -> str:
    picks = rng.sample(templates, min(len(templates), rng.choice([1, 2, 2])))
    return " ".join(_fill(t, rng) for t in picks)


def clauses(rng: random.Random, section: str, n: int, *, start: int = 1) -> list[str]:
    """``n`` flat clauses ``section.k Topic. text`` (short sections and unnumbered prose)."""
    out = []
    for k in range(n):
        topic, templates = TOPICS[rng.randrange(len(TOPICS))]
        out.append(f"{section}.{start + k} {topic}. {_clause(rng, templates)}")
    return out


@dataclass(frozen=True, slots=True)
class Entry:
    kind: str  # "heading" | "para"
    number: str
    text: str

    def render(self) -> str:
        return f"{self.number} {self.text}"


def structured(rng: random.Random, section: str, n: int) -> list[Entry]:
    """About ``n`` clauses in topic subsections: ``section.s Topic`` then ``section.s.k``.

    Within a subsection the slot values are drawn once and each template is used at most
    once, so a subsection does not contradict itself. One clause in five adds a sentence
    from another topic, as drafts drift.
    """
    entries: list[Entry] = []
    sub = made = 0
    while made < n:
        sub += 1
        topic, templates = TOPICS[rng.randrange(len(TOPICS))]
        values = {k: v[rng.randrange(len(v))] for k, v in SLOTS.items()}
        pool = list(templates)
        rng.shuffle(pool)
        size = min(n - made, len(pool), rng.randint(3, 6))
        entries.append(Entry("heading", f"{section}.{sub}", topic))
        for k in range(size):
            text = pool[k].format(**values)
            if rng.random() < 0.2:
                other = TOPICS[rng.randrange(len(TOPICS))][1]
                text += " " + _fill(other[rng.randrange(len(other))], rng)
            entries.append(Entry("para", f"{section}.{sub}.{k + 1}", text))
        made += size
    return entries
