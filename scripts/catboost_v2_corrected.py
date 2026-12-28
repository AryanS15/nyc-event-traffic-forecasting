#!/usr/bin/env python3
"""Versioned CatBoost experiment v2: incorporate the CORRECTED 2025 NYC Marathon
route into training via a geometry-only correction. Separate output folder; the
original experiment (outputs/event_forecasting) is never modified.

WHY THE ORIGINAL OMITTED IT (verified in scripts/audit + here): the frozen
matcher accepts an event only if its cemsid resolves to exactly ONE permit-area
polygon (train.py: len(areas[x])==1). The 2025 race (eid 823664) has a MULTI-area
cemsid ('3566, 0, 4990, 149, ...' spanning the whole route), so it matched no
single area and was dropped. Its single-venue 'Viewing Area'/staging permits
(category Special Event) did match (11 of 47) and are what the frozen trees saw.

CORRECTION (geometry only; established 1.5 km rule, verified in config.json):
  - Reuse the frozen examples.parquet (unchanged on disk) with all traffic /
    calendar / normal / target columns and existing event features.
  - For 2025-marathon-window rows on roads within 1.5 km of the CORRECTED 2025
    route (route_2025.geojson, provenance in route_correction_v1.json), set the
    event exposure to the race using the frozen 'nearest venue supplies features'
    rule: the race route is 0-5.4 m from the core roads, nearer than the park
    staging polygons, so it legitimately becomes the nearest exposure. This is
    NOT double-counting; provenance of the superseded Special-Event permit is kept.
  - event features: category='Athletic Race / Tour', venue='MARATHON_2025_ROUTE',
    distance=road->route metres, relative=min from 08:00 ET start, duration=event
    hours, event_count=max(existing,1). No invented local passage/closure timing;
    event-wide scheduled hours only (documented).
  - 2026 marathon is NOT in the data (after 2026-09-30) => cannot leak into train.

Then retrain MATCHED no_event + event CatBoost with the SAME seed/features/
sample budget/splits as the original. Horizons and selection metric unchanged.

Run: python3 scripts/catboost_v2_corrected.py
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
ANA = ROOT / 'outputs/cbma/marathon_analogue'
GEO = ROOT / 'outputs/cbma/geocoding'
OUT = ROOT / 'outputs/event_forecasting_v2_corrected'
(OUT / 'results').mkdir(parents=True, exist_ok=True)

RADIUS_M = 1500            # established CatBoost rule (config.json), NOT the 150 m CBMA rule
SEED = 42
COMMON = ['road', 'normal', 'dow', 'slot', 'horizon']
TRAFFIC = ['recent', 'past30', 'trend']
EVENT = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']
CATS = ['road', 'category', 'venue']
EVT_START = pd.Timestamp('2025-11-02 08:00', tz='America/New_York')
EVT_END = pd.Timestamp('2025-11-02 18:00', tz='America/New_York')
PAD = pd.Timedelta(hours=2)
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0


def main():
    df = pd.read_parquet(EF / 'examples.parquet')
    df['t'] = pd.to_datetime(df['time'])
    before = df[['category', 'venue', 'distance', 'relative', 'duration', 'event_count', 'eid']].copy()

    # corrected 2025 route -> road distances (<=1.5 km)
    r25 = T(to_ft, shape(json.loads((ANA / 'route_2025.geojson').read_text())['features'][0]['geometry']))
    rg = json.loads((GEO / 'road_links_recovered.geojson').read_text())
    exroads = set(df.road.unique())
    road_dist = {}
    for f in rg['features']:
        lid = str(f['properties']['link_id'])
        if lid not in exroads:
            continue
        d = T(to_ft, LineString(f['geometry']['coordinates'])).distance(r25) * FT2M
        if d <= RADIUS_M:
            road_dist[lid] = d

    lo, hi = (EVT_START - PAD).tz_convert('UTC'), (EVT_END + PAD).tz_convert('UTC')
    dur_min = (EVT_END - EVT_START).total_seconds() / 60.0

    # rows to correct: 2025 marathon window, matched roads
    mask = (df.t >= lo) & (df.t <= hi) & (df.road.isin(road_dist))
    idx = df.index[mask]
    provenance = []
    for i in idx:
        road = df.at[i, 'road']; dist = road_dist[road]
        existing_cat = before.at[i, 'category']; existing_eid = before.at[i, 'eid']
        existing_dist = before.at[i, 'distance']
        # frozen rule: NEAREST venue supplies features. Race route is nearer than
        # the park staging polygon for the core roads -> race wins; else keep existing.
        if not (existing_cat != 'none' and existing_dist < dist):
            rel = (df.at[i, 't'] - EVT_START.tz_convert('UTC')).total_seconds() / 60.0
            df.at[i, 'category'] = 'Athletic Race / Tour'
            df.at[i, 'venue'] = 'MARATHON_2025_ROUTE'
            df.at[i, 'distance'] = float(dist)
            df.at[i, 'relative'] = float(rel)
            df.at[i, 'duration'] = float(dur_min)
            df.at[i, 'event_count'] = int(max(before.at[i, 'event_count'], 1))
            df.at[i, 'eid'] = 'MARATHON_2025'
        provenance.append({'road': road, 'time': str(df.at[i, 'time']),
                           'prior_category': existing_cat, 'prior_eid': existing_eid,
                           'prior_distance_m': float(existing_dist),
                           'marathon_distance_m': round(dist, 1),
                           'now_category': df.at[i, 'category'], 'now_eid': df.at[i, 'eid']})
    prov = pd.DataFrame(provenance)
    prov.to_csv(OUT / 'results' / 'correction_provenance.csv', index=False)
    n_corrected = int((df.loc[idx, 'eid'] == 'MARATHON_2025').sum())
    print(f'window rows on matched roads: {len(idx)}; set to marathon race: {n_corrected}')

    # ---- matched retraining (same budget/seed/splits/sample rows) ----
    tr = df.split == 'train'; va = df.split == 'validation'; te = df.split == 'test'
    # reuse the SAME train/val sample row indices as the original for matched comparison
    tr_rows = pd.read_csv(EF / 'model_training_rows.csv')['row'].tolist()
    va_rows = pd.read_csv(EF / 'model_validation_rows.csv')['row'].tolist()
    # rows must still exist (same examples.parquet index) -> they do (we only edited cols)
    test = df[te].copy()
    tuning = []
    for name, feats in [('no_event', COMMON + TRAFFIC), ('event', COMMON + TRAFFIC + EVENT)]:
        cat = [c for c in CATS if c in feats]
        best = None; score = np.inf; best_depth = None
        for depth in [4, 6]:
            m = CatBoostRegressor(iterations=350, depth=depth, learning_rate=.08,
                                  loss_function='RMSE', random_seed=SEED, thread_count=4,
                                  verbose=False, allow_writing_files=False)
            Xtr = df.loc[tr_rows, feats].copy(); Xva = df.loc[va_rows, feats].copy()
            for c in cat:
                Xtr[c] = Xtr[c].astype(str); Xva[c] = Xva[c].astype(str)
            m.fit(Xtr, df.loc[tr_rows, 'y'], cat_features=cat,
                  eval_set=(Xva, df.loc[va_rows, 'y']), early_stopping_rounds=35)
            rmse = float(np.sqrt(np.mean((m.predict(Xva) - df.loc[va_rows, 'y'].values) ** 2)))
            tuning.append({'model': name, 'depth': depth, 'validation_rmse': rmse,
                           'iterations': m.tree_count_})
            if rmse < score:
                score, best, best_depth = rmse, m, depth
        best.save_model(str(OUT / 'results' / f'{name}.cbm'))
        Xte = test[feats].copy()
        for c in cat:
            Xte[c] = Xte[c].astype(str)
        test['pred_' + name] = best.predict(Xte)
        pd.DataFrame({'feature': feats, 'importance': best.feature_importances_}).to_csv(
            OUT / 'results' / f'{name}_importance.csv', index=False)
        print(f'{name}: depth {best_depth}, val RMSE {score:.4f}')
    test['pred_normal'] = 0.0
    test.drop(columns=['t']).to_parquet(OUT / 'results' / 'predictions.parquet', index=False)
    pd.DataFrame(tuning).to_csv(OUT / 'results' / 'tuning.csv', index=False)

    # how many TRAIN examples now carry the corrected marathon race
    train_race = int(((df.split == 'train') & (df.eid == 'MARATHON_2025')).sum())
    race_roads = sorted(df[(df.eid == 'MARATHON_2025')].road.unique())
    cfg = {'experiment': 'catboost_v2_corrected (geometry-only 2025-marathon-route correction)',
           'radius_m': RADIUS_M, 'rule_source': 'event_forecasting/config.json (1.5 km, not 150 m CBMA)',
           'route_2025_source': 'outputs/cbma/marathon_analogue/route_2025.geojson',
           'window_local': ['2025-11-02T08:00', '2025-11-02T18:00'], 'padding_hours': 2,
           'window_rows_matched': len(idx), 'rows_set_to_race': n_corrected,
           'train_examples_with_race': train_race, 'race_roads': race_roads,
           'n_race_roads': len(race_roads),
           'seed': SEED, 'horizons': [30, 60, 120], 'tuning_depths': [4, 6], 'iterations': 350,
           'reused_sample_rows': 'same model_training_rows.csv / model_validation_rows.csv as original',
           'notes': ['2026 marathon absent from data (after 2026-09-30) -> cannot leak into train/val.',
                     'nearest-venue-supplies-features rule preserved; viewing-permit provenance kept.',
                     'geometry-only correction; no new feature families; no tuning on test or 2026.']}
    (OUT / 'config.json').write_text(json.dumps(cfg, indent=2) + '\n')
    print(json.dumps({k: cfg[k] for k in ('window_rows_matched', 'rows_set_to_race',
          'train_examples_with_race', 'n_race_roads', 'race_roads')}, indent=2))


if __name__ == '__main__':
    main()
