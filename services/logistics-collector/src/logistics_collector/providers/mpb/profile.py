"""Reproducible profile of the MPB 99641 history (analysis only, vessel level).

Input: a raw directory and the download manifest. Every file's SHA-256 is verified against
the manifest before anything is read. Output: a JSON-serializable dict (``build_profile``)
and a Markdown report rendered from that dict only (``render_markdown``), so the JSON alone
reproduces the report.

No wall-clock time, randomness or network is used: the same inputs give identical output.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from logistics_collector import __version__
from logistics_collector.providers.mpb.classify import (
    CARGO_GROUPS,
    OriginKind,
    ShipGroup,
    is_bilingual_port,
    normalize_port,
    origin_kind,
    ship_group,
)
from logistics_collector.providers.mpb.model import (
    FIELDS,
    IssueCode,
    MpbFile,
    MpbPortCall,
    RowIssue,
)
from logistics_collector.providers.mpb.reader import read_mpb_file

#: Lunar New Year's Day (first day of the first lunar month), 2020-2026.
LUNAR_NEW_YEAR: dict[int, date] = {
    2020: date(2020, 1, 25),
    2021: date(2021, 2, 12),
    2022: date(2022, 2, 1),
    2023: date(2023, 1, 22),
    2024: date(2024, 2, 10),
    2025: date(2025, 1, 29),
    2026: date(2026, 2, 17),
}
#: Days relative to Lunar New Year's Day: holiday window and pre-holiday baseline.
LNY_WINDOW = (-2, 5)
LNY_BASELINE = (-30, -9)
#: A month is flagged low-volume if its row count is below this share of the median month.
LOW_VOLUME_SHARE = 0.65
PERCENTILES = (10, 50, 90, 99)
STAY_TYPES = ("全貨櫃船", "半貨櫃船", "散裝船", "雜貨船", "多用途船", "油化船", "油輪", "汽車船")


class ManifestError(ValueError):
    """The raw files do not match the manifest."""


@dataclass(frozen=True, slots=True)
class FileCheck:
    month: str
    file: str
    expected_sha256: str
    actual_sha256: str | None
    expected_bytes: int | None
    actual_bytes: int | None

    @property
    def ok(self) -> bool:
        return self.actual_sha256 == self.expected_sha256 and (
            self.expected_bytes is None or self.actual_bytes == self.expected_bytes
        )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest(
    raw_dir: Path, manifest_path: Path
) -> tuple[dict[str, Any], list[FileCheck], list[str]]:
    """Check every manifest entry; return (manifest, checks, files not in manifest)."""
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    checks: list[FileCheck] = []
    listed: set[str] = set()
    for entry in manifest["files"]:
        name = str(entry["file"])
        listed.add(name)
        path = raw_dir / name
        exists = path.is_file()
        checks.append(
            FileCheck(
                month=str(entry["month"]),
                file=name,
                expected_sha256=str(entry["sha256"]).lower(),
                actual_sha256=sha256_file(path) if exists else None,
                expected_bytes=int(entry["bytes"]) if "bytes" in entry else None,
                actual_bytes=path.stat().st_size if exists else None,
            )
        )
    extra = sorted(p.name for p in raw_dir.iterdir() if p.is_file() and p.name not in listed)
    return manifest, checks, extra


# ---------------------------------------------------------------- statistics helpers


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile (Hyndman-Fan type 7, numpy's default)."""
    if not sorted_values:
        raise ValueError("empty sample")
    pos = (len(sorted_values) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_values[lo])
    return float(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo))


def distribution(values: Iterable[float]) -> dict[str, Any]:
    v = sorted(values)
    if not v:
        return {"n": 0}
    out: dict[str, Any] = {"n": len(v), "min": round(v[0], 2), "max": round(v[-1], 2)}
    for q in PERCENTILES:
        out[f"p{q}"] = round(percentile(v, q), 2)
    out["mean"] = round(sum(v) / len(v), 2)
    return out


def _share(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _month(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _next_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:])
    return f"{y + (m == 12):04d}-{(m % 12) + 1:02d}"


def _months_between(first: str, last: str) -> list[str]:
    out = [first]
    while out[-1] != last:
        out.append(_next_month(out[-1]))
    return out


