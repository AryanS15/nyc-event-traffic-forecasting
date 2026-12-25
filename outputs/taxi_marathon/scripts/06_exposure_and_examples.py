"""Section 6: cross comparison results with course exposure; placebo (cancelled)
years; honest example selection.

- Tag each directed pair by whether its pickup and/or dropoff zone is course-
  exposed (on_course / within buffers). Compare event-associated duration
  differences for course-exposed vs non-exposed pairs.
- Placebo: 2012 and 2020 had NO marathon. Run the same first-Sunday-of-November
  'pseudo-marathon' comparison; a real marathon signal should be absent here.
- Example selection rule (pre-stated): among well-supported pairs (marathon_n>=100
  and comp_days>=3) in 2023-2025, pick a small balanced set spanning a clear
  slowdown, a clear speedup, and little/no change, preferring course-exposed
  pairs. NOT chosen by largest delay.
"""
import json
import numpy as np
import pandas as pd
from config import MARATHON_DATE, RES, LOOKUP

WINDOWS = {'race_morning_0700_1200': (7, 12), 'race_window_0700_1700': (7, 17)}


def load_year(tag):
    f = RES / f'sundays_{tag}.parquet'
    return pd.read_parquet(f) if f.exists() else None


def day_pair_stats(df, h_lo, h_hi):
    m = (df['zone_matched'] & df['pickup_hour'].between(h_lo, h_hi - 1))
    d = df[m]
    dur = d[d['dur_valid']]
    g = dur.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n_dur=('duration_min', 'size'), dur_med=('duration_min', 'median')).reset_index()
    dist = d[~d['dist_implausible']]
    gd = dist.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        dist_med=('distance_mi', 'median')).reset_index()
    cnt = d.groupby(['pickup_date', 'pu_zone', 'do_zone']).size().rename('n_trips').reset_index()
    return g.merge(gd, on=['pickup_date', 'pu_zone', 'do_zone'], how='outer').merge(
        cnt, on=['pickup_date', 'pu_zone', 'do_zone'], how='outer')


MIN_TRIPS = 30


