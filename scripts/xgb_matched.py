#!/usr/bin/env python3
"""Matched XGBoost experiment (the missing tree family), reusing the EXACT shared
examples, splits, train/val sample rows, feature lists, target, and comparable
tuning budget as the existing CatBoost experiment (outputs/event_forecasting).

Produces three variants mirroring CatBoost: no_event, event, schedule.
Target y = future observed speed - training-only normal (same as CatBoost).
Separate outputs in outputs/tree_models_xgb/ (does NOT touch CatBoost/SVR/CBMA).

Matched-comparison choices (documented):
  - Same examples.parquet, same 'split', same 250k train / 100k val sample rows
    (reused from CatBoost's model_training_rows.csv / model_validation_rows.csv
    so both families fit on identical populations).
  - Same feature lists. Categoricals (road, category, venue) use XGBoost native
    categorical support (enable_categorical). CatBoost handles them internally;
    this is the unavoidable, documented difference between the libraries.
  - Same tuning grid spirit: depths [4,6], max 350 trees, validation early stop
    (35 rounds), seed 42, learning_rate 0.08, RMSE objective. Select by val RMSE.
  - Test untouched during tuning.

Run: python3 scripts/xgb_matched.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[1]
EF = ROOT / 'outputs/event_forecasting/results'
OUT = ROOT / 'outputs/tree_models_xgb'
(OUT / 'results').mkdir(parents=True, exist_ok=True)

COMMON = ['road', 'normal', 'dow', 'slot', 'horizon']
TRAFFIC = ['recent', 'past30', 'trend']
EVENT = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']
CATS = ['road', 'category', 'venue']
VARIANTS = {'no_event': COMMON + TRAFFIC, 'event': COMMON + TRAFFIC + EVENT, 'schedule': COMMON + EVENT}
DEPTHS = [4, 6]
SEED = 42


def prep(df, feats):
    X = df[feats].copy()
    for c in CATS:
        if c in X:
            X[c] = X[c].astype('category')
    return X


def main():
    df = pd.read_parquet(EF / 'examples.parquet')
    # reuse CatBoost's exact train/val sample rows for a matched population
    tr_rows = pd.read_csv(EF / 'model_training_rows.csv')['row'].tolist()
    va_rows = pd.read_csv(EF / 'model_validation_rows.csv')['row'].tolist()
    train = df.loc[tr_rows]; val = df.loc[va_rows]; test = df[df.split == 'test'].copy()
    print(f'train {len(train)} val {len(val)} test {len(test)}')

    test['pred_normal'] = 0.0
    tuning = []
    for name, feats in VARIANTS.items():
        cat = [c for c in CATS if c in feats]
        Xtr, Xva, Xte = prep(train, feats), prep(val, feats), prep(test, feats)
        ytr, yva = train['y'].values, val['y'].values
        best = None; best_rmse = np.inf; best_depth = None
        for depth in DEPTHS:
            m = xgb.XGBRegressor(
                n_estimators=350, max_depth=depth, learning_rate=0.08,
                objective='reg:squarederror', random_state=SEED, n_jobs=4,
                tree_method='hist', enable_categorical=True,
                early_stopping_rounds=35, eval_metric='rmse')
            m.fit(Xtr, ytr, eval_set=[(Xva, yva)], verbose=False)
            rmse = float(np.sqrt(np.mean((m.predict(Xva) - yva) ** 2)))
            tuning.append({'model': name, 'depth': depth, 'validation_rmse': rmse,
                           'best_iteration': int(m.best_iteration)})
            if rmse < best_rmse:
                best_rmse, best, best_depth = rmse, m, depth
        best.save_model(str(OUT / 'results' / f'{name}.json'))
        test['pred_' + name] = best.predict(Xte)
        imp = best.get_booster().get_score(importance_type='gain')
        pd.DataFrame([{'feature': f, 'gain': imp.get(f, 0.0)} for f in feats]).to_csv(
            OUT / 'results' / f'{name}_importance.csv', index=False)
        print(f'{name}: best depth {best_depth}, val RMSE {best_rmse:.4f}')

    # CBMA baseline (reuse CatBoost's exact definition for compatibility)
    d = df.copy(); d['relative_bin'] = (d.relative // 30).astype('Int64')
    tr_mask = d.split == 'train'
    e = d[tr_mask & d.event_count.gt(0)].drop_duplicates(['eid', 'road', 'time'])
    profile = e.groupby(['category', 'relative_bin']).y.mean()
    test['pred_cbma'] = [profile.get((c, int(r // 30)), 0.) if n else 0.
                         for c, r, n in zip(test.category, test.relative, test.event_count)]

    keep = ['road', 'issue', 'time', 'horizon', 'split', 'speed', 'normal', 'y',
            'category', 'event_count', 'relative', 'eid', 'pre_slowdown',
            'pred_normal', 'pred_cbma', 'pred_no_event', 'pred_event', 'pred_schedule']
    test[keep].to_parquet(OUT / 'results' / 'predictions.parquet', index=False)
    pd.DataFrame(tuning).to_csv(OUT / 'results' / 'tuning.csv', index=False)

    # ---- metrics by horizon x stratum ----
    rows = []
    PRESLOW = test['pre_slowdown'].astype(bool)
    strata = {'all': np.ones(len(test), bool), 'event': test.event_count.gt(0).values,
              'ordinary': test.event_count.eq(0).values,
              'pre_slowdown_event': (test.event_count.gt(0) & PRESLOW).values}
    models = ['pred_normal', 'pred_cbma', 'pred_no_event', 'pred_event', 'pred_schedule']
    for h in [30, 60, 120]:
        hm = (test.horizon == h).values
        for sname, smask in strata.items():
            sel = hm & smask
            if sel.sum() == 0:
                continue
            sub = test[sel]; yt = sub['y'].values
            norm_mae = np.mean(np.abs(sub['pred_normal'].values - yt))
            for mdl in models:
                p = sub[mdl].values
                # event-macro MAE (mean over primary events) on event strata
                emac = ''
                if sname in ('event', 'pre_slowdown_event'):
                    tmp = pd.DataFrame({'eid': sub['eid'].values, 'ae': np.abs(p - yt)})
                    emac = tmp.groupby('eid').ae.mean().mean()
                # impossible predicted speed = normal + pred < 0 or > 100
                pspeed = sub['normal'].values + p
                rows.append({'horizon': h, 'stratum': sname, 'model': mdl,
                             'n': int(sel.sum()), 'events': int(sub['eid'].nunique()),
                             'mae': float(np.mean(np.abs(p - yt))),
                             'rmse': float(np.sqrt(np.mean((p - yt) ** 2))),
                             'event_macro_mae': (float(emac) if emac != '' else ''),
                             'improvement_normal_pct': float(100 * (norm_mae - np.mean(np.abs(p - yt))) / norm_mae) if norm_mae else 0.0,
                             'neg_speed_preds': int((pspeed < 0).sum()),
                             'over_100_preds': int((pspeed > 100).sum())})
    pd.DataFrame(rows).to_csv(OUT / 'results' / 'metrics.csv', index=False)

    # concise summary
    md = pd.DataFrame(rows)
    allh = md[(md.stratum == 'all')].pivot_table(index='horizon', columns='model', values='mae')
    summary = {
        'experiment': 'matched XGBoost (no_event/event/schedule), reused CatBoost examples+splits+sample rows',
        'reused_from': 'outputs/event_forecasting/results (examples, splits, train/val rows, CBMA def)',
        'test_examples': int(len(test)), 'test_roads': int(test.road.nunique()),
        'test_primary_events': int(test.eid.nunique()),
        'all_period_mae': {str(h): {m: round(float(allh.loc[h, m]), 4) for m in allh.columns}
                           for h in allh.index},
        'event_features_helped_all': {str(h): bool(allh.loc[h, 'pred_event'] < allh.loc[h, 'pred_no_event'])
                                      for h in allh.index},
        'library_diff_note': 'XGBoost native categorical vs CatBoost internal ordered target '
                             'encoding; same features/examples/splits/budget otherwise.',
    }
    (OUT / 'results' / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('\nALL-period MAE by model/horizon:')
    print(allh.round(4).to_string())
    print('\nevent helped (all)?', summary['event_features_helped_all'])


if __name__ == '__main__':
    main()