def _time_shape(raw: str | None) -> str:
    if raw is None or raw.strip() == "":
        return "empty"
    return re.sub(r"\d", "9", raw.strip())


# ---------------------------------------------------------------- deduplication


def deduplicate(
    calls: Sequence[MpbPortCall],
) -> tuple[list[MpbPortCall], list[MpbPortCall], dict[str, Any]]:
    """Mark duplicate calls (same vessel key and same actual arrival) and drop repeats.

    The first occurrence (by file month, then row) is kept; later ones are returned
    separately with a ``DUPLICATE_CALL`` issue and are excluded from the unique set. Calls
    without an arrival time or vessel key cannot be keyed and are kept as they are.
    """
    ordered = sorted(calls, key=lambda c: (c.source_month, c.source_file, c.row_number))
    first: dict[tuple[str, str], MpbPortCall] = {}
    unique: list[MpbPortCall] = []
    duplicates: list[MpbPortCall] = []
    within = across = exact = 0
    for c in ordered:
        key_vessel = c.vessel_key
        if c.arrival is None or key_vessel is None:
            unique.append(c)
            continue
        key = (key_vessel, c.arrival.isoformat())
        kept = first.get(key)
        if kept is None:
            first[key] = c
            unique.append(c)
            continue
        if kept.source_file == c.source_file:
            within += 1
        else:
            across += 1
        same = {k: v.strip() for k, v in kept.raw} == {k: v.strip() for k, v in c.raw}
        exact += same
        duplicates.append(
            replace(
                c,
                issues=(
                    *c.issues,
                    RowIssue(
                        IssueCode.DUPLICATE_CALL, None, f"{kept.source_file}:{kept.row_number}"
                    ),
                ),
            )
        )
    stats = {
        "rows": len(calls),
        "unique_calls": len(unique),
        "duplicates_within_file": within,
        "duplicates_across_files": across,
        "duplicates_identical_all_fields": exact,
        "unkeyed_rows": sum(1 for c in calls if c.arrival is None or c.vessel_key is None),
    }
    return unique, duplicates, stats


# ---------------------------------------------------------------- profile sections


def _filled(c: MpbPortCall, name: str) -> bool:
    v = c.raw_value(name)
    return v is not None and v.strip() != ""


def _fill_rates(calls: Sequence[MpbPortCall]) -> dict[str, float | None]:
    n = len(calls)
    out = {f: _share(sum(_filled(c, f) for c in calls), n) for f in FIELDS}
    out["arrival_datetime_parsed"] = _share(sum(c.arrival is not None for c in calls), n)
    out["departure_datetime_parsed"] = _share(sum(c.departure is not None for c in calls), n)
    return out


def _valid_stay(c: MpbPortCall) -> float | None:
    s = c.stay_hours
    return s if s is not None and s >= 0 else None


def _files_section(files: Sequence[MpbFile], checks: Sequence[FileCheck]) -> list[dict[str, Any]]:
    by_file = {c.file: c for c in checks}
    rows = []
    for f in files:
        dep_in = sum(
            1
            for c in f.calls
            if c.departure is not None and _month(c.departure.date()) == f.source_month
        )
        dep_n = sum(1 for c in f.calls if c.departure is not None)
        arr_in = sum(
            1
            for c in f.calls
            if c.arrival is not None and _month(c.arrival.date()) == f.source_month
        )
        arr_n = sum(1 for c in f.calls if c.arrival is not None)
        shapes = Counter(_time_shape(c.raw_value("arrival_time")) for c in f.calls)
        shapes.update(_time_shape(c.raw_value("departure_time")) for c in f.calls)
        check = by_file.get(f.source_file)
        rows.append(
            {
                "month": f.source_month,
                "file": f.source_file,
                "detected_format": f.detected_format,
                "encoding": f.encoding,
                "sha256_ok": check.ok if check else None,
                "rows": len(f.calls),
                "blank_rows": f.blank_rows,
                "file_issues": [f"{code.value}: {detail}" for code, detail in f.file_issues],
                "share_departure_in_file_month": _share(dep_in, dep_n),
                "share_arrival_in_file_month": _share(arr_in, arr_n),
                "time_shapes": dict(sorted(shapes.items(), key=lambda kv: (-kv[1], kv[0]))),
                "groups": {
                    g.value: sum(1 for c in f.calls if ship_group(c.ship_type) is g)
                    for g in ShipGroup
                },
            }
        )
    return rows


