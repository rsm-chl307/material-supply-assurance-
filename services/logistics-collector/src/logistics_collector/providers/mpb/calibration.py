"""Generator-calibration statistics from the MPB 99641 history (T2b, P2-WP4 extension).

Vessel level, national (all Taiwan ports pooled). Two statistics feed the synthetic generator:

1. **Port-disruption episodes.** A day is *disrupted* when its container arrivals fall to at
   most ``threshold`` x the median of the surrounding days (centred window, the day itself
   excluded). Neighbouring disrupted days (gap <= ``merge_gap``) form one episode. Lunar New
   Year windows are excluded so seasonal dips are not counted as disruptions.
2. **Lunar New Year arrival profile.** Mean ratio of container arrivals per day, by offset
   from Lunar New Year's Day, against the pre-holiday baseline.

Rules (Owner decision ADR-026): days whose arrivals could fall in a **low-volume month** are
excluded, as are days whose arrivals are not fully covered by the files. Nothing here is a
shipment delay: vessel arrivals are a proxy for port conditions (Vessel != Shipment).
Deterministic: no clock, randomness or network.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from logistics_collector import __version__
from logistics_collector.providers.mpb.classify import ShipGroup, ship_group
from logistics_collector.providers.mpb.model import MpbPortCall

THRESHOLDS = (0.5, 0.6, 0.7)
PRIMARY_THRESHOLD = 0.6
BASELINE_HALF_WINDOW = 14  # days on each side
MIN_BASELINE_DAYS = 14
MERGE_GAP = 1
LNY_EXCLUDE = (-3, 7)  # offsets excluded from disruption detection
LNY_PROFILE = (-10, 15)  # offsets reported in the seasonal profile
LNY_BASELINE = (-30, -9)
LNY_DIP_RATIO = 0.9


@dataclass(frozen=True, slots=True)
class Episode:
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def _month(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _next_month(m: str) -> str:
    y, mm = int(m[:4]), int(m[5:])
    return f"{y + (mm == 12):04d}-{mm % 12 + 1:02d}"


def usable_day(d: date, months_present: set[str], low_volume: set[str]) -> bool:
    """Arrivals on ``d`` appear in the file of month(d) or the next one: both must be usable."""
    months = (_month(d), _next_month(_month(d)))
    return all(m in months_present and m not in low_volume for m in months)


def daily_arrivals(calls: Iterable[MpbPortCall], group: ShipGroup) -> Counter[date]:
    out: Counter[date] = Counter()
    for c in calls:
        if c.arrival is not None and ship_group(c.ship_type) is group:
            out[c.arrival.date()] += 1
    return out


def usable_days(first: date, last: date, months_present: set[str], low: set[str]) -> list[date]:
    out = []
    d = first
    while d <= last:
        if usable_day(d, months_present, low):
            out.append(d)
        d += timedelta(days=1)
    return out


def arrival_ratios(counts: Counter[date], days: Sequence[date]) -> dict[date, float]:
    """Arrivals / median of the usable days within +-BASELINE_HALF_WINDOW (day excluded)."""
    usable = set(days)
    out: dict[date, float] = {}
    for d in days:
        around = [
            counts.get(d + timedelta(days=k), 0)
            for k in range(-BASELINE_HALF_WINDOW, BASELINE_HALF_WINDOW + 1)
            if k != 0 and d + timedelta(days=k) in usable
        ]
        if len(around) < MIN_BASELINE_DAYS:
            continue
        base = median(around)
        if base > 0:
            out[d] = counts.get(d, 0) / base
    return out


def episodes(
    ratios: dict[date, float],
    threshold: float,
    excluded: set[date] = frozenset(),  # type: ignore[assignment]
    merge_gap: int = MERGE_GAP,
) -> list[Episode]:
    out: list[Episode] = []
    cur: Episode | None = None
    for d in sorted(ratios):
        if d in excluded or ratios[d] > threshold:
            continue
        if cur is not None and (d - cur.end).days <= merge_gap + 1:
            cur = Episode(cur.start, d)
        else:
            if cur is not None:
                out.append(cur)
            cur = Episode(d, d)
    if cur is not None:
        out.append(cur)
    return out


def lny_days(lunar_new_year: dict[int, date], offsets: tuple[int, int]) -> set[date]:
    return {
        lny + timedelta(days=k)
        for lny in lunar_new_year.values()
        for k in range(offsets[0], offsets[1] + 1)
    }


def _quantile(values: Sequence[float], q: float) -> float:
    """Linear-interpolation quantile (q in 0..1) of a non-empty sequence."""
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def summarize(eps: Sequence[Episode], usable_day_count: int) -> dict[str, Any]:
    lengths = [float(e.days) for e in eps]
    years = usable_day_count / 365.25
    return {
        "episodes": len(eps),
        "per_year": round(len(eps) / years, 2) if years else None,
        "length_days": None
        if not lengths
        else {
            "min": min(lengths),
            "p50": _quantile(lengths, 0.5),
            "p90": round(_quantile(lengths, 0.9), 2),
            "max": max(lengths),
        },
    }


def lny_profile(
    counts: Counter[date],
    lunar_new_year: dict[int, date],
    months_present: set[str],
    low: set[str],
) -> dict[str, Any]:
    """Mean arrival ratio by offset over years whose window and baseline are fully usable."""
    years: list[int] = []
    per_offset: dict[int, list[float]] = {k: [] for k in range(LNY_PROFILE[0], LNY_PROFILE[1] + 1)}
    for year, lny in sorted(lunar_new_year.items()):
        span = range(min(LNY_BASELINE[0], LNY_PROFILE[0]), LNY_PROFILE[1] + 1)
        if not all(usable_day(lny + timedelta(days=k), months_present, low) for k in span):
            continue
        base = [
            counts.get(lny + timedelta(days=k), 0)
            for k in range(LNY_BASELINE[0], LNY_BASELINE[1] + 1)
        ]
        mean_base = sum(base) / len(base)
        if mean_base <= 0:
            continue
        years.append(year)
        for k in per_offset:
            per_offset[k].append(counts.get(lny + timedelta(days=k), 0) / mean_base)
    mean = {k: round(sum(v) / len(v), 3) for k, v in per_offset.items() if v}
    # Contiguous run of offsets around day 0 whose mean ratio is below LNY_DIP_RATIO.
    dip: tuple[int, int] | None = None
    if mean.get(0, 1.0) < LNY_DIP_RATIO:
        a = b = 0
        while mean.get(a - 1, 1.0) < LNY_DIP_RATIO:
            a -= 1
        while mean.get(b + 1, 1.0) < LNY_DIP_RATIO:
            b += 1
        dip = (a, b)
    return {
        "years_used": years,
        "mean_ratio_by_offset": {str(k): v for k, v in mean.items()},
        "dip_ratio_threshold": LNY_DIP_RATIO,
        "dip_offsets": list(dip) if dip else None,
        "dip_mean_ratio": round(
            sum(mean[k] for k in range(dip[0], dip[1] + 1)) / (dip[1] - dip[0] + 1), 3
        )
        if dip
        else None,
    }


def triangular_from(
    summary: dict[str, Any], sensitivity: Sequence[dict[str, Any]]
) -> dict[str, Any]:
    """low = shortest episode, mode = primary median, high = longest over all thresholds."""
    lengths = [s["length_days"] for s in sensitivity if s["length_days"]]
    primary = summary["length_days"]
    if not primary or not lengths:
        return {"supported": False}
    return {
        "supported": True,
        "low": min(x["min"] for x in lengths),
        "mode": primary["p50"],
        "high": max(x["max"] for x in lengths),
        "unit": "days",
    }


def build_calibration(
    calls: Sequence[MpbPortCall],
    months_present: set[str],
    low_volume: set[str],
    lunar_new_year: dict[int, date],
) -> dict[str, Any]:
    counts = daily_arrivals(calls, ShipGroup.CONTAINER)
    if not counts:
        raise ValueError("no container arrivals")
    days = usable_days(min(counts), max(counts), months_present, low_volume)
    ratios = arrival_ratios(counts, days)
    excluded = lny_days(lunar_new_year, LNY_EXCLUDE)
    runs = {t: episodes(ratios, t, excluded) for t in THRESHOLDS}
    scored = len([d for d in ratios if d not in excluded])
    sens = [{"threshold": t, **summarize(runs[t], scored)} for t in THRESHOLDS]
    primary = next(s for s in sens if s["threshold"] == PRIMARY_THRESHOLD)
    return {
        "method": {
            "group": ShipGroup.CONTAINER.value,
            "signal": "daily container arrivals / median of usable days within +-"
            f"{BASELINE_HALF_WINDOW} d (day excluded)",
            "primary_threshold": PRIMARY_THRESHOLD,
            "thresholds": list(THRESHOLDS),
            "merge_gap_days": MERGE_GAP,
            "min_baseline_days": MIN_BASELINE_DAYS,
            "lny_excluded_offsets": list(LNY_EXCLUDE),
            "low_volume_months_excluded": sorted(low_volume),
        },
        "coverage": {
            "first_arrival_day": min(counts).isoformat(),
            "last_arrival_day": max(counts).isoformat(),
            "usable_days": len(days),
            "scored_days": scored,
        },
        "disruption": {
            "sensitivity": sens,
            "primary_episodes": [
                {"start": e.start.isoformat(), "days": e.days} for e in runs[PRIMARY_THRESHOLD]
            ],
            "proposed_triangular": triangular_from(primary, sens),
        },
        "lunar_new_year": lny_profile(counts, lunar_new_year, months_present, low_volume),
    }


def run_calibration(raw_dir: Path, manifest_path: Path) -> dict[str, Any]:
    """Verify the manifest, read all files, deduplicate, then build the calibration."""
    from logistics_collector.providers.mpb.profile import (
        LOW_VOLUME_SHARE,
        LUNAR_NEW_YEAR,
        ManifestError,
        deduplicate,
        percentile,
        verify_manifest,
    )
    from logistics_collector.providers.mpb.reader import read_mpb_file

    manifest, checks, _extra = verify_manifest(raw_dir, manifest_path)
    bad = [c for c in checks if not c.ok]
    if bad:
        raise ManifestError(f"{len(bad)} file(s) do not match the manifest")
    files = [
        read_mpb_file(raw_dir / c.file, c.month) for c in sorted(checks, key=lambda c: c.month)
    ]
    median_rows = percentile(sorted(float(len(f.calls)) for f in files), 50)
    low = {f.source_month for f in files if len(f.calls) < LOW_VOLUME_SHARE * median_rows}
    unique, _dups, _stats = deduplicate([c for f in files for c in f.calls])
    out = build_calibration(unique, {f.source_month for f in files}, low, LUNAR_NEW_YEAR)
    out["meta"] = {
        "tool": f"msa-logistics-collector {__version__} (calibrate-mpb)",
        "dataset": manifest.get("dataset"),
        "publisher": manifest.get("publisher"),
        "licence": manifest.get("licence"),
        "retrieved_at": manifest.get("retrieved_at"),
        "evidence_class": manifest.get("evidence_class"),
        "files": len(files),
        "unique_calls": len(unique),
    }
    return out


def render_markdown(cal: dict[str, Any]) -> str:
    m, meth, cov = cal["meta"], cal["method"], cal["coverage"]
    dis, lny = cal["disruption"], cal["lunar_new_year"]
    tri = dis["proposed_triangular"]
    lines = [
        "# MPB 99641: generator calibration statistics (T2b)",
        "",
        f"Generated by `{m['tool']}` with:",
        "",
        "```bash",
        COMMAND,
        "```",
        "",
        f"- **Source:** {m['dataset']}, {m['publisher']}; licence {m['licence']}; "
        f"retrieved {m['retrieved_at']}. Evidence class **{m['evidence_class']}** at vessel "
        "level; used here as a **PUBLIC_PROXY** for port conditions.",
        f"- **Input:** {m['files']} files, {m['unique_calls']:,} unique calls. "
        f"Arrival days {cov['first_arrival_day']}..{cov['last_arrival_day']}; "
        f"{cov['usable_days']:,} usable days, {cov['scored_days']:,} scored.",
        f"- **Excluded:** {len(meth['low_volume_months_excluded'])} low-volume months "
        "(Owner decision, ADR-026) and every day whose arrivals could fall in one of them; "
        f"Lunar New Year offsets {meth['lny_excluded_offsets'][0]}..+"
        f"{meth['lny_excluded_offsets'][1]} for disruption detection.",
        "- **Not a shipment delay.** National, all ports pooled, vessel arrivals only "
        "(Vessel ≠ Shipment). Single-port events are diluted and under-detected.",
        "",
        "## 1. Port-disruption episodes",
        "",
        f"Signal: {meth['signal']}. A day is disrupted when the ratio is at most the "
        f"threshold; disrupted days at most {meth['merge_gap_days']} day apart form one "
        "episode. A baseline needs at least "
        f"{meth['min_baseline_days']} usable days.",
        "",
        "| Threshold | Episodes | Per year | Length min / P50 / P90 / max (days) |",
        "|---|---|---|---|",
    ]
    for s in dis["sensitivity"]:
        ln = s["length_days"]
        mark = " (primary)" if s["threshold"] == meth["primary_threshold"] else ""
        span = "n/a" if not ln else f"{ln['min']:g} / {ln['p50']:g} / {ln['p90']:g} / {ln['max']:g}"
        lines.append(f"| {s['threshold']:g}{mark} | {s['episodes']} | {s['per_year']} | {span} |")
    lines += ["", "Primary episodes (start, days):", ""]
    lines.append(
        ", ".join(f"{e['start']} ({e['days']})" for e in dis["primary_episodes"]) or "none"
    )
    lines += ["", "**Proposed `scenario.port_disruption_length`:** "]
    if tri["supported"]:
        lines[-1] += (
            f"Triangular(low {tri['low']:g}, mode {tri['mode']:g}, high {tri['high']:g}) days: "
            "low = shortest episode, mode = primary median, high = longest episode across "
            "the thresholds."
        )
    else:
        lines[-1] += "not supported (no episodes)."
    lines += [
        "",
        "## 2. Lunar New Year arrival profile",
        "",
        f"Mean container arrivals per day relative to the baseline "
        f"(offsets {LNY_BASELINE[0]}..{LNY_BASELINE[1]}), over years with every day usable: "
        f"{', '.join(str(y) for y in lny['years_used']) or 'none'}.",
        "",
        "| Offset | " + " | ".join(lny["mean_ratio_by_offset"]) + " |",
        "|---" * (len(lny["mean_ratio_by_offset"]) + 1) + "|",
        "| Ratio | " + " | ".join(f"{v:.2f}" for v in lny["mean_ratio_by_offset"].values()) + " |",
        "",
    ]
    if lny["dip_offsets"]:
        a, b = lny["dip_offsets"]
        lines.append(
            f"Contiguous dip below {lny['dip_ratio_threshold']:g} around the holiday: offsets "
            f"{a}..+{b} ({b - a + 1} days), mean ratio {lny['dip_mean_ratio']:.2f}."
        )
    else:
        lines.append("No contiguous dip below the threshold at offset 0.")
    lines += [
        "",
        "This is a **Taiwan-side arrival** pattern. The generator's Lunar New Year driver is "
        "an **origin-side factory closure**, which this data does not observe; see the "
        "calibration note in `packages/synthetic-data/src/synthetic_data/assumptions.py`.",
        "",
        "## 3. Limitations",
        "",
        "- Arrival dips reflect port closures, weather and schedule gaps alike; the data has "
        "no cause field. No causal claim is made.",
        "- Threshold and window are analyst choices; the sensitivity table shows their effect.",
        "- A dip in vessel arrivals is not the time a particular cargo waits.",
        "",
    ]
    return "\n".join(lines)


COMMAND = (
    "cd services/logistics-collector && uv run msa-logistics calibrate-mpb "
    "--raw ../../data/public/mpb_99641/raw --manifest ../../data/public/mpb_99641/manifest.json "
    "--report ../../docs/research/logistics/MPB_99641_CALIBRATION.md"
)
