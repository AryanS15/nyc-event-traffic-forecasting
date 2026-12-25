"""Final audit: general-test metrics on identical retained observations.

CatBoost (v1) and XGBoost reused the SAME examples, splits, and train/val
sample rows (verified: 2,063,819 test rows inner-join exactly). So both
families are already evaluated on common retained observations.

This script:
  - recomputes MAE/RMSE per horizon x stratum (all/event/ordinary/
    pre_slowdown_event) for both families from the saved prediction files,
    as a consistency check against the recorded metrics;
  - records the validation-selected depth per model/family from tuning.csv;
  - isolates the 120-min CatBoost event-vs-no_event flip.

Speeds are deviation preds (y-hat); MAE is on y (= speed - normal) which is
identical in rank to MAE on speed since normal cancels. We report MAE on y to
match train.py's metrics.csv convention.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
EF = ROOT / 'outputs/event_forecasting/results'
XG = ROOT / 'outputs/tree_models_xgb/results'
OUT = ROOT / 'outputs/final_results_audit/results'
OUT.mkdir(parents=True, exist_ok=True)

key = ['road', 'issue', 'time', 'horizon']
cb = pd.read_parquet(EF / 'predictions.parquet')
xg = pd.read_parquet(XG / 'predictions.parquet')

# Shared ground-truth columns from CatBoost file.
base = cb[key + ['y', 'speed', 'normal', 'eid', 'event_count', 'pre_slowdown']].copy()
cb_preds = {c: cb[c] for c in cb.columns if c.startswith('pred_')}
xg_m = xg[key + [c for c in xg.columns if c.startswith('pred_')]].rename(
    columns={c: c + '_xgb' for c in xg.columns if c.startswith('pred_')})
cb_m = base.copy()
for c, v in cb_preds.items():
    cb_m[c + '_cb'] = v
df = cb_m.merge(xg_m, on=key, how='inner')
assert len(df) == len(cb) == len(xg), 'test sets not identical'

pred_cols = [c for c in df.columns if c.startswith('pred_')]


def strata(g):
    return {
        'all': g,
        'event': g[g.event_count > 0],
        'ordinary': g[g.event_count == 0],
        'pre_slowdown_event': g[(g.event_count > 0) & g.pre_slowdown],
    }


rows = []
for h, gh in df.groupby('horizon'):
    for sname, part in strata(gh).items():
        if part.empty:
            continue
        for col in pred_cols:
            err = part[col] - part['y']
            rows.append(dict(horizon=int(h), stratum=sname, model=col,
                             n=len(part),
                             events=part.loc[part.eid != 'none', 'eid'].nunique(),
                             mae=float(np.abs(err).mean()),
                             rmse=float(np.sqrt((err ** 2).mean()))))
metrics = pd.DataFrame(rows)
metrics.to_csv(OUT / 'general_test_metrics.csv', index=False)

# --- validation-selected depth per family (global, horizon is a feature) ---
cb_tune = pd.read_csv(EF / 'tuning.csv')
xg_tune = pd.read_csv(XG / 'tuning.csv')
cb_sel = cb_tune.loc[cb_tune.groupby('model').validation_rmse.idxmin()]
xg_sel = xg_tune.loc[xg_tune.groupby('model').validation_rmse.idxmin()]
sel = pd.concat([cb_sel.assign(family='catboost'), xg_sel.assign(family='xgboost')])
sel.to_csv(OUT / 'validation_selection.csv', index=False)

# --- the 120-min event-vs-no_event flip, both families ---
flip = []
for h, gh in df.groupby('horizon'):
    for fam, ev_c, ne_c in [('catboost', 'pred_event_cb', 'pred_no_event_cb'),
                            ('xgboost', 'pred_event_xgb', 'pred_no_event_xgb')]:
        ev = float(np.abs(gh[ev_c] - gh['y']).mean())
        ne = float(np.abs(gh[ne_c] - gh['y']).mean())
        flip.append(dict(horizon=int(h), family=fam, event_mae=ev,
                         no_event_mae=ne, event_minus_no_event=ev - ne,
                         event_helps=ev < ne))
pd.DataFrame(flip).to_csv(OUT / 'general_event_vs_noevent.csv', index=False)

print('=== Validation-selected depth (global; horizon is a model feature) ===')
print(sel[['family', 'model', 'depth', 'validation_rmse']].to_string(index=False))
print('\n=== General-test MAE, stratum=all ===')
print(metrics[metrics.stratum == 'all'].to_string(index=False))
print('\n=== event - no_event (negative = event helps), stratum=all ===')
print(pd.DataFrame(flip).to_string(index=False))
print('\n=== event stratum only (where marathon-type features could matter) ===')
print(metrics[metrics.stratum == 'event'].to_string(index=False))
