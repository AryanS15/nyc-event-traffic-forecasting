"""Sections 4 & 5: comparable-journey comparison, per year.

Design (pre-registered BEFORE inspecting which pairs show the biggest effects):
  - Unit of comparison: (directed zone pair pu->do) x departure-time window.
  - Marathon Sunday vs eligible non-Marathon Sundays in the SAME November
    (plus Oct-2025 Sundays for year 2025). Comparison Sundays labelled earlier
    / later relative to the race; later Sundays cannot be an operational
    baseline for an advance forecast (reported, not used for that purpose).
  - Departure windows: race-morning 07:00-12:00 and race-window 07:00-17:00
    (local clock; no official closure times claimed).
  - MIN_TRIPS per (pair, window, day-type) = 30, pre-registered. Sensitivity
    reported at 20 and 50.
  - Only dur_valid trips (positive, <=24h, not DST-ambiguous) for duration;
    distance uses non-null, non-implausible. zone_matched required.
  - Uncertainty respects day-level clustering: the comparison baseline is the
    set of comparison-Sunday DAY medians, and we report the spread across days,
    NOT a trip-level CI that would treat trips as independent.

Cancelled years (2012, 2020) analysed as placebo/negative controls only.
"""
import json
import numpy as np
import pandas as pd
from config import MARATHON_DATE, CANCELLED_YEARS, RES

MIN_TRIPS = 30
WINDOWS = {'race_morning_0700_1200': (7, 12), 'race_window_0700_1700': (7, 17)}


def load_year(tag):
    f = RES / f'sundays_{tag}.parquet'
    if not f.exists():
        return None
    return pd.read_parquet(f)


def day_pair_stats(df, h_lo, h_hi):
    """Per (pickup_date, pu_zone, do_zone) stats within an hour window."""
    m = (df['zone_matched'] & df['pickup_hour'].between(h_lo, h_hi - 1))
    d = df[m].copy()
    # duration stats use dur_valid; distance uses non-implausible
    dur = d[d['dur_valid']]
    g_dur = dur.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n_dur=('duration_min', 'size'),
        dur_med=('duration_min', 'median'),
        dur_mean=('duration_min', 'mean'),
        dur_p25=('duration_min', lambda s: s.quantile(.25)),
        dur_p75=('duration_min', lambda s: s.quantile(.75)))
    dist = d[~d['dist_implausible']]
    g_dist = dist.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n_dist=('distance_mi', 'size'),
        dist_med=('distance_mi', 'median'),
        dist_mean=('distance_mi', 'mean'))
    g_cnt = d.groupby(['pickup_date', 'pu_zone', 'do_zone']).size().rename('n_trips')
    out = g_dur.join(g_dist, how='outer').join(g_cnt, how='outer').reset_index()
    return out


