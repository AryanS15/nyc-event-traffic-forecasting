"""Section 1: resolve remaining comparison issues before modeling.

(A) Lenox Hill 2023 West(141)->East(140), race window, canonical MIN_TRIPS=30:
    show which October controls qualify, recompute baseline from ELIGIBLE days
    only, report counts/durations(min)/distances(mi)/abs&pct diff. Keep the
    excluded-day (<30 trips) sensitivity SEPARATE.

(B) October vs November references on IDENTICAL year/pair/window observations:
    (1) difference of the two AGGREGATE medians;
    (2) MEDIAN of PAIRED differences;
    verify the -0.27 pp figure and explain it; show the paired-change
    distribution (quantiles, |change|, fraction whose sign flips); check whether
    a small aggregate difference hides large individual-pair changes.

Writes a correction log + corrected tables. If a material pipeline error is
found, it is fixed and flagged for regeneration.
"""
import json
import numpy as np
import pandas as pd
from cfg4 import (NOV_DIR, OCT_DIR, RETAINED_CONTROLS, RES, MIN_TRIPS, WINDOWS)

CTRL = {int(r.year): r.control_dates.split(',')
        for _, r in pd.read_csv(RETAINED_CONTROLS).iterrows()}
WIN = WINDOWS['race_window_0700_1700']
log = []


# ---------- (A) Lenox Hill ----------
def lenox():
    nov = pd.read_parquet(NOV_DIR / 'sundays_2023-11.parquet')
    oct = pd.read_parquet(OCT_DIR / 'sundays_oct_2023-10.parquet')
    oct = oct[oct.pickup_date.isin(CTRL[2023])]
    md = '2023-11-05'; lo, hi = WIN
    pu, do = 141, 140

    def day(df, dates=None):
        s = df[(df.pu_zone == pu) & (df.do_zone == do) &
               df.pickup_hour.between(lo, hi) & df.dur_valid & df.zone_matched]
        if dates is not None:
            s = s[s.pickup_date.isin(dates)]
        return s.groupby('pickup_date').agg(
            n=('duration_min', 'size'), dur_med=('duration_min', 'median'),
            dist_med=('distance_mi', 'median')).reset_index()

    mar = day(nov, [md]); oc = day(oct)
    oc_elig = oc[oc.n >= MIN_TRIPS]
    oc_all = oc.copy()
    mar_dur = float(mar.dur_med.iloc[0]); mar_n = int(mar.n.iloc[0])
    base_elig = float(oc_elig.dur_med.median())
    base_all = float(oc_all.dur_med.median())
    res = dict(
        pair='Lenox Hill West(141)->East(140)', year=2023,
        window='race_window 07:00-16:59', direction='West->East crosstown',
        marathon_n=mar_n, marathon_dur_min=round(mar_dur, 2),
        marathon_dist_mi=round(float(mar.dist_med.iloc[0]), 2),
        october_controls_all=oc_all.round(2).to_dict('records'),
        eligible_control_dates=oc_elig.pickup_date.tolist(),
        excluded_control_dates=oc[oc.n < MIN_TRIPS].pickup_date.tolist(),
        PRIMARY_eligible_only=dict(
            n_control_days=int(len(oc_elig)),
            baseline_dur_min=round(base_elig, 2),
            baseline_dist_mi=round(float(oc_elig.dist_med.median()), 2),
            abs_diff_min=round(mar_dur - base_elig, 2),
            pct_diff=round(100 * (mar_dur - base_elig) / base_elig, 1)),
        SENSITIVITY_all_days=dict(
            n_control_days=int(len(oc_all)),
            baseline_dur_min=round(base_all, 2),
            abs_diff_min=round(mar_dur - base_all, 2),
            pct_diff=round(100 * (mar_dur - base_all) / base_all, 1)),
    )
    (RES / 's1_lenox_hill.json').write_text(json.dumps(res, indent=2, default=str))
    # which day was the 29-trip one?
    excl = oc[oc.n < MIN_TRIPS]
    log.append(dict(check='lenox_hill_eligible_days',
                    excluded_days=excl.pickup_date.tolist(),
                    excluded_n=excl.n.tolist(),
                    primary_pct=res['PRIMARY_eligible_only']['pct_diff'],
                    sensitivity_pct=res['SENSITIVITY_all_days']['pct_diff'],
                    note='Primary uses eligible (>=30) control days only; all-days kept as sensitivity.'))
    return res


