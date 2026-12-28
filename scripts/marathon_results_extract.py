#!/usr/bin/env python3
"""Extract exact 2026 NYC Marathon case-study results from the completed tree
experiment. READ ONLY on predictions; no retraining, no setting changes.

Source predictions (speed space, identical observations for every model):
  outputs/tree_models_xgb/marathon/marathon_predictions.parquet
Each row = (road, issue_local, target_local, horizon) on 2026-11-01, with:
  actual, normal (training road/dow/slot reference), y=actual-normal, and
  speed_<model> predictions. All 7 models are present on all 839 rows, so the
  common-observation set == full set (no subsetting needed).

Outputs (same experiment folder):
  outputs/tree_models_xgb/marathon/marathon_model_results.csv   (the metrics table)
  outputs/tree_models_xgb/marathon/marathon_road_deviations.csv (per-road window)
Run: python3 scripts/marathon_results_extract.py
"""
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAR = ROOT / 'outputs/tree_models_xgb/marathon'
X = pd.read_parquet(MAR / 'marathon_predictions.parquet')

MODELS = [
    ('normal_speed', 'speed_normal'),
    ('cbma', None),  # not available on marathon day (see note)
    ('historical_analogue', 'speed_analogue'),
    ('catboost_no_event', 'speed_catboost_no_event'),
    ('catboost_event', 'speed_catboost_event'),
    ('xgboost_no_event', 'speed_xgboost_no_event'),
    ('xgboost_event', 'speed_xgboost_event'),
]
HORIZONS = [30, 60, 120]
# documented covered race window (runners on course) on 2026-11-01, local
WINDOW_LO, WINDOW_HI = '08:00', '14:45'   # export ends ~14:56; window truncated


def mae(p, a):
    return float(np.mean(np.abs(p - a)))


def rmse(p, a):
    return float(np.sqrt(np.mean((p - a) ** 2)))


def main():
    rows = []
    for h in HORIZONS:
        s = X[X.horizon == h]
        a = s['actual'].values
        n = len(s); roads = s.road.nunique()
        norm_mae = mae(s['speed_normal'].values, a)
        # per-family event - no_event diff
        fam_diff = {}
        for fam in ('catboost', 'xgboost'):
            ev = mae(s[f'speed_{fam}_event'].values, a)
            ne = mae(s[f'speed_{fam}_no_event'].values, a)
            fam_diff[fam] = ev - ne
        for label, col in MODELS:
            if col is None:
                rows.append({'horizon': h, 'model': label, 'n_forecasts': n, 'n_roads': roads,
                             'mae_mph': '', 'rmse_mph': '', 'pct_vs_normal_mae': '',
                             'event_minus_noevent_mae': '',
                             'note': 'not available: CBMA baseline exists only on the general '
                                     'test set (ends 2026-10-01), not on 2026-11-01'})
                continue
            p = s[col].values
            m = mae(p, a)
            pct = 100.0 * (norm_mae - m) / norm_mae  # >0 = improvement vs normal
            emn = ''
            if label == 'catboost_event':
                emn = fam_diff['catboost']
            elif label == 'xgboost_event':
                emn = fam_diff['xgboost']
            rows.append({'horizon': h, 'model': label, 'n_forecasts': n, 'n_roads': roads,
                         'mae_mph': round(m, 4), 'rmse_mph': round(rmse(p, a), 4),
                         'pct_vs_normal_mae': round(pct, 2),
                         'event_minus_noevent_mae': (round(emn, 4) if emn != '' else ''),
                         'note': ''})
    tbl = pd.DataFrame(rows)
    tbl.to_csv(MAR / 'marathon_model_results.csv', index=False)

    # ---- per-road deviation analysis in the COVERED RACE WINDOW (08:00-14:45) ----
    w = X[(X.target_local >= WINDOW_LO) & (X.target_local <= WINDOW_HI)].copy()
    # one row per (road,target) to avoid triple-counting horizons for the mean-speed
    # summary; use horizon==30 rows (densest) for the window mean, catboost no_event
    # as the reference tree prediction. (Predictions are near-identical across horizon
    # only in deviation-free models; trees differ by horizon, so we note horizon=30.)
    w30 = w[w.horizon == 30]
    dev_rows = []
    for road, g in w30.groupby('road'):
        mean_actual = g['actual'].mean()
        mean_normal = g['normal'].mean()
        mean_pred_cat_ne = g['speed_catboost_no_event'].mean()
        mean_pred_cat_ev = g['speed_catboost_event'].mean()
        dev_rows.append({
            'road': road, 'n_bins_window_h30': len(g),
            'mean_actual_mph': round(mean_actual, 2),
            'mean_normal_ref_mph': round(mean_normal, 2),
            'mean_catboost_noevent_pred_mph': round(mean_pred_cat_ne, 2),
            'mean_catboost_event_pred_mph': round(mean_pred_cat_ev, 2),
            'actual_dev_from_normal_mph': round(mean_actual - mean_normal, 2),
            'catboost_noevent_pred_dev_mph': round(mean_pred_cat_ne - mean_normal, 2),
            'direction': 'slower_than_normal' if mean_actual < mean_normal else 'faster_than_normal',
        })
    dev = pd.DataFrame(dev_rows).sort_values('actual_dev_from_normal_mph')
    dev.to_csv(MAR / 'marathon_road_deviations.csv', index=False)

    print('=== MARATHON MODEL RESULTS (common observations, speed MAE/RMSE mph) ===')
    print(tbl.to_string(index=False))
    print('\n=== PER-ROAD DEVIATION, covered window 08:00-14:45 local, horizon=30 ===')
    print(dev.to_string(index=False))
    # exact catboost numbers for the findings paragraph
    cat = tbl[tbl.model.isin(['catboost_no_event', 'catboost_event', 'normal_speed'])]
    print('\n=== exact CatBoost vs normal ===')
    print(cat[['horizon', 'model', 'n_forecasts', 'n_roads', 'mae_mph', 'rmse_mph',
               'pct_vs_normal_mae', 'event_minus_noevent_mae']].to_string(index=False))


if __name__ == '__main__':
    main()
