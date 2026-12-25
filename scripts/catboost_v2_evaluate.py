#!/usr/bin/env python3
"""Evaluate corrected CatBoost v2 vs frozen original, general + marathon, on
identical observations. READ ONLY on models/predictions. EXPLORATORY (test and
marathon already inspected). Run: python3 scripts/catboost_v2_evaluate.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from pyproj import Transformer
from shapely.geometry import shape, LineString
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
EF = ROOT / 'outputs/event_forecasting/results'
V2 = ROOT / 'outputs/event_forecasting_v2_corrected/results'
ANA = ROOT / 'outputs/cbma/marathon_analogue'
GEO = ROOT / 'outputs/cbma/geocoding'
MARPRED = ROOT / 'outputs/tree_models_xgb/marathon/marathon_predictions.parquet'
OUT = ROOT / 'outputs/event_forecasting_v2_corrected'
COMMON = ['road', 'normal', 'dow', 'slot', 'horizon']; TRAFFIC = ['recent', 'past30', 'trend']
EVENT = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']
CATS = ['road', 'category', 'venue']
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform; FT2M = 1200.0 / 3937.0
EVT_START = pd.Timestamp('2026-11-01 08:00', tz='America/New_York')


def mae(p, a): return float(np.mean(np.abs(p - a)))
def rmse(p, a): return float(np.sqrt(np.mean((p - a) ** 2)))


def cbpred(model_path, X, feats):
    m = CatBoostRegressor(); m.load_model(str(model_path))
    Z = X[feats].copy()
    for c in CATS:
        if c in Z: Z[c] = Z[c].astype(str)
    return m.predict(Z)


def general():
    """corrected v2 vs frozen original on identical TEST observations."""
    pv2 = pd.read_parquet(V2 / 'predictions.parquet')
    pv1 = pd.read_parquet(EF / 'predictions.parquet')
    # align on identical keys
    key = ['road', 'issue', 'time', 'horizon']
    v1 = pv1[key + ['pred_no_event', 'pred_event', 'pred_normal', 'y', 'event_count', 'pre_slowdown']].rename(
        columns={'pred_no_event': 'v1_no_event', 'pred_event': 'v1_event'})
    v2 = pv2[key + ['pred_no_event', 'pred_event']].rename(
        columns={'pred_no_event': 'v2_no_event', 'pred_event': 'v2_event'})
    m = v1.merge(v2, on=key, how='inner')
    rows = []
    strata = {'all': np.ones(len(m), bool), 'event': m.event_count.gt(0).values,
              'pre_slowdown_event': (m.event_count.gt(0) & m.pre_slowdown.astype(bool)).values}
    for h in [30, 60, 120]:
        hm = (m.horizon == h).values
        for sname, smask in strata.items():
            s = m[hm & smask]
            if len(s) == 0: continue
            a = s['y'].values
            rows.append({'horizon': h, 'stratum': sname, 'n': len(s), 'events': int(s.get('event_count').gt(0).sum()),
                         'normal_mae': round(mae(s['pred_normal'].values, a), 4),
                         'v1_no_event_mae': round(mae(s['v1_no_event'].values, a), 4),
                         'v2_no_event_mae': round(mae(s['v2_no_event'].values, a), 4),
                         'v1_event_mae': round(mae(s['v1_event'].values, a), 4),
                         'v2_event_mae': round(mae(s['v2_event'].values, a), 4),
                         'v2event_minus_v2noevent': round(mae(s['v2_event'].values, a) - mae(s['v2_no_event'].values, a), 4),
                         'v2event_minus_v1event': round(mae(s['v2_event'].values, a) - mae(s['v1_event'].values, a), 4)})
    pd.DataFrame(rows).to_csv(OUT / 'results' / 'general_comparison.csv', index=False)
    return pd.DataFrame(rows)


def marathon():
    """Apply corrected v2 models to the 2026 marathon rows, add marathon event
    features under the SAME 1.5km rule on the official 2026 route. Compare vs
    original v1 models, analogue, normal on identical targets."""
    X = pd.read_parquet(MARPRED).copy()
    # 2026 route distances (official) for event features under 1.5km
    r26 = T(to_ft, shape(json.loads((ANA / 'route_2026_verified.geojson').read_text())['features'][0]['geometry']))
    rg = {str(f['properties']['link_id']): T(to_ft, LineString(f['geometry']['coordinates']))
          for f in json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']}
    def dist(road): return rg[road].distance(r26) * FT2M if road in rg else 9e9
    X['m_distance'] = X.road.map(dist)
    X['m_relative'] = [(pd.Timestamp('2026-11-01 ' + t, tz='America/New_York') - EVT_START).total_seconds() / 60.0
                       for t in X.target_local]
    # build event-feature frame for v2 (marathon within 1.5km & in padded window).
    # Recompute window on the TARGET time with the established +/-2h padding around
    # the 2026 runners-on-course hours (08:00-17:00 local); the saved 'in_window'
    # column is stale, so compute fresh from target_local.
    tgt = pd.to_datetime('2026-11-01 ' + X['target_local'])
    win_lo = pd.Timestamp('2026-11-01 06:00'); win_hi = pd.Timestamp('2026-11-01 19:00')
    inwin = ((tgt >= win_lo) & (tgt <= win_hi)).values
    matched = (X['m_distance'] <= 1500).values & inwin
    Xe = X.copy()
    Xe['category'] = np.where(matched, 'Athletic Race / Tour', 'none')
    Xe['venue'] = np.where(matched, 'MARATHON_2025_ROUTE', 'none')  # same category token as training
    Xe['distance'] = np.where(matched, X['m_distance'].values, 2000.0)
    Xe['relative'] = np.where(matched, X['m_relative'].values, 0.0)
    Xe['duration'] = np.where(matched, 600.0, 0.0)
    Xe['event_count'] = np.where(matched, 1, 0)
    # predictions (deviation) -> speed
    for tag, mp, feats, src in [
        ('v2_no_event', V2 / 'no_event.cbm', COMMON + TRAFFIC, X),
        ('v2_event', V2 / 'event.cbm', COMMON + TRAFFIC + EVENT, Xe)]:
        X['pred_' + tag] = cbpred(mp, src, feats)
        X['speed_' + tag] = X['normal'].values + X['pred_' + tag].values
    rows = []
    speed_models = {'normal': 'speed_normal', 'historical_analogue': 'speed_analogue',
                    'v1_catboost_no_event': 'speed_catboost_no_event',
                    'v1_catboost_event': 'speed_catboost_event',
                    'v2_catboost_no_event': 'speed_v2_no_event',
                    'v2_catboost_event': 'speed_v2_event'}
    for h in [30, 60, 120]:
        s = X[X.horizon == h]; a = s['actual'].values; nm = mae(s['speed_normal'].values, a)
        for label, col in speed_models.items():
            p = s[col].values
            rows.append({'horizon': h, 'model': label, 'n': len(s), 'roads': s.road.nunique(),
                         'mae': round(mae(p, a), 4), 'rmse': round(rmse(p, a), 4),
                         'pct_vs_normal': round(100 * (nm - mae(p, a)) / nm, 2)})
    mar = pd.DataFrame(rows)
    mar.to_csv(OUT / 'results' / 'marathon_comparison.csv', index=False)
    # per-road deviation (window, h30) v1 vs v2 event
    w = X[(X.horizon == 30) & (X.target_local >= '08:00') & (X.target_local <= '14:45')]
    dr = []
    for road, g in w.groupby('road'):
        dr.append({'road': road, 'n_bins': len(g),
                   'mean_actual': round(g.actual.mean(), 2), 'mean_normal': round(g.normal.mean(), 2),
                   'actual_dev': round((g.actual - g.normal).mean(), 2),
                   'v1_event_pred_dev': round((g.speed_catboost_event - g.normal).mean(), 2),
                   'v2_event_pred_dev': round((g.speed_v2_event - g.normal).mean(), 2)})
    pd.DataFrame(dr).sort_values('actual_dev').to_csv(OUT / 'results' / 'marathon_road_deviations.csv', index=False)
    X.drop(columns=[c for c in ['t'] if c in X]).to_parquet(OUT / 'results' / 'marathon_predictions_v2.parquet', index=False)
    return mar, int(matched.sum())


def main():
    g = general()
    mar, n_matched = marathon()
    print('=== GENERAL (corrected v2 vs frozen v1), identical test obs ===')
    print(g.to_string(index=False))
    print('\n=== MARATHON (speed MAE, identical targets) ===')
    print(mar.pivot_table(index='horizon', columns='model', values='mae').round(3).to_string())
    print(f'\n2026 marathon rows matched to event features (v2): {n_matched}')
    (OUT / 'results' / 'eval_summary.json').write_text(json.dumps({
        'note': 'EXPLORATORY; test + 2026 marathon already inspected. Geometry-only correction.',
        'general_rows': 'identical common test observations v1 vs v2',
        'marathon_2026_event_matched_rows': n_matched}, indent=2) + '\n')


if __name__ == '__main__':
    main()
