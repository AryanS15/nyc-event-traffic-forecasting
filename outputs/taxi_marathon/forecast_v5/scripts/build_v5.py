"""forecast_v5 dataset: leakage-safe, with ordinary November Sundays added.

Rows: every eligible (year, pu, do, window, target_date) Sunday cell where
target_date is an October control Sunday OR a November Sunday (race or ordinary),
with >= MIN_TRIPS valid trips. is_marathon = (target_date == race day).

LEAKAGE-SAFE rolling operational reference: for each row, pool ONLY the Sunday
cells for the same (pu,do,window,year) whose date < issue_time (= target_date -
1 day). Target day never contributes; later Sundays never contribute. Fallback
to frozen-train reference if no eligible prior cell.

frozen-train reference: per (pu,do,window) median over TRAIN years' ordinary
Sundays only (ordinary = not that year's race day). Fallbacks borough->window.

Features (prediction-time safe), config columns computed; A/B/C select subsets.
"""
import json, datetime
import numpy as np
import pandas as pd
from cfg5 import (NOV_DIR, OCT_DIR, ZONE_EXPOSURE, LOOKUP, RES, MARATHON_DATE,
                  HELD_YEARS, MIN_TRIPS, WINDOWS, EXPOSED_CLASSES,
                  TRAIN_YEARS, VAL_YEARS, EVAL_YEARS)

exp = pd.read_csv(ZONE_EXPOSURE)
EXP_CLASS = dict(zip(exp.LocationID, exp.exposure))
EXP_DIST = dict(zip(exp.LocationID, exp.dist_to_course_m))
lk = pd.read_csv(LOOKUP).set_index('LocationID'); BORO = lk.Borough.to_dict()
CLASS_RANK = {'on_course': 0, 'within_400m': 1, 'within_800m': 2, 'within_1600m': 3, 'far': 4}


def day_cells(df, lo, hi, year, month):
    s = df[df.zone_matched & df.pickup_hour.between(lo, hi) & df.dur_valid]
    g = s.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n=('duration_min', 'size'), dur_med=('duration_min', 'median'),
        dist_med=('distance_mi', 'median')).reset_index()
    g = g[g.n >= MIN_TRIPS].copy()
    g['year'] = year
    return g


def all_cells():
    frames = []
    for y in HELD_YEARS:
        oct = pd.read_parquet(OCT_DIR / f'sundays_oct_{y}-10.parquet')
        nov = pd.read_parquet(NOV_DIR / f'sundays_{y}-11.parquet')
        for wname, (lo, hi) in WINDOWS.items():
            for df, mo in [(oct, 10), (nov, 11)]:
                c = day_cells(df, lo, hi, y, mo)
                if len(c):
                    c['window'] = wname
                    frames.append(c)
    d = pd.concat(frames, ignore_index=True)
    d['is_marathon'] = (d.pickup_date == d.year.map(MARATHON_DATE)).astype(int)
    d['dt'] = pd.to_datetime(d.pickup_date)
    d['month'] = d.dt.dt.month
    d['day_of_month'] = d.dt.dt.day
    # first Sunday of November = calendar coincidence of race day (NOT an event label)
    d['is_first_sun_nov'] = ((d.month == 11) & (d.day_of_month <= 7)).astype(int)
    return d


def add_geo(d):
    d['pu_boro'] = d.pu_zone.map(BORO); d['do_boro'] = d.do_zone.map(BORO)
    d['pu_exp'] = d.pu_zone.map(EXP_CLASS); d['do_exp'] = d.do_zone.map(EXP_CLASS)
    d['pu_on_course'] = (d.pu_exp == 'on_course').astype(int)
    d['do_on_course'] = (d.do_exp == 'on_course').astype(int)
    d['course_pair'] = (d.pu_exp.isin(EXPOSED_CLASSES) | d.do_exp.isin(EXPOSED_CLASSES)).astype(int)
    d['min_course_rank'] = np.minimum(d.pu_exp.map(CLASS_RANK).fillna(4), d.do_exp.map(CLASS_RANK).fillna(4)).astype(int)
    d['min_dist_course_m'] = np.minimum(d.pu_zone.map(EXP_DIST).fillna(9e9), d.do_zone.map(EXP_DIST).fillna(9e9))
    d['mar_course'] = d.is_marathon * (d.course_pair)   # interaction for C
    return d