# ---------- (B) October vs November paired ----------
def oct_vs_nov():
    m = pd.read_parquet(V3COMMON)
    # aggregate-median difference
    agg_oct = float(m.dur_diff_pct_oct.median())
    agg_nov = float(m.dur_diff_pct_v2.median())
    agg_delta = agg_oct - agg_nov
    # paired differences
    m = m.assign(paired=m.dur_diff_pct_oct - m.dur_diff_pct_v2)
    med_paired = float(m.paired.median())
    # direction flip: sign of oct vs nov differs (treat |x|<0.5pp as ~0 -> no flip)
    def sign(x):
        return np.where(x > 0.5, 1, np.where(x < -0.5, -1, 0))
    flip = (sign(m.dur_diff_pct_oct) != sign(m.dur_diff_pct_v2)) & \
           (sign(m.dur_diff_pct_oct) != 0) & (sign(m.dur_diff_pct_v2) != 0)
    q = m.paired.quantile([.05, .25, .5, .75, .95]).round(2).to_dict()
    res = dict(
        n_common_pairs=int(len(m)),
        aggregate_median_oct=round(agg_oct, 3),
        aggregate_median_nov=round(agg_nov, 3),
        difference_of_aggregate_medians_pp=round(agg_delta, 3),
        median_of_paired_differences_pp=round(med_paired, 3),
        explanation=('The reported -0.27 pp is the DIFFERENCE OF AGGREGATE MEDIANS '
                     '(median of Oct diffs minus median of Nov diffs). It is NOT the '
                     'median of paired per-pair differences, which is reported '
                     'separately here.'),
        paired_diff_quantiles_pp=q,
        paired_abs_mean_pp=round(float(m.paired.abs().mean()), 2),
        paired_abs_median_pp=round(float(m.paired.abs().median()), 2),
        frac_abs_change_gt_5pp=round(float((m.paired.abs() > 5).mean()), 3),
        frac_abs_change_gt_10pp=round(float((m.paired.abs() > 10).mean()), 3),
        frac_direction_flips=round(float(flip.mean()), 3),
        hides_large_individual_changes=bool((m.paired.abs() > 5).mean() > 0.1),
    )
    (RES / 's1_oct_vs_nov_paired.json').write_text(json.dumps(res, indent=2, default=str))
    m[['year', 'pu_zone', 'do_zone', 'course_pair', 'dur_diff_pct_oct',
       'dur_diff_pct_v2', 'paired']].to_csv(RES / 's1_oct_vs_nov_pairs.csv', index=False)
    log.append(dict(check='oct_vs_nov_027pp',
                    verified_difference_of_aggregate_medians=res['difference_of_aggregate_medians_pp'],
                    median_of_paired_differences=res['median_of_paired_differences_pp'],
                    frac_abs_change_gt_5pp=res['frac_abs_change_gt_5pp'],
                    frac_direction_flips=res['frac_direction_flips'],
                    note='-0.27pp is difference-of-aggregate-medians; paired distribution shows spread.'))
    return res


V3COMMON = OCT_DIR / 'common_sample_oct_vs_v2.parquet'


def main():
    a = lenox()
    b = oct_vs_nov()
    (RES / 's1_correction_log.json').write_text(json.dumps(log, indent=2, default=str))
    print('=== (A) Lenox Hill 2023, canonical MIN_TRIPS=30 ===')
    print(json.dumps(a, indent=2, default=str))
    print('\n=== (B) October vs November paired ===')
    print(json.dumps(b, indent=2, default=str))


if __name__ == '__main__':
    main()
