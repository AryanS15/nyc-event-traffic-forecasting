"""Sections 4 & 6: recompute Marathon-associated differences with PRE-RACE
October controls, per year / directed zone pair / departure window.

Race-day cells come from the AUDITED November extracts
(outputs/taxi_marathon/results/sundays_YYYY-11.parquet). Control cells come from
the 4 retained October Sundays (v3). Both use the audited rules:
  - directed pair (pu_zone, do_zone); window pickup_hour in [lo,hi];
  - trip eligibility: zone_matched & dur_valid; distance uses non-implausible;
  - a day-pair cell needs >=MIN_TRIPS (30) trips;
  - a pair enters if it has a marathon-day cell AND >=2 control-day cells;
  - BASELINE = median across the control-DAY medians (day-level, so a
    high-volume control Sunday gets no extra weight).
Exposure: audited 2026-route zone exposure (audit_v2/results/zone_exposure*),
reused; course-exposed = pickup OR dropoff zone within buffers. Endpoints only.

Outputs per (year, window, pair): race/control n, durations (min), diffs
(min & %), distances (mi) & diff, trip-count diff normalised per control day.
"""
import json
import numpy as np
import pandas as pd
from cfg import (ALL_YEARS, MARATHON_DATE, HELD_YEARS, RES, AUDIT_SUNDAYS,
                 AUDIT_V2_RES, WINDOWS, MIN_TRIPS)

# audited exposure (2026 route)
import os
_expcsv = pd.read_csv(AUDIT_SUNDAYS / 'zone_exposure.csv')
EXPMAP = dict(zip(_expcsv.LocationID, _expcsv.exposure))
EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
RETAINED = pd.read_csv(RES / 'retained_controls_by_year.csv')
CTRL = {int(r.year): r.control_dates.split(',') for _, r in RETAINED.iterrows()}


def load_nov(y):
    f = AUDIT_SUNDAYS / f'sundays_{y}-11.parquet'
    return pd.read_parquet(f) if f.exists() else None


def load_oct(y):
    f = RES / f'sundays_oct_{y}-10.parquet'
    return pd.read_parquet(f) if f.exists() else None


def cells(df, lo, hi):
    m = df['zone_matched'] & df['pickup_hour'].between(lo, hi) & df['dur_valid']
    d = df[m]
    g = d.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n=('duration_min', 'size'), dur_med=('duration_min', 'median')).reset_index()
    dist = df[df['zone_matched'] & df['pickup_hour'].between(lo, hi) & (~df['dist_implausible'])]
    gd = dist.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        dist_med=('distance_mi', 'median')).reset_index()
    return g.merge(gd, on=['pickup_date', 'pu_zone', 'do_zone'], how='left')


def compare_year(y):
    nov = load_nov(y); oct = load_oct(y)
    if nov is None or oct is None:
        return pd.DataFrame()
    md = MARATHON_DATE[y]
    oct = oct[oct.pickup_date.isin(CTRL.get(y, []))]
    rows = []
    for w, (lo, hi) in WINDOWS.items():
        nc = cells(nov, lo, hi)
        mar = nc[nc.pickup_date == md]
        mar = mar[mar.n >= MIN_TRIPS].groupby(['pu_zone', 'do_zone']).agg(
            mar_n=('n', 'first'), mar_dur=('dur_med', 'first'), mar_dist=('dist_med', 'first')).reset_index()
        oc = cells(oct, lo, hi)
        oc = oc[oc.n >= MIN_TRIPS]
        comp = oc.groupby(['pu_zone', 'do_zone']).agg(
            ctrl_days=('dur_med', 'size'), ctrl_dur=('dur_med', 'median'),
            ctrl_dur_min=('dur_med', 'min'), ctrl_dur_max=('dur_med', 'max'),
            ctrl_dist=('dist_med', 'median'),
            ctrl_n_med=('n', 'median'), ctrl_n_sum=('n', 'sum')).reset_index()
        comp = comp[comp.ctrl_days >= 2]
        m = mar.merge(comp, on=['pu_zone', 'do_zone'])
        if m.empty:
            continue
        m['year'] = y; m['window'] = w
        m['dur_diff_min'] = m.mar_dur - m.ctrl_dur
        m['dur_diff_pct'] = 100 * m.dur_diff_min / m.ctrl_dur
        m['dist_diff_mi'] = m.mar_dist - m.ctrl_dist
        m['dist_diff_pct'] = 100 * (m.mar_dist - m.ctrl_dist) / m.ctrl_dist
        # trip-count diff normalised per control day (race is 1 day)
        m['ctrl_n_perday'] = m.ctrl_n_sum / m.ctrl_days
        m['tripcount_diff_perday'] = m.mar_n - m.ctrl_n_perday
        m['tripcount_pct'] = 100 * (m.mar_n - m.ctrl_n_perday) / m.ctrl_n_perday
        m['longer'] = m.dur_diff_min > 0
        m['beyond_ctrl_range'] = (m.mar_dur > m.ctrl_dur_max) | (m.mar_dur < m.ctrl_dur_min)
        m['pu_exp'] = m.pu_zone.map(EXPMAP); m['do_exp'] = m.do_zone.map(EXPMAP)
        m['course_pair'] = m.pu_exp.isin(EXP) | m.do_exp.isin(EXP)
        rows.append(m)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def main():
    allr = [compare_year(y) for y in HELD_YEARS]
    allr = [r for r in allr if not r.empty]
    full = pd.concat(allr, ignore_index=True)
    full.to_parquet(RES / 'october_pairs.parquet', index=False)

    # also compute DISRUPTED years separately (reported, not pooled)
    dis = [compare_year(y) for y in (2012, 2020)]
    dis = [r for r in dis if not r.empty]
    if dis:
        pd.concat(dis, ignore_index=True).to_parquet(RES / 'october_pairs_disrupted.parquet', index=False)

    # per-year coverage
    cov = []
    for (y, w), g in full.groupby(['year', 'window']):
        cov.append(dict(year=int(y), window=w, usable_pairs=len(g),
                        n_control_days=int(g.ctrl_days.median()),
                        median_dur_diff_min=round(float(g.dur_diff_min.median()), 3),
                        median_dur_diff_pct=round(float(g.dur_diff_pct.median()), 2),
                        median_dist_diff_mi=round(float(g.dist_diff_mi.median()), 3),
                        median_dist_diff_pct=round(float(g.dist_diff_pct.median()), 2),
                        median_tripcount_pct=round(float(g.tripcount_pct.median()), 1),
                        pct_pairs_longer=round(100 * float(g.longer.mean()), 1)))
    pd.DataFrame(cov).to_csv(RES / 'october_per_year_coverage.csv', index=False)

    print('october control pair-rows:', len(full))
    print(pd.DataFrame(cov)[pd.DataFrame(cov).window == 'race_window_0700_1700'].to_string(index=False))


if __name__ == '__main__':
    main()
