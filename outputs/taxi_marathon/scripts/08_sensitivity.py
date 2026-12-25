"""Sensitivity to the minimum-support threshold + day-clustered uncertainty.

Re-runs the course-exposed-vs-non-exposed contrast at MIN_TRIPS in {20,30,50}
to show the qualitative finding is not an artifact of one threshold. Reports,
per threshold, the % of pairs slower on marathon day for exposed vs non-exposed.

Day-clustered uncertainty: for the pooled course-exposed set we bootstrap over
(year, marathon-day) CLUSTERS, not trips, to respect that one marathon day is a
single shared condition. We resample marathon days with replacement and report
the 95% interval of the median duration-difference percentage.
"""
import numpy as np
import pandas as pd
from config import MARATHON_DATE, RES

WIN = (7, 17)


def load_year(tag):
    f = RES / f'sundays_{tag}.parquet'
    return pd.read_parquet(f) if f.exists() else None


def day_pair(df):
    m = df['zone_matched'] & df['pickup_hour'].between(WIN[0], WIN[1] - 1)
    d = df[m]
    dur = d[d['dur_valid']]
    g = dur.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        dur_med=('duration_min', 'median'), n=('duration_min', 'size')).reset_index()
    return g


def contrast(min_trips, exp_set, exp_map):
    comp25 = load_year('2025-10')
    rows = []
    for y, md in MARATHON_DATE.items():
        if md == 'CANCELLED':
            continue
        df = load_year(f'{y}-11')
        if df is None:
            continue
        g = day_pair(df)
        if y == 2025 and comp25 is not None:
            g = pd.concat([g, day_pair(comp25)], ignore_index=True)
        g = g[g['n'] >= min_trips]
        g['is_m'] = g['pickup_date'] == md
        mar = g[g.is_m].groupby(['pu_zone', 'do_zone']).dur_med.first().rename('m_dur')
        comp = g[~g.is_m].groupby(['pu_zone', 'do_zone']).agg(c_dur=('dur_med', 'median'), days=('dur_med', 'size'))
        comp = comp[comp.days >= 2]
        m = pd.concat([mar, comp], axis=1, join='inner').reset_index()
        if m.empty:
            continue
        m['year'] = y
        m['diff_pct'] = 100 * (m.m_dur - m.c_dur) / m.c_dur
        m['slower'] = m.m_dur > m.c_dur
        m['course'] = m.pu_zone.map(exp_map).isin(exp_set) | m.do_zone.map(exp_map).isin(exp_set)
        rows.append(m)
    P = pd.concat(rows, ignore_index=True)
    out = []
    for cp in (False, True):
        s = P[P.course == cp]
        out.append(dict(min_trips=min_trips, course_pair=cp, n_pairs=len(s),
                        pct_slower=round(100 * s.slower.mean(), 1),
                        median_diff_pct=round(float(s.diff_pct.median()), 2)))
    return pd.DataFrame(out), P


def main():
    zexp = pd.read_csv(RES / 'zone_exposure.csv')
    exp_map = dict(zip(zexp.LocationID, zexp.exposure))
    EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
    tables = []
    Pmain = None
    for mt in (20, 30, 50):
        t, P = contrast(mt, EXP, exp_map)
        tables.append(t)
        if mt == 30:
            Pmain = P
    sens = pd.concat(tables, ignore_index=True)
    sens.to_csv(RES / 'sensitivity_min_support.csv', index=False)

    # day-clustered bootstrap on course-exposed median diff_pct
    rng = np.random.default_rng(42)
    ce = Pmain[Pmain.course]
    years = ce.year.unique()
    boot = []
    for _ in range(2000):
        pick = rng.choice(years, size=len(years), replace=True)
        samp = pd.concat([ce[ce.year == y] for y in pick])
        boot.append(samp.diff_pct.median())
    lo, hi = np.percentile(boot, [2.5, 97.5])
    clres = dict(statistic='median duration diff_pct, course-exposed pairs, race window',
                 cluster_unit='marathon year/day', n_clusters=int(len(years)),
                 point=round(float(ce.diff_pct.median()), 2),
                 ci95=[round(float(lo), 2), round(float(hi), 2)],
                 note='Bootstrap over marathon DAYS (clusters), not trips.')
    import json
    (RES / 'day_clustered_uncertainty.json').write_text(json.dumps(clres, indent=2))

    print('=== Sensitivity to MIN_TRIPS (race window) ===')
    print(sens.to_string(index=False))
    print('\n=== Day-clustered uncertainty (course-exposed) ===')
    print(json.dumps(clres, indent=2))


if __name__ == '__main__':
    main()
