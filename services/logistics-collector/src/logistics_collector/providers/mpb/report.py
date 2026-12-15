"""Render the MPB 99641 profile dict as the Markdown report (English).

The report is rendered only from the profile dict, so ``--json`` output reproduces it.
Interpretive text states observations; it makes no causal claims about the causes of
volume or dwell changes.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from logistics_collector.providers.mpb.classify import CARGO_GROUPS, SHIP_TYPE_GROUPS, ShipGroup
from logistics_collector.providers.mpb.model import FIELDS

COMMAND = (
    "cd services/logistics-collector && uv run msa-logistics profile-mpb "
    "--raw ../../data/public/mpb_99641/raw --manifest ../../data/public/mpb_99641/manifest.json "
    "--report ../../docs/research/logistics/MPB_99641_PROFILE.md "
    "--json ../../data/processed/mpb_99641_profile.json"
)


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def _span(per_year: dict[str, Any], key: str) -> str:
    """'min..max (first year -> last year)' of a per-year share."""
    vals = [v[key] for v in per_year.values() if v.get(key) is not None]
    if not vals:
        return "n/a"
    years = list(per_year)
    return (
        f"{_pct(min(vals))}..{_pct(max(vals))} "
        f"({years[0]} {_pct(per_year[years[0]][key])}, {years[-1]} "
        f"{_pct(per_year[years[-1]][key])})"
    )


def _ratio(num: float, den: float) -> str:
    return _pct(num / den if den else None)


def _num(x: Any) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, float):
        return f"{x:,.1f}"
    if isinstance(x, int):
        return f"{x:,}"
    return str(x)


def _table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def _short(group: str) -> str:
    return {
        "CONTAINER": "Container",
        "DRY_BULK": "Dry bulk",
        "GENERAL_CARGO": "General cargo",
        "RO_RO": "Ro-ro",
        "TANKER": "Tanker",
        "PASSENGER_LEISURE": "Passenger/leisure",
        "SERVICE_OTHER": "Service/other",
        "UNKNOWN": "Unknown",
    }[group]


def _stay_row(label: str, d: dict[str, Any]) -> list[Any]:
    if not d.get("n"):
        return [label, 0, "", "", "", "", ""]
    return [
        label,
        _num(d["n"]),
        _num(d["p10"]),
        _num(d["p50"]),
        _num(d["p90"]),
        _num(d["p99"]),
        _num(d["max"]),
    ]


def _longest_run(months: Sequence[str], flagged: set[str]) -> str:
    """Longest run of consecutive *files* (in file order) that are all flagged."""
    best: list[str] = []
    cur: list[str] = []
    for mo in months:
        cur = [*cur, mo] if mo in flagged else []
        if len(cur) > len(best):
            best = cur
    if not best:
        return "none"
    return f"{best[0]}..{best[-1]} ({len(best)} files)"


def _dominant_shapes(files: Sequence[dict[str, Any]]) -> str:
    """Group consecutive files by their most frequent non-empty time shape."""
    runs: list[tuple[str, str, str]] = []
    for f in files:
        shapes = [k for k in f["time_shapes"] if k != "empty"]
        shape = shapes[0] if shapes else "none"
        if runs and runs[-1][0] == shape:
            runs[-1] = (shape, runs[-1][1], f["month"])
        else:
            runs.append((shape, f["month"], f["month"]))
    return "; ".join(f"`{shape}` {a}" + (f"..{b}" if b != a else "") for shape, a, b in runs)


def _mean_key(q: dict[str, Any], year: str, key: str) -> float:
    vs = [v[key] for k, v in q.items() if k.startswith(year) and v.get("n")]
    return sum(vs) / len(vs) if vs else float("nan")


def _mean_n(q: dict[str, Any], year: str) -> float:
    ns = [v["n"] for k, v in q.items() if k.startswith(year)]
    return sum(ns) / len(ns) if ns else float("nan")


def _quarter_extremes(q: dict[str, Any], key: str) -> tuple[str, float, str, float]:
    items = [(k, v[key]) for k, v in q.items() if v.get("n", 0) >= 200]
    if not items:
        return "n/a", float("nan"), "n/a", float("nan")
    lo = min(items, key=lambda kv: kv[1])
    hi = max(items, key=lambda kv: kv[1])
    return lo[0], lo[1], hi[0], hi[1]


def render_markdown(p: dict[str, Any]) -> str:
    m = p["meta"]
    files = p["files"]
    low = set(m["low_volume_months"])
    stay = p["port_stay"]
    groups = p["ship_types"]["by_group"]
    total_unique = p["dedup"]["unique_calls"]
    cargo_total = sum(groups[g.value] for g in CARGO_GROUPS)
    container_q = stay["quarterly_by_arrival"]["CONTAINER"]
    lo_q, lo_v, hi_q, hi_v = _quarter_extremes(container_q, "p50")
    lo_q90, lo_v90, hi_q90, hi_v90 = _quarter_extremes(container_q, "p90")
    header_mismatch = sum(
        1 for f in files for i in f["file_issues"] if i.startswith("HEADER_MISMATCH")
    )
    ext_mismatch = [
        f["file"] for f in files if any("EXTENSION_MISMATCH" in i for i in f["file_issues"])
    ]
    bom = [f["file"] for f in files if any("UTF8_BOM" in i for i in f["file_issues"])]
    arrival_only_files = [
        f["file"]
        for f in files
        if f["share_departure_in_file_month"] is not None
        and f["share_departure_in_file_month"] < 0.99
    ]
    ids = p["identifiers"]
    L: list[str] = []
    add = L.append

    add("# MPB dataset 99641: profile of the 2020-01..2026-10 history")
    add("")
    add(
        "> **Evidence class: REAL_OBSERVED (vessel level).** Every number below describes "
        "vessel port calls at Taiwan's international commercial ports. None of it describes "
        "shipments, cargo or this project's materials (**Vessel ≠ Shipment**)."
    )
    add("")
    add(
        "> Generated by `msa-logistics profile-mpb` (services/logistics-collector). "
        "Do not edit by hand; re-run the command below."
    )
    add("")
    add(
        _table(
            ["Field", "Value"],
            [
                ["Dataset", f"{m['dataset']} (國際商港船舶進出港動態資料)"],
                ["Publisher", m["publisher"]],
                ["Licence", m["licence"]],
                [
                    "Attribution",
                    "Source: MOTC Maritime and Port Bureau, data.gov.tw dataset 99641, "
                    "Open Government Data License v1",
                ],
                ["Retrieved (manifest)", m["retrieved_at"]],
                ["Files", f"{m['files']} monthly files, {m['months_first']}..{m['months_last']}"],
                ["Months missing in the dataset", ", ".join(m["months_missing"]) or "none"],
                [
                    "SHA-256 verified against manifest",
                    "yes" if m["manifest_all_sha256_ok"] else "NO",
                ],
                [
                    "Files in raw dir not in manifest",
                    ", ".join(m["files_not_in_manifest"]) or "none",
                ],
                ["Rows read", _num(m["rows"])],
                ["Unique calls after dedup", _num(total_unique)],
                ["Tool", m["tool"]],
            ],
        )
    )
    add("")
    add("Reproduce (from the repository root; the raw files are git-ignored):")
    add("")
    add("```bash")
    add(COMMAND)
    add("```")
    add("")

    # ---------------------------------------------------------------- key findings
    add("## 1. Key findings")
    add("")
    add(
        f"1. **Unit of publication.** Each monthly file lists the calls whose actual departure "
        f"falls in that month (share of rows with departure in the file month = 100% in "
        f"{sum(1 for f in files if f['share_departure_in_file_month'] == 1.0)} of "
        f"{len(files)} files). "
        f"Files {', '.join(arrival_only_files)} also contain rows with an arrival but no departure."
    )
    add(
        f"2. **Volume is not comparable across the whole span.** {len(low)} months have fewer "
        f"than {m['low_volume_threshold_rows']:,.0f} rows ({int(100 * 0.65)}% of the median "
        f"{m['median_rows_per_file']:,.0f}): {', '.join(sorted(low))}. The longest run is "
        f"{_longest_run([f['month'] for f in files], low)}. Median count in low-volume files "
        "relative to the other files, by group: "
        + ", ".join(
            f"{_short(g)} {_pct(v)}" for g, v in m.get("low_volume_group_ratio", {}).items()
        )
        + ". The drop is uneven across ship groups, which looks like a change in publication "
        "coverage (for example, some ports or call types missing) rather than in traffic; "
        "the files have no port field, so this cannot be verified. "
        "**Do not read these months as traffic changes.**"
    )
    add(
        f"3. **Cargo-relevant calls** (container, dry bulk, general cargo, ro-ro, tanker) are "
        f"{_pct(cargo_total / total_unique)} of unique calls; container ships alone are "
        f"{_pct(groups['CONTAINER'] / total_unique)}."
    )
    cs = stay["by_group"]["CONTAINER"]
    add(
        f"4. **Container port stay** (actual out - actual in, all ports pooled): P10 "
        f"{cs['p10']:.1f} h, P50 {cs['p50']:.1f} h, P90 {cs['p90']:.1f} h (n = {cs['n']:,}). "
        f"Quarterly container P50 ranged from {lo_v:.1f} h ({lo_q}) to {hi_v:.1f} h ({hi_q}); "
        f"P90 from {lo_v90:.1f} h ({lo_q90}) to {hi_v90:.1f} h ({hi_q90})."
    )
    add(
        f"5. **Identifiers.** {ids['distinct_valid_imo_total']:,} distinct IMO numbers pass the "
        "check digit. Valid IMO by year: "
        f"{_span(ids['per_year'], 'imo_valid_check_digit')}; valid MMSI by year: "
        f"{_span(ids['per_year'], 'mmsi_valid_9_digits')}; call sign present: "
        f"{_span(ids['per_year'], 'call_sign_present')}."
    )
    add(
        "6. **No Taiwan port of call, no origin departure time, no cargo.** The data can describe "
        "port-side timing and congestion at the national level; it cannot give ocean transit "
        "time, the Taiwan port a vessel called at, or any shipment association."
    )
    add("")

    # ---------------------------------------------------------------- files
    add("## 2. Files, formats and schema")
    add("")
    add(
        f"All {len(files)} files carry the same 17 published columns "
        f"({header_mismatch} header mismatches). The file format and encoding vary:"
    )
    add("")
    add(f"- Extension does not match content: {', '.join(ext_mismatch) or 'none'}.")
    add(f"- UTF-8 with BOM instead of Big5 / cp950: {', '.join(bom) or 'none'}.")
    odd = [f["month"] for f in files if any(k in ("9", "99", "999") for k in f["time_shapes"])]
    add(
        "- Dominant time format by file (digits shown as 9): "
        + _dominant_shapes(files)
        + f". Files with 1-3 digit times (leading zeros lost): {', '.join(odd) or 'none'}; "
        "those values are reported as unparseable, not guessed."
    )
    bl = p["origins"]["bilingual_label_share_by_year"]
    add(
        "- Port labels: bilingual `English‧中文` labels replace Chinese-only labels in part of "
        "the history (share of bilingual origin values by year: "
        + ", ".join(f"{y} {_pct(v)}" for y, v in bl.items())
        + "). For counting, labels are normalized to the Chinese part; raw values are kept."
    )
    add("")
    add("### 2.1 Rows per file month and calls by ship group")
    add("")
    add(
        "Counts are rows in each monthly file (= calls departing in that month), before "
        "deduplication. `low` marks low-volume months (see finding 2)."
    )
    add("")
    gcols = [g.value for g in ShipGroup]
    rows = []
    for f in files:
        rows.append(
            [
                f["month"],
                f["file"],
                f["detected_format"] + (f"/{f['encoding']}" if f["encoding"] else ""),
                _num(f["rows"]),
                *[_num(f["groups"][g]) for g in gcols],
                "low" if f["month"] in low else "",
            ]
        )
    add(_table(["Month", "File", "Format", "Rows", *[_short(g) for g in gcols], "Flag"], rows))
    add("")

    # ---------------------------------------------------------------- fill rates
    add("## 3. Field fill rates")
    add("")
    add(
        "Share of rows with a non-blank cell (padding stripped). `*_parsed` = date and time "
        "both present and parseable."
    )
    add("")
    years = list(p["fill_rates_by_year"])
    keys = [*FIELDS, "arrival_datetime_parsed", "departure_datetime_parsed"]
    add(
        _table(
            ["Field", *years],
            [[k, *[_pct(p["fill_rates_by_year"][y][k]) for y in years]] for k in keys],
        )
    )
    add("")
    add("### 3.1 Key fields by month")
    add("")
    mk = [
        "imo",
        "mmsi",
        "route",
        "origin_port",
        "destination_port",
        "arrival_datetime_parsed",
        "departure_datetime_parsed",
    ]
    add(
        _table(
            ["Month", *mk],
            [[mo, *[_pct(v[k]) for k in mk]] for mo, v in p["fill_rates_by_month"].items()],
        )
    )
    add("")
    fy = p["fill_rates_by_year"]
    add(
        f"Observations by year: `route` (航線) {_span(fy, 'route')}; `destination_port` "
        f"(目的港, the next port) {_span(fy, 'destination_port')}; `mmsi` {_span(fy, 'mmsi')}; "
        f"`imo` {_span(fy, 'imo')}. Arrival / departure gaps concentrate in the files listed "
        "in finding 1 and in the files with 1-3 digit times (section 2)."
    )
    add("")

    # ---------------------------------------------------------------- identifiers
    add("## 4. IMO / MMSI coverage")
    add("")
    add(
        "IMO is valid when it has 7 digits and passes the IMO check digit; MMSI is valid when "
        "it has 9 digits. `#V…` values are placeholder identifiers, not IMO numbers."
    )
    add("")
    add(
        _table(
            [
                "Year",
                "Rows",
                "IMO present",
                "IMO valid",
                "`#…` placeholders",
                "MMSI present",
                "MMSI valid",
                "Call sign present",
                "Cargo rows: IMO valid",
                "Distinct valid IMO",
            ],
            [
                [
                    y,
                    _num(v["rows"]),
                    _pct(v["imo_present"]),
                    _pct(v["imo_valid_check_digit"]),
                    _num(v["imo_placeholder_hash_v"]),
                    _pct(v["mmsi_present"]),
                    _pct(v["mmsi_valid_9_digits"]),
                    _pct(v["call_sign_present"]),
                    _pct(v["cargo_imo_valid"]),
                    _num(v["distinct_valid_imo"]),
                ]
                for y, v in ids["per_year"].items()
            ],
        )
    )
    add("")
    add(
        f"Distinct valid IMO, all years: {ids['distinct_valid_imo_total']:,} "
        f"(cargo groups: {ids['distinct_valid_imo_cargo']:,}); distinct call signs: "
        f"{ids['distinct_call_signs_total']:,}. Shapes of invalid IMO values (digits as 9): "
        + ", ".join(f"`{k}` {v:,}" for k, v in ids["invalid_imo_examples_shapes"].items())
        + "."
    )
    add("")

    # ---------------------------------------------------------------- ship types
    add("## 5. Ship-type mix")
    add("")
    add(
        f"{p['ship_types']['distinct_types']} distinct published ship types (船種) on unique "
        "calls. The grouping is this project's analytical mapping "
        "(`logistics_collector/providers/mpb/classify.py`); unlisted non-empty types are "
        "`SERVICE_OTHER`."
    )
    add("")
    add(
        _table(
            ["Group", "Unique calls", "Share"],
            [[_short(g), _num(n), _pct(n / total_unique)] for g, n in groups.items()],
        )
    )
    add("")
    add(
        _table(
            ["Ship type (船種)", "Unique calls", "Group"],
            [[t, _num(n), _short(g)] for t, n, g in p["ship_types"]["by_type"]],
        )
    )
    add("")
    mapping: dict[str, list[str]] = {}
    for t, g in SHIP_TYPE_GROUPS.items():
        mapping.setdefault(g.value, []).append(t)
    add(
        "Mapping of cargo groups: "
        + "; ".join(f"**{_short(g.value)}**: {', '.join(mapping[g.value])}" for g in CARGO_GROUPS)
        + "."
    )
    add("")

    # ---------------------------------------------------------------- port stay
    add("## 6. Port stay (actual out - actual in)")
    add("")
    add(
        "Hours, unique calls with both timestamps; negative stays (departure before arrival) "
        "are excluded and counted. All ports are pooled because the data has no port field. "
        "Stays of calls arriving in the last month are right-censored (calls still in port at "
        "the end of the data are absent); calls departing in the missing month 2024-05 are absent."
    )
    add("")
    add(
        _table(
            ["Group", "n", "P10", "P50", "P90", "P99", "Max", ">7 d", ">30 d", "Negative excl."],
            [
                [
                    *_stay_row(_short(g), d),
                    _num(d.get("over_7_days")),
                    _num(d.get("over_30_days")),
                    _num(d.get("negative_excluded")),
                ]
                for g, d in stay["by_group"].items()
            ],
        )
    )
    add("")
    add("By published ship type (cargo types with enough calls):")
    add("")
    add(
        _table(
            ["Ship type", "n", "P10", "P50", "P90", "P99", "Max"],
            [_stay_row(t, d) for t, d in stay["by_ship_type"].items()],
        )
    )
    add("")
    add(
        _table(
            ["Subset", "n", "P10", "P50", "P90", "P99", "Max"],
            [
                _stay_row(
                    "Container, origin not a Taiwan port", stay["container_non_domestic_origin"]
                )
            ],
        )
    )
    add("")
    add(
        "Outliers: maxima of hundreds to tens of thousands of hours belong to vessels whose "
        "recorded arrival lies months or years before departure (lay-ups, work vessels based in "
        "port, or recording errors). They are kept in the data and visible in P99 / max; use "
        "P50 / P90 for calibration."
    )
    add("")
    add("### 6.1 Port stay by arrival quarter (hours)")
    add("")
    qg = [ShipGroup.CONTAINER.value, ShipGroup.DRY_BULK.value, ShipGroup.GENERAL_CARGO.value]
    quarters = sorted({q for gk in qg for q in stay["quarterly_by_arrival"][gk]})
    low_quarters = {f"{mo[:4]}-Q{(int(mo[5:]) - 1) // 3 + 1}" for mo in low}
    last = m["months_last"]
    last_q = f"{last[:4]}-Q{(int(last[5:]) - 1) // 3 + 1}"
    qrows = []
    for q in quarters:
        row: list[Any] = [q]
        for gk in qg:
            d = stay["quarterly_by_arrival"][gk].get(q, {"n": 0})
            row += [_num(d["n"]), _num(d.get("p50")), _num(d.get("p90"))]
        flags = []
        if q in low_quarters:
            flags.append("low-volume")
        if q == last_q:
            flags.append("censored")
        row.append(", ".join(flags))
        qrows.append(row)
    add(
        "`low-volume`: the quarter includes a low-volume month, so the mix of calls (and ports) "
        "may differ from other quarters; `censored`: the last data quarter, where long stays "
        "are missing."
    )
    add("")
    add(
        _table(
            [
                "Quarter",
                "Container n",
                "Container P50",
                "Container P90",
                "Dry bulk n",
                "Dry bulk P50",
                "Dry bulk P90",
                "General n",
                "General P50",
                "General P90",
                "Flag",
            ],
            qrows,
        )
    )
    add("")

    # ---------------------------------------------------------------- disruptions
    add("## 7. Monthly cargo calls and visible disruptions")
    add("")
    add(
        "Cargo-group calls by **arrival** month (unique calls; arrivals before the first file "
        "month and in the months around 2024-05 are incomplete)."
    )
    add("")
    arr = p["cargo_arrivals_by_arrival_month"]
    cg = [g.value for g in CARGO_GROUPS]
    add(
        _table(
            ["Arrival month", *[_short(g) for g in cg], "Flag"],
            [
                [mo, *[_num(v[g]) for g in cg], "low" if mo in low else ""]
                for mo, v in arr.items()
                if mo >= m["months_first"]
            ],
        )
    )
    add("")
    add("### 7.1 Lunar New Year")
    add("")
    add(
        "Mean cargo arrivals per day in the window LNY-2..LNY+5 versus the baseline "
        "LNY-30..LNY-9 (days whose arrivals are fully covered by the files). Ratio < 1 means "
        "fewer arrivals per day in the holiday window. Years that touch low-volume months are "
        "flagged: their absolute levels are not comparable with other years."
    )
    add("")
    lrows = []
    for r in p["lunar_new_year"]:
        cells: list[Any] = [r["year"], r["lny"]]
        for gk in qg:
            v = r.get(gk)
            cells += (
                [
                    f"{v['window_mean_per_day']:.1f} / {v['baseline_mean_per_day']:.1f}",
                    f"{v['ratio']:.2f}",
                ]
                if v
                else ["n/a", "n/a"]
            )
        cells.append(", ".join(r["low_volume_months_touched"]) or "")
        lrows.append(cells)
    add(
        _table(
            [
                "Year",
                "LNY",
                "Container window / base",
                "Ratio",
                "Dry bulk window / base",
                "Ratio",
                "General window / base",
                "Ratio",
                "Low-volume months",
            ],
            lrows,
        )
    )
    add("")
    ratios = [r["CONTAINER"]["ratio"] for r in p["lunar_new_year"] if r.get("CONTAINER")]
    general = [
        (r["CONTAINER"]["ratio"], r["GENERAL_CARGO"]["ratio"])
        for r in p["lunar_new_year"]
        if r.get("CONTAINER") and r.get("GENERAL_CARGO")
    ]
    if ratios:
        add(
            f"Observation: container arrivals per day were lower in the holiday window than in "
            f"the baseline in {sum(1 for x in ratios if x < 1)} of {len(ratios)} years "
            f"(container ratio {min(ratios):.2f}..{max(ratios):.2f}). The general-cargo ratio "
            f"was below the container ratio in {sum(1 for c, g in general if g < c)} of "
            f"{len(general)} years; general cargo includes many domestic short-sea legs (section "
            "8). This describes a recurring seasonal pattern in the data, not its cause."
        )
    else:
        add("Observation: no year has full coverage of the window and baseline.")
    add("")
    add("### 7.2 2021-2022")
    add("")
    b50 = _mean_key(container_q, "2020", "p50")
    b90 = _mean_key(container_q, "2020", "p90")
    c50 = _mean_key(container_q, "2023", "p50")
    c90 = _mean_key(container_q, "2023", "p90")
    add(
        f"Observation: container port-stay P50 by arrival quarter averaged {b50:.1f} h in 2020 "
        f"and peaked at {hi_v:.1f} h ({hi_q}); P90 averaged {b90:.1f} h in 2020 and peaked at "
        f"{hi_v90:.1f} h ({hi_q90}). In 2023 the averages were back at {c50:.1f} h / {c90:.1f} h "
        f"(table 6.1). Mean container calls per arrival quarter: 2020 "
        f"{_mean_n(container_q, '2020'):,.0f}, 2021 {_mean_n(container_q, '2021'):,.0f}, 2022 "
        f"{_mean_n(container_q, '2022'):,.0f}. These are observations of vessel time in port; "
        "the dataset does not show their cause."
    )
    add("")

    # ---------------------------------------------------------------- origins
    add("## 8. Origin ports of cargo calls")
    add("")
    add(
        "`出發港` as published (the port the vessel came from, per the source), normalized to the "
        "Chinese label. `TAIWAN_DOMESTIC` = a Taiwan port (incl. outlying islands); "
        "`FOREIGN_UNSPECIFIED` = country buckets such as `日本其他港口`."
    )
    add("")
    orig = p["origins"]
    add(
        _table(
            ["Group", "Calls", "Domestic", "Foreign named", "Foreign unspecified", "Missing"],
            [
                [
                    _short(gk),
                    _num(orig[gk]["calls"]),
                    _ratio(orig[gk]["origin_kind"]["TAIWAN_DOMESTIC"], orig[gk]["calls"]),
                    _ratio(orig[gk]["origin_kind"]["FOREIGN_NAMED"], orig[gk]["calls"]),
                    _ratio(orig[gk]["origin_kind"]["FOREIGN_UNSPECIFIED"], orig[gk]["calls"]),
                    _ratio(orig[gk]["origin_kind"]["MISSING"], orig[gk]["calls"]),
                ]
                for gk in cg
            ],
        )
    )
    add("")
    for gk in cg:
        o = orig[gk]
        add(
            f"**{_short(gk)}**, top foreign origins: "
            + ", ".join(f"{p_} {n:,}" for p_, n in o["top_foreign_named"])
            + "."
        )
        add("")
    add("Taiwan labels classified as domestic: " + ", ".join(orig["domestic_labels"]) + ".")
    add("")

    # ---------------------------------------------------------------- quality
    add("## 9. Data-quality issues")
    add("")
    add(
        "Row issues are reported by the reader and never repaired. Counts are over all rows "
        "(before deduplication)."
    )
    add("")
    add(
        _table(
            ["Issue", "Field", "Count"],
            [[*k.split("|"), _num(v)] for k, v in p["issues"]["by_code_field"].items()],
        )
    )
    add("")
    d = p["dedup"]
    add(
        f"Duplicates (same vessel key and same actual arrival): {d['duplicates_within_file']:,} "
        f"within a file and {d['duplicates_across_files']:,} across files; "
        f"{d['duplicates_identical_all_fields']:,} of them are identical in every field. "
        f"{d['unkeyed_rows']:,} rows have no arrival time or vessel key and cannot be "
        "deduplicated; they are kept. Analyses use the first occurrence."
    )
    add("")
    rc = p["issues"]["rows_affected_by_code"]
    add(
        f"Other observations: {rc.get('SPREADSHEET_COERCED', 0)} cells in ODS files were typed "
        "as dates by the spreadsheet that produced them (e.g. a call sign displayed as `3-2月`); "
        "the original text is lost and cannot be recovered from the file. "
        f"{rc.get('DECODE_ERROR', 0)} row(s) contain bytes that are not valid in the file's "
        "encoding."
    )
    add("")

    # ---------------------------------------------------------------- usability
    add("## 10. Usability for the project")
    add("")
    add("### 10.1 Event Intelligence (congestion signal)")
    add("")
    add(
        "- **Usable** as a national, vessel-level port-condition signal: monthly / quarterly "
        "container and bulk port-stay percentiles and call counts by arrival date, with a "
        "baseline from 2020 onwards. Label REAL_OBSERVED (vessel level) with attribution.\n"
        "- **Limits:** monthly publication only (lag of weeks), no port field (a Kaohsiung "
        "problem and a Keelung problem look the same), low-volume months must be masked, and "
        "a change in the signal is not evidence about any particular shipment. Near-real-time "
        "or per-port signals need the gated TWPort collector (P5-WP3)."
    )
    add("")
    add("### 10.2 Synthetic generator parameters (`packages/synthetic-data` assumptions)")
    add("")
    add(
        _table(
            ["Parameter", "Today", "What this data supports"],
            [
                [
                    "`scenario.port_disruption_length`",
                    "ASSUMPTION (2-4-9 d)",
                    "Candidate for PUBLIC_PROXY: the duration and depth of elevated container "
                    "port-stay quarters (6.1) can bound disruption windows; vessel dwell is a "
                    "proxy, not cargo delay.",
                ],
                [
                    "Seasonality / LNY effect (scenario timing)",
                    "ASSUMPTION",
                    "Candidate for PUBLIC_PROXY: LNY arrival ratios (7.1) give an observed "
                    "Taiwan-side arrival dip; origin-side factory closures are not observed.",
                ],
                [
                    "Vessel port stay (berth time) if the generator models it",
                    "not modelled",
                    "PUBLIC_PROXY for vessel time in port by ship type (6). Not cargo dwell.",
                ],
                [
                    "`main_carriage.OCEAN.*` (ocean transit)",
                    "ASSUMPTION",
                    "**Cannot move.** No departure time at the origin port.",
                ],
                [
                    "`import_customs.*`",
                    "ASSUMPTION",
                    "**Cannot move.** No customs data.",
                ],
                [
                    "`destination_inland.OCEAN` (container dwell + haul)",
                    "ASSUMPTION",
                    "**Cannot move.** Vessel stay is not container yard dwell; free-time "
                    "evidence stays the basis.",
                ],
                [
                    "Lane mix / origin ports (`ORIGIN_LANES`)",
                    "ASSUMPTION",
                    "Weak PUBLIC_PROXY at most: container origin mix (8) shows which origin "
                    "ports have frequent services to Taiwan, not where this project's "
                    "suppliers ship from.",
                ],
                [
                    "Manufacturing, origin inland, export customs, IQC, QA",
                    "ASSUMPTION / SYNTHETIC",
                    "**Cannot move.** Not observed in this data.",
                ],
            ],
        )
    )
    add("")
    add("### 10.3 Explicit non-uses")
    add("")
    add(
        "- **No ocean transit time:** the data has no departure time at the origin port.\n"
        "- **No Taiwan arrival port:** the files have no port-of-call field; "
        "all ports are pooled.\n"
        "- **No shipment association:** no B/L, booking, container or cargo fields. A call by "
        "a vessel is never evidence that a given shipment was aboard (**Vessel ≠ Shipment**). "
        "No record of this dataset may be joined to a shipment without a document-backed "
        "vessel link.\n"
        "- **Not a training label** for shipment ETA models, and not real-world validation of "
        "any synthetic result.\n"
        "- **Not a shared contract:** `MpbPortCall` is an internal raw model; the "
        "`packages/logistics-contracts` schema remains gated (P5-WP1)."
    )
    add("")
    add("## 11. Limitations")
    add("")
    add(
        "- Coverage changes between months are unexplained (finding 2); 2024-05 is absent.\n"
        "- Ship-type grouping and the Taiwan port list are this project's choices; see "
        "`classify.py`.\n"
        "- Duplicate detection uses call sign (else valid IMO, else MMSI) plus actual arrival; "
        "calls without these are kept unkeyed.\n"
        "- Port stay is right-censored at the end of the data and around the missing month.\n"
        "- LNY windows are fixed calendar offsets from Lunar New Year's Day; Taiwan's official "
        "holiday length varies by year."
    )
    add("")
    return "\n".join(L)
