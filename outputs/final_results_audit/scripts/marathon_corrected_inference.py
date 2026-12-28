"""Final audit: corrected marathon inference.

Repairs INFERENCE ONLY (no model params, no retraining) for the 2026-11-01
NYC Marathon case, fixing three defects in scripts/tree_marathon_case.py:

  1. in_window bug: strptime('%H:%M') produced a YEAR-1900 naive datetime;
     tt.replace(tzinfo=NY) was then compared to 2026 EVT_START, so
     in_window was always False and the marathon was NEVER encoded. Every
     row fell into the else-branch sentinel.
  2. Wrong no-event sentinel: script used category='', venue='',
     distance=9e9. train.py uses category='none', venue='none',
     distance=2000.
  3. Duration units: script set duration = 9.0 HOURS. train.py stores
     duration in MINUTES (end-start).total_seconds()/60.

Also drops the 8 DST-crossing examples (issue 00:45 EDT -> target 02:45
EST; true UTC gap 180 min, labeled horizon=120). The 2026 fall-back is at
02:00 local on 2026-11-01, so these violate target-issue==horizon in UTC.

Starts from the saved marathon_predictions.parquet (reuses its real
traffic features, normal, actual/y, pred_normal, pred_*_no_event,
analogue columns, and the real road distances from marathon_summary.json)
and recomputes ONLY the event-variant inputs + event predictions.
"""
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[3]
MAR = ROOT / 'outputs/tree_models_xgb/marathon'
EF_V1 = ROOT / 'outputs/event_forecasting/results'
EF_V2 = ROOT / 'outputs/event_forecasting_v2_corrected/results'
XGBD = ROOT / 'outputs/tree_models_xgb/results'
OUT = ROOT / 'outputs/final_results_audit/results'
OUT.mkdir(parents=True, exist_ok=True)

NY = ZoneInfo('America/New_York'); UTC = timezone.utc

# Ground-truth event semantics from train.py.
COMMON = ['road', 'normal', 'dow', 'slot', 'horizon']
TRAFFIC = ['recent', 'past30', 'trend']
EVENT = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']

# Marathon event definition (documented ~08:00-17:00 local 2026-11-01).
EVT_CATEGORY = 'Athletic Race / Tour'
EVT_VENUE = 'MARATHON_2026'
EVT_START = datetime(2026, 11, 1, 8, 0, tzinfo=NY)
EVT_END = datetime(2026, 11, 1, 17, 0, tzinfo=NY)
EVT_DURATION_MIN = (EVT_END - EVT_START).total_seconds() / 60.0  # MINUTES (train.py)


def local_to_utc(hm):
    """Convert 2026-11-01 local HH:MM to a correct tz-aware UTC datetime.

    Fall-back is at 02:00 local on 2026-11-01: 00:00-01:59 is EDT, >=02:00
    is EST. We never see the ambiguous repeated 01:xx more than once in the
    data, so we pick EDT (fold=0) for <02:00 and EST for >=02:00.
    """
    h, m = map(int, hm.split(':'))
    dt = datetime(2026, 11, 1, h, m, tzinfo=NY, fold=(0 if h < 2 else 1))
    return dt.astimezone(UTC)


