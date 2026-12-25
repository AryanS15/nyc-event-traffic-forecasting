"""Sections 5 & 6: baselines + CatBoost/XGBoost (no-event vs event-aware),
trained leakage-safe, evaluated in MINUTES on withheld years.

Two reference settings, each applied identically to every model/baseline:
  - frozen   : ref_hist_dur (TRAINING ordinary-October history only)
  - operational: ref_op_dur (eval-year PRE-RACE October, 24h-ahead legitimate)

Models per reference:
  B1 reference baseline      : predict = ref (no learning)
  B2 marathon analogue       : ref * (median train-marathon/ref ratio by exposure
                               class), learned from TRAIN races only (event-aware ref)
  M_cat_noevent              : CatBoost, features w/o course exposure
  M_cat_event                : CatBoost, + course-exposure features
  M_xgb_noevent / M_xgb_event: matched XGBoost

Matched: same rows, same non-event inputs, same train sample, seed=42, same
budget (depth grid {4,6}, 400 iters, early stop on val). Selection = val MAE.
Report minutes MAE/RMSE overall, per-year, equal-year, course vs non-course,
by window, by observed-change sign, event-minus-no-event on identical rows,
improvement over baselines. Marathon-day rows only are the evaluation targets.
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path
from catboost import CatBoostRegressor, Pool
import xgboost as xgb
from cfg4 import RES, MODELS, TRAIN_YEARS, VAL_YEARS, EVAL_YEARS, SEED

d = pd.read_parquet(RES / 'dataset.parquet')

COMMON = ['pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'is_marathon',
          'ref_dur', 'ref_hist_n']
EVENT = ['pu_exp', 'do_exp', 'pu_on_course', 'do_on_course', 'course_pair',
         'min_course_rank', 'min_dist_course_m']
CAT = ['pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'pu_exp', 'do_exp']

rng = np.random.default_rng(SEED)


def prep(df, ref_col):
    x = df.copy()
    x['ref_dur'] = x[ref_col]
    return x


def cat_pool(x, feats):
    z = x[feats].copy()
    cats = [c for c in CAT if c in feats]
    for c in cats:
        z[c] = z[c].astype(str)
    return z, cats


def fit_cat(tr, va, feats, label):
    ztr, cats = cat_pool(tr, feats); zva, _ = cat_pool(va, feats)
    best = None; best_mae = np.inf; best_depth = None
    for depth in (4, 6):
        m = CatBoostRegressor(iterations=400, depth=depth, learning_rate=0.08,
                              loss_function='MAE', random_seed=SEED, thread_count=4,
                              verbose=False, allow_writing_files=False)
        m.fit(ztr, tr.y_dur, cat_features=cats,
              eval_set=(zva, va.y_dur), early_stopping_rounds=40)
        mae = float(np.mean(np.abs(m.predict(zva) - va.y_dur)))
        if mae < best_mae:
            best, best_mae, best_depth = m, mae, depth
    best.save_model(str(MODELS / f'{label}.cbm'))
    return best, best_depth, best_mae


def fit_xgb(tr, va, feats, label):
    def enc(x):
        z = x[feats].copy()
        for c in [c for c in CAT if c in feats]:
            z[c] = z[c].astype('category')
        return z
    best = None; best_mae = np.inf; best_depth = None
    for depth in (4, 6):
        m = xgb.XGBRegressor(n_estimators=400, max_depth=depth, learning_rate=0.08,
                             objective='reg:absoluteerror', random_state=SEED,
                             enable_categorical=True, early_stopping_rounds=40, tree_method='hist')
        m.fit(enc(tr), tr.y_dur, eval_set=[(enc(va), va.y_dur)], verbose=False)
        mae = float(np.mean(np.abs(m.predict(enc(va)) - va.y_dur)))
        if mae < best_mae:
            best, best_mae, best_depth = m, mae, depth
    best.save_model(str(MODELS / f'{label}.json'))
    return best, best_depth, best_mae


def predict_xgb(m, x, feats):
    z = x[feats].copy()
    for c in [c for c in CAT if c in feats]:
        z[c] = z[c].astype('category')
    return m.predict(z)


def analogue(tr, ev, ref_col):
    """Marathon analogue: learn median(marathon_y / ref) by course-exposure class
    from TRAIN marathon rows only; apply to eval rows. Event-aware reference."""
    t = tr[(tr.is_marathon == 1)].copy()
    t['ratio'] = t.y_dur / t[ref_col].replace(0, np.nan)
    by = t.groupby('min_course_rank').ratio.median()
    glob = float(t.ratio.median())
    ev = ev.copy()
    ev['adj'] = ev.min_course_rank.map(by).fillna(glob)
    return (ev[ref_col] * ev['adj']).to_numpy()


def evaluate(pred, truth):
    e = pred - truth
    return dict(mae=float(np.mean(np.abs(e))), rmse=float(np.sqrt(np.mean(e**2))), n=int(len(e)))


def run_for_reference(ref_name, ref_col):
    dd = prep(d, ref_col)
    tr = dd[dd.split == 'train']; va = dd[dd.split == 'val']
    ev = dd[(dd.split == 'eval') & (dd.is_marathon == 1)].copy()   # eval targets = marathon rows
    preds = pd.DataFrame(dict(key=ev.key.values, year=ev.year.values, window=ev.window.values,
                              pu_zone=ev.pu_zone.values, do_zone=ev.do_zone.values,
                              course_pair=ev.course_pair.values, n_trips=ev.n_trips.values,
                              y_dur=ev.y_dur.values, ref=ev[ref_col].values))
    # B1 reference baseline
    preds['pred_ref'] = ev[ref_col].values
    # B2 analogue (event-aware ref)
    preds['pred_analogue'] = analogue(tr, ev, ref_col)
    sel = {}
    # CatBoost
    m, dpt, vmae = fit_cat(tr, va, COMMON, f'{ref_name}_cat_noevent')
    preds['pred_cat_noevent'] = m.predict(cat_pool(ev, COMMON)[0]); sel['cat_noevent'] = dict(depth=dpt, val_mae=vmae)
    m, dpt, vmae = fit_cat(tr, va, COMMON + EVENT, f'{ref_name}_cat_event')
    preds['pred_cat_event'] = m.predict(cat_pool(ev, COMMON + EVENT)[0]); sel['cat_event'] = dict(depth=dpt, val_mae=vmae)
    # XGBoost
    m, dpt, vmae = fit_xgb(tr, va, COMMON, f'{ref_name}_xgb_noevent')
    preds['pred_xgb_noevent'] = predict_xgb(m, ev, COMMON); sel['xgb_noevent'] = dict(depth=dpt, val_mae=vmae)
    m, dpt, vmae = fit_xgb(tr, va, COMMON + EVENT, f'{ref_name}_xgb_event')
    preds['pred_xgb_event'] = predict_xgb(m, ev, COMMON + EVENT); sel['xgb_event'] = dict(depth=dpt, val_mae=vmae)

    # clip for diagnostics only (fixed a-priori bounds)
    for c in [c for c in preds.columns if c.startswith('pred_')]:
        preds[c + '_clip'] = preds[c].clip(0.5, 180)
    preds['reference_setting'] = ref_name
    preds.to_parquet(RES / f'predictions_{ref_name}.parquet', index=False)
    (MODELS / f'selection_{ref_name}.json').write_text(json.dumps(sel, indent=2))
    return preds, sel


def main():
    allpreds = {}
    allsel = {}
    for ref_name, ref_col in [('frozen', 'ref_hist_dur'), ('operational', 'ref_op_dur')]:
        p, s = run_for_reference(ref_name, ref_col)
        allpreds[ref_name] = p; allsel[ref_name] = s
        print(f'=== {ref_name} reference: trained, predictions saved (n_eval={len(p)}) ===')
        print('val selection:', json.dumps(s))
    (MODELS / 'feature_lists.json').write_text(json.dumps(
        dict(common=COMMON, event=EVENT, cat=CAT, seed=SEED,
             note='event-aware adds EVENT (course exposure) features only.'), indent=2))
    print('\ndone.')


if __name__ == '__main__':
    main()
