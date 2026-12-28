#!/usr/bin/env python3
"""v3 plots: official-route overview map + per-road actual/normal/CBMA with lines
BROKEN across missing observations (NaN gaps). READ ONLY; writes v3 PNGs.
Run: python3 scripts/marathon_plots_v3.py
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta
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
RACE_END = datetime(2026, 11, 1, 17, 0, tzinfo=NY)
STEP = timedelta(minutes=15)


def overview():
    route = json.loads((OUT / 'marathon_route_official.geojson').read_text())['features'][0]['geometry']['coordinates']
    links = {str(f['properties']['link_id']): f['geometry']['coordinates']
             for f in json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']}
    rel = {r['link_id']: (r['relationship'], r['coverage_class'], float(r['distance_m']))
           for r in csv.DictReader((OUT / 'candidate_links_v3.csv').open())}
    fig, ax = plt.subplots(figsize=(10, 12))
    for lid, coords in links.items():
        relationship, cov, dist = rel.get(lid, ('far', '', 9e9))
        if dist > 1000:
            ax.plot([c[0] for c in coords], [c[1] for c in coords], color='0.82', lw=0.7, zorder=1)
    style = {'race_infrastructure': ('red', 3.0),
             'adjacent_highway_status_UNKNOWN': ('tab:orange', 2.2),
             'on_surface_status_UNKNOWN': ('purple', 2.2),
             'nearby_<=150m': ('gold', 2.0), 'nearby_<=500m': ('tab:green', 1.6),
             'nearby_<=1000m': ('tab:blue', 1.4)}
    seen = set()
    for lid, coords in links.items():
        relationship, cov, dist = rel.get(lid, ('far', '', 9e9))
        if dist > 1000:
            continue
        col, lw = style.get(relationship, ('0.5', 1.0)); dead = cov == 'dead_all_zero'
        tag = relationship + ('|D' if dead else '')
        lbl = (relationship[:30] + (' (dead)' if dead else '')) if tag not in seen else None
        seen.add(tag)
        ax.plot([c[0] for c in coords], [c[1] for c in coords], color=col, lw=lw,
                ls=':' if dead else '-', zorder=4, label=lbl)
    ax.plot([c[0] for c in route], [c[1] for c in route], color='black', lw=2.2, zorder=6,
            label='official 2026 course (42.37 km)')
    ax.scatter(route[0][0], route[0][1], marker='o', s=70, color='lime', edgecolor='k', zorder=7, label='start')
    ax.scatter(route[-1][0], route[-1][1], marker='s', s=70, color='magenta', edgecolor='k', zorder=7, label='finish')
    ax.set_title('NYC Marathon 2026 OFFICIAL route vs monitored speed links\n'
                 'dotted = dead sensor; orange = adjacent highway (closure status UNKNOWN)', fontsize=9)
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude'); ax.set_aspect('equal'); ax.legend(fontsize=7, loc='lower left')
    fig.tight_layout(); fig.savefig(OUT / 'overview_map_v3.png', dpi=140); print('wrote overview_map_v3.png')


def road_plots():
    # 30-min horizon series per road
    data = defaultdict(dict)
    with gzip.open(OUT / 'marathon_predictions_v3.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['horizon_minutes'] != '30':
                continue
            t = datetime.fromisoformat(row['target_time_utc']).astimezone(NY)
            data[row['link_id']][t] = (float(row['normal_pred_mph']), float(row['cbma_pred_mph']),
                                       float(row['actual_speed_mph']))
    mae = {r['scope']: float(r['mae_mph']) for r in csv.DictReader((OUT / 'marathon_metrics_v3.csv').open())
           if r['model'] == 'normal' and r['horizon'] == 'all' and r['scope'] != 'all'}
    roads = sorted(mae, key=lambda r: mae[r]); pick = [roads[0], roads[len(roads) // 2], roads[-1]]

    def broken(series_times, vals_map, idx):
        """Insert NaN where consecutive 30-min-horizon target bins are not contiguous."""
        xs, ys = [], []
        prev = None
        for t in series_times:
            if prev is not None and (t - prev) > STEP + timedelta(seconds=1):
                xs.append(prev + STEP); ys.append(float('nan'))   # gap break
            xs.append(t); ys.append(vals_map[t][idx]); prev = t
        return xs, ys

    fig, axes = plt.subplots(len(pick), 1, figsize=(11, 4 * len(pick)), sharex=True)
    for ax, road in zip(axes, pick):
        times = sorted(data[road])
        for idx, (col, lbl, ls) in [(2, ('0.35', 'actual', '-')),
                                    (0, ('tab:blue', 'normal (30m)', '-')),
                                    (1, ('tab:red', 'CBMA (30m)', '--'))]:
            xs, ys = broken(times, data[road], idx)
            ax.plot(xs, ys, color=col, lw=1.1, ls=ls, marker='.' if idx == 2 else None, ms=3, label=lbl)
        ax.axvspan(RACE_START, RACE_END, color='orange', alpha=0.12, label='runners on course ~08:00-17:00')
        ax.set_title(f'link {road}  (MAE {mae[road]:.2f} mph; CBMA==normal: event matched but R3 zero adj)', fontsize=9)
        ax.set_ylabel('speed (mph)'); ax.legend(fontsize=7, loc='upper right')
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%H:%M', tz=NY))
    axes[-1].set_xlabel('2026-11-01 local; data ends ~14:56 (lines break across missing bins)')
    fig.suptitle('Marathon case study v3 — event supplied, adjustment 0 (R3); nearby OPEN highways', fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.99)); fig.savefig(OUT / 'marathon_road_forecasts_v3.png', dpi=140)
    print('wrote marathon_road_forecasts_v3.png (panels:', pick, ')')


if __name__ == '__main__':
    overview(); road_plots()