def frozen_ref(d):
    tr = d[(d.year.isin(TRAIN_YEARS)) & (d.is_marathon == 0)]
    pair = tr.groupby(['pu_zone', 'do_zone', 'window']).dur_med.median().rename('fz_pair')
    pair_n = tr.groupby(['pu_zone', 'do_zone', 'window']).n.median().rename('fz_pair_n')
    boro = tr.groupby(['pu_boro', 'do_boro', 'window']).dur_med.median().rename('fz_boro')
    win = tr.groupby('window').dur_med.median().rename('fz_win')
    d = d.merge(pair, on=['pu_zone', 'do_zone', 'window'], how='left')
    d = d.merge(pair_n, on=['pu_zone', 'do_zone', 'window'], how='left')
    d = d.merge(boro, on=['pu_boro', 'do_boro', 'window'], how='left')
    d = d.merge(win, on='window', how='left')
    d['ref_frozen'] = d.fz_pair.fillna(d.fz_boro).fillna(d.fz_win)
    d['ref_frozen_n'] = d.fz_pair_n
    return d


def rolling_ref(d):
    """For each row: median of SAME (year,pu,do,window) cells with date < issue
    (issue = target_date - 1 day). Target excluded; later Sundays excluded."""
    d = d.sort_values(['year', 'pu_zone', 'do_zone', 'window', 'dt']).reset_index(drop=True)
    d['issue'] = d.dt - pd.Timedelta(days=1)
    roll_dur = np.full(len(d), np.nan); roll_n = np.full(len(d), np.nan)
    # group and for each row take strictly-prior cells
    for _, idx in d.groupby(['year', 'pu_zone', 'do_zone', 'window']).groups.items():
        sub = d.loc[idx]
        dts = sub.dt.values; durs = sub.dur_med.values; ns = sub.n.values
        issues = sub.issue.values
        for i, gi in enumerate(idx):
            prior = dts < issues[i]           # strictly before issue time
            if prior.any():
                roll_dur[gi] = np.median(durs[prior])
                roll_n[gi] = np.median(ns[prior])
    d['ref_roll'] = roll_dur
    d['ref_roll_n'] = roll_n
    d['ref_roll_src'] = np.where(~np.isnan(roll_dur), 'rolling_prior', 'fallback_frozen')
    d['ref_roll'] = pd.Series(roll_dur).fillna(d.ref_frozen).values
    d['ref_roll_n'] = pd.Series(roll_n).fillna(d.ref_frozen_n).values
    return d


def main():
    d = all_cells()
    d = add_geo(d)
    d = frozen_ref(d)
    d = rolling_ref(d)
    d['split'] = np.where(d.year.isin(TRAIN_YEARS), 'train',
                  np.where(d.year.isin(VAL_YEARS), 'val',
                  np.where(d.year.isin(EVAL_YEARS), 'eval', 'drop')))
    d = d[d.split != 'drop'].reset_index(drop=True)
    d['key'] = (d.year.astype(str) + '|' + d.pu_zone.astype(str) + '|' + d.do_zone.astype(str)
                + '|' + d.window + '|' + d.pickup_date)
    assert d.key.is_unique
    d.rename(columns={'dur_med': 'y_dur', 'dist_med': 'obs_dist', 'n': 'n_trips'}, inplace=True)
    d.to_parquet(RES / 'dataset_v5.parquet', index=False)

    summ = dict(n_rows=len(d),
                by_split={k: int(v) for k, v in d.groupby('split').size().items()},
                marathon_rows={k: int(v) for k, v in d[d.is_marathon == 1].groupby('split').size().items()},
                ordinary_nov_rows=int(((d.month == 11) & (d.is_marathon == 0)).sum()),
                ordinary_oct_rows=int((d.month == 10).sum()),
                rolling_ref_fallback_rows=int((d.ref_roll_src == 'fallback_frozen').sum()),
                rolling_ref_fallback_frac=round(float((d.ref_roll_src == 'fallback_frozen').mean()), 3),
                n_pairs=d.groupby(['pu_zone', 'do_zone']).ngroups,
                note='is_marathon varies within November (ordinary Nov Sundays added).')
    (RES / 'dataset_v5_summary.json').write_text(json.dumps(summ, indent=2, default=str))
    print(json.dumps(summ, indent=2, default=str))


if __name__ == '__main__':
    main()