def _identifier_section(calls: Sequence[MpbPortCall]) -> dict[str, Any]:
    per_year: dict[str, Any] = {}
    years = sorted({c.source_month[:4] for c in calls})
    for y in years:
        sub = [c for c in calls if c.source_month[:4] == y]
        cargo = [c for c in sub if ship_group(c.ship_type) in CARGO_GROUPS]
        per_year[y] = {
            "rows": len(sub),
            "imo_present": _share(sum(c.imo is not None for c in sub), len(sub)),
            "imo_valid_check_digit": _share(sum(c.imo_valid for c in sub), len(sub)),
            "imo_placeholder_hash_v": sum(1 for c in sub if c.imo and c.imo.startswith("#")),
            "mmsi_present": _share(sum(c.mmsi is not None for c in sub), len(sub)),
            "mmsi_valid_9_digits": _share(sum(c.mmsi_valid for c in sub), len(sub)),
            "call_sign_present": _share(sum(c.call_sign is not None for c in sub), len(sub)),
            "cargo_rows": len(cargo),
            "cargo_imo_valid": _share(sum(c.imo_valid for c in cargo), len(cargo)),
            "distinct_valid_imo": len({c.imo for c in sub if c.imo_valid}),
        }
    cargo_all = [c for c in calls if ship_group(c.ship_type) in CARGO_GROUPS]
    return {
        "per_year": per_year,
        "distinct_valid_imo_total": len({c.imo for c in calls if c.imo_valid}),
        "distinct_valid_imo_cargo": len({c.imo for c in cargo_all if c.imo_valid}),
        "distinct_call_signs_total": len({c.call_sign for c in calls if c.call_sign}),
        "invalid_imo_examples_shapes": dict(
            Counter(
                re.sub(r"\d", "9", c.imo) for c in calls if c.imo is not None and not c.imo_valid
            ).most_common(8)
        ),
    }


def _stay_section(calls: Sequence[MpbPortCall], first_month: str) -> dict[str, Any]:
    by_group: dict[str, Any] = {}
    for g in ShipGroup:
        sub = [c for c in calls if ship_group(c.ship_type) is g]
        stays = [s for c in sub if (s := _valid_stay(c)) is not None]
        d = distribution(stays)
        d["calls"] = len(sub)
        d["zero_stay"] = sum(1 for s in stays if s == 0)
        d["over_7_days"] = sum(1 for s in stays if s > 168)
        d["over_30_days"] = sum(1 for s in stays if s > 720)
        d["negative_excluded"] = sum(1 for c in sub if c.has(IssueCode.DEPARTURE_BEFORE_ARRIVAL))
        by_group[g.value] = d
    by_type = {}
    for t in STAY_TYPES:
        stays = [s for c in calls if c.ship_type == t and (s := _valid_stay(c)) is not None]
        by_type[t] = distribution(stays)
    foreign_container = [
        s
        for c in calls
        if ship_group(c.ship_type) is ShipGroup.CONTAINER
        and origin_kind(c.origin_port) is not OriginKind.TAIWAN_DOMESTIC
        and (s := _valid_stay(c)) is not None
    ]
    quarterly: dict[str, Any] = {}
    for g in (ShipGroup.CONTAINER, ShipGroup.DRY_BULK, ShipGroup.GENERAL_CARGO):
        buckets: dict[str, list[float]] = defaultdict(list)
        for c in calls:
            if (
                ship_group(c.ship_type) is g
                and c.arrival is not None
                and _month(c.arrival.date()) >= first_month
            ):
                s = _valid_stay(c)
                if s is not None:
                    q = f"{c.arrival.year}-Q{(c.arrival.month - 1) // 3 + 1}"
                    buckets[q].append(s)
        quarterly[g.value] = {q: distribution(v) for q, v in sorted(buckets.items())}
    return {
        "unit": "hours",
        "by_group": by_group,
        "by_ship_type": by_type,
        "container_non_domestic_origin": distribution(foreign_container),
        "quarterly_by_arrival": quarterly,
    }


