"""Sections 3 & 4: recompute v5 metrics from saved predictions on identical rows;
verify cohort/selection/CI; build the final results table; v4->v5 change list.
No retraining. Primary setting DECLARED: rolling reference, Marathon-only eval
cohort, CatBoost (XGBoost shown for completeness).
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

HERE = Path(__file__).resolve()
V5 = HERE.parents[2]
OUT = HERE.parents[1] / 'results'
SEED = 42

pred = pd.read_parquet(V5 / 'results/pred_rolling.parquet')
mar = pred[pred.is_marathon == 1].copy()          # PRIMARY cohort
y = mar.y_dur.values


def mae(p): return float(np.mean(np.abs(p - y)))
def rmse(p): return float(np.sqrt(np.mean((p - y) ** 2)))


MODELS = {
    'reference_baseline': 'pred_ref',
    'marathon_analogue(event-aware)': 'pred_analogue',
    'CatBoost A (calendar+history, no explicit event)': 'pred_cat_A_noevent',
    'CatBoost B (A + marathon flag)': 'pred_cat_B_flag',
    'CatBoost C (B + course features)': 'pred_cat_C_flag_course',
    'XGBoost A': 'pred_xgb_A_noevent',
    'XGBoost B': 'pred_xgb_B_flag',
    'XGBoost C': 'pred_xgb_C_flag_course',
}
ref_mae = mae(mar['pred_ref'].values)

rows = []
for name, col in MODELS.items():
    m = mae(mar[col].values)
    rows.append(dict(model=name, eval_races=int(mar.year.nunique()), forecast_cells=int(len(mar)),
                     mae_min=round(m, 3), rmse_min=round(rmse(mar[col].values), 3),
                     mae_reduction_vs_reference_min=round(ref_mae - m, 3),
                     mae_reduction_vs_reference_pct=round(100 * (ref_mae - m) / ref_mae, 1)))
final = pd.DataFrame(rows)

# matched contrasts A->B, B->C, A->C (sign: negative = improvement) + year-cluster CI
rng = np.random.default_rng(SEED)
years = sorted(mar.year.unique())
by = {yr: mar[mar.year == yr] for yr in years}


def contrast(ca, cb, n_boot=2000):
    """MAE(cb) - MAE(ca): negative means cb improves over ca."""
    point = mae(mar[cb].values) - mae(mar[ca].values)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(years, size=len(years), replace=True)
        b = pd.concat([by[yr] for yr in pick]); yy = b.y_dur.values
        vals.append(np.abs(b[cb]-yy).mean() - np.abs(b[ca]-yy).mean())
    return round(point, 4), [round(float(np.percentile(vals, 2.5)), 4), round(float(np.percentile(vals, 97.5)), 4)]

contrasts = []
for fam, A, B, C in [('CatBoost', 'pred_cat_A_noevent', 'pred_cat_B_flag', 'pred_cat_C_flag_course'),
                     ('XGBoost', 'pred_xgb_A_noevent', 'pred_xgb_B_flag', 'pred_xgb_C_flag_course')]:
    for lab, a, b in [('A->B (add flag)', A, B), ('B->C (add course)', B, C), ('A->C (total)', A, C)]:
        pt, ci = contrast(a, b)
        contrasts.append(dict(family=fam, contrast=lab,
                              delta_mae_min=pt, delta_mae_sec=round(pt * 60, 2),
                              ci95_min=ci, improves=bool(ci[1] < 0),
                              sign_convention='negative = MAE reduction (improvement)'))
cont = pd.DataFrame(contrasts)

# equal-year vs pooled (CatBoost C and A)
eq = []
for col in ['pred_cat_A_noevent', 'pred_cat_C_flag_course', 'pred_ref']:
    per = mar.groupby('year').apply(lambda g: float(np.mean(np.abs(g[col]-g.y_dur))), include_groups=False)
    eq.append(dict(model=col, pooled_mae=round(mae(mar[col].values), 3),
                   equal_year_mae=round(float(per.mean()), 3),
                   per_year={int(k): round(float(v), 3) for k, v in per.items()}))

# advance-identifiable on-course cohort (min_course_rank==0), with sizes + CI
ds = pd.read_parquet(V5 / 'results/dataset_v5.parquet', columns=['key', 'min_course_rank'])
marx = mar.merge(ds, on='key')
onc = marx[marx.min_course_rank == 0]
yc = onc.y_dur.values
def mae_c(p): return float(np.mean(np.abs(p - yc)))
# year-cluster CI for C-A on the on-course cohort
yrs2 = sorted(onc.year.unique()); by2 = {yr: onc[onc.year == yr] for yr in yrs2}
vals = []
for _ in range(2000):
    pick = rng.choice(yrs2, size=len(yrs2), replace=True)
    b = pd.concat([by2[yr] for yr in pick]); yy = b.y_dur.values
    vals.append(np.abs(b.pred_cat_C_flag_course-yy).mean() - np.abs(b.pred_cat_A_noevent-yy).mean())
onc_tbl = dict(cohort='advance-identifiable on-course pairs (min_course_rank==0)',
               n_cells=int(len(onc)), n_pairs=int(onc.groupby(['pu_zone', 'do_zone']).ngroups),
               eval_races=int(onc.year.nunique()),
               mae_A_min=round(mae_c(onc.pred_cat_A_noevent.values), 3),
               mae_C_min=round(mae_c(onc.pred_cat_C_flag_course.values), 3),
               C_minus_A_min=round(mae_c(onc.pred_cat_C_flag_course.values) - mae_c(onc.pred_cat_A_noevent.values), 3),
               C_minus_A_sec=round((mae_c(onc.pred_cat_C_flag_course.values) - mae_c(onc.pred_cat_A_noevent.values)) * 60, 1),
               C_minus_A_ci95_min=[round(float(np.percentile(vals, 2.5)), 4), round(float(np.percentile(vals, 97.5)), 4)])

# selection verification
sel = json.loads((V5 / 'models/selection_rolling.json').read_text())

# v4->v5 change list + attribution
changes = dict(
    reference_construction='v4 operational = all-October median (leaky for ordinary rows); '
                           'v5 rolling = strictly-prior Sundays only. CHANGED.',
    event_feature_definition='v4 "no-event" INCLUDED is_marathon; v5 A excludes it, '
                             'B adds flag, C adds course. CHANGED.',
    added_ordinary_november='v5 added ordinary November Sundays as non-marathon rows. ADDED.',
    sample_eligibility='both require target-day n>=30; v5 has MORE rows (Nov ordinary). CHANGED.',
    hyperparameters='same grid depth{4,6}, 400 iters, MAE loss, seed 42, early stop 40. SAME.',
    attribution_note=('The v4->v5 headline change (v4 cat-noevent 1.422 vs v5 A 1.478 on '
                      'identical eval keys) CANNOT be attributed solely to the leakage fix: '
                      'the reference, the feature set (is_marathon moved out of A), AND the '
                      'training data (ordinary-Nov rows) all changed together. The saved '
                      'common-key comparison matches EVAL targets but NOT training inputs, so '
                      'it does not isolate any single cause. Reported as unresolved attribution; '
                      'no new ablation run (per instructions).'))

final.to_csv(OUT / 'final_results_table.csv', index=False)
cont.to_csv(OUT / 'matched_contrasts.csv', index=False)
(OUT / 'equal_vs_pooled.json').write_text(json.dumps(eq, indent=2, default=str))
(OUT / 'oncourse_cohort.json').write_text(json.dumps(onc_tbl, indent=2, default=str))
(OUT / 'selection_verification.json').write_text(json.dumps(
    dict(selection_metric='validation MAE (minutes)', selected=sel,
         note='lowest val MAE depth kept per config; eval never used for selection.'), indent=2))
(OUT / 'v4_v5_changes.json').write_text(json.dumps(changes, indent=2))

print('=== FINAL TABLE (rolling ref, Marathon-only eval, 5 races) ===')
print(final.to_string(index=False))
print('\n=== MATCHED CONTRASTS (negative = improvement) ===')
print(cont.to_string(index=False))
print('\n=== ON-COURSE advance-identifiable cohort ===')
print(json.dumps(onc_tbl, indent=2, default=str))
print('\n=== equal-year vs pooled ===')
for e in eq: print(e['model'], 'pooled', e['pooled_mae'], 'equal-year', e['equal_year_mae'])
