#!/usr/bin/env python3
"""Analogue plots: 2026 actual vs forecast A (reference) vs forecast B (reference
+ 2025 deviation), gaps preserved (NaN breaks). Also a cross-year route map.
READ ONLY; writes to outputs/cbma/marathon_analogue/.
Run: python3 scripts/analogue_plots.py
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/cbma/marathon_analogue'
STEP = timedelta(minutes=15)


def road_plots():
    data = defaultdict(dict)   # road -> target_hm -> (A, B, actual) at horizon 30
    with gzip.open(OUT / 'predictions.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['horizon_min'] != '30':
                continue
            data[row['link_id']][row['target_local']] = (
                float(row['forecastA_reference_only']), float(row['forecastB_reference_plus_dev']),
                float(row['actual_speed_mph']))
    mae = {}
    for r in csv.DictReader((OUT / 'metrics_by_road.csv').open()):
        if r['model'] == 'B_analogue' and r['horizon'] == 'all' and r['scope'] != 'all':
            mae[r['scope']] = float(r['mae_mph'])
    roads = sorted(data)
    n = len(roads)
    fig, axes = plt.subplots(n, 1, figsize=(11, 2.6 * n), sharex=True)
    if n == 1:
        axes = [axes]
    for ax, road in zip(axes, roads):
        hms = sorted(data[road])
        xs = [datetime.strptime(h, '%H:%M') for h in hms]
        # break lines across missing 15-min slots
        def series(idx):
            X, Y, prev = [], [], None
            for h in hms:
                t = datetime.strptime(h, '%H:%M')
                if prev is not None and (t - prev) > STEP + timedelta(seconds=1):
                    X.append(prev + STEP); Y.append(float('nan'))
                X.append(t); Y.append(data[road][h][idx]); prev = t
            return X, Y
        for idx, col, lbl, ls in [(2, '0.35', 'actual', '-'),
                                  (0, 'tab:blue', 'A: reference', '-'),
                                  (1, 'tab:red', 'B: reference+2025 dev', '--')]:
            X, Y = series(idx)
            ax.plot(X, Y, color=col, lw=1.1, ls=ls, marker='.' if idx == 2 else None, ms=3, label=lbl)
        ax.set_title(f'link {road}  (B MAE {mae.get(road, float("nan")):.2f} mph)', fontsize=8)
        ax.set_ylabel('mph'); ax.legend(fontsize=6, loc='upper right')
    axes[-1].set_xlabel('2026-11-01 local time (targets <=14:45; lines break across missing bins)')
    fig.suptitle('2025->2026 historical analogue (EXPLORATORY): actual vs reference vs reference+2025 dev',
                 fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.995))
    fig.savefig(OUT / 'analogue_road_forecasts.png', dpi=140)
    print('wrote analogue_road_forecasts.png')


def route_map():
    r25 = json.loads((OUT / 'route_2025.geojson').read_text())['features'][0]['geometry']['coordinates']
    r26 = json.loads((OUT / 'route_2026_verified.geojson').read_text())['features'][0]['geometry']['coordinates']
    links = {str(f['properties']['link_id']): f['geometry']['coordinates']
             for f in json.loads((ROOT / 'outputs/cbma/geocoding/road_links_recovered.geojson').read_text())['features']}
    cand = set(json.loads((OUT / 'cross_year_summary.json').read_text())['eligible_candidates'])
    fig, ax = plt.subplots(figsize=(10, 12))
    for lid, c in links.items():
        ax.plot([p[0] for p in c], [p[1] for p in c], color='0.85', lw=0.6, zorder=1)
    for lid in cand:
        c = links[lid]
        ax.plot([p[0] for p in c], [p[1] for p in c], color='tab:green', lw=2.4, zorder=5,
                label='eligible candidate road' if lid == sorted(cand)[0] else None)
    ax.plot([p[0] for p in r26], [p[1] for p in r26], color='black', lw=1.8, zorder=6, label='2026 course (official)')
    ax.plot([p[0] for p in r25], [p[1] for p in r25], color='tab:red', lw=1.2, ls='--', zorder=7, label='2025 course (analogue)')
    # zoom Bronx inset note
    ax.set_title('Marathon routes 2025 (red dashed) vs 2026 (black) + eligible candidate roads (green)\n'
                 'differ only in the Bronx micro-reroute; no candidate road is in the Bronx', fontsize=9)
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude'); ax.set_aspect('equal'); ax.legend(fontsize=7, loc='lower left')
    fig.tight_layout(); fig.savefig(OUT / 'routes_2025_2026_map.png', dpi=140)
    print('wrote routes_2025_2026_map.png')


if __name__ == '__main__':
    route_map(); road_plots()
