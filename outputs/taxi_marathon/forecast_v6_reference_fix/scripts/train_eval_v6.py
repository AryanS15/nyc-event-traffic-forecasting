"""Sections 3-5: retrain affected models on corrected references; evaluate;
controlled comparison isolating feature correction from row removal.

REUSES v5 unchanged: target/units, 24h issue rule, year partitions, A/B/C
feature sets, v5-selected depths (CatBoost 6, XGBoost 4), seed 42, budget,
preprocessing. ONLY ref_dur/ref_n change (now pre-issue only) and unsupported
training rows are dropped. Early stopping still uses validation (no re-tuning,
fixed depth).

Outputs: v6 models, v6 eval predictions (rolling-equivalent = the single
corrected reference), metrics, A/B/C contrasts, and a controlled comparison on
IDENTICAL retained training rows: v5 reference feature vs v6 reference feature.
"""
import json
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
import xgboost as xgb
from cfg6 import RES, MODELS, V5_DATASET, SEED

d6 = pd.read_parquet(RES / 'dataset_v6.parquet')
d5 = pd.read_parquet(V5_DATASET)[['key', 'ref_roll', 'ref_roll_n']]  # v5 rolling ref feature
d6 = d6.merge(d5, on='key', how='left', suffixes=('', '_v5'))

CAL = ['pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'month',
       'day_of_month', 'is_first_sun_nov', 'ref_dur', 'ref_n']
A = CAL[:]
B = CAL + ['is_marathon']
C = B + ['pu_exp', 'do_exp', 'pu_on_course', 'do_on_course', 'course_pair',
         'min_course_rank', 'min_dist_course_m', 'mar_course']
CATS = ['pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'pu_exp', 'do_exp']
CONFIGS = {'A_noevent': A, 'B_flag': B, 'C_flag_course': C}
DEPTH_CAT = 6; DEPTH_XGB = 4   # v5-selected; NOT re-tuned


def catpool(x, feats):
    z = x[feats].copy()
    for c in [c for c in CATS if c in feats]:
        z[c] = z[c].astype(str)
    return z, [c for c in CATS if c in feats]


def xgbenc(x, feats):
    z = x[feats].copy()
    for c in [c for c in CATS if c in feats]:
        z[c] = z[c].astype('category')
    return z


def fit_cat(tr, va, feats, tag):
    ztr, cats = catpool(tr, feats); zva, _ = catpool(va, feats)
    m = CatBoostRegressor(iterations=400, depth=DEPTH_CAT, learning_rate=0.08,
                          loss_function='MAE', random_seed=SEED, thread_count=4,
                          verbose=False, allow_writing_files=False)
    m.fit(ztr, tr.y_dur, cat_features=cats, eval_set=(zva, va.y_dur), early_stopping_rounds=40)
    m.save_model(str(MODELS / f'v6_cat_{tag}.cbm'))
    return m, lambda x: m.predict(catpool(x, feats)[0])


def fit_xgb(tr, va, feats, tag):
    m = xgb.XGBRegressor(n_estimators=400, max_depth=DEPTH_XGB, learning_rate=0.08,
                         objective='reg:absoluteerror', random_state=SEED,
                         enable_categorical=True, early_stopping_rounds=40, tree_method='hist')
    m.fit(xgbenc(tr, feats), tr.y_dur, eval_set=[(xgbenc(va, feats), va.y_dur)], verbose=False)
    m.save_model(str(MODELS / f'v6_xgb_{tag}.json'))
    return m, lambda x: m.predict(xgbenc(x, feats))


def analogue(tr, ev):
    t = tr[tr.is_marathon == 1].copy()
    t['ratio'] = t.y_dur / t.ref_dur.replace(0, np.nan)
    by = t.groupby('min_course_rank').ratio.median(); glob = float(t.ratio.median())
    return (ev.ref_dur * ev.min_course_rank.map(by).fillna(glob)).to_numpy()


def main():
    sup = d6[d6.supported].copy()
    tr = sup[sup.split == 'train']; va = sup[sup.split == 'val']
    ev = sup[(sup.split == 'eval') & (sup.is_marathon == 1)].copy()
    out = ev[['key', 'year', 'window', 'pu_zone', 'do_zone', 'course_pair',
              'is_marathon', 'n_trips', 'y_dur', 'ref_dur', 'min_course_rank']].copy()
    out['pred_ref'] = ev.ref_dur.values
    out['pred_analogue'] = analogue(tr, ev)
    for cname, feats in CONFIGS.items():
        _, pc = fit_cat(tr, va, feats, cname); out[f'pred_cat_{cname}'] = pc(ev)
        _, px = fit_xgb(tr, va, feats, cname); out[f'pred_xgb_{cname}'] = px(ev)
    out.to_parquet(RES / 'pred_v6.parquet', index=False)

    # sample identities
    tr[['key']].to_csv(RES / 'train_keys_v6.csv', index=False)
    ev[['key']].to_csv(RES / 'eval_keys_v6.csv', index=False)

    # ---- Controlled comparison: IDENTICAL retained training rows, v5-ref vs v6-ref ----
    # Use rows supported in v6 AND having a v5 rolling ref; train CatBoost C with
    # each reference feature, evaluate on the SAME eval cells. Isolates the
    # feature correction from row removal.
    ctrl_tr = tr[tr.ref_roll.notna()].copy()
    ctrl_va = va[va.ref_roll.notna()].copy()
    feats = C
    # v6-ref version
    _, p6 = fit_cat(ctrl_tr, ctrl_va, feats, 'CTRL_v6ref')
    # v5-ref version: swap ref_dur/ref_n to the v5 rolling values on identical rows
    tr5 = ctrl_tr.copy(); tr5['ref_dur'] = tr5.ref_roll; tr5['ref_n'] = tr5.ref_roll_n
    va5 = ctrl_va.copy(); va5['ref_dur'] = va5.ref_roll; va5['ref_n'] = va5.ref_roll_n
    _, p5 = fit_cat(tr5, va5, feats, 'CTRL_v5ref')
    ev6 = ev.copy()
    ev5 = ev.copy()   # eval ref feature: v6 eval refs are already pre-issue safe; for the
    # v5-ref model, feed the v5 rolling eval ref to match its training feature distribution
    ev5m = ev.merge(d5, on='key', how='left', suffixes=('', '_v5b'))
    ev5['ref_dur'] = ev5m.ref_roll.fillna(ev.ref_dur).values
    ev5['ref_n'] = ev5m.ref_roll_n.fillna(ev.ref_n).values
    y = ev.y_dur.values
    ctrl = dict(
        design='identical retained training rows; CatBoost C; only the reference FEATURE differs',
        n_train_rows=int(len(ctrl_tr)),
        mae_v6ref=round(float(np.mean(np.abs(p6(ev6) - y))), 4),
        mae_v5ref=round(float(np.mean(np.abs(p5(ev5) - y))), 4))
    ctrl['v6ref_minus_v5ref_min'] = round(ctrl['mae_v6ref'] - ctrl['mae_v5ref'], 4)
    (RES / 'controlled_feature_comparison.json').write_text(json.dumps(ctrl, indent=2))

    print('eval cells:', len(ev), '| train supported:', len(tr))
    print('controlled comparison:', json.dumps(ctrl, indent=2))


if __name__ == '__main__':
    main()
