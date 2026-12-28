"""Final v6 metrics + A/B/C contrasts + v5 deltas + on-course cohort.
Same year-cluster bootstrap (5 eval races, 2000 reps, seed 42) as v5.
Primary: corrected pre-issue reference, Marathon-only eval cohort, CatBoost.
"""
import json
import numpy as np
import pandas as pd
from cfg6 import RES, V5
SEED = 42

ev = pd.read_parquet(RES / 'pred_v6.parquet')
y = ev.y_dur.values
def mae(p): return float(np.mean(np.abs(p - y)))
def rmse(p): return float(np.sqrt(np.mean((p - y) ** 2)))

MODELS = {
    'reference_baseline': 'pred_ref',
    'marathon_analogue(event-aware)': 'pred_analogue',
    'CatBoost A (calendar+history incl. race-date calendar)': 'pred_cat_A_noevent',
    'CatBoost B (A + marathon flag)': 'pred_cat_B_flag',
    'CatBoost C (B + course features)': 'pred_cat_C_flag_course',
    'XGBoost A': 'pred_xgb_A_noevent',
    'XGBoost B': 'pred_xgb_B_flag',
    'XGBoost C': 'pred_xgb_C_flag_course',
}
ref_mae = mae(ev.pred_ref.values)

# v5 numbers (from v5 pred_rolling, marathon cohort) for delta
v5 = pd.read_parquet(V5 / 'results/pred_rolling.parquet')
v5m = v5[v5.is_marathon == 1]
y5 = v5m.y_dur.values
def v5mae(col): return float(np.mean(np.abs(v5m[col].values - y5)))
V5MAP = {'pred_ref': 'pred_ref', 'pred_analogue': 'pred_analogue',
         'pred_cat_A_noevent': 'pred_cat_A_noevent', 'pred_cat_B_flag': 'pred_cat_B_flag',
         'pred_cat_C_flag_course': 'pred_cat_C_flag_course', 'pred_xgb_A_noevent': 'pred_xgb_A_noevent',
         'pred_xgb_B_flag': 'pred_xgb_B_flag', 'pred_xgb_C_flag_course': 'pred_xgb_C_flag_course'}

rows = []
for name, col in MODELS.items():
    m = mae(ev[col].values)
    rows.append(dict(model=name, eval_races=int(ev.year.nunique()), cells=int(len(ev)),
                     mae_min=round(m, 3), rmse_min=round(rmse(ev[col].values), 3),
                     mae_reduction_vs_ref_min=round(ref_mae - m, 3),
                     mae_reduction_vs_ref_pct=round(100 * (ref_mae - m) / ref_mae, 1),
                     v5_mae_min=round(v5mae(V5MAP[col]), 3),
                     v6_minus_v5_min=round(m - v5mae(V5MAP[col]), 3)))
final = pd.DataFrame(rows)
final.to_csv(RES / 'final_results_table_v6.csv', index=False)

# contrasts with year-cluster CI
rng = np.random.default_rng(SEED)
years = sorted(ev.year.unique()); by = {yr: ev[ev.year == yr] for yr in years}
def contrast(ca, cb):
    pt = mae(ev[cb].values) - mae(ev[ca].values)
    vals = []
    for _ in range(2000):
        pick = rng.choice(years, size=len(years), replace=True)
        b = pd.concat([by[yr] for yr in pick]); yy = b.y_dur.values
        vals.append(np.abs(b[cb]-yy).mean() - np.abs(b[ca]-yy).mean())
    return round(pt, 4), [round(float(np.percentile(vals, 2.5)), 4), round(float(np.percentile(vals, 97.5)), 4)]
cont = []
for fam, A, B, C in [('CatBoost', 'pred_cat_A_noevent', 'pred_cat_B_flag', 'pred_cat_C_flag_course'),
                     ('XGBoost', 'pred_xgb_A_noevent', 'pred_xgb_B_flag', 'pred_xgb_C_flag_course')]:
    for lab, a, b in [('A->B flag', A, B), ('B->C course', B, C), ('A->C total', A, C)]:
        pt, ci = contrast(a, b)
        cont.append(dict(family=fam, contrast=lab, delta_min=pt, delta_sec=round(pt*60, 2),
                         ci95_min=ci, improves=bool(ci[1] < 0), sign='negative=improvement'))
pd.DataFrame(cont).to_csv(RES / 'contrasts_v6.csv', index=False)

# per-year + equal-year (CatBoost A/C and ref)
eq = []
for col in ['pred_ref', 'pred_cat_A_noevent', 'pred_cat_C_flag_course']:
    per = ev.groupby('year').apply(lambda g: float(np.mean(np.abs(g[col]-g.y_dur))), include_groups=False)
    eq.append(dict(model=col, pooled=round(mae(ev[col].values), 3),
                   equal_year=round(float(per.mean()), 3),
                   per_year={int(k): round(float(v), 3) for k, v in per.items()}))
(RES / 'equal_vs_pooled_v6.json').write_text(json.dumps(eq, indent=2, default=str))

# on-course cohort (advance-identifiable), conditional on scoring support
onc = ev[ev.min_course_rank == 0]
yc = onc.y_dur.values
yrs2 = sorted(onc.year.unique()); by2 = {yr: onc[onc.year == yr] for yr in yrs2}
vals = []
for _ in range(2000):
    pick = rng.choice(yrs2, size=len(yrs2), replace=True)
    b = pd.concat([by2[yr] for yr in pick]); yy = b.y_dur.values
    vals.append(np.abs(b.pred_cat_C_flag_course-yy).mean() - np.abs(b.pred_cat_A_noevent-yy).mean())
mA = float(np.mean(np.abs(onc.pred_cat_A_noevent-yc))); mC = float(np.mean(np.abs(onc.pred_cat_C_flag_course-yc)))
onc_tbl = dict(cohort='advance-identifiable on-course (min_course_rank==0), scorable only',
               cells=int(len(onc)), pairs=int(onc.groupby(['pu_zone', 'do_zone']).ngroups),
               races=int(onc.year.nunique()), mae_A=round(mA, 3), mae_C=round(mC, 3),
               C_minus_A_min=round(mC-mA, 3), C_minus_A_sec=round((mC-mA)*60, 1),
               ci95_min=[round(float(np.percentile(vals, 2.5)), 4), round(float(np.percentile(vals, 97.5)), 4)])
(RES / 'oncourse_cohort_v6.json').write_text(json.dumps(onc_tbl, indent=2, default=str))

print('=== FINAL v6 TABLE (corrected pre-issue reference, Marathon-only, 5 races) ===')
print(final.to_string(index=False))
print('\n=== A/B/C contrasts (negative=improvement) ===')
print(pd.DataFrame(cont).to_string(index=False))
print('\n=== on-course cohort ===')
print(json.dumps(onc_tbl, indent=2, default=str))