def _lny_section(
    calls: Sequence[MpbPortCall], months_present: set[str], low_volume: set[str]
) -> list[dict[str, Any]]:
    daily: dict[ShipGroup, Counter[date]] = {g: Counter() for g in CARGO_GROUPS}
    for c in calls:
        g = ship_group(c.ship_type)
        if g in daily and c.arrival is not None:
            daily[g][c.arrival.date()] += 1

    def covered(d: date) -> bool:
        m = _month(d)
        return m in months_present and _next_month(m) in months_present

    out = []
    for year, lny in sorted(LUNAR_NEW_YEAR.items()):
        win = [lny + timedelta(days=k) for k in range(LNY_WINDOW[0], LNY_WINDOW[1] + 1)]
        base = [lny + timedelta(days=k) for k in range(LNY_BASELINE[0], LNY_BASELINE[1] + 1)]
        win_cov = [d for d in win if covered(d)]
        base_cov = [d for d in base if covered(d)]
        row: dict[str, Any] = {
            "year": year,
            "lny": lny.isoformat(),
            "window_days_covered": len(win_cov),
            "baseline_days_covered": len(base_cov),
            "low_volume_months_touched": sorted({_month(d) for d in win + base} & low_volume),
        }
        for g in (ShipGroup.CONTAINER, ShipGroup.DRY_BULK, ShipGroup.GENERAL_CARGO):
            if len(win_cov) < len(win) or len(base_cov) < 7:
                row[g.value] = None
                continue
            w = sum(daily[g][d] for d in win_cov) / len(win_cov)
            b = sum(daily[g][d] for d in base_cov) / len(base_cov)
            row[g.value] = {
                "window_mean_per_day": round(w, 2),
                "baseline_mean_per_day": round(b, 2),
                "ratio": round(w / b, 3) if b else None,
            }
        out.append(row)
    return out


