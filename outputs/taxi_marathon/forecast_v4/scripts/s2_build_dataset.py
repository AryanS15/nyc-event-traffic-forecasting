"""Section 3/4: build the leakage-safe modeling dataset + chronological split.

One row = (year, pu_zone, do_zone, window, day_type, pickup_date) where
day_type in {marathon, ordinary_october}. Target y = that DAY's median trip
duration (minutes) for the directed pair/window, from dur_valid & zone_matched
trips, requiring >= MIN_TRIPS. This gives is_marathon REAL variation so the
event-feature comparison is meaningful (ordinary Sundays vs the race Sunday).

Prediction-time-safe features only (see FORECAST_CONTRACT.md):
  pu_zone, do_zone, pu_borough, do_borough, window,
  is_marathon (0/1 calendar), pu/do course-exposure class + on_course flag,
  course_pair, min_dist_to_course_bucket,
  ref_hist_dur  (FROZEN reference: pair median duration from TRAINING years'
                 ordinary-October Sundays; fallbacks documented),
  ref_hist_n    (historical trip-count summary),
  ref_op_dur    (OPERATIONAL reference: this year's pre-race October pair median;
                 reconstructed from October Sundays strictly before issue time).
NO completed-trip distance/duration of the row, no eval-target stats, no post-race days.

Split by YEAR (event-year grouping): train 2009-2017, val 2018-2019,
eval 2021-2025. 2012/2020 excluded.
"""
import json
import numpy as np
import pandas as pd
from cfg4 import (NOV_DIR, OCT_DIR, ZONE_EXPOSURE, LOOKUP, RETAINED_CONTROLS, RES,
                  MARATHON_DATE, HELD_YEARS, MIN_TRIPS, WINDOWS,
                  EXPOSED_CLASSES, TRAIN_YEARS, VAL_YEARS, EVAL_YEARS)

CTRL = {int(r.year): r.control_dates.split(',')
        for _, r in pd.read_csv(RETAINED_CONTROLS).iterrows()}
exp = pd.read_csv(ZONE_EXPOSURE)
EXP_CLASS = dict(zip(exp.LocationID, exp.exposure))
EXP_DIST = dict(zip(exp.LocationID, exp.dist_to_course_m))
lk = pd.read_csv(LOOKUP).set_index('LocationID')
BORO = lk.Borough.to_dict()

CLASS_RANK = {'on_course': 0, 'within_400m': 1, 'within_800m': 2,
              'within_1600m': 3, 'far': 4}


def day_cells(df, lo, hi):
    s = df[df.zone_matched & df.pickup_hour.between(lo, hi) & df.dur_valid]
    g = s.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n=('duration_min', 'size'), dur_med=('duration_min', 'median'),
        dist_med=('distance_mi', 'median')).reset_index()
    return g[g.n >= MIN_TRIPS]


def build_rows():
    rows = []
    for y in HELD_YEARS:
        md = MARATHON_DATE[y]
        nov = pd.read_parquet(NOV_DIR / f'sundays_{y}-11.parquet')
        oct = pd.read_parquet(OCT_DIR / f'sundays_oct_{y}-10.parquet')
        octc_dates = CTRL[y]
        oct = oct[oct.pickup_date.isin(octc_dates)]
        for wname, (lo, hi) in WINDOWS.items():
            nc = day_cells(nov, lo, hi)
            oc = day_cells(oct, lo, hi)
            mar = nc[nc.pickup_date == md].copy()
            # operational reference: this year's pre-race October pair median
            op = oc.groupby(['pu_zone', 'do_zone']).agg(
                ref_op_dur=('dur_med', 'median'), ref_op_n=('n', 'median'),
                op_days=('dur_med', 'size')).reset_index()
            # marathon rows
            for _, r in mar.iterrows():
                rows.append(dict(year=y, window=wname, pickup_date=r.pickup_date,
                                 day_type='marathon', is_marathon=1,
                                 pu_zone=int(r.pu_zone), do_zone=int(r.do_zone),
                                 n_trips=int(r.n), y_dur=float(r.dur_med),
                                 obs_dist=float(r.dist_med)))
            # ordinary october rows (one per control Sunday)
            for _, r in oc.iterrows():
                rows.append(dict(year=y, window=wname, pickup_date=r.pickup_date,
                                 day_type='ordinary_october', is_marathon=0,
                                 pu_zone=int(r.pu_zone), do_zone=int(r.do_zone),
                                 n_trips=int(r.n), y_dur=float(r.dur_med),
                                 obs_dist=float(r.dist_med)))
    d = pd.DataFrame(rows)
    # attach geography
    d['pu_boro'] = d.pu_zone.map(BORO); d['do_boro'] = d.do_zone.map(BORO)
    d['pu_exp'] = d.pu_zone.map(EXP_CLASS); d['do_exp'] = d.do_zone.map(EXP_CLASS)
    d['pu_on_course'] = (d.pu_exp == 'on_course').astype(int)
    d['do_on_course'] = (d.do_exp == 'on_course').astype(int)
    d['course_pair'] = (d.pu_exp.isin(EXPOSED_CLASSES) | d.do_exp.isin(EXPOSED_CLASSES)).astype(int)
    d['min_course_rank'] = d[['pu_exp', 'do_exp']].apply(
        lambda s: min(CLASS_RANK.get(s.pu_exp, 4), CLASS_RANK.get(s.do_exp, 4)), axis=1)
    d['min_dist_course_m'] = d.apply(
        lambda r: min(EXP_DIST.get(r.pu_zone, 9e9), EXP_DIST.get(r.do_zone, 9e9)), axis=1)
    return d


