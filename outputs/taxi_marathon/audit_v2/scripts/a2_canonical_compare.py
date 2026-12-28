"""Audit v2 — canonical recomputation of the comparison (single ruleset).

Reconciles the three slightly different implementations in the original
(05_compare, 06_exposure, 08_sensitivity) with ONE explicit rule set, and
records the discrepancy source.

CANONICAL RULES (fixed, documented):
  - Window: race_window 07:00-16:59 inclusive (pickup_hour in [7,16]); also
    race_morning 07:00-11:59. (The original used .between(lo, hi-1), i.e.
    7..16 and 7..11 — we keep that, it is the 07-17 / 07-12 local frame.)
  - Trip eligibility: zone_matched AND dur_valid (positive, <=24h, not
    DST-ambiguous) for duration; distance uses non-implausible.
  - Day-pair cell kept if n_trips(dur_valid) >= MIN_TRIPS (default 30).
  - A pair enters the comparison if it has a marathon-day cell AND >=2 distinct
    comparison-day cells (comp_days>=2). Baseline = MEDIAN across comparison-DAY
    medians (day-level, so a busy control day gets no extra weight).
  - 2025 comparison SET is reported three ways: pre-race October Sundays,
    post-race November Sundays, and the combined eligible set. (For other years
    only November Sundays exist; earlier/later labelled.)

Outputs per (year, window, pair): marathon/comp medians, diffs in min/%/mi,
trip-count change, day-level spread, exposure tags (2026 and 2025 routes).
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parents[1].parent
RES = BASE / 'results'
OUT = Path(__file__).resolve().parents[1] / 'results'
OUT.mkdir(parents=True, exist_ok=True)

MARATHON = {2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
            2013: '2013-11-03', 2014: '2014-11-02', 2015: '2015-11-01',
            2016: '2016-11-06', 2017: '2017-11-05', 2018: '2018-11-04',
            2019: '2019-11-03', 2021: '2021-11-07', 2022: '2022-11-06',
            2023: '2023-11-05', 2024: '2024-11-03', 2025: '2025-11-02'}
WINDOWS = {'race_morning_0700_1200': (7, 11), 'race_window_0700_1700': (7, 16)}
MIN_TRIPS = 30


def load(tag):
    f = RES / f'sundays_{tag}.parquet'
    return pd.read_parquet(f) if f.exists() else None


def cell_stats(df, lo, hi):
    """Day-pair cells within an hour window; duration from dur_valid trips."""
    m = df['zone_matched'] & df['pickup_hour'].between(lo, hi)
    d = df[m]
    dur = d[d['dur_valid']]
    g = dur.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n_trips=('duration_min', 'size'),
        dur_med=('duration_min', 'median')).reset_index()
    dist = d[~d['dist_implausible']]
    gd = dist.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        dist_med=('distance_mi', 'median')).reset_index()
    return g.merge(gd, on=['pickup_date', 'pu_zone', 'do_zone'], how='left')


def pair_table(marathon_cells, comp_cells, year, window, comp_label):
    mar = marathon_cells[marathon_cells['n_trips'] >= MIN_TRIPS]
    comp = comp_cells[comp_cells['n_trips'] >= MIN_TRIPS]
    mar_p = mar.groupby(['pu_zone', 'do_zone']).agg(
        marathon_n=('n_trips', 'first'), marathon_dur=('dur_med', 'first'),
        marathon_dist=('dist_med', 'first')).reset_index()
    comp_p = comp.groupby(['pu_zone', 'do_zone']).agg(
        comp_days=('dur_med', 'size'), comp_dur=('dur_med', 'median'),
        comp_dur_min=('dur_med', 'min'), comp_dur_max=('dur_med', 'max'),
        comp_dist=('dist_med', 'median'), comp_n_med=('n_trips', 'median')).reset_index()
    comp_p = comp_p[comp_p['comp_days'] >= 2]
    m = mar_p.merge(comp_p, on=['pu_zone', 'do_zone'])
    if m.empty:
        return m
    m['year'] = year; m['window'] = window; m['comp_set'] = comp_label
    m['dur_diff_min'] = m.marathon_dur - m.comp_dur
    m['dur_diff_pct'] = 100 * m['dur_diff_min'] / m.comp_dur
    m['dist_diff_mi'] = m.marathon_dist - m.comp_dist
    m['dist_diff_pct'] = 100 * (m.marathon_dist - m.comp_dist) / m.comp_dist
    m['tripcount_diff'] = m.marathon_n - m.comp_n_med
    m['tripcount_pct'] = 100 * (m.marathon_n - m.comp_n_med) / m.comp_n_med
    m['slower'] = m.dur_diff_min > 0
    m['beyond_comp_range'] = (m.marathon_dur > m.comp_dur_max) | (m.marathon_dur < m.comp_dur_min)
    return m


def main():
    exp = pd.read_csv(RES / 'zone_exposure.csv')
    exp26 = dict(zip(exp.LocationID, exp.exposure))
    # 2025-route exposure computed in a3; here default both to 2026 and fill later
    allrows = []
    for y, md in MARATHON.items():
        df = load(f'{y}-11')
        if df is None:
            continue
        oct25 = load('2025-10') if y == 2025 else None
        for w, (lo, hi) in WINDOWS.items():
            nov_cells = cell_stats(df, lo, hi)
            mar_cells = nov_cells[nov_cells['pickup_date'] == md]
            nov_comp = nov_cells[nov_cells['pickup_date'] != md]
            # earlier/later labelling of November comparison days
            comp_sets = {}
            later = nov_comp[nov_comp['pickup_date'] > md]
            earlier = nov_comp[nov_comp['pickup_date'] < md]
            comp_sets['nov_all'] = nov_comp
            comp_sets['nov_later'] = later
            if len(earlier):
                comp_sets['nov_earlier'] = earlier
            if y == 2025 and oct25 is not None:
                oct_cells = cell_stats(oct25, lo, hi)
                comp_sets['oct_prerace'] = oct_cells
                comp_sets['combined_oct_nov'] = pd.concat([oct_cells, nov_comp], ignore_index=True)
            for label, cc in comp_sets.items():
                t = pair_table(mar_cells, cc, y, w, label)
                if not t.empty:
                    allrows.append(t)
    full = pd.concat(allrows, ignore_index=True)
    full['pu_exp'] = full.pu_zone.map(exp26)
    full['do_exp'] = full.do_zone.map(exp26)
    EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
    full['course_pair_2026'] = full.pu_exp.isin(EXP) | full.do_exp.isin(EXP)
    full.to_parquet(OUT / 'canonical_pairs.parquet', index=False)

    # default comp set per year: nov_all for <=2024; for 2025 we keep all labels
    print('canonical pair-rows:', len(full))
    print('comp_set values:', full.comp_set.value_counts().to_dict())
    print('windows:', full.window.value_counts().to_dict())


if __name__ == '__main__':
    main()
