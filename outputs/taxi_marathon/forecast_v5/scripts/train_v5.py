"""forecast_v5: train A/B/C configs x {frozen, rolling} reference x {CatBoost, XGBoost}.

A = no event info (zones, boro, window, calendar month/day/first-sun-nov, ref).
B = A + is_marathon.
C = B + course-exposure features + marathon x course interaction.
Shared reference has NO marathon adjustment. Matched rows/samples/seed/budget.
Selection = validation MAE. Eval cohort = marathon rows (headline) + ordinary
reported separately. Predictions saved for every eval row (marathon & ordinary).
"""
import json
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
import xgboost as xgb
from cfg5 import RES, MODELS, SEED

d = pd.read_parquet(RES / 'dataset_v5.parquet')

CAL = ['pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'month',
       'day_of_month', 'is_first_sun_nov', 'ref_dur', 'ref_n']
A = CAL[:]                                   # no event info
B = CAL + ['is_marathon']                    # + flag
C = B + ['pu_exp', 'do_exp', 'pu_on_course', 'do_on_course', 'course_pair',
         'min_course_rank', 'min_dist_course_m', 'mar_course']
CATS = ['pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'pu_exp', 'do_exp']
CONFIGS = {'A_noevent': A, 'B_flag': B, 'C_flag_course': C}


def setref(df, refcol):
    ncol = {'ref_frozen': 'ref_frozen_n', 'ref_roll': 'ref_roll_n'}[refcol]
    x = df.copy()
    x['ref_dur'] = x[refcol]
    x['ref_n'] = x[ncol]
    return x


def fit_cat(tr, va, feats, tag):
    cats = [c for c in CATS if c in feats]
    def pool(x):
        z = x[feats].copy()
        for c in cats: z[c] = z[c].astype(str)
        return z
    best = None; bmae = np.inf; bdep = None
    for depth in (4, 6):
        m = CatBoostRegressor(iterations=400, depth=depth, learning_rate=0.08,
                              loss_function='MAE', random_seed=SEED, thread_count=4,
                              verbose=False, allow_writing_files=False)
        m.fit(pool(tr), tr.y_dur, cat_features=cats, eval_set=(pool(va), va.y_dur),
              early_stopping_rounds=40)
        mae = float(np.mean(np.abs(m.predict(pool(va)) - va.y_dur)))
        if mae < bmae: best, bmae, bdep = m, mae, depth
    best.save_model(str(MODELS / f'{tag}.cbm'))
    return best, bdep, bmae, (lambda x: best.predict(pool(x)))


def fit_xgb(tr, va, feats, tag):
    cats = [c for c in CATS if c in feats]
    def enc(x):
        z = x[feats].copy()
        for c in cats: z[c] = z[c].astype('category')
        return z
    best = None; bmae = np.inf; bdep = None
    for depth in (4, 6):
        m = xgb.XGBRegressor(n_estimators=400, max_depth=depth, learning_rate=0.08,
                             objective='reg:absoluteerror', random_state=SEED,
                             enable_categorical=True, early_stopping_rounds=40, tree_method='hist')
        m.fit(enc(tr), tr.y_dur, eval_set=[(enc(va), va.y_dur)], verbose=False)
        mae = float(np.mean(np.abs(m.predict(enc(va)) - va.y_dur)))
        if mae < bmae: best, bmae, bdep = m, mae, depth
    best.save_model(str(MODELS / f'{tag}.json'))
    return best, bdep, bmae, (lambda x: best.predict(enc(x)))


def analogue(tr, ev, refcol):
    t = tr[tr.is_marathon == 1].copy()
    t['ratio'] = t.y_dur / t[refcol].replace(0, np.nan)
    by = t.groupby('min_course_rank').ratio.median(); glob = float(t.ratio.median())
    return (ev[refcol] * ev.min_course_rank.map(by).fillna(glob)).to_numpy()


def run(refname, refcol):
    dd = setref(d, refcol)
    tr = dd[dd.split == 'train']; va = dd[dd.split == 'val']; ev = dd[dd.split == 'eval'].copy()
    out = ev[['key', 'year', 'window', 'pu_zone', 'do_zone', 'course_pair', 'is_marathon',
              'n_trips', 'y_dur', 'ref_dur']].copy()
    out['pred_ref'] = ev.ref_dur.values
    out['pred_analogue'] = analogue(tr, ev, 'ref_dur')
    sel = {}
    for cname, feats in CONFIGS.items():
        _, dep, vmae, pred = fit_cat(tr, va, feats, f'{refname}_cat_{cname}')
        out[f'pred_cat_{cname}'] = pred(ev); sel[f'cat_{cname}'] = dict(depth=dep, val_mae=round(vmae, 4))
        _, dep, vmae, pred = fit_xgb(tr, va, feats, f'{refname}_xgb_{cname}')
        out[f'pred_xgb_{cname}'] = pred(ev); sel[f'xgb_{cname}'] = dict(depth=dep, val_mae=round(vmae, 4))
    for c in [c for c in out.columns if c.startswith('pred_')]:
        out[c + '_clip'] = out[c].clip(0.5, 180)
    out['reference'] = refname
    out.to_parquet(RES / f'pred_{refname}.parquet', index=False)
    (MODELS / f'selection_{refname}.json').write_text(json.dumps(sel, indent=2))
    return sel


def main():
    allsel = {}
    for refname, refcol in [('frozen', 'ref_frozen'), ('rolling', 'ref_roll')]:
        allsel[refname] = run(refname, refcol)
        print(refname, 'val selection:', json.dumps(allsel[refname]))
    (MODELS / 'feature_lists_v5.json').write_text(json.dumps(
        dict(A_noevent=A, B_flag=B, C_flag_course=C, cats=CATS, seed=SEED,
             note='A has NO is_marathon/course; B adds flag; C adds course+interaction. '
                  'Shared reference has no marathon adjustment.'), indent=2))
    print('done')


if __name__ == '__main__':
    main()
