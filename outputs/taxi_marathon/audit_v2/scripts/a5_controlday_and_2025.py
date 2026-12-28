"""Audit v2 — Sections 5 & 7: control-day design + true day-resampling bootstrap.

Builds day-level comparison cells (one median per comparison DAY per pair) so we
can (a) report 2025 three ways and (b) run a bootstrap that resamples CONTROL
DAYS within years (the dependence that matters: shared control days reused
across pairs).

Control-day inventory: lists every comparison date per year, earlier/later than
the race, and flags Thanksgiving-period Sundays (the 4th Thursday of November;
the Sunday just before/after is holiday-affected).
"""
import json
import datetime
import numpy as np
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parents[1].parent
RES = BASE / 'results'
OUT = Path(__file__).resolve().parents[1] / 'results'
MARATHON = {2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
            2013: '2013-11-03', 2014: '2014-11-02', 2015: '2015-11-01',
            2016: '2016-11-06', 2017: '2017-11-05', 2018: '2018-11-04',
            2019: '2019-11-03', 2021: '2021-11-07', 2022: '2022-11-06',
            2023: '2023-11-05', 2024: '2024-11-03', 2025: '2025-11-02'}
WIN = (7, 16)
MIN_TRIPS = 30
EXPcsv = pd.read_csv(RES / 'zone_exposure.csv')
EXPMAP = dict(zip(EXPcsv.LocationID, EXPcsv.exposure))
EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}


def thanksgiving(y):
    d = datetime.date(y, 11, 1)
    thurs = [dt for dt in (d + datetime.timedelta(i) for i in range(30))
             if dt.month == 11 and dt.weekday() == 3]
    return thurs[3]  # 4th Thursday


def load(tag):
    f = RES / f'sundays_{tag}.parquet'
    return pd.read_parquet(f) if f.exists() else None


def day_cells(df):
    m = df['zone_matched'] & df['pickup_hour'].between(*WIN) & df['dur_valid']
    d = df[m]
    g = d.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
        n=('duration_min', 'size'), dur_med=('duration_min', 'median')).reset_index()
    return g[g['n'] >= MIN_TRIPS]


def pair_diffs(mar_cells, comp_day_cells):
    """Return per-pair (marathon_dur, comp baseline=median of comp day medians)."""
    mar = mar_cells.groupby(['pu_zone', 'do_zone']).dur_med.first().rename('m')
    cd = comp_day_cells.groupby(['pu_zone', 'do_zone'])
    base = cd.dur_med.median().rename('c')
    days = cd.size().rename('days')
    t = pd.concat([mar, base, days], axis=1, join='inner')
    t = t[t.days >= 2].reset_index()
    t['diff_pct'] = 100 * (t.m - t.c) / t.c
    t['course'] = t.pu_zone.map(EXPMAP).isin(EXP) | t.do_zone.map(EXPMAP).isin(EXP)
    return t


def main():
    # ---- control-day inventory ----
    inv = []
    for y, md in MARATHON.items():
        df = load(f'{y}-11')
        if df is None:
            continue
        tg = thanksgiving(y)
        dates = sorted(df.pickup_date.unique())
        for dt in dates:
            if dt == md:
                continue
            dd = datetime.date.fromisoformat(dt)
            days_to_tg = (tg - dd).days
            inv.append(dict(year=y, control_date=dt,
                            position=('later' if dt > md else 'earlier'),
                            days_from_marathon=(dd - datetime.date.fromisoformat(md)).days,
                            thanksgiving=str(tg),
                            near_thanksgiving=bool(abs(days_to_tg) <= 3)))
        if y == 2025:
            o = load('2025-10')
            for dt in sorted(o.pickup_date.unique()):
                inv.append(dict(year=y, control_date=dt, position='earlier_october',
                                days_from_marathon=(datetime.date.fromisoformat(dt) - datetime.date.fromisoformat(md)).days,
                                thanksgiving=str(tg), near_thanksgiving=False))
    invdf = pd.DataFrame(inv)
    invdf.to_csv(OUT / 'control_day_inventory.csv', index=False)

    # ---- 2025 three-way ----
    df25 = load('2025-11'); oct25 = load('2025-10'); md25 = MARATHON[2025]
    mc = day_cells(df25); mar25 = mc[mc.pickup_date == md25]
    nov_comp = mc[mc.pickup_date != md25]
    nov_later = nov_comp[nov_comp.pickup_date > md25]
    octc = day_cells(oct25)
    sets25 = {'oct_prerace': octc, 'nov_later': nov_later,
              'combined': pd.concat([octc, nov_comp], ignore_index=True)}
    r25 = []
    for lab, cc in sets25.items():
        t = pair_diffs(mar25, cc)
        for grp, s in [('all', t), ('exposed', t[t.course]), ('non_exposed', t[~t.course])]:
            r25.append(dict(comp_set=lab, group=grp, n_pairs=len(s),
                            median_diff_pct=round(float(s.diff_pct.median()), 2) if len(s) else None,
                            pct_slower=round(100 * float((s.diff_pct > 0).mean()), 1) if len(s) else None))
    pd.DataFrame(r25).to_csv(OUT / 'comparison_2025_threeway.csv', index=False)

    # ---- true control-day bootstrap (resample control DAYS within year) ----
    # Build per-year marathon cells + comp day-cells once.
    yr_data = {}
    for y, md in MARATHON.items():
        df = load(f'{y}-11')
        if df is None:
            continue
        mc = day_cells(df)
        mar = mc[mc.pickup_date == md]
        comp = mc[mc.pickup_date != md]
        if y == 2025:
            comp = day_cells(load('2025-10'))  # leakage-safe pre-race controls
        yr_data[y] = (mar, comp)

    rng = np.random.default_rng(42)
    years = sorted(yr_data)
    boot = []
    for _ in range(1500):
        yy = rng.choice(years, size=len(years), replace=True)
        meds = []
        for y in yy:
            mar, comp = yr_data[y]
            cdays = comp.pickup_date.unique()
            if len(cdays) < 2:
                continue
            draw = rng.choice(cdays, size=len(cdays), replace=True)
            comp_bs = pd.concat([comp[comp.pickup_date == dd] for dd in draw], ignore_index=True)
            t = pair_diffs(mar, comp_bs)
            te = t[t.course]
            if len(te):
                meds.append(np.median(te.diff_pct))
        if meds:
            boot.append(np.mean(meds))  # equal-year mean of medians
    lo, hi = np.percentile(boot, [2.5, 97.5])
    cb = dict(statistic='course-exposed race-window median duration diff %, equal-year',
              design='resample YEARS, then resample CONTROL DAYS within each year; '
                     'rebuild each pair baseline from the resampled control days',
              n_years=len(years), point_equal_year=round(float(np.mean(boot)), 2),
              ci95=[round(float(lo), 2), round(float(hi), 2)],
              captures='between-year variation AND control-day choice (shared days reused across pairs)',
              cannot_capture='single marathon day/yr (no race-day replication); weather/holiday confounders; zone-sharing dependence not fully modelled')
    (OUT / 'controlday_bootstrap.json').write_text(json.dumps(cb, indent=2))

    print('=== control-day inventory (head) ===')
    print(invdf.head(25).to_string(index=False))
    print('\nThanksgiving-adjacent control Sundays:',
          int(invdf.near_thanksgiving.sum()), 'of', len(invdf))
    print('\n=== 2025 three-way ===')
    print(pd.DataFrame(r25).to_string(index=False))
    print('\n=== control-day bootstrap ===')
    print(json.dumps(cb, indent=2))


if __name__ == '__main__':
    main()
