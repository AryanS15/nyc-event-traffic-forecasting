"""Section 8: Lenox Hill 2023 example with OCTOBER controls + balanced re-selection.

Lenox Hill West(141)->East(140), 2023, race window: race day from Nov extract,
controls from the 4 retained October 2023 Sundays. Reports per-control-day
spread, duration (min) and distance (mi), abs & % diff. Keeps the audit_v2
post-race result separate and flags its outcome-based selection.

Balanced re-selection rule (stated up-front, avoids tiny baselines/sparse):
  2025, race window, October pre-race controls, marathon_n>=100, ctrl_days>=3,
  baseline duration >=2 min; rank by dur_diff_pct; take p90 (increase), p50
  (small), p10 (decrease). Percentile+floor avoids cherry-picking extremes.
"""
import json
import numpy as np
import pandas as pd
from cfg import RES, AUDIT_SUNDAYS, WINDOWS, MIN_TRIPS

LOOK = pd.read_csv(__import__('cfg').LOOKUP).set_index('LocationID')
_expcsv = pd.read_csv(AUDIT_SUNDAYS / 'zone_exposure.csv')
EXPMAP = dict(zip(_expcsv.LocationID, _expcsv.exposure))
EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
RETAINED = pd.read_csv(RES / 'retained_controls_by_year.csv')
CTRL = {int(r.year): r.control_dates.split(',') for _, r in RETAINED.iterrows()}
WIN = WINDOWS['race_window_0700_1700']


def zname(z):
    return LOOK.Zone.get(z, '?')


def pair_daydetail(year, pu, do):
    nov = pd.read_parquet(AUDIT_SUNDAYS / f'sundays_{year}-11.parquet')
    oct = pd.read_parquet(RES / f'sundays_oct_{year}-10.parquet')
    oct = oct[oct.pickup_date.isin(CTRL[year])]
    md = {2023: '2023-11-05', 2025: '2025-11-02'}[year]

    def days(df, dates=None):
        s = df[(df.pu_zone == pu) & (df.do_zone == do) & df.pickup_hour.between(*WIN) & df.dur_valid & df.zone_matched]
        if dates is not None:
            s = s[s.pickup_date.isin(dates)]
        return s.groupby('pickup_date').agg(n=('duration_min', 'size'),
                                            dur_med=('duration_min', 'median'),
                                            dur_mean=('duration_min', 'mean'),
                                            dist_med=('distance_mi', 'median')).round(2).reset_index()
    return days(nov, [md]).to_dict('records'), days(oct).to_dict('records')


def main():
    mar23, oct23 = pair_daydetail(2023, 141, 140)
    mar_dur = mar23[0]['dur_med'] if mar23 else None
    oct_meds = [r['dur_med'] for r in oct23]
    base = float(np.median(oct_meds)) if oct_meds else None
    lenox = dict(
        pair='Lenox Hill West (141) -> Lenox Hill East (140)', year=2023,
        direction='West->East (crosstown)', window='race_window 07:00-16:59',
        marathon_day=mar23, october_controls=oct23,
        marathon_dur_min=mar_dur,
        october_baseline_min=round(base, 2) if base else None,
        abs_diff_min=round(mar_dur - base, 2) if (mar_dur and base) else None,
        pct_diff=round(100 * (mar_dur - base) / base, 1) if (mar_dur and base) else None,
        october_control_spread_min=[round(min(oct_meds), 2), round(max(oct_meds), 2)] if oct_meds else None,
        marathon_dist_mi=mar23[0]['dist_med'] if mar23 else None,
        october_dist_mi=round(float(np.median([r['dist_med'] for r in oct23])), 2) if oct23 else None,
        audit_v2_postrace_result=dict(
            note='SEPARATE retrospective diagnostic; outcome-selected (max-% course pair).',
            marathon_dur_min=14.88, postrace_nov_baseline_min=4.66,
            pct_diff=219.0, control_days='2023-11-12/19/26 (ALL post-race)'),
    )
    (RES / 'lenox_hill_october.json').write_text(json.dumps(lenox, indent=2, default=str))

    # balanced re-selection with October controls (2025)
    nov = pd.read_parquet(AUDIT_SUNDAYS / 'sundays_2025-11.parquet')
    oct = pd.read_parquet(RES / 'sundays_oct_2025-10.parquet')
    oct = oct[oct.pickup_date.isin(CTRL[2025])]
    md = '2025-11-02'

    def cells(df, lo, hi):
        s = df[df.pickup_hour.between(lo, hi) & df.dur_valid & df.zone_matched]
        return s.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
            n=('duration_min', 'size'), dur_med=('duration_min', 'median'),
            dist_med=('distance_mi', 'median')).reset_index()
    lo, hi = WIN
    mc = cells(nov, lo, hi); oc = cells(oct, lo, hi)
    mar = mc[(mc.pickup_date == md) & (mc.n >= 100)].groupby(['pu_zone', 'do_zone']).agg(
        m_dur=('dur_med', 'first'), m_n=('n', 'first'), m_dist=('dist_med', 'first')).reset_index()
    comp = oc[oc.n >= MIN_TRIPS].groupby(['pu_zone', 'do_zone']).agg(
        c_days=('dur_med', 'size'), c_dur=('dur_med', 'median'),
        c_min=('dur_med', 'min'), c_max=('dur_med', 'max'), c_dist=('dist_med', 'median')).reset_index()
    comp = comp[comp.c_days >= 3]
    t = mar.merge(comp, on=['pu_zone', 'do_zone'])
    t = t[t.c_dur >= 2.0]
    t['diff_min'] = t.m_dur - t.c_dur
    t['diff_pct'] = 100 * t.diff_min / t.c_dur
    t['course'] = t.pu_zone.map(EXPMAP).isin(EXP) | t.do_zone.map(EXPMAP).isin(EXP)
    t = t.sort_values('diff_pct').reset_index(drop=True)
    ex = []
    for lab, q in [('increase_p90', .90), ('small_change_p50', .50), ('decrease_p10', .10)]:
        r = t.iloc[int(round(q * (len(t) - 1)))]
        ex.append(dict(selection=lab, pu=int(r.pu_zone), pu_name=zname(r.pu_zone),
                       do=int(r.do_zone), do_name=zname(r.do_zone), course_pair=bool(r.course),
                       marathon_n=int(r.m_n), control_days=int(r.c_days),
                       marathon_dur_min=round(float(r.m_dur), 2), control_dur_min=round(float(r.c_dur), 2),
                       control_dur_range=[round(float(r.c_min), 2), round(float(r.c_max), 2)],
                       diff_min=round(float(r.diff_min), 2), diff_pct=round(float(r.diff_pct), 1),
                       marathon_dist_mi=round(float(r.m_dist), 2), control_dist_mi=round(float(r.c_dist), 2)))
    (RES / 'examples_october_reselected.json').write_text(json.dumps(dict(
        rule=('2025, race window, OCTOBER pre-race controls, marathon_n>=100 & '
              'ctrl_days>=3, baseline>=2 min; rank by dur_diff_pct; p90/p50/p10.'),
        n_candidates=int(len(t)), examples=ex), indent=2, default=str))

    print('=== Lenox Hill 2023 with OCTOBER controls ===')
    print(json.dumps(lenox, indent=2, default=str))
    print('\n=== balanced re-selected examples (October controls) ===')
    print(json.dumps(ex, indent=2, default=str))


if __name__ == '__main__':
    main()