def analyze_year(year, mdate, comp_df=None):
    tag = f'{year}-11'
    df = load_year(tag)
    if df is None:
        return None
    frames = {w: day_pair_stats(df, lo, hi) for w, (lo, hi) in WINDOWS.items()}
    comp_frames = {}
    if comp_df is not None:
        comp_frames = {w: day_pair_stats(comp_df, lo, hi) for w, (lo, hi) in WINDOWS.items()}

    results = []
    for w, g in frames.items():
        g['is_marathon'] = g['pickup_date'] == mdate
        extra = comp_frames.get(w)
        pool = pd.concat([g, extra], ignore_index=True) if extra is not None else g
        pool['is_marathon'] = (pool['pickup_date'] == mdate).fillna(False)
        ok = pool[pool['n_trips'] >= MIN_TRIPS].copy()
        mar = ok[ok['is_marathon']].copy()
        comp = ok[~ok['is_marathon']].copy()
        if mar.empty or comp.empty:
            continue

        # marathon-day stats per pair (one row per pair)
        mar_p = mar.groupby(['pu_zone', 'do_zone']).agg(
            marathon_n=('n_trips', 'first'),
            marathon_dur_med=('dur_med', 'first'),
            marathon_dist_med=('dist_med', 'first')).reset_index()

        # comparison DAY-LEVEL distribution per pair (cluster unit = day)
        comp_p = comp.groupby(['pu_zone', 'do_zone']).agg(
            comp_days=('dur_med', 'size'),
            comp_dur_med=('dur_med', 'median'),
            comp_dur_day_spread=('dur_med', 'std'),
            comp_dur_day_min=('dur_med', 'min'),
            comp_dur_day_max=('dur_med', 'max'),
            comp_dist_med=('dist_med', 'median'),
            comp_n_median=('n_trips', 'median')).reset_index()
        comp_p = comp_p[comp_p['comp_days'] >= 2]

        merged = mar_p.merge(comp_p, on=['pu_zone', 'do_zone'], how='inner')
        if merged.empty:
            continue
        merged['year'] = year; merged['window'] = w; merged['marathon_date'] = mdate
        merged['dur_diff_min'] = (merged['marathon_dur_med'] - merged['comp_dur_med']).round(2)
        merged['dur_diff_pct'] = (100 * (merged['marathon_dur_med'] - merged['comp_dur_med']) / merged['comp_dur_med']).round(1)
        merged['dist_diff_mi'] = (merged['marathon_dist_med'] - merged['comp_dist_med']).round(3)
        merged['dist_diff_pct'] = (100 * (merged['marathon_dist_med'] - merged['comp_dist_med']) / merged['comp_dist_med']).round(1)
        merged['trip_count_diff'] = (merged['marathon_n'] - merged['comp_n_median']).round(1)
        merged['trip_count_pct'] = (100 * (merged['marathon_n'] - merged['comp_n_median']) / merged['comp_n_median']).round(1)
        merged['dur_beyond_comp_range'] = (
            (merged['marathon_dur_med'] > merged['comp_dur_day_max']) |
            (merged['marathon_dur_med'] < merged['comp_dur_day_min']))
        for c in ['marathon_dur_med', 'comp_dur_med', 'comp_dur_day_spread',
                  'comp_dur_day_min', 'comp_dur_day_max', 'marathon_dist_med',
                  'comp_dist_med', 'comp_n_median']:
            merged[c] = merged[c].round(2)
        results.append(merged)
    return pd.concat(results, ignore_index=True) if results else pd.DataFrame()


def main():
    comp2025 = load_year('2025-10')  # pre-race Sundays for 2025
    allres = []
    coverage = []
    for y, md in MARATHON_DATE.items():
        if md == 'CANCELLED':
            continue
        extra = comp2025 if y == 2025 else None
        r = analyze_year(y, md, extra)
        if r is None or r.empty:
            coverage.append(dict(year=y, usable_pairs=0, note='no supported pairs'))
            continue
        allres.append(r)
        for w in WINDOWS:
            rw = r[r.window == w]
            coverage.append(dict(year=y, window=w, usable_pairs=len(rw),
                                 median_dur_diff_min=round(float(rw['dur_diff_min'].median()), 2) if len(rw) else None,
                                 median_dur_diff_pct=round(float(rw['dur_diff_pct'].median()), 1) if len(rw) else None,
                                 median_dist_diff_pct=round(float(rw['dist_diff_pct'].median()), 1) if len(rw) else None,
                                 median_tripcount_pct=round(float(rw['trip_count_pct'].median()), 1) if len(rw) else None,
                                 pct_pairs_slower=round(100 * float((rw['dur_diff_min'] > 0).mean()), 1) if len(rw) else None))
    full = pd.concat(allres, ignore_index=True) if allres else pd.DataFrame()
    full.to_csv(RES / 'comparison_pairs.csv', index=False)
    pd.DataFrame(coverage).to_csv(RES / 'per_year_coverage.csv', index=False)
    print('MIN_TRIPS =', MIN_TRIPS, '| total supported (pair,window,year) rows:', len(full))
    print(pd.DataFrame(coverage).to_string(index=False))


if __name__ == '__main__':
    main()