def add_references(d):
    """FROZEN historical references from TRAINING ordinary-October only."""
    tr = d[(d.year.isin(TRAIN_YEARS)) & (d.day_type == 'ordinary_october')]
    # pair-level
    pair_ref = tr.groupby(['pu_zone', 'do_zone', 'window']).y_dur.median().rename('ref_pair')
    pair_n = tr.groupby(['pu_zone', 'do_zone', 'window']).n_trips.median().rename('ref_pair_n')
    # borough-pair fallback
    trb = tr.assign(pu_boro=tr.pu_zone.map(BORO), do_boro=tr.do_zone.map(BORO))
    boro_ref = trb.groupby(['pu_boro', 'do_boro', 'window']).y_dur.median().rename('ref_boro')
    # window global fallback
    win_ref = tr.groupby('window').y_dur.median().rename('ref_win')
    d = d.merge(pair_ref, on=['pu_zone', 'do_zone', 'window'], how='left')
    d = d.merge(pair_n, on=['pu_zone', 'do_zone', 'window'], how='left')
    d = d.merge(boro_ref, on=['pu_boro', 'do_boro', 'window'], how='left')
    d = d.merge(win_ref, on='window', how='left')
    d['ref_hist_dur'] = d.ref_pair.fillna(d.ref_boro).fillna(d.ref_win)
    d['ref_hist_src'] = np.where(d.ref_pair.notna(), 'pair',
                          np.where(d.ref_boro.notna(), 'boro', 'window'))
    d['ref_hist_n'] = d.ref_pair_n
    return d


def add_operational_ref(d):
    """OPERATIONAL reference: each row's SAME-YEAR pre-race October pair median,
    reconstructed from that year's control Sundays (available 24h ahead)."""
    op_rows = []
    for y in HELD_YEARS:
        oct = pd.read_parquet(OCT_DIR / f'sundays_oct_{y}-10.parquet')
        oct = oct[oct.pickup_date.isin(CTRL[y])]
        for wname, (lo, hi) in WINDOWS.items():
            oc = day_cells(oct, lo, hi)
            g = oc.groupby(['pu_zone', 'do_zone']).agg(
                ref_op_dur=('dur_med', 'median'), ref_op_n=('n', 'median')).reset_index()
            g['year'] = y; g['window'] = wname
            op_rows.append(g)
    op = pd.concat(op_rows, ignore_index=True)
    d = d.merge(op, on=['year', 'window', 'pu_zone', 'do_zone'], how='left')
    # fallback to frozen historical if a pair has no operational cell
    d['ref_op_dur'] = d.ref_op_dur.fillna(d.ref_hist_dur)
    return d


def main():
    d = build_rows()
    d = add_references(d)
    d = add_operational_ref(d)
    d['split'] = np.where(d.year.isin(TRAIN_YEARS), 'train',
                  np.where(d.year.isin(VAL_YEARS), 'val',
                  np.where(d.year.isin(EVAL_YEARS), 'eval', 'drop')))
    d = d[d.split != 'drop'].reset_index(drop=True)
    # unique key
    d['key'] = (d.year.astype(str) + '|' + d.pu_zone.astype(str) + '|' +
                d.do_zone.astype(str) + '|' + d.window + '|' + d.pickup_date)
    assert d.key.is_unique, 'prediction keys not unique'
    d.to_parquet(RES / 'dataset.parquet', index=False)

    summ = dict(
        n_rows=len(d),
        by_split=d.groupby('split').size().to_dict(),
        by_split_daytype={f'{k[0]}|{k[1]}': int(v) for k, v in
                          d.groupby(['split', 'day_type']).size().items()},
        marathon_rows_by_split=d[d.is_marathon == 1].groupby('split').size().to_dict(),
        n_pairs=d.groupby(['pu_zone', 'do_zone']).ngroups,
        ref_hist_src_counts=d.ref_hist_src.value_counts().to_dict(),
        years=dict(train=TRAIN_YEARS, val=VAL_YEARS, eval=EVAL_YEARS),
        target='day-level median trip duration (minutes)',
        note='rows include ordinary-October Sundays (is_marathon=0) + Marathon Sunday (=1).',
    )
    (RES / 'dataset_summary.json').write_text(json.dumps(summ, indent=2, default=str))
    print(json.dumps(summ, indent=2, default=str))


if __name__ == '__main__':
    main()
