"""Sections 4 & 7: exposure contrast, equal-year vs pooled, common-sample
comparison with audit_v2, threshold sensitivity, hierarchical uncertainty.

Loads october_pairs.parquet (pre-race controls). Rebuilds audit_v2's canonical
pairs for the SAME default set (Nov controls <=2024, Oct for 2025) to compare:
  - how eligible-pair sets differ (October vs November controls),
  - results on the COMMON pairs present in both versions (so baseline change is
    isolated from sample change).
Hierarchical bootstrap: resample YEARS, then CONTROL DAYS within year (rebuild
each pair baseline); equal-year median of course-exposed duration diff %.
"""
import json
import numpy as np
import pandas as pd
from cfg import RES, AUDIT_SUNDAYS, AUDIT_V2_RES, MARATHON_DATE, HELD_YEARS, MIN_TRIPS, WINDOWS

EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
_expcsv = pd.read_csv(AUDIT_SUNDAYS / 'zone_exposure.csv')
EXPMAP = dict(zip(_expcsv.LocationID, _expcsv.exposure))
RETAINED = pd.read_csv(RES / 'retained_controls_by_year.csv')
CTRL = {int(r.year): r.control_dates.split(',') for _, r in RETAINED.iterrows()}
WIN = 'race_window_0700_1700'


def per_year(df, flag='longer'):
    out = []
    for y, g in df.groupby('year'):
        for grp, s in [('all', g), ('exposed', g[g.course_pair]), ('non_exposed', g[~g.course_pair])]:
            if s.empty:
                continue
            out.append(dict(year=int(y), group=grp, n_pairs=len(s),
                            median_dur_diff_pct=round(float(s.dur_diff_pct.median()), 2),
                            median_dur_diff_min=round(float(s.dur_diff_min.median()), 3),
                            median_dist_diff_pct=round(float(s.dist_diff_pct.median()), 2),
                            median_tripcount_pct=round(float(s.tripcount_pct.median()), 1),
                            pct_longer=round(100 * float(s[flag].mean()), 1)))
    return pd.DataFrame(out)


def summaries(df, label):
    dw = df[df.window == WIN]
    py = per_year(dw)
    rows = []
    for grp in ['all', 'exposed', 'non_exposed']:
        g = py[py.group == grp]
        sub = dw if grp == 'all' else (dw[dw.course_pair] if grp == 'exposed' else dw[~dw.course_pair])
        rows.append(dict(version=label, group=grp, n_pairs=len(sub),
                         equal_year_dur_pct=round(float(g.median_dur_diff_pct.mean()), 2),
                         equal_year_pct_longer=round(float(g.pct_longer.mean()), 1),
                         pooled_dur_pct=round(float(sub.dur_diff_pct.median()), 2),
                         pooled_pct_longer=round(100 * float(sub.longer.mean()), 1)))
    return py, pd.DataFrame(rows)


# ---- audit_v2 canonical rebuild (default set) for common-sample compare ----
def nov_cells(y, lo, hi):
    f = AUDIT_SUNDAYS / f'sundays_{y}-11.parquet'
    df = pd.read_parquet(f)
    m = df.zone_matched & df.pickup_hour.between(lo, hi) & df.dur_valid
    g = df[m].groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n=('duration_min', 'size'), dur_med=('duration_min', 'median')).reset_index()
    dist = df[df.zone_matched & df.pickup_hour.between(lo, hi) & (~df.dist_implausible)]
    gd = dist.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        dist_med=('distance_mi', 'median')).reset_index()
    return g.merge(gd, on=['pickup_date', 'pu_zone', 'do_zone'], how='left')


def audit_v2_pairs():
    """November-control version (post-race for <=2024; Oct for 2025) = audit_v2 default."""
    rows = []
    lo, hi = WINDOWS[WIN]
    for y in HELD_YEARS:
        md = MARATHON_DATE[y]
        nc = nov_cells(y, lo, hi)
        mar = nc[nc.pickup_date == md]
        mar = mar[mar.n >= MIN_TRIPS].groupby(['pu_zone', 'do_zone']).agg(
            mar_dur=('dur_med', 'first'), mar_dist=('dist_med', 'first'), mar_n=('n', 'first')).reset_index()
        if y == 2025:
            oc = pd.read_parquet(RES / 'sundays_oct_2025-10.parquet')
            oc = oc[oc.pickup_date.isin(CTRL[2025])]
            m2 = oc.zone_matched & oc.pickup_hour.between(lo, hi) & oc.dur_valid
            comp_src = oc[m2].groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
                n=('duration_min', 'size'), dur_med=('duration_min', 'median')).reset_index()
        else:
            comp_src = nc[nc.pickup_date != md].rename(columns={'n': 'n'})
        comp_src = comp_src[comp_src.n >= MIN_TRIPS]
        comp = comp_src.groupby(['pu_zone', 'do_zone']).agg(
            ctrl_days=('dur_med', 'size'), ctrl_dur=('dur_med', 'median')).reset_index()
        comp = comp[comp.ctrl_days >= 2]
        m = mar.merge(comp, on=['pu_zone', 'do_zone'])
        if m.empty:
            continue
        m['year'] = y
        m['dur_diff_pct_v2'] = 100 * (m.mar_dur - m.ctrl_dur) / m.ctrl_dur
        rows.append(m[['year', 'pu_zone', 'do_zone', 'dur_diff_pct_v2']])
    return pd.concat(rows, ignore_index=True)


