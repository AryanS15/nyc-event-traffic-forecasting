#!/usr/bin/env python3
"""Step 5: evaluate the trained XGBoost + CatBoost tree models (no_event, event)
on the 2026 NYC Marathon (2026-11-01), as an EXPLORATORY retrospective case.

Provenance / leakage:
  - Both tree families were trained on data ending 2026-10-01 (test max target
    2026-10-01); 2026-11-01 is entirely OUTSIDE training. Models predate the event.
  - The models did NOT learn from the actual 2025 marathon race: the race (eid
    823664) is absent from mapped_events; only its park 'Viewing Area' permits
    (category Special Event) matched some roads. The corrected route geometry was
    NOT in tree training. Documented, not assumed.

Feature construction uses the models' ESTABLISHED rules (unchanged):
  - normal = training-only road/dow/slot median (reused from CatBoost prep via the
    examples' (road,dow,slot)->normal map; road-median fallback).
  - recent/past30/trend = from 2026-11-01 positive-speed bins strictly up to issue
    time (recent = last bin; past30 = bin 2 ago; trend = recent - past30).
  - event features under the FROZEN 1.5 km rule using the supplied 2026 marathon
    record + official route; category label from NYC permit taxonomy. If the
    marathon is not within 1.5 km of a road, event_count=0 and event features take
    the models' no-event sentinel (category='', distances large) exactly as ordinary.
  - Do NOT widen the radius or alter matching to improve marathon accuracy.

Window: targets with ny_local_time <= 14:45 (export ends ~14:56). Roads selected
by geography+coverage (the 8 analogue-eligible) BEFORE inspecting errors.
Recent-traffic inputs stop at each issue time. Horizons 30/60/120.

Outputs: outputs/tree_models_xgb/marathon/ (separate).
Run: python3 scripts/tree_marathon_case.py
"""
import gzip
import csv
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import xgboost as xgb
from catboost import CatBoostRegressor
from pyproj import Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
EF = ROOT / 'outputs/event_forecasting/results'
XGBD = ROOT / 'outputs/tree_models_xgb/results'
ANA = ROOT / 'outputs/cbma/marathon_analogue'
OUT = ROOT / 'outputs/tree_models_xgb/marathon'
OUT.mkdir(parents=True, exist_ok=True)
NY = ZoneInfo('America/New_York'); UTC = timezone.utc
HAL = ROOT / 'outputs/cbma/halloween/prepared/road_time_provisional.csv.gz'

HORIZONS = [30, 60, 120]; HIST = 4; LAST_HM = '14:45'
FROZEN_RADIUS_M = 1500
CAND = ['4616220', '4616226', '4616257', '4616271', '4616318', '4616319', '4616329', '4616332']
COMMON = ['road', 'normal', 'dow', 'slot', 'horizon']; TRAFFIC = ['recent', 'past30', 'trend']
EVENT = ['category', 'venue', 'distance', 'relative', 'duration', 'event_count']
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0

# Supplied 2026 marathon (documented): Athletic Race / Tour, runners on course
# ~08:00-17:00 local 2026-11-01.
EVT_CATEGORY = 'Athletic Race / Tour'
EVT_START = datetime(2026, 11, 1, 8, 0, tzinfo=NY)
EVT_END = datetime(2026, 11, 1, 17, 0, tzinfo=NY)
EVT_DURATION_H = (EVT_END - EVT_START).total_seconds() / 3600.0


def normal_map():
    """(road,dow,slot)->normal and road->median, from the examples (training-only
    normal already embedded per example)."""
    df = pd.read_parquet(EF / 'examples.parquet', columns=['road', 'dow', 'slot', 'normal', 'split'])
    tr = df[df.split == 'train']
    m = tr.groupby(['road', 'dow', 'slot']).normal.median()
    rmed = tr.groupby('road').normal.median()
    return m.to_dict(), rmed.to_dict()


