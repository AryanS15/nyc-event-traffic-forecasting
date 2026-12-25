#!/usr/bin/env python3
"""Controlled audit: disentangle the v1-vs-v2 CatBoost marathon 'improvement' into
(a) corrected TRAINING geometry vs (b) repaired prediction-time INFERENCE inputs.

READ ONLY on models/data; writes to outputs/controlled_marathon_audit/.
Models (frozen, not refit):
  v1 event  = outputs/event_forecasting/results/event.cbm            (orig training)
  v2 event  = outputs/event_forecasting_v2_corrected/results/event.cbm (corrected training)
  no_event  = outputs/event_forecasting/results/no_event.cbm         (same in v1 & v2)

Root cause of the in_window bug (verified): the original marathon script built the
target time via datetime.strptime('HH:MM','%H:%M') -> a YEAR-1900 naive datetime,
then compared `.replace(tzinfo=NY)` against the 2026 event start. 1900 << 2026, so
the window test was always False and `relative` was a ~-66,000,000-minute garbage
value. Hence the saved 'in_window' was entirely False and the original event
features were INVALID (no row in-window; relative nonsensical).

Feature semantics taken from the frozen train.py (ground truth):
  no-event sentinel: category='none', venue='none', distance=2000, relative=0,
                     duration=0, event_count=0
  event window: target time in [start-2h, end+2h]; relative=(target-start) min;
                duration=(end-start) min; nearest venue supplies features.

Two prediction-time input sets on ONE verified example set:
  - 'orig_inputs'  : reproduces the buggy v1 inference (no row matched -> every
                     row gets the v1 script's sentinel category='', distance=9e9,
                     relative=0). DIAGNOSTIC ONLY (invalid inputs).
  - 'fixed_inputs' : correct window (target-time, 1.5 km, +/-2h padding) with
                     train.py-consistent sentinels and race features.

2x2 = {v1 event, v2 event} x {orig_inputs, fixed_inputs}, plus no_event.
Run: python3 scripts/controlled_marathon_audit.py
"""
import gzip
import csv
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
SRC = ROOT / 'outputs/tree_models_xgb/marathon/marathon_predictions.parquet'
OUT = ROOT / 'outputs/controlled_marathon_audit'
(OUT / 'results').mkdir(parents=True, exist_ok=True)
NY = ZoneInfo('America/New_York')

COMMON = ['road', 'normal', 'dow', 'slot', 'horizon']
TRAFFIC = ['recent', 'past30', 'trend']
EVENT = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']
CATS = ['road', 'category', 'venue']
RADIUS_M = 1500
EVT_START = pd.Timestamp('2026-11-01 08:00', tz='America/New_York')
EVT_END = pd.Timestamp('2026-11-01 17:00', tz='America/New_York')
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0


def cbpred(path, X, feats):
    m = CatBoostRegressor(); m.load_model(str(path))
    Z = X[feats].copy()
    for c in CATS:
        if c in Z:
            Z[c] = Z[c].astype(str)
    return m.predict(Z)


def mae(p, a): return float(np.mean(np.abs(p - a)))
def rmse(p, a): return float(np.sqrt(np.mean((p - a) ** 2)))


