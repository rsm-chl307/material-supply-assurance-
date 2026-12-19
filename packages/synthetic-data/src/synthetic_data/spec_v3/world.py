"""Latent truth for the v3 corpus: suppliers, products, guaranteed / typical / measured values,
buyer requirements and their amendments.

Values are drawn order-independently with ``rng_for(seed, purpose, entity)`` so adding a
supplier never reshuffles another. Most supplier guarantees meet the buyer requirement; a
deterministic minority is weaker, so the corpus also contains genuine non-conformances that a
downstream compliance check must catch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from synthetic_data.rng import rng_for
from synthetic_data.spec_v3.ctq import Ctq, Register, Requirement

STYLES = ("CN_BILINGUAL", "EN_INTL", "EN_LOCALE")
WEAK_SHARE = 0.12
BUYER = "SYN-BUYER-TW"
BUYER_NAME = "Synthetic Module Plant (Taiwan)"


@dataclass(frozen=True, slots=True)
class Value:
    """What a supplier states (guaranteed limit and typical) and what a lot measured."""

    guaranteed: Requirement
    typical: str | None = None
    measured: str | None = None
    weak: bool = False  # guaranteed limit does not meet the buyer requirement


@dataclass(frozen=True, slots=True)
class Product:
    product_id: str
    supplier_id: str
    family: str
    variant: str
    grade: str
    values: dict[str, Value]


@dataclass(frozen=True, slots=True)
class Supplier:
    supplier_id: str
    name: str
    family: str
    style: str
    products: tuple[Product, ...]


@dataclass(frozen=True, slots=True)
class Amendment:
    ctq_id: str
    variant: str
    old: Requirement
    new: Requirement
    effective: date


@dataclass(slots=True)
class World:
    seed: int
    register: Register
    suppliers: dict[str, list[Supplier]] = field(default_factory=dict)
    amendments: dict[str, list[Amendment]] = field(default_factory=dict)
    base_date: date = date(2026, 1, 15)

    def requirement(self, ctq: Ctq, variant: str, on: date | None = None) -> Requirement:
        """The buyer requirement in force on ``on`` (latest amendment effective by then)."""
        req = ctq.requirement_for(variant)
        for amd in self.amendments.get(ctq.family, []):
            same = amd.ctq_id == ctq.ctq_id and amd.variant == variant
            if same and (on is None or amd.effective <= on):
                req = amd.new
        return req


def q(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step


def step_of(ctq: Ctq, *texts: str | None) -> Decimal:
    if ctq.resolution:
        return Decimal(ctq.resolution)
    places = 0
    for t in texts:
        if t and "E" not in t.upper():
            exp = Decimal(t).as_tuple().exponent
            if isinstance(exp, int):
                places = max(places, -exp)
    return Decimal(1).scaleb(-places)


def _fmt(d: Decimal, step: Decimal) -> str:
    exp = step.as_tuple().exponent
    places = max(0, -exp) if isinstance(exp, int) else 0
    return f"{d:.{places}f}"


def _sci(d: Decimal) -> str:
    exponent = d.adjusted()
    mantissa = d.scaleb(-exponent)
    return f"{mantissa:.1f}E{exponent}"


def _bound(comp: str, value: str) -> Requirement:
    return Requirement(lower=value) if comp == "MIN" else Requirement(upper=value)


def _supplier_value(ctq: Ctq, req: Requirement, key: str, seed: int, weak: bool) -> Value:
    rng = rng_for(seed, "v3-value", key)
    comp = ctq.comparator
    if comp == "CATEGORICAL":
        allowed = list(req.allowed)
        if weak:
            alt = {
                "EN.TYPE": "EVA",
                "AF.ALLOY_TEMPER": "6060-T66",
                "CE.BUSBARS": "18BB",
                "JB.IP_RATING": "IP67",
                "JB.CONNECTOR": "H4",
                "JB.FLAMMABILITY": "V-1",
            }
            return Value(Requirement(allowed=(alt.get(ctq.ctq_id, "OTHER"),)), weak=True)
        pick = allowed[rng.randrange(len(allowed))]
        return Value(Requirement(allowed=(pick,)), typical=None, measured=pick)
    if comp == "ATTESTATION":
        return Value(Requirement(text="CONFORMS" if not weak else "DEVIATION REQUESTED"), weak=weak)
    assert ctq.supplier_range is not None
    sci = "E" in (req.lower or req.upper or "").upper()
    lo_r, hi_r = Decimal(ctq.supplier_range[0]), Decimal(ctq.supplier_range[1])
    span = hi_r - lo_r if hi_r != lo_r else abs(lo_r) * Decimal("0.05") or Decimal(1)
    step = step_of(ctq, req.lower, req.upper, req.nominal, req.tol, *ctq.supplier_range)
    frac = Decimal(str(round(rng.uniform(0.05, 0.35), 3)))
    if comp in ("MIN", "MAX"):
        limit = Decimal(req.lower if comp == "MIN" else req.upper)  # type: ignore[arg-type]
        better = 1 if comp == "MIN" else -1
        delta = span * frac * (Decimal("0.5") if not weak else Decimal("0.6"))
        if sci:
            stronger = (not weak) == (comp == "MIN")
            g = limit * (Decimal(3) if stronger else Decimal("0.5"))
            typ = g * 2 if comp == "MIN" else g / 2
            meas = g * Decimal(str(round(rng.uniform(1.1, 3.0), 2)))
            gs = _sci(g)
            return Value(
                _bound(comp, gs),
                typical=_sci(typ),
                measured=_sci(meas),
                weak=weak,
            )
        if lo_r == hi_r:  # the market offers exactly this rating (e.g. 1500 V systems)
            g = limit if not weak else q(limit * Decimal("0.67"), step)
            return Value(
                _bound(comp, _fmt(g, step)),
                typical=_fmt(g, step),
                measured=_fmt(g, step),
                weak=weak,
            )
        g = limit + better * delta * (1 if not weak else -1)
        if not weak and rng.random() < 0.35:
            g = limit  # many suppliers guarantee exactly the buyer limit
        g = q(g, step)
        if weak and g == limit:
            g = limit - better * step
        typ = q(g + better * span * Decimal("0.15"), step)
        meas = q(g + better * span * Decimal(str(round(rng.uniform(0.02, 0.4), 3))), step)
        return Value(
            _bound(comp, _fmt(g, step)),
            typical=_fmt(typ, step),
            measured=_fmt(meas, step),
            weak=weak,
        )
    if comp == "RANGE":
        lo, hi = Decimal(req.lower), Decimal(req.upper)  # type: ignore[arg-type]
        width = hi - lo
        shrink = width * frac * Decimal("0.3")
        if weak:
            glo, ghi = q(lo - width * Decimal("0.08"), step), hi
            if glo == lo:
                glo = lo - step
        else:
            glo, ghi = q(lo + shrink, step), q(hi - shrink, step)
        mid = (glo + ghi) / 2
        meas = q(mid + (ghi - glo) * Decimal(str(round(rng.uniform(-0.3, 0.3), 3))), step)
        return Value(
            Requirement(lower=_fmt(glo, step), upper=_fmt(ghi, step)),
            typical=_fmt(q(mid, step), step),
            measured=_fmt(meas, step),
            weak=weak,
        )
    # NOMINAL_TOL
    nom, tol = Decimal(req.nominal), Decimal(req.tol)  # type: ignore[arg-type]
    tstep = step_of(ctq, req.tol, *ctq.supplier_range)
    if weak:
        gtol = q(tol * Decimal("1.5"), tstep)
        if gtol == tol:
            gtol = tol + tstep
    else:
        gtol = q(min(tol, Decimal(ctq.supplier_range[0]) + span * frac), tstep)
        gtol = min(gtol, tol)
        if gtol <= 0:
            gtol = tol
    meas = q(
        nom + gtol * Decimal(str(round(rng.uniform(-0.7, 0.7), 2))),
        tstep / 10 if tstep >= 1 else tstep,
    )
    nstep = step_of(ctq, req.nominal)
    return Value(
        Requirement(nominal=_fmt(nom, nstep), tol=_fmt(gtol, tstep)), measured=str(meas), weak=weak
    )


GRADE_STEMS = {
    "SOLAR_GLASS": ("SG", "AR"),
    "ENCAPSULANT_FILM": ("EF", "P"),
    "ALUMINUM_FRAME": ("AFP", "35"),
    "TOPCON_CELL": ("TC", "G12R"),
    "JUNCTION_BOX": ("JX", "30A"),
}


def build_world(
    register: Register, *, seed: int, suppliers_per_family: int, products_per_variant: int = 1
) -> World:
    world = World(seed=seed, register=register)
    for code, fam in register.families.items():
        sups: list[Supplier] = []
        for s in range(suppliers_per_family):
            sid = f"SYN-{fam.prefix}-S{s + 1:02d}"
            style = STYLES[s % len(STYLES)]
            products: list[Product] = []
            for vi, variant in enumerate(fam.variants):
                for p in range(products_per_variant):
                    pid = f"{sid}-{variant}-{p + 1}"
                    stem, suffix = GRADE_STEMS[code]
                    grade = f"{stem}-{s + 1}{vi + 1}{p + 1}{suffix}"
                    applicable = [c for c in fam.ctqs if c.applies_to(variant)]
                    rng = rng_for(seed, "v3-weak", pid)
                    weak_ids = {c.ctq_id for c in applicable if rng.random() < WEAK_SHARE}
                    values = {
                        c.ctq_id: _supplier_value(
                            c,
                            c.requirement_for(variant),
                            f"{pid}/{c.ctq_id}",
                            seed,
                            c.ctq_id in weak_ids,
                        )
                        for c in applicable
                    }
                    products.append(Product(pid, sid, code, variant, grade, values))
            sups.append(
                Supplier(
                    sid,
                    f"Synthetic {fam.label} Supplier {chr(65 + s)}",
                    code,
                    style,
                    tuple(products),
                )
            )
        world.suppliers[code] = sups
        # One tightening amendment per family on its first numeric MIN/MAX CTQ per variant.
        amds: list[Amendment] = []
        rng = rng_for(seed, "v3-amendment", code)
        for variant in fam.variants:
            cands = [
                c
                for c in fam.ctqs
                if c.applies_to(variant)
                and c.comparator in ("MIN", "MAX")
                and c.supplier_range is not None
                and c.supplier_range[0] != c.supplier_range[1]
                and "E"
                not in (
                    c.requirement_for(variant).lower or c.requirement_for(variant).upper or ""
                ).upper()
            ]
            if not cands:
                continue
            c = cands[rng.randrange(len(cands))]
            old = c.requirement_for(variant)
            step = step_of(c, old.lower, old.upper, *c.supplier_range)  # type: ignore[misc]
            span = abs(Decimal(c.supplier_range[1]) - Decimal(c.supplier_range[0]))  # type: ignore[index]
            delta = max(step, q(span * Decimal("0.1"), step))
            if c.comparator == "MIN":
                new = Requirement(lower=_fmt(Decimal(old.lower) + delta, step))  # type: ignore[arg-type]
            else:
                new = Requirement(upper=_fmt(Decimal(old.upper) - delta, step))  # type: ignore[arg-type]
            amds.append(
                Amendment(c.ctq_id, variant, old, new, world.base_date + timedelta(days=150))
            )
        world.amendments[code] = amds
    return world
