"""Calibration statistics (T2b) on hand-made daily counts; no real data."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from logistics_collector.providers.mpb import calibration as cal

D0 = date(2021, 3, 1)


def _days(n: int) -> list[date]:
    return [D0 + timedelta(days=k) for k in range(n)]


def test_usable_day_needs_both_months_present_and_not_low() -> None:
    present = {"2021-03", "2021-04"}
    assert cal.usable_day(date(2021, 3, 10), present, set())
    assert not cal.usable_day(date(2021, 4, 10), present, set())  # 2021-05 missing
    assert not cal.usable_day(date(2021, 3, 10), present, {"2021-04"})  # next month low


def test_dip_episode_detected_and_gaps_merged() -> None:
    days = _days(60)
    counts: Counter[date] = Counter({d: 40 for d in days})
    for k in (20, 21, 23):  # 22 is normal: gap of one day merges into one episode
        counts[D0 + timedelta(days=k)] = 10
    counts[D0 + timedelta(days=45)] = 30  # 0.75: not a dip at 0.6
    ratios = cal.arrival_ratios(counts, days)
    eps = cal.episodes(ratios, 0.6)
    assert [(e.start, e.days) for e in eps] == [(D0 + timedelta(days=20), 4)]
    assert len(cal.episodes(ratios, 0.8)) == 2


def test_excluded_days_are_not_episodes() -> None:
    days = _days(60)
    counts: Counter[date] = Counter({d: 40 for d in days})
    counts[D0 + timedelta(days=30)] = 0
    ratios = cal.arrival_ratios(counts, days)
    assert cal.episodes(ratios, 0.6, {D0 + timedelta(days=30)}) == []


def test_short_baseline_is_not_scored() -> None:
    days = _days(10)  # fewer than MIN_BASELINE_DAYS neighbours
    counts: Counter[date] = Counter({d: 40 for d in days})
    assert cal.arrival_ratios(counts, days) == {}


def test_triangular_uses_sensitivity_extremes() -> None:
    eps = [cal.Episode(D0, D0), cal.Episode(D0, D0 + timedelta(days=2))]
    s = cal.summarize(eps, 730)
    assert s["episodes"] == 2 and s["per_year"] == 1.0
    wide = cal.summarize([cal.Episode(D0, D0 + timedelta(days=4))], 730)
    tri = cal.triangular_from(s, [s, wide])
    assert (tri["low"], tri["mode"], tri["high"]) == (1.0, 2.0, 5.0)
    assert cal.triangular_from(cal.summarize([], 730), []) == {"supported": False}


def test_lny_profile_finds_dip_and_skips_unusable_years() -> None:
    lny = {2021: date(2021, 2, 12), 2022: date(2022, 2, 1)}
    counts: Counter[date] = Counter()
    d = date(2020, 12, 1)
    while d < date(2022, 4, 1):
        counts[d] = 40
        d += timedelta(days=1)
    for k in (-1, 0, 1):
        counts[lny[2021] + timedelta(days=k)] = 10
    present = {f"{y}-{m:02d}" for y in (2020, 2021, 2022) for m in range(1, 13)}
    out = cal.lny_profile(counts, lny, present, {"2022-01"})  # 2022 window touches a low month
    assert out["years_used"] == [2021]
    assert out["dip_offsets"] == [-1, 1] and out["dip_mean_ratio"] == 0.25