def main():
    df = pd.read_parquet(MAR / 'marathon_predictions.parquet')
    summary = json.loads((MAR / 'marathon_summary.json').read_text())
    road_dist = {k: float(v) for k, v in summary['road_distances_m'].items()}

    n0 = len(df)

    # --- Timing audit: true UTC gap vs labeled horizon ---
    df['issue_utc'] = df['issue_local'].map(local_to_utc)
    df['target_utc'] = df['target_local'].map(local_to_utc)
    df['true_gap_min'] = (df['target_utc'] - df['issue_utc']).dt.total_seconds() / 60.0
    df['timing_ok'] = df['true_gap_min'] == df['horizon']

    excluded = df[~df['timing_ok']].copy()
    excluded_log = excluded[['road', 'issue_local', 'target_local', 'horizon',
                             'true_gap_min']].copy()
    excluded_log['reason'] = 'DST fall-back crossing: issue EDT -> target EST; true UTC gap != labeled horizon'
    excluded_log.to_csv(OUT / 'marathon_excluded_examples.csv', index=False)

    clean = df[df['timing_ok']].copy().reset_index(drop=True)

    # --- Rebuild event-variant inputs per train.py semantics ---
    # target in [start-2h, end+2h] window, in UTC.
    start_utc = EVT_START.astimezone(UTC)
    end_utc = EVT_END.astimezone(UTC)
    lo = start_utc - timedelta(hours=2)
    hi = end_utc + timedelta(hours=2)
    in_window = (clean['target_utc'] >= lo) & (clean['target_utc'] <= hi)

    # relative = (target - start) minutes (train.py). Use correct UTC target.
    relative = (clean['target_utc'] - start_utc).dt.total_seconds() / 60.0

    # All candidate roads are within 1500 m (matched), per summary.
    dist_vec = clean['road'].map(road_dist).astype(float)

    ev = clean.copy()
    # Correct no-event sentinel (train.py) everywhere first.
    ev['category'] = 'none'; ev['venue'] = 'none'
    ev['distance'] = 2000.0; ev['relative'] = 0.0
    ev['duration'] = 0.0; ev['event_count'] = 0
    # Then overwrite in-window rows with the marathon exposure.
    w = in_window.to_numpy()
    ev.loc[w, 'category'] = EVT_CATEGORY
    ev.loc[w, 'venue'] = EVT_VENUE
    ev.loc[w, 'distance'] = dist_vec[w].to_numpy()
    ev.loc[w, 'relative'] = relative[w].to_numpy()
    ev.loc[w, 'duration'] = EVT_DURATION_MIN
    ev.loc[w, 'event_count'] = 1
    ev['in_window_corrected'] = w

    # --- Predict event variant with corrected inputs for each family ---
    def cat_prep(d, feats):
        z = d[feats].copy()
        for c in ['road', 'category', 'venue']:
            if c in z:
                z[c] = z[c].astype(str)
        return z

    def xgb_prep(d, feats):
        z = d[feats].copy()
        for c in ['road', 'category', 'venue']:
            if c in z:
                z[c] = z[c].astype('category')
        return z

    feats_event = COMMON + TRAFFIC + EVENT

    # CatBoost v1 event
    cb1 = CatBoostRegressor(); cb1.load_model(str(EF_V1 / 'event.cbm'))
    ev['pred_catboost_v1_event_corrected'] = cb1.predict(cat_prep(ev, feats_event))
    # CatBoost v2 (corrected-2025-route training) event
    cb2 = CatBoostRegressor(); cb2.load_model(str(EF_V2 / 'event.cbm'))
    ev['pred_catboost_v2_event_corrected'] = cb2.predict(cat_prep(ev, feats_event))
    # XGBoost event
    xm = xgb.XGBRegressor(enable_categorical=True); xm.load_model(str(XGBD / 'event.json'))
    ev['pred_xgboost_event_corrected'] = xm.predict(xgb_prep(ev, feats_event))

    # Convert deviation preds to speeds (speed = normal + y_hat).
    for col in ['pred_catboost_v1_event_corrected',
                'pred_catboost_v2_event_corrected',
                'pred_xgboost_event_corrected']:
        ev['speed_' + col.replace('pred_', '')] = ev['normal'] + ev[col]

    ev.to_parquet(OUT / 'marathon_corrected_predictions.parquet', index=False)

    # --- Provenance summary ---
    prov = {
        'source_file': str(MAR / 'marathon_predictions.parquet'),
        'rows_in_source': int(n0),
        'rows_excluded_dst': int(len(excluded)),
        'rows_retained_clean': int(len(clean)),
        'retained_by_horizon': clean.groupby('horizon').size().to_dict(),
        'roads_retained': sorted(clean['road'].unique().tolist()),
        'in_window_corrected_rows': int(w.sum()),
        'in_window_by_horizon': ev[ev['in_window_corrected']].groupby('horizon').size().to_dict(),
        'defects_fixed': [
            'in_window year-1900 datetime bug (marathon never encoded)',
            "sentinel category ''->'none', venue ''->'none', distance 9e9->2000",
            'duration 9.0 hours -> 540.0 minutes',
            '8 DST-crossing examples excluded (true UTC gap 180 min labeled horizon=120)',
        ],
        'event_duration_min': EVT_DURATION_MIN,
    }
    (OUT / 'marathon_corrected_provenance.json').write_text(json.dumps(prov, indent=2, default=str))
    print(json.dumps(prov, indent=2, default=str))


if __name__ == '__main__':
    main()