def main():
    nmap, rmed = normal_map()
    # marathon route distance per candidate road (frozen 1.5 km), using official 2026 route
    route = shape(json.loads((ANA / 'route_2026_verified.geojson').read_text())['features'][0]['geometry'])
    route_ft = T(to_ft, route)
    linkgeom = {str(f['properties']['link_id']): T(to_ft, LineString(f['geometry']['coordinates']))
                for f in json.loads((ROOT / 'outputs/cbma/geocoding/road_links_recovered.geojson').read_text())['features']}
    road_dist = {lid: (linkgeom[lid].distance(route_ft) * FT2M if lid in linkgeom else 9e9) for lid in CAND}

    # Nov-1-2026 positive-speed bins per road
    obs = defaultdict(dict)
    for row in csv.DictReader(gzip.open(HAL, 'rt')):
        if row['link_id'] in CAND and row['ny_local_time'].startswith('2026-11-01'):
            v = row['positive_speed_mean_source_units']
            if v:
                obs[row['link_id']][row['ny_local_time'][11:16]] = float(v)

    step = timedelta(minutes=15)
    rows = []
    for road in CAND:
        series = obs[road]
        times = sorted(series)
        tset = set(times)
        dist = road_dist[road]
        matched = dist <= FROZEN_RADIUS_M
        for issue_hm in times:
            ih = datetime.strptime(issue_hm, '%H:%M')
            if not all(((ih - k * step).strftime('%H:%M')) in tset for k in range(HIST)):
                continue
            recent = series[issue_hm]
            past30 = series[(ih - 2 * step).strftime('%H:%M')]
            trend = recent - past30
            for h in HORIZONS:
                tt = ih + timedelta(minutes=h); thm = tt.strftime('%H:%M')
                if thm > LAST_HM or thm not in series:
                    continue
                dow = 6  # 2026-11-01 is Sunday
                slot = tt.hour * 4 + tt.minute // 15
                normal = nmap.get((road, dow, slot), rmed.get(road, np.nan))
                if not np.isfinite(normal):
                    continue
                actual = series[thm]
                # event features (frozen rule): relative minutes from event start to target
                tt_utc = tt.replace(tzinfo=NY).astimezone(UTC)
                relative = (tt.replace(tzinfo=NY) - EVT_START).total_seconds() / 60.0
                in_window = EVT_START - timedelta(hours=2) <= tt.replace(tzinfo=NY) <= EVT_END + timedelta(hours=2)
                if matched and in_window:
                    ev = dict(category=EVT_CATEGORY, venue='MARATHON_2026', distance=dist,
                              relative=relative, duration=EVT_DURATION_H, event_count=1)
                else:
                    ev = dict(category='', venue='', distance=9e9, relative=0.0,
                              duration=0.0, event_count=0)
                rows.append(dict(road=road, issue_local=issue_hm, target_local=thm, horizon=h,
                                 normal=normal, dow=dow, slot=slot, recent=recent, past30=past30,
                                 trend=trend, actual=actual, y=actual - normal,
                                 marathon_matched=matched, in_window=in_window, **ev))
    X = pd.DataFrame(rows)
    if X.empty:
        raise SystemExit('no case-study rows')

    # predict with both families, both variants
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

    preds = {}
    for variant, feats in [('no_event', COMMON + TRAFFIC), ('event', COMMON + TRAFFIC + EVENT)]:
        cb = CatBoostRegressor(); cb.load_model(str(EF / f'{variant}.cbm'))
        preds[f'catboost_{variant}'] = cb.predict(cat_prep(X, feats))
        xm = xgb.XGBRegressor(enable_categorical=True); xm.load_model(str(XGBD / f'{variant}.json'))
        preds[f'xgboost_{variant}'] = xm.predict(xgb_prep(X, feats))
    for k, v in preds.items():
        X['pred_' + k] = v
    X['pred_normal'] = 0.0

    # ---- convert all model predictions to SPEED space for identical-observation
    # comparison (actual speed). tree/normal preds are deviations on the trees'
    # normal; add trees' normal. Analogue forecastB is already a speed (its own
    # 2026-Sunday reference), merged directly by (road, target_local, horizon). ----
    for k in list(preds) + ['normal']:
        X['speed_' + k] = X['normal'].values + X['pred_' + k].values
    ana = pd.read_csv(gzip.open(ANA / 'predictions.csv.gz', 'rt')) if (ANA / 'predictions.csv.gz').exists() else None
    X['speed_analogue'] = np.nan
    X['speed_analogue_ref'] = np.nan
    if ana is not None:
        amap = {(str(r.link_id), r.target_local, int(r.horizon_min)): r.forecastB_reference_plus_dev
                for r in ana.itertuples()}
        rmap = {(str(r.link_id), r.target_local, int(r.horizon_min)): r.forecastA_reference_only
                for r in ana.itertuples()}
        X['speed_analogue'] = [amap.get((r.road, r.target_local, r.horizon), np.nan) for r in X.itertuples()]
        X['speed_analogue_ref'] = [rmap.get((r.road, r.target_local, r.horizon), np.nan) for r in X.itertuples()]

    X.to_parquet(OUT / 'marathon_predictions.parquet', index=False)

    # metrics on predicted SPEED vs actual speed (identical observations)
    speed_models = ['speed_normal', 'speed_analogue_ref', 'speed_analogue'] + ['speed_' + k for k in preds]
    speed_models = [c for c in speed_models if c in X.columns]
    out = []
    for h in HORIZONS:
        s = X[X.horizon == h]
        for mdl in speed_models:
            p = s[mdl].values; a = s['actual'].values; ok = np.isfinite(p)
            if ok.sum() == 0:
                continue
            out.append({'horizon': h, 'model': mdl.replace('speed_', ''), 'n': int(ok.sum()),
                        'mae': float(np.mean(np.abs(p[ok] - a[ok]))),
                        'rmse': float(np.sqrt(np.mean((p[ok] - a[ok]) ** 2)))})
    perroad = []
    for road in CAND:
        s = X[X.road == road]
        for mdl in speed_models:
            p = s[mdl].values; a = s['actual'].values; ok = np.isfinite(p)
            if ok.sum():
                perroad.append({'road': road, 'model': mdl.replace('speed_', ''), 'n': int(ok.sum()),
                                'mae': float(np.mean(np.abs(p[ok] - a[ok])))})
    pd.DataFrame(out).to_csv(OUT / 'marathon_metrics.csv', index=False)
    pd.DataFrame(perroad).to_csv(OUT / 'marathon_metrics_by_road.csv', index=False)

    matched_roads = sorted(set(X[X.marathon_matched].road))
    summary = {
        'experiment': 'tree-model marathon case (EXPLORATORY, retrospective)',
        'models_predate_event': True, 'tree_test_max_target': '2026-10-01',
        'models_learned_from_2025_marathon_race': False,
        'note_2025_learning': 'Trees used 1.5km park-staging matching; the actual race '
            '(eid 823664) is absent from mapped_events. Only its Special-Event viewing '
            'permits matched some roads. Corrected route NOT in tree training.',
        'frozen_radius_m': FROZEN_RADIUS_M, 'event_category_supplied': EVT_CATEGORY,
        'candidate_roads': CAND, 'marathon_matched_roads_within_1500m': matched_roads,
        'road_distances_m': {k: round(v, 1) for k, v in road_dist.items()},
        'window_local': '2026-11-01 targets <= 14:45 (export ends ~14:56)',
        'metrics_by_horizon': out,
        'event_minus_noevent_by_family': {},
        'caveats': ['Exploratory; 2026 already inspected. One event -> no generalization. '
                    'Associations not causal. Adjacent OPEN highways, not the closed deck. '
                    'Radius/matching unchanged; no accuracy-driven tuning. Analogue/schedule '
                    'use NO recent traffic, unlike the recent-traffic tree variants.'],
    }
    md = pd.DataFrame(out)
    for fam in ['catboost', 'xgboost']:
        d = {}
        for h in HORIZONS:
            ev = md[(md.horizon == h) & (md.model == f'{fam}_event')]['mae']
            ne = md[(md.horizon == h) & (md.model == f'{fam}_no_event')]['mae']
            if len(ev) and len(ne):
                d[str(h)] = round(float(ev.iloc[0] - ne.iloc[0]), 4)
        summary['event_minus_noevent_by_family'][fam] = d
    summary['metric_space'] = 'predicted speed (mph) vs actual speed; identical observations'
    summary['analogue_note'] = ('analogue uses its own 2026-Sunday reference (no recent '
                                'traffic); speed_analogue_ref = that reference only, '
                                'speed_analogue = reference + 2025 transferred deviation.')
    (OUT / 'marathon_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in (
        'marathon_matched_roads_within_1500m', 'road_distances_m',
        'event_minus_noevent_by_family')}, indent=2))
    print('\nmetrics by horizon (deviation MAE):')
    print(md.pivot_table(index='horizon', columns='model', values='mae').round(3).to_string())


if __name__ == '__main__':
    main()
