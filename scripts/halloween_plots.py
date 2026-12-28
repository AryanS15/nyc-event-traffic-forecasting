#!/usr/bin/env python3
"""Halloween case study plots: actual vs normal vs CBMA per covered road, with
the event window (and the parade-corridor dead-sensor roads) marked.

Plots a representative panel: the roads nearest the parade route (to show they
are dead / have no data), plus a spread of covered roads by forecast error.
Run: python3 scripts/halloween_plots.py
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
HAL = ROOT / 'outputs/cbma/halloween'
NY = ZoneInfo('America/New_York')
EVENT_START = datetime(2026, 10, 31, 19, 0, tzinfo=NY)
EVENT_END = datetime(2026, 10, 31, 23, 0, tzinfo=NY)


def main():
    # observed series (from prepared bins) per road
    obs = defaultdict(list)
    with gzip.open(HAL / 'prepared/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            v = row['positive_speed_mean_source_units']
            if v == '':
                continue
            t = datetime.fromisoformat(row['target_time_utc']).astimezone(NY)
            obs[row['link_id']].append((t, float(v)))
    for r in obs:
        obs[r].sort()

    # 30-min horizon predictions per road (normal; cbma equals normal here)
    pred = defaultdict(list)
    names = {}
    with gzip.open(HAL / 'forecast_predictions.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['horizon_minutes'] != '30':
                continue
            t = datetime.fromisoformat(row['target_time_utc']).astimezone(NY)
            pred[row['link_id']].append((t, float(row['normal_pred_mph']),
                                         float(row['cbma_pred_mph']),
                                         float(row['actual_speed_mph'])))
    for r in pred:
        pred[r].sort()

    match = json.loads((HAL / 'halloween_match.json').read_text())
    nearest = [d['link_id'] for d in match['nearest_roads'][:3]]   # parade-corridor roads (dead)

    # per-road MAE for choosing a spread of covered roads
    road_mae = {}
    with (HAL / 'metrics_by_road.csv').open() as f:
        for row in csv.DictReader(f):
            if row['model'] == 'normal':
                road_mae[row['link_id']] = float(row['mae_mph'])
    covered = sorted(road_mae, key=lambda r: road_mae[r])
    pick = [covered[0], covered[len(covered) // 2], covered[-1]]   # best / median / worst

    panels = [('parade-corridor nearest (DEAD sensor, no valid data)', nearest[0]),
              ('best-covered road (low MAE)', pick[0]),
              ('median-covered road', pick[1]),
              ('worst-covered road (high MAE)', pick[2])]

    fig, axes = plt.subplots(len(panels), 1, figsize=(11, 4 * len(panels)), sharex=True)
    for ax, (title, road) in zip(axes, panels):
        o = obs.get(road, [])
        p = pred.get(road, [])
        if o:
            ax.plot([t for t, _ in o], [v for _, v in o], color='0.35', lw=1.2,
                    marker='.', ms=3, label='actual (observed 15-min)')
        if p:
            ax.plot([t for t, *_ in p], [n for _, n, _, _ in p], color='tab:blue',
                    lw=1.0, label='normal-speed forecast (30 min)')
            ax.plot([t for t, *_ in p], [c for _, _, c, _ in p], color='tab:red',
                    lw=1.0, ls='--', label='CBMA forecast (30 min)')
        ax.axvspan(EVENT_START, EVENT_END, color='orange', alpha=0.15,
                   label='parade window (19:00-23:00)')
        if not o:
            ax.text(0.5, 0.5, 'NO VALID SPEED DATA (dead sensor / STATUS -101)',
                    transform=ax.transAxes, ha='center', va='center', color='firebrick', fontsize=11)
        mae = road_mae.get(road)
        ax.set_title(f'{title}: link {road}' + (f'  (MAE {mae:.2f} mph)' if mae is not None else ''),
                     fontsize=10)
        ax.set_ylabel('speed (mph)')
        ax.legend(fontsize=7, loc='upper right')
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%m-%d %H:%M', tz=NY))
    axes[-1].set_xlabel('time (America/New_York)')
    fig.suptitle('NYC Halloween 2026 case study — actual vs normal vs CBMA (CBMA==normal: '
                 'no parade road match)', fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.99))
    fig.savefig(HAL / 'halloween_road_forecasts.png', dpi=140)
    print('wrote halloween_road_forecasts.png (panels:',
          [p[1] for p in panels], ')')


if __name__ == '__main__':
    main()