def compare(df, mdate, extra=None):
    out = []
    for w, (lo, hi) in WINDOWS.items():
        g = day_pair_stats(df, lo, hi)
        if extra is not None:
            g = pd.concat([g, day_pair_stats(extra, lo, hi)], ignore_index=True)
        g = g[g['n_trips'] >= MIN_TRIPS]
        g['is_m'] = g['pickup_date'] == mdate
        mar = g[g.is_m].groupby(['pu_zone', 'do_zone']).agg(
            marathon_n=('n_trips', 'first'), marathon_dur_med=('dur_med', 'first'),
            marathon_dist_med=('dist_med', 'first')).reset_index()
        comp = g[~g.is_m].groupby(['pu_zone', 'do_zone']).agg(
            comp_days=('dur_med', 'size'), comp_dur_med=('dur_med', 'median'),
            comp_dur_min=('dur_med', 'min'), comp_dur_max=('dur_med', 'max'),
            comp_dist_med=('dist_med', 'median'), comp_n_med=('n_trips', 'median')).reset_index()
        comp = comp[comp['comp_days'] >= 2]
        m = mar.merge(comp, on=['pu_zone', 'do_zone'])
        if m.empty:
            continue
        m['window'] = w
        m['dur_diff_min'] = m.marathon_dur_med - m.comp_dur_med
        m['dur_diff_pct'] = 100 * m['dur_diff_min'] / m.comp_dur_med
        m['dist_diff_pct'] = 100 * (m.marathon_dist_med - m.comp_dist_med) / m.comp_dist_med
        m['tripcount_pct'] = 100 * (m.marathon_n - m.comp_n_med) / m.comp_n_med
        out.append(m)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def main():
    zexp = pd.read_csv(RES / 'zone_exposure.csv')
    exp_map = dict(zip(zexp.LocationID, zexp.exposure))
    lk = pd.read_csv(LOOKUP).set_index('LocationID')

    def zname(z):
        return lk.Zone.get(z, '?') if z in lk.index else '?'

    # ---- course-exposed vs non-exposed, pooled over real marathon years ----
    comp2025 = load_year('2025-10')
    pooled = []
    for y, md in MARATHON_DATE.items():
        if md == 'CANCELLED':
            continue
        df = load_year(f'{y}-11')
        if df is None:
            continue
        r = compare(df, md, comp2025 if y == 2025 else None)
        if r.empty:
            continue
        r['year'] = y
        pooled.append(r)
    P = pd.concat(pooled, ignore_index=True)
    P['pu_exp'] = P.pu_zone.map(exp_map)
    P['do_exp'] = P.do_zone.map(exp_map)
    EXPOSED = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
    P['course_pair'] = P.pu_exp.isin(EXPOSED) | P.do_exp.isin(EXPOSED)
    P['both_course'] = P.pu_exp.isin(EXPOSED) & P.do_exp.isin(EXPOSED)

    expo = P.groupby(['window', 'course_pair']).agg(
        n_pairs=('dur_diff_min', 'size'),
        median_dur_diff_min=('dur_diff_min', 'median'),
        median_dur_diff_pct=('dur_diff_pct', 'median'),
        median_dist_diff_pct=('dist_diff_pct', 'median'),
        median_tripcount_pct=('tripcount_pct', 'median'),
        pct_slower=('dur_diff_min', lambda s: 100 * (s > 0).mean())).round(2).reset_index()
    expo.to_csv(RES / 'exposure_contrast.csv', index=False)

    # ---- placebo: cancelled years (pseudo-marathon = first Sunday Nov) ----
    import datetime
    placebo = []
    for y in (2012, 2020):
        df = load_year(f'{y}-11')
        if df is None:
            continue
        d = datetime.date(y, 11, 1)
        while d.weekday() != 6:
            d += datetime.timedelta(days=1)
        r = compare(df, str(d))
        if r.empty:
            continue
        for w in WINDOWS:
            rw = r[r.window == w]
            placebo.append(dict(year=y, pseudo_marathon_sunday=str(d), window=w,
                                n_pairs=len(rw),
                                median_dur_diff_pct=round(float(rw.dur_diff_pct.median()), 1),
                                median_tripcount_pct=round(float(rw.tripcount_pct.median()), 1),
                                pct_slower=round(100 * float((rw.dur_diff_min > 0).mean()), 1)))
    pd.DataFrame(placebo).to_csv(RES / 'placebo_cancelled_years.csv', index=False)

    # ---- honest example set ----
    cand = P[(P.year >= 2023) & (P.marathon_n >= 100) & (P.comp_days >= 3) &
             (P.window == 'race_window_0700_1700')].copy()
    cand['pu_name'] = cand.pu_zone.map(zname)
    cand['do_name'] = cand.do_zone.map(zname)
    cand['beyond_comp_range'] = (cand.marathon_dur_med > cand.comp_dur_max) | (cand.marathon_dur_med < cand.comp_dur_min)
    # prefer course-exposed; pick a slowdown, a speedup, a no-change
    cexp = cand[cand.course_pair].sort_values('dur_diff_pct')
    examples = []
    if len(cexp):
        examples.append(('clear_speedup', cexp.iloc[0]))
        examples.append(('clear_slowdown', cexp.iloc[-1]))
        mid = cexp.iloc[(cexp.dur_diff_pct.abs()).argsort().iloc[0]] if len(cexp) else None
        if mid is not None:
            examples.append(('little_or_no_change', mid))
    ex_rows = []
    for label, r in examples:
        ex_rows.append(dict(selection=label, year=int(r.year), window=r.window,
                            pu_zone=int(r.pu_zone), pu_name=r.pu_name,
                            do_zone=int(r.do_zone), do_name=r.do_name,
                            pu_exposure=r.pu_exp, do_exposure=r.do_exp,
                            marathon_n=int(r.marathon_n), comp_days=int(r.comp_days),
                            comp_n_med=round(float(r.comp_n_med), 0),
                            marathon_dur_med=round(float(r.marathon_dur_med), 2),
                            comp_dur_med=round(float(r.comp_dur_med), 2),
                            comp_dur_range=[round(float(r.comp_dur_min), 2), round(float(r.comp_dur_max), 2)],
                            dur_diff_min=round(float(r.dur_diff_min), 2),
                            dur_diff_pct=round(float(r.dur_diff_pct), 1),
                            marathon_dist_med=round(float(r.marathon_dist_med), 2),
                            comp_dist_med=round(float(r.comp_dist_med), 2),
                            dist_diff_pct=round(float(r.dist_diff_pct), 1),
                            tripcount_pct=round(float(r.tripcount_pct), 1),
                            beyond_comp_day_range=bool(r.beyond_comp_range)))
    (RES / 'selected_examples.json').write_text(json.dumps(dict(
        selection_rule=('Well-supported (marathon_n>=100, comp_days>=3), 2023-2025, '
                        'race window, course-exposed pairs; one speedup, one '
                        'slowdown, one near-zero. NOT chosen by largest delay.'),
        examples=ex_rows), indent=2, default=str))

    print('=== Course-exposed vs non-exposed (pooled real marathon years) ===')
    print(expo.to_string(index=False))
    print('\n=== Placebo (cancelled years, pseudo-marathon Sunday) ===')
    print(pd.DataFrame(placebo).to_string(index=False))
    print('\n=== Selected examples ===')
    print(json.dumps(ex_rows, indent=2, default=str))


if __name__ == '__main__':
    main()