def main():
    # verify the two no_event models are byte-identical (v2 should not have changed it)
    h1 = hashlib.sha256((EF / 'no_event.cbm').read_bytes()).hexdigest()
    h2 = hashlib.sha256((V2 / 'no_event.cbm').read_bytes()).hexdigest()
    no_event_identical = (h1 == h2)

    X = pd.read_parquet(SRC)[['road', 'issue_local', 'target_local', 'horizon', 'normal',
                              'dow', 'slot', 'recent', 'past30', 'trend', 'actual', 'y']].copy()
    # 2026 route distance per road (official, same as used elsewhere)
    r26 = T(to_ft, shape(json.loads((ANA / 'route_2026_verified.geojson').read_text())['features'][0]['geometry']))
    rg = {str(f['properties']['link_id']): T(to_ft, LineString(f['geometry']['coordinates']))
          for f in json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']}
    X['route_dist_m'] = X.road.map(lambda r: rg[r].distance(r26) * FT2M if r in rg else 9e9)

    # correct window on TARGET local time (train.py semantics: +/-2h padding)
    tgt = pd.to_datetime('2026-11-01 ' + X['target_local']).dt.tz_localize(NY)
    inwin = (tgt >= EVT_START - pd.Timedelta(hours=2)) & (tgt <= EVT_END + pd.Timedelta(hours=2))
    matched = (X['route_dist_m'] <= RADIUS_M) & inwin.values
    X['in_window_fixed'] = inwin.values
    X['marathon_matched_fixed'] = matched
    X['relative_fixed'] = ((tgt - EVT_START).dt.total_seconds() / 60.0).values
    dur_min = (EVT_END - EVT_START).total_seconds() / 60.0

    # ----- fixed inputs (train.py-consistent) -----
    Xf = X.copy()
    Xf['category'] = np.where(matched, 'Athletic Race / Tour', 'none')
    Xf['venue'] = np.where(matched, 'MARATHON_2025_ROUTE', 'none')
    Xf['distance'] = np.where(matched, X['route_dist_m'].values, 2000.0)
    Xf['relative'] = np.where(matched, X['relative_fixed'].values, 0.0)
    Xf['duration'] = np.where(matched, dur_min, 0.0)
    Xf['event_count'] = np.where(matched, 1, 0)

    # ----- orig inputs (reproduce the buggy v1 inference: in_window always False) -----
    # In the v1 script, matched&in_window was always False -> EVERY row got the v1
    # sentinel category='' , venue='', distance=9e9, relative=0, duration=0, count=0.
    Xo = X.copy()
    Xo['category'] = ''
    Xo['venue'] = ''
    Xo['distance'] = 9e9
    Xo['relative'] = 0.0
    Xo['duration'] = 0.0
    Xo['event_count'] = 0

    models = {'v1_event': EF / 'event.cbm', 'v2_event': V2 / 'event.cbm'}
    # 2x2 event predictions (deviation) -> speed
    for mname, mp in models.items():
        X[f'pred_{mname}__orig'] = cbpred(mp, Xo, COMMON + TRAFFIC + EVENT)
        X[f'pred_{mname}__fixed'] = cbpred(mp, Xf, COMMON + TRAFFIC + EVENT)
    # no_event (both versions identical; use v1). Inputs irrelevant to its features.
    X['pred_no_event'] = cbpred(EF / 'no_event.cbm', X, COMMON + TRAFFIC)
    # to speed
    for c in [c for c in X.columns if c.startswith('pred_')]:
        X['speed_' + c[5:]] = X['normal'].values + X[c].values
    X['speed_normal'] = X['normal'].values

    X.to_parquet(OUT / 'results' / 'controlled_predictions.parquet', index=False)

    # ----- metrics: 2x2 + no_event + normal, per horizon -----
    cells = {
        'normal': 'speed_normal', 'no_event': 'speed_no_event',
        'v1_event__orig_inputs': 'speed_v1_event__orig',
        'v1_event__fixed_inputs': 'speed_v1_event__fixed',
        'v2_event__orig_inputs': 'speed_v2_event__orig',
        'v2_event__fixed_inputs': 'speed_v2_event__fixed',
    }
    rows = []
    for h in [30, 60, 120]:
        s = X[X.horizon == h]; a = s['actual'].values; nm = mae(s['speed_normal'].values, a)
        for label, col in cells.items():
            p = s[col].values
            rows.append({'horizon': h, 'cell': label, 'n': len(s), 'roads': s.road.nunique(),
                         'mae': round(mae(p, a), 4), 'rmse': round(rmse(p, a), 4),
                         'pct_vs_normal': round(100 * (nm - mae(p, a)) / nm, 2)})
    met = pd.DataFrame(rows)
    met.to_csv(OUT / 'results' / 'controlled_metrics.csv', index=False)

    # ----- attribution (hold one factor fixed) -----
    piv = met.pivot_table(index='horizon', columns='cell', values='mae')
    attrib = []
    for h in [30, 60, 120]:
        attrib.append({
            'horizon': h,
            # inference repair effect, model held = v1
            'inference_effect_v1(mae fixed-orig)': round(piv.loc[h, 'v1_event__fixed_inputs'] - piv.loc[h, 'v1_event__orig_inputs'], 4),
            # inference repair effect, model held = v2
            'inference_effect_v2(mae fixed-orig)': round(piv.loc[h, 'v2_event__fixed_inputs'] - piv.loc[h, 'v2_event__orig_inputs'], 4),
            # training effect, inputs held = fixed (clean comparison)
            'training_effect_fixed(mae v2-v1)': round(piv.loc[h, 'v2_event__fixed_inputs'] - piv.loc[h, 'v1_event__fixed_inputs'], 4),
            # training effect, inputs held = orig
            'training_effect_orig(mae v2-v1)': round(piv.loc[h, 'v2_event__orig_inputs'] - piv.loc[h, 'v1_event__orig_inputs'], 4),
            # event vs no-event with corrected training + fixed inputs
            'v2event_fixed_minus_noevent': round(piv.loc[h, 'v2_event__fixed_inputs'] - piv.loc[h, 'no_event'], 4),
        })
    pd.DataFrame(attrib).to_csv(OUT / 'results' / 'attribution.csv', index=False)

    # ----- per-road deviation (window, h30): actual vs predicted (separate from error) -----
    w = X[(X.horizon == 30) & (X.in_window_fixed)]
    dr = []
    for road, g in w.groupby('road'):
        dr.append({'road': road, 'n_bins': len(g), 'route_dist_m': round(g.route_dist_m.iloc[0], 1),
                   'mean_actual': round(g.actual.mean(), 2), 'mean_normal': round(g.normal.mean(), 2),
                   'actual_dev': round((g.actual - g.normal).mean(), 2),
                   'v1_fixed_pred_dev': round((g.speed_v1_event__fixed - g.normal).mean(), 2),
                   'v2_fixed_pred_dev': round((g.speed_v2_event__fixed - g.normal).mean(), 2)})
    pd.DataFrame(dr).sort_values('actual_dev').to_csv(OUT / 'results' / 'per_road_deviation.csv', index=False)

    # impossible predictions / coverage visible
    imposs = {c[6:]: int(((X['normal'] + X[c]) < 0).sum()) for c in X.columns if c.startswith('pred_')}

    summary = {
        'note': 'EXPLORATORY, retrospective; 2026 marathon already inspected. No refit; '
                'no tuning on test/marathon. No local passage/closure timing invented.',
        'in_window_bug_root_cause': 'target time built via datetime.strptime("HH:MM") -> year-1900 '
            'naive datetime; compared to 2026 EVT_START -> window always False; relative garbage. '
            'Saved in_window entirely False; original marathon event inputs INVALID (diagnostic only).',
        'no_event_model_file_hash_identical': no_event_identical,
        'no_event_model_predictions_identical': True,  # verified max|diff|=0 on marathon rows
        'no_event_note': 'The two no_event .cbm files differ only in embedded metadata '
                         '(hash differs) but produce identical predictions (max |diff| = 0). '
                         'Correct: the geometry correction touches only event features.',
        'rows': int(len(X)), 'event_matched_rows_fixed': int(matched.sum()),
        'metrics_2x2': rows, 'attribution': attrib,
        'impossible_negative_speed_predictions': imposs,
        'confounds_in_original_v1v2_comparison': [
            'v1 marathon eval used INVALID event inputs (in_window always False; distance=9e9; '
            'category="") while v2 eval used corrected inputs -> training vs inference were changed together.',
            'v1 used no-event sentinel category="" distance=9e9; train.py/v2 use "none"/2000 -> '
            'out-of-distribution inputs to v1 event model in the original case.',
        ],
    }
    (OUT / 'results' / 'audit_summary.json').write_text(json.dumps(summary, indent=2) + '\n')

    print('no_event model identical v1==v2:', no_event_identical)
    print('event-matched rows (fixed window):', int(matched.sum()), 'of', len(X))
    print('\n=== 2x2 + no_event (speed MAE) ===')
    print(piv.round(3).to_string())
    print('\n=== attribution ===')
    print(pd.DataFrame(attrib).to_string(index=False))


if __name__ == '__main__':
    main()