def _origin_section(calls: Sequence[MpbPortCall]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for g in CARGO_GROUPS:
        sub = [c for c in calls if ship_group(c.ship_type) is g]
        kinds = Counter(origin_kind(c.origin_port).value for c in sub)
        labels: dict[OriginKind, Counter[str]] = {k: Counter() for k in OriginKind}
        for c in sub:
            label = normalize_port(c.origin_port)
            if label is not None:
                labels[origin_kind(label)][label] += 1
        out[g.value] = {
            "calls": len(sub),
            "origin_kind": {k.value: kinds.get(k.value, 0) for k in OriginKind},
            "top_foreign_named": [list(x) for x in _top(labels[OriginKind.FOREIGN_NAMED], 15)],
            "top_foreign_unspecified": [
                list(x) for x in _top(labels[OriginKind.FOREIGN_UNSPECIFIED], 5)
            ],
            "top_domestic": [list(x) for x in _top(labels[OriginKind.TAIWAN_DOMESTIC], 5)],
        }
    per_year: dict[str, Any] = {}
    for y in sorted({c.source_month[:4] for c in calls}):
        sub = [c for c in calls if c.source_month[:4] == y and c.origin_port is not None]
        per_year[y] = _share(sum(is_bilingual_port(c.origin_port) for c in sub), len(sub))
    out["bilingual_label_share_by_year"] = per_year
    out["domestic_labels"] = sorted(
        {
            label
            for c in calls
            if (label := normalize_port(c.origin_port)) is not None
            and origin_kind(label) is OriginKind.TAIWAN_DOMESTIC
        }
    )
    return out


def _top(counter: Counter[str], n: int) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def _low_volume_ratio(files: Sequence[MpbFile], low: set[str]) -> dict[str, float | None]:
    """Median group count in low-volume files / median in the other files."""
    out: dict[str, float | None] = {}
    for g in ShipGroup:
        lo = [
            float(sum(1 for c in f.calls if ship_group(c.ship_type) is g))
            for f in files
            if f.source_month in low
        ]
        hi = [
            float(sum(1 for c in f.calls if ship_group(c.ship_type) is g))
            for f in files
            if f.source_month not in low
        ]
        if not lo or not hi:
            out[g.value] = None
            continue
        base = percentile(sorted(hi), 50)
        out[g.value] = round(percentile(sorted(lo), 50) / base, 3) if base else None
    return out


def build_profile(
    files: Sequence[MpbFile],
    manifest: dict[str, Any],
    checks: Sequence[FileCheck],
    extra_files: Sequence[str],
) -> dict[str, Any]:
    all_calls = [c for f in files for c in f.calls]
    unique, _duplicates, dup = deduplicate(all_calls)
    months_present = {f.source_month for f in files}
    span = _months_between(min(months_present), max(months_present))
    counts = sorted(len(f.calls) for f in files)
    median_rows = percentile([float(x) for x in counts], 50)
    low_volume = {f.source_month for f in files if len(f.calls) < LOW_VOLUME_SHARE * median_rows}

    issues = Counter((i.code.value, i.field or "-") for c in all_calls for i in c.issues)
    rows_with_issue = Counter(
        i.code.value for c in all_calls for i in {x.code: x for x in c.issues}.values()
    )

    years = sorted({f.source_month[:4] for f in files})
    fill_year = {y: _fill_rates([c for c in all_calls if c.source_month[:4] == y]) for y in years}
    fill_month = {f.source_month: _fill_rates(f.calls) for f in files}

    types = Counter(c.ship_type or "(empty)" for c in unique)
    groups = Counter(ship_group(c.ship_type).value for c in unique)

    arrivals_by_month: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for c in unique:
        g = ship_group(c.ship_type)
        if c.arrival is not None and g in CARGO_GROUPS:
            arrivals_by_month[_month(c.arrival.date())][g.value] += 1

    return {
        "meta": {
            "tool": f"msa-logistics-collector {__version__} (profile-mpb)",
            "dataset": manifest.get("dataset"),
            "publisher": manifest.get("publisher"),
            "licence": manifest.get("licence"),
            "retrieved_at": manifest.get("retrieved_at"),
            "evidence_class": manifest.get("evidence_class"),
            "files": len(files),
            "months_first": span[0],
            "months_last": span[-1],
            "months_missing": [m for m in span if m not in months_present],
            "manifest_all_sha256_ok": all(c.ok for c in checks),
            "files_not_in_manifest": list(extra_files),
            "rows": len(all_calls),
            "low_volume_threshold_rows": round(LOW_VOLUME_SHARE * median_rows, 1),
            "median_rows_per_file": median_rows,
            "low_volume_months": sorted(low_volume),
            "low_volume_group_ratio": _low_volume_ratio(files, low_volume),
        },
        "files": _files_section(files, checks),
        "dedup": dup,
        "issues": {
            "by_code_field": {f"{k[0]}|{k[1]}": v for k, v in sorted(issues.items())},
            "rows_affected_by_code": dict(sorted(rows_with_issue.items())),
        },
        "fill_rates_by_year": fill_year,
        "fill_rates_by_month": fill_month,
        "identifiers": _identifier_section(all_calls),
        "ship_types": {
            "by_type": [
                [t, n, ship_group(None if t == "(empty)" else t).value] for t, n in _top(types, 40)
            ],
            "distinct_types": len(types),
            "by_group": {g.value: groups.get(g.value, 0) for g in ShipGroup},
        },
        "port_stay": _stay_section(unique, span[0]),
        "cargo_arrivals_by_arrival_month": {
            m: {g.value: arrivals_by_month[m].get(g.value, 0) for g in CARGO_GROUPS}
            for m in sorted(arrivals_by_month)
        },
        "lunar_new_year": _lny_section(unique, months_present, low_volume),
        "origins": _origin_section(unique),
    }


def run_profile(raw_dir: Path, manifest_path: Path) -> dict[str, Any]:
    """Verify the manifest, read every listed file in month order and build the profile."""
    manifest, checks, extra = verify_manifest(raw_dir, manifest_path)
    bad = [c for c in checks if not c.ok]
    if bad:
        names = ", ".join(f"{c.file} (sha256 {c.actual_sha256 or 'missing'})" for c in bad)
        raise ManifestError(f"{len(bad)} file(s) do not match the manifest: {names}")
    files = [
        read_mpb_file(raw_dir / c.file, c.month) for c in sorted(checks, key=lambda c: c.month)
    ]
    return build_profile(files, manifest, checks, extra)
