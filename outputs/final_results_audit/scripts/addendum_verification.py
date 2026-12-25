"""Final-audit ADDENDUM verification (session 13).

Resolves the five documentation/verification issues without training,
retuning, or selecting new models. Reads only saved artifacts. Writes to
outputs/final_results_audit/results/addendum_*. Does NOT modify originals.

Issue 1  model-selection criteria (hyperparameter vs cross-variant/family),
         criterion actually used, reproduced on identical validation rows,
         SVR included.
Issue 3  timestamp arithmetic across full examples + retained marathon set.
Issue 4  numerical consistency of the reported deltas, and a GROUP-clustered
         bootstrap that respects overlapping/shared event windows, plus the
         distinction between the overall delta and the event-stratum delta.

(Issue 2 units and issue 5 interpretation are handled in the written
addendum; the quantization check is reproduced here for the record.)
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
EF = ROOT / 'outputs/event_forecasting/results'
EF2 = ROOT / 'outputs/event_forecasting_v2_corrected/results'
XG = ROOT / 'outputs/tree_models_xgb/results'
SVR = ROOT / 'outputs/linear_svr_experiment/results'
MAR = ROOT / 'outputs/tree_models_xgb/marathon'
AUD = ROOT / 'outputs/final_results_audit/results'
OUT = AUD
checks = []


def check(name, passed, detail=''):
    checks.append(dict(check=name, result='PASS' if passed else 'FAIL', detail=detail))
    print(f"[{'PASS' if passed else 'FAIL'}] {name} :: {detail}")


# ---------------------------------------------------------------------------
# ISSUE 1: selection criteria, reproduced on identical validation rows
# ---------------------------------------------------------------------------
# Criterion actually used, read from each saved tuning log's recorded columns
# and confirmed against source code comments in the written addendum:
#   CatBoost v1/v2 : validation_rmse (train.py: if rmse<score)
#   XGBoost        : validation_rmse (xgb_matched.py: if rmse<best_rmse)
#   SVR            : validation_mae  (run.py: if converged and mae<score)
#
# NONE select per horizon: horizon is a model feature; one model per variant.
# We reproduce the within-variant hyperparameter ranking from saved logs and,
# independently, recompute validation MAE *and* RMSE on the identical saved
# validation rows for every saved model, so both criteria can be compared.

d = pd.read_parquet(EF / 'examples.parquet')
va_rows = pd.read_csv(EF / 'model_validation_rows.csv').row.to_numpy()
val = d.loc[va_rows].copy()
check('validation rows all in validation split', bool((val.split == 'validation').all()),
      f'n={len(val)}')

common = ['road', 'normal', 'dow', 'slot', 'horizon']
traffic = ['recent', 'past30', 'trend']
event = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']

from catboost import CatBoostRegressor
import xgboost as xgb
import joblib

yv = val['y'].to_numpy()


def mae_rmse(pred):
    e = pred - yv
    return float(np.abs(e).mean()), float(np.sqrt((e ** 2).mean()))


rows = []
# CatBoost v1 + v2 (selected depth-6 models)
for tag, base in [('catboost_v1', EF), ('catboost_v2', EF2)]:
    for variant, feats in [('no_event', common + traffic),
                           ('event', common + traffic + event)]:
        p = base / f'{variant}.cbm'
        if not p.exists():
            continue
        m = CatBoostRegressor(); m.load_model(str(p))
        z = val[feats].copy()
        for c in ['road', 'category', 'venue']:
            if c in z: z[c] = z[c].astype(str)
        mae, rmse = mae_rmse(m.predict(z))
        rows.append(dict(family=tag, variant=variant, val_mae=mae, val_rmse=rmse))
# v1 schedule too
for variant, feats in [('schedule', common + event)]:
    m = CatBoostRegressor(); m.load_model(str(EF / f'{variant}.cbm'))
    z = val[feats].copy()
    for c in ['road', 'category', 'venue']:
        if c in z: z[c] = z[c].astype(str)
    mae, rmse = mae_rmse(m.predict(z))
    rows.append(dict(family='catboost_v1', variant=variant, val_mae=mae, val_rmse=rmse))

# XGBoost
for variant, feats in [('no_event', common + traffic),
                       ('event', common + traffic + event),
                       ('schedule', common + event)]:
    m = xgb.XGBRegressor(enable_categorical=True); m.load_model(str(XG / f'{variant}.json'))
    z = val[feats].copy()
    for c in ['road', 'category', 'venue']:
        if c in z: z[c] = z[c].astype('category')
    mae, rmse = mae_rmse(m.predict(z))
    rows.append(dict(family='xgboost', variant=variant, val_mae=mae, val_rmse=rmse))

# SVR (pipeline joblibs); uses same validation rows
for variant, feats in [('no_event', common + traffic),
                       ('event', common + traffic + event)]:
    p = SVR / f'svr_{variant}.joblib'
    pipe = joblib.load(p)
    # SVR pipeline expects the raw feature frame; numeric+categorical handled inside.
    z = val[feats].copy()
    mae, rmse = mae_rmse(pipe.predict(z))
    rows.append(dict(family='svr', variant=variant, val_mae=mae, val_rmse=rmse))

val_rank = pd.DataFrame(rows).sort_values('val_rmse')
val_rank.to_csv(OUT / 'addendum_validation_ranking.csv', index=False)
print('\n=== Validation ranking on identical rows (selected models) ===')
print(val_rank.to_string(index=False))

# Does the cross-family winner differ under MAE vs RMSE?
best_by_rmse = val_rank.sort_values('val_rmse').iloc[0]
best_by_mae = val_rank.sort_values('val_mae').iloc[0]
check('cross-family winner same under MAE and RMSE',
      (best_by_rmse['family'], best_by_rmse['variant']) == (best_by_mae['family'], best_by_mae['variant']),
      f"RMSE-best={best_by_rmse.family}/{best_by_rmse.variant}; MAE-best={best_by_mae.family}/{best_by_mae.variant}")

# ---------------------------------------------------------------------------
# ISSUE 3: timestamp arithmetic on full examples + retained marathon set
# ---------------------------------------------------------------------------
full = pd.read_parquet(EF / 'examples.parquet', columns=['issue', 'time', 'horizon'])
gap = (full['time'] - full['issue']).dt.total_seconds() / 60
check('full examples: (time-issue)==horizon for ALL rows',
      bool((gap == full['horizon']).all()), f'n={len(full)}, bad={int((gap!=full.horizon).sum())}')

mc = pd.read_parquet(AUD / 'marathon_corrected_predictions.parquet')
mgap = (mc['target_utc'] - mc['issue_utc']).dt.total_seconds() / 60
check('retained marathon (831): (target-issue)==horizon',
      bool((mgap == mc['horizon']).all()), f'n={len(mc)}, bad={int((mgap!=mc.horizon).sum())}')

# ---------------------------------------------------------------------------
# ISSUE 4: numerical consistency of reported deltas on identical valid obs
# ---------------------------------------------------------------------------
key = ['road', 'issue', 'time', 'horizon']
cb = pd.read_parquet(EF / 'predictions.parquet')
# (a) marathon: original CatBoost event vs no_event delta, AND corrected-training
#     (v2) vs original-training (v1) with inference held identical.
#     Use the corrected marathon file (inference identical across v1/v2/no_event).
delta_rows = []
for h, g in mc.groupby('horizon'):
    ev1 = np.abs(g['speed_catboost_v1_event_corrected'] - g['actual']).mean()
    ev2 = np.abs(g['speed_catboost_v2_event_corrected'] - g['actual']).mean()
    ne = np.abs(g['speed_catboost_no_event'] - g['actual']).mean()
    delta_rows.append(dict(horizon=int(h),
                           v1_event_minus_no_event=float(ev1 - ne),
                           v2_event_minus_no_event=float(ev2 - ne),
                           v2_minus_v1_event_inference_identical=float(ev2 - ev1)))
pd.DataFrame(delta_rows).to_csv(OUT / 'addendum_marathon_deltas.csv', index=False)

# no_event preds identical across v1 and v2 (inference held identical check)
z = cb[common + traffic].copy(); z['road'] = z['road'].astype(str)
m1 = CatBoostRegressor(); m1.load_model(str(EF / 'no_event.cbm'))
m2 = CatBoostRegressor(); m2.load_model(str(EF2 / 'no_event.cbm'))
check('v1/v2 no_event predictions identical (inference-held baseline)',
      bool(np.abs(m1.predict(z) - m2.predict(z)).max() == 0.0), 'max|diff|=0')

# (b) general-test overall vs event-stratum vs pre-slowdown deltas (CatBoost)
gt = cb[key + ['y', 'eid', 'event_count', 'pre_slowdown', 'pred_event', 'pred_no_event']].copy()
strata_delta = []
for h, g in gt.groupby('horizon'):
    for sname, part in [('overall', g),
                        ('event_assoc', g[g.event_count > 0]),
                        ('pre_slowdown_event', g[(g.event_count > 0) & g.pre_slowdown])]:
        ev = np.abs(part['pred_event'] - part['y']).mean()
        ne = np.abs(part['pred_no_event'] - part['y']).mean()
        strata_delta.append(dict(horizon=int(h), stratum=sname, n=len(part),
                                 event_minus_no_event=float(ev - ne)))
pd.DataFrame(strata_delta).to_csv(OUT / 'addendum_general_strata_deltas.csv', index=False)
print('\n=== General-test event-no_event delta by stratum (CatBoost) ===')
print(pd.DataFrame(strata_delta).to_string(index=False))

# ---------------------------------------------------------------------------
# ISSUE 4 (cont.): GROUP-clustered bootstrap respecting overlapping windows
# ---------------------------------------------------------------------------
# Reconstruct eid->group (connected components of [start-2h,end+2h]) exactly as
# train.py; this collapses overlapping/shared event windows into one cluster.
me = pd.read_parquet(EF / 'mapped_events.parquet')
intervals = me[['eid', 'start', 'end']].drop_duplicates().sort_values('start')
eid2group = {}; end = None; grp = -1
for r in intervals.itertuples():
    left = r.start - pd.Timedelta(hours=2); right = r.end + pd.Timedelta(hours=2)
    if end is None or left > end: grp += 1
    end = max(end, right) if end is not None else right
    eid2group[r.eid] = grp
n_groups = grp + 1
check('eid->group reconstruction matches saved splits (191 groups)',
      n_groups == len(pd.read_csv(EF / 'event_group_splits.csv')), f'n_groups={n_groups}')

xg = pd.read_parquet(XG / 'predictions.parquet', columns=key + ['pred_event', 'pred_no_event'])
cb_side = cb[key + ['y', 'eid', 'event_count', 'pred_event', 'pred_no_event']].rename(
    columns={'pred_event': 'pred_event_cb', 'pred_no_event': 'pred_no_event_cb'})
xg_side = xg.rename(columns={'pred_event': 'pred_event_xgb', 'pred_no_event': 'pred_no_event_xgb'})
bg = cb_side.merge(xg_side, on=key)
bg = bg[bg.event_count > 0].copy()
bg['group'] = bg['eid'].map(eid2group)
check('all event-stratum rows have a group', bool(bg['group'].notna().all()),
      f"unmapped={int(bg['group'].isna().sum())}")

rng = np.random.default_rng(42)
N_BOOT = 1000
boot_rows = []
for h in [30, 60, 120]:
    sub = bg[bg.horizon == h]
    for fam, ev_c, ne_c in [('catboost', 'pred_event_cb', 'pred_no_event_cb'),
                            ('xgboost', 'pred_event_xgb', 'pred_no_event_xgb')]:
        ev_err = np.abs(sub[ev_c] - sub['y'])
        ne_err = np.abs(sub[ne_c] - sub['y'])
        agg = pd.DataFrame({'group': sub['group'].values, 'ev': ev_err.values,
                            'ne': ne_err.values, 'cnt': 1}).groupby('group').sum()
        ev_sum = agg['ev'].to_numpy(); ne_sum = agg['ne'].to_numpy(); cnt = agg['cnt'].to_numpy()
        n_g = len(agg)
        point = float(ev_sum.sum() / cnt.sum() - ne_sum.sum() / cnt.sum())
        idx = rng.integers(0, n_g, size=(N_BOOT, n_g))
        diffs = ev_sum[idx].sum(1) / cnt[idx].sum(1) - ne_sum[idx].sum(1) / cnt[idx].sum(1)
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        boot_rows.append(dict(family=fam, horizon=h, cluster_unit='event_group',
                              n_clusters=int(n_g), point_delta=point,
                              ci_lo=float(lo), ci_hi=float(hi),
                              ci_spans_zero=bool(lo <= 0 <= hi)))
boot = pd.DataFrame(boot_rows)
boot.to_csv(OUT / 'addendum_general_group_bootstrap.csv', index=False)
print('\n=== GROUP-clustered bootstrap (overlapping windows collapsed) ===')
print(boot.to_string(index=False))

# ---------------------------------------------------------------------------
# ISSUE 2 (record): km/h->mph quantization reproduction
# ---------------------------------------------------------------------------
top_vals = [50.95, 51.57, 52.19, 50.33, 52.81, 49.08, 53.43, 48.46, 47.84,
            54.05, 47.22, 54.68, 49.70, 45.98, 45.36, 55.92, 44.73, 46.60]
kmh = np.array(top_vals) * 1.609344
max_resid = float(np.abs(kmh - np.round(kmh)).max())
check('frequent SPEED values are integer km/h within 0.02 mph after *1.609344',
      max_resid < 0.02, f'max_resid={max_resid:.4f} mph; step=1/1.609344={1/1.609344:.5f} mph')

pd.DataFrame(checks).to_csv(OUT / 'addendum_checks.csv', index=False)
print('\n=== CHECKS TABLE ===')
print(pd.DataFrame(checks).to_string(index=False))
