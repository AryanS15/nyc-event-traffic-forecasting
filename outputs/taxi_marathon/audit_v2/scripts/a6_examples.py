"""Audit v2 — Section 8: verify the Lenox Hill +219% example and re-select a
balanced example set with an explicit, outcome-blind-ish rule.

Lenox Hill deep-dive (140 Lenox Hill East <-> 141 Lenox Hill West, 2025):
  direction, window, race/control n, baseline & race-day medians (min),
  distance distributions, per-control-day medians, sensitivity to MIN_TRIPS.
Explicitly note the original example was chosen AFTER inspecting outcomes
(it was the max-% course-exposed pair) — i.e. a selection effect.

Re-selection rule (stated before picking): among pairs with marathon_n>=100 and
comp_days>=3 in the LATEST available year (2025, pre-race Oct controls), rank by
|dur_diff_pct|; take the pair nearest the 90th percentile (clear slowdown), the
10th percentile (clear speedup), and the median (small change). This avoids
cherry-picking the single most extreme pair.
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parents[1].parent
RES = BASE / 'results'
OUT = Path(__file__).resolve().parents[1] / 'results'
import os
LOOKUP = Path(os.path.expanduser('~/Downloads/taxi_zone_lookup.csv'))
lk = pd.read_csv(LOOKUP).set_index('LocationID')
EXPcsv = pd.read_csv(RES / 'zone_exposure.csv'); EXPMAP = dict(zip(EXPcsv.LocationID, EXPcsv.exposure))
EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
WIN = (7, 16)


def zname(z):
    return lk.Zone.get(z, '?')


def load(tag):
    f = RES / f'sundays_{tag}.parquet'
    return pd.read_parquet(f) if f.exists() else None


def deep_dive(pu, do, year=2023):
    df = load(f'{year}-11')
    md = {2023: '2023-11-05', 2025: '2025-11-02'}[year]
    out = {}
    blocks = [('marathon', df, [md]), ('nov_control', df, None)]
    if year == 2025:
        blocks.append(('oct_control', load('2025-10'), None))
    for label, d, dates in blocks:
        sub = d[(d.pu_zone == pu) & (d.do_zone == do) &
                d.pickup_hour.between(*WIN) & d.dur_valid & d.zone_matched]
        if dates:
            sub = sub[sub.pickup_date.isin(dates)]
        elif label == 'nov_control':
            sub = sub[sub.pickup_date != md]
        per_day = sub.groupby('pickup_date').agg(
            n=('duration_min', 'size'),
            dur_med=('duration_min', 'median'),
            dur_mean=('duration_min', 'mean'),
            dist_med=('distance_mi', 'median'),
            dist_p90=('distance_mi', lambda s: s.quantile(.9))).round(2)
        out[label] = per_day.reset_index().to_dict('records')
    return out


def main():
    # --- Lenox Hill deep dive: ORIGINAL example is 141->140 in 2023 (FINDINGS
    #     text mislabeled it 2025). Report both years. ---
    dd2023 = deep_dive(141, 140, 2023)
    dd2025 = deep_dive(141, 140, 2025)
    report = dict(
        pair='Lenox Hill West (141) -> Lenox Hill East (140)',
        original_example_year=2023,
        findings_text_year_label='2025 (ERROR — actual year is 2023)',
        window='race_window 07:00-16:59', direction='West->East (crosstown)',
        both_on_course=True,
        per_day_2023=dd2023, per_day_2025=dd2025,
        control_days_are_post_race=True,
        selection_caveat=('The original FINDINGS picked this pair as the MAX-% '
                          'course-exposed slowdown among 2023-2025 — an outcome-'
                          'dependent selection. It is illustrative, not typical.'),
    )
    (OUT / 'lenox_hill_deepdive.json').write_text(json.dumps(report, indent=2, default=str))

    # sensitivity: MIN_TRIPS 20/30/50 for the pair (2023, its actual year)
    df = load('2023-11'); md = '2023-11-05'
    def pair_cells(d):
        s = d[(d.pu_zone == 141) & (d.do_zone == 140) & d.pickup_hour.between(*WIN) & d.dur_valid & d.zone_matched]
        return s.groupby('pickup_date').agg(n=('duration_min', 'size'), dur_med=('duration_min', 'median'))
    mg = pair_cells(df)
    sens = []
    for mt in (20, 30, 50):
        mar = mg[(mg.index == md) & (mg.n >= mt)]
        comp = mg[mg.index != md]
        comp = comp[comp.n >= mt]
        if len(mar) and len(comp) >= 2:
            diff = float(mar.dur_med.iloc[0] - comp.dur_med.median())
            sens.append(dict(min_trips=mt, marathon_dur=round(float(mar.dur_med.iloc[0]), 2),
                             comp_dur_med=round(float(comp.dur_med.median()), 2),
                             comp_days=int(len(comp)), diff_min=round(diff, 2),
                             diff_pct=round(100 * diff / comp.dur_med.median(), 1)))
    (OUT / 'lenox_hill_sensitivity.json').write_text(json.dumps(sens, indent=2))

    # --- balanced re-selection by percentile rule (2025, pre-race Oct controls) ---
    df25 = load('2025-11'); oct25 = load('2025-10')
    def day_cells(d):
        s = d[d.pickup_hour.between(*WIN) & d.dur_valid & d.zone_matched]
        return s.groupby(['pickup_date', 'pu_zone', 'do_zone']).agg(
            n=('duration_min', 'size'), dur_med=('duration_min', 'median'),
            dist_med=('distance_mi', 'median')).reset_index()
    mc = day_cells(df25); octc = day_cells(oct25)
    mc = mc[mc.n >= 100]
    md = '2025-11-02'
    mar = mc[mc.pickup_date == md].groupby(['pu_zone', 'do_zone']).agg(
        m_dur=('dur_med', 'first'), m_n=('n', 'first'), m_dist=('dist_med', 'first')).reset_index()
    comp = octc[octc.n >= 30].groupby(['pu_zone', 'do_zone']).agg(
        c_days=('dur_med', 'size'), c_dur=('dur_med', 'median'),
        c_dur_min=('dur_med', 'min'), c_dur_max=('dur_med', 'max'),
        c_dist=('dist_med', 'median')).reset_index()
    comp = comp[comp.c_days >= 3]
    t = mar.merge(comp, on=['pu_zone', 'do_zone'])
    # floor on baseline duration so % is meaningful (exclude sub-2-min micro-trips
    # like intra-airport where tiny absolute values make % noisy)
    t = t[t.c_dur >= 2.0]
    t['diff_pct'] = 100 * (t.m_dur - t.c_dur) / t.c_dur
    t['diff_min'] = t.m_dur - t.c_dur
    t['course'] = t.pu_zone.map(EXPMAP).isin(EXP) | t.do_zone.map(EXPMAP).isin(EXP)
    t = t.sort_values('diff_pct').reset_index(drop=True)
    picks = {}
    if len(t) >= 3:
        for lab, q in [('clear_slowdown_p90', .90), ('small_change_p50', .50), ('clear_speedup_p10', .10)]:
            idx = int(round(q * (len(t) - 1)))
            picks[lab] = t.iloc[idx]
    ex = []
    for lab, r in picks.items():
        ex.append(dict(selection=lab, pu=int(r.pu_zone), pu_name=zname(r.pu_zone),
                       do=int(r.do_zone), do_name=zname(r.do_zone), course_pair=bool(r.course),
                       marathon_n=int(r.m_n), comp_days=int(r.c_days),
                       marathon_dur_min=round(float(r.m_dur), 2), comp_dur_min=round(float(r.c_dur), 2),
                       comp_dur_range=[round(float(r.c_dur_min), 2), round(float(r.c_dur_max), 2)],
                       diff_min=round(float(r.diff_min), 2), diff_pct=round(float(r.diff_pct), 1),
                       marathon_dist_mi=round(float(r.m_dist), 2), comp_dist_mi=round(float(r.c_dist), 2)))
    (OUT / 'examples_reselected.json').write_text(json.dumps(dict(
        rule=('2025, race window, pre-race Oct controls, marathon_n>=100 & comp_days>=3, '
              'baseline comp_dur>=2 min; rank by dur_diff_pct; take p90 (slowdown), '
              'p50 (small), p10 (speedup). Percentile+floor avoids cherry-picking the '
              'single most extreme pair and trivial micro-trips.'),
        n_candidate_pairs=int(len(t)), examples=ex), indent=2, default=str))

    print('=== Lenox Hill 141->140 per-day (2023 = actual example year) ===')
    print(json.dumps(dd2023, indent=2, default=str))
    print('\n=== Lenox Hill sensitivity to MIN_TRIPS ===')
    print(json.dumps(sens, indent=2))
    print('\n=== Re-selected balanced examples (n_candidates=%d) ===' % len(t))
    print(json.dumps(ex, indent=2, default=str))


if __name__ == '__main__':
    main()