def main():
    octp = pd.read_parquet(RES / 'october_pairs.parquet')
    py_oct, summ_oct = summaries(octp, 'october_prerace')
    py_oct.to_csv(RES / 'october_per_year_bygroup.csv', index=False)
    summ_oct.to_csv(RES / 'october_summary.csv', index=False)

    # exposure contrast
    dw = octp[octp.window == WIN]
    expo = dw.groupby('course_pair').agg(
        n_pairs=('dur_diff_min', 'size'),
        median_dur_pct=('dur_diff_pct', 'median'),
        median_dist_pct=('dist_diff_pct', 'median'),
        pct_longer=('longer', lambda s: round(100 * s.mean(), 1))).round(2).reset_index()
    expo.to_csv(RES / 'october_exposure_contrast.csv', index=False)

    # common-sample comparison with audit_v2 (November-control) default
    v2 = audit_v2_pairs()
    octw = dw[['year', 'pu_zone', 'do_zone', 'dur_diff_pct', 'course_pair']].rename(
        columns={'dur_diff_pct': 'dur_diff_pct_oct'})
    merged = octw.merge(v2, on=['year', 'pu_zone', 'do_zone'], how='inner')
    merged.to_parquet(RES / 'common_sample_oct_vs_v2.parquet', index=False)
    common = dict(
        n_common_pairs=int(len(merged)),
        n_october_pairs=int(len(octw)),
        n_v2_pairs=int(len(v2)),
        jaccard=round(len(merged) / (len(octw) + len(v2) - len(merged)), 3),
        common_median_oct=round(float(merged.dur_diff_pct_oct.median()), 2),
        common_median_v2=round(float(merged.dur_diff_pct_v2.median()), 2),
        common_median_delta_oct_minus_v2=round(float((merged.dur_diff_pct_oct - merged.dur_diff_pct_v2).median()), 2),
        exposed_common_median_oct=round(float(merged[merged.course_pair].dur_diff_pct_oct.median()), 2),
        exposed_common_median_v2=round(float(merged[merged.course_pair].dur_diff_pct_v2.median()), 2),
        interpretation=('On the COMMON pairs, october_minus_v2 isolates the BASELINE '
                        'effect (Oct pre-race vs Nov post-race). Differences in the '
                        'full-sample medians also reflect which pairs are eligible.'),
    )
    (RES / 'common_sample_summary.json').write_text(json.dumps(common, indent=2))

    # threshold sensitivity (recompute pct_longer at marathon_n>= 20/30/50 proxy:
    # we only kept >=30 cells; emulate >=50 by filtering mar_n, >=20 not available
    # upward, so report >=30 and >=50 and note >=20 needs re-harmonisation)
    sens = []
    for mt in (30, 50, 100):
        s = dw[dw.mar_n >= mt]
        for grp, ss in [('exposed', s[s.course_pair]), ('non_exposed', s[~s.course_pair])]:
            sens.append(dict(min_marathon_trips=mt, group=grp, n_pairs=len(ss),
                             pct_longer=round(100 * float(ss.longer.mean()), 1),
                             median_dur_pct=round(float(ss.dur_diff_pct.median()), 2)))
    pd.DataFrame(sens).to_csv(RES / 'october_sensitivity.csv', index=False)

    # hierarchical bootstrap (years -> control days within year)
    oct_src = {}
    for y in HELD_YEARS:
        oc = pd.read_parquet(RES / f'sundays_oct_{y}-10.parquet')
        oc = oc[oc.pickup_date.isin(CTRL[y])]
        lo, hi = WINDOWS[WIN]
        m = oc.zone_matched & oc.pickup_hour.between(lo, hi) & oc.dur_valid
        c = oc[m].groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
            n=('duration_min', 'size'), dur_med=('duration_min', 'median')).reset_index()
        c = c[c.n >= MIN_TRIPS]
        marrows = octp[(octp.year == y) & (octp.window == WIN)][['pu_zone', 'do_zone', 'mar_dur', 'course_pair']]
        oct_src[y] = (marrows, c)
    rng = np.random.default_rng(42)
    boot = []
    for _ in range(1500):
        yy = rng.choice(HELD_YEARS, size=len(HELD_YEARS), replace=True)
        meds = []
        for y in yy:
            mar, c = oct_src[y]
            days = c.pickup_date.unique()
            if len(days) < 2:
                continue
            draw = rng.choice(days, size=len(days), replace=True)
            cb = pd.concat([c[c.pickup_date == dd] for dd in draw], ignore_index=True)
            base = cb.groupby(['pu_zone', 'do_zone']).dur_med.median().rename('c')
            t = mar.merge(base, on=['pu_zone', 'do_zone'])
            te = t[t.course_pair]
            if len(te):
                meds.append(float((100 * (te.mar_dur - te.c) / te.c).median()))
        if meds:
            boot.append(np.mean(meds))
    lo_ci, hi_ci = np.percentile(boot, [2.5, 97.5])
    hb = dict(statistic='course-exposed race-window duration diff %, equal-year, PRE-RACE Oct controls',
              design='resample YEARS then CONTROL DAYS within year; rebuild baselines',
              n_years=len(HELD_YEARS), point_equal_year=round(float(np.mean(boot)), 2),
              ci95=[round(float(lo_ci), 2), round(float(hi_ci), 2)],
              captures='between-year + control-day sampling',
              cannot_capture='one marathon day/yr; weather/other confounders; zone-sharing dependence')
    (RES / 'october_hierarchical_uncertainty.json').write_text(json.dumps(hb, indent=2))

    print('=== october summary (race window) ===')
    print(summ_oct.to_string(index=False))
    print('\n=== exposure contrast ===')
    print(expo.to_string(index=False))
    print('\n=== common-sample vs audit_v2 ===')
    print(json.dumps(common, indent=2))
    print('\n=== sensitivity ===')
    print(pd.DataFrame(sens).to_string(index=False))
    print('\n=== hierarchical uncertainty ===')
    print(json.dumps(hb, indent=2))


if __name__ == '__main__':
    main()
