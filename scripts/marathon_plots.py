#!/usr/bin/env python3
"""Marathon case-study plots: corrected-route overview map + per-road actual vs
normal vs CBMA (restricted window). READ ONLY; writes PNGs to the feasibility dir.
Run: python3 scripts/marathon_plots.py
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
NY = ZoneInfo('America/New_York')
RACE_START = datetime(2026, 11, 1, 8, 0, tzinfo=NY)
RACE_END = datetime(2026, 11, 1, 16, 0, tzinfo=NY)

# corrected route (same as marathon_feasibility_v2.py)
ROUTE = [(-74.04470, 40.60620), (-74.04030, 40.60640), (-74.03350, 40.60660),
         (-74.02700, 40.61050), (-74.02270, 40.61520), (-74.02150, 40.62800),
         (-74.02040, 40.64010), (-74.00500, 40.66400), (-73.98780, 40.68650),
         (-73.95640, 40.69500), (-73.95300, 40.71870), (-73.95050, 40.73720),
         (-73.95410, 40.74430), (-73.95410, 40.74600), (-73.95410, 40.75170),
         (-73.95980, 40.75660), (-73.96450, 40.75820), (-73.95200, 40.77800),
         (-73.93360, 40.80310), (-73.92930, 40.80870), (-73.92560, 40.80850),
         (-73.92680, 40.81130), (-73.92740, 40.81320), (-73.92490, 40.81420),
         (-73.92730, 40.81210), (-73.93170, 40.81090), (-73.93470, 40.81000),
         (-73.93730, 40.80600), (-73.94350, 40.79560), (-73.95300, 40.78200),
         (-73.95880, 40.76910), (-73.97200, 40.76400), (-73.97340, 40.76800)]


def overview_map():
    links = {str(f['properties']['link_id']): f['geometry']['coordinates']
             for f in json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']}
    rel = {r['link_id']: (r['relationship'], r['coverage_class'], float(r['distance_m']))
           for r in csv.DictReader((OUT / 'candidate_links_v2.csv').open())}
    fig, ax = plt.subplots(figsize=(10, 12))
    for lid, coords in links.items():
        relationship, cov, dist = rel.get(lid, ('far', '', 9e9))
        if dist > 1000:
            ax.plot([c[0] for c in coords], [c[1] for c in coords], color='0.82', lw=0.7, zorder=1)
    style = {'race_infrastructure_bridge_candidate': ('red', 3.0),
             'parallel_or_under_highway_grade_separated<=50m': ('tab:orange', 2.2),
             'nearby_<=150m': ('gold', 2.0), 'nearby_<=500m': ('tab:green', 1.6),
             'nearby_<=1000m': ('tab:blue', 1.4)}
    seen = set()
    for lid, coords in links.items():
        relationship, cov, dist = rel.get(lid, ('far', '', 9e9))
        if dist > 1000:
            continue
        col, lw = style.get(relationship, ('0.5', 1.0))
        dead = cov == 'dead_all_zero'
        tag = relationship + ('|D' if dead else '')
        lbl = (relationship.replace('_', ' ')[:36] + (' (dead)' if dead else '')) if tag not in seen else None
        seen.add(tag)
        ax.plot([c[0] for c in coords], [c[1] for c in coords], color=col, lw=lw,
                ls=':' if dead else '-', zorder=4, label=lbl)
    ax.plot([c[0] for c in ROUTE], [c[1] for c in ROUTE], color='black', lw=2.5, zorder=6,
            label='2026 route (corrected, approx)')
    ax.scatter(ROUTE[0][0], ROUTE[0][1], marker='o', s=70, color='lime', edgecolor='k', zorder=7, label='start SI')
    ax.scatter(ROUTE[-1][0], ROUTE[-1][1], marker='s', s=70, color='magenta', edgecolor='k', zorder=7, label='finish CP')
    # highlight the corrected Bronx segment
    bx = ROUTE[19:27]
    ax.plot([c[0] for c in bx], [c[1] for c in bx], color='purple', lw=4, alpha=0.5, zorder=5,
            label='2026 Bronx change')
    ax.set_title('NYC Marathon 2026 (corrected route) vs monitored speed links\n'
                 'dotted = dead sensor; orange = grade-separated highway (status uncertain, not race deck)',
                 fontsize=9)
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude'); ax.set_aspect('equal')
    ax.legend(fontsize=7, loc='lower left')
    fig.tight_layout(); fig.savefig(OUT / 'overview_map_v2.png', dpi=140)
    print('wrote overview_map_v2.png')


def road_plots():
    pred = defaultdict(lambda: defaultdict(dict))   # road -> target -> {h: (normal,cbma,actual)}
    with gzip.open(OUT / 'marathon_predictions.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            t = datetime.fromisoformat(row['target_time_utc']).astimezone(NY)
            pred[row['link_id']][t][int(row['horizon_minutes'])] = (
                float(row['normal_pred_mph']), float(row['cbma_pred_mph']), float(row['actual_speed_mph']))
    # per-road MAE to order panels
    mae = {r['scope']: float(r['mae_mph']) for r in csv.DictReader((OUT / 'marathon_metrics_by_road_horizon.csv').open())
           if r['model'] == 'normal' and r['horizon'] == 'all' and r['scope'] != 'all'}
    roads = sorted(mae, key=lambda r: mae[r])
    pick = [roads[0], roads[len(roads) // 2], roads[-1]]   # best / median / worst
    fig, axes = plt.subplots(len(pick), 1, figsize=(11, 4 * len(pick)), sharex=True)
    for ax, road in zip(axes, pick):
        series = sorted(pred[road].items())
        times = [t for t, _ in series]
        # use 30-min horizon line for clarity
        act = [v[30][2] if 30 in v else None for _, v in series]
        nor = [v[30][0] if 30 in v else None for _, v in series]
        cb = [v[30][1] if 30 in v else None for _, v in series]
        ax.plot(times, act, color='0.35', lw=1.2, marker='.', ms=3, label='actual')
        ax.plot(times, nor, color='tab:blue', lw=1.0, label='normal (30m)')
        ax.plot(times, cb, color='tab:red', lw=1.0, ls='--', label='CBMA (30m)')
        ax.axvspan(RACE_START, RACE_END, color='orange', alpha=0.12, label='race active (approx)')
        ax.set_title(f'link {road}  (MAE {mae[road]:.2f} mph; CBMA==normal: no event match)', fontsize=9)
        ax.set_ylabel('speed (mph)'); ax.legend(fontsize=7, loc='upper right')
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%H:%M', tz=NY))
    axes[-1].set_xlabel('2026-11-01 time (America/New_York); data ends ~14:56')
    fig.suptitle('Marathon case study — nearby OPEN highways, covered window only', fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.99))
    fig.savefig(OUT / 'marathon_road_forecasts.png', dpi=140)
    print('wrote marathon_road_forecasts.png (panels:', pick, ')')


if __name__ == '__main__':
    overview_map()
    road_plots()
