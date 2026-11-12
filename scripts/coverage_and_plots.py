#!/usr/bin/env python3
"""Stage 3 + plots: usable-overlap coverage assessment and baseline plots.

Reports (from the finalized, labeled examples and occurrence matches):
  * distinct events, venues/locations, categories, roads with valid traffic
    coverage that are event-associated;
  * coverage counts before / during / after event windows on measured roads;
  * unmatched and low-confidence cases;
  * how the 100 usable + 10 intermittent roads are handled.
Plots:
  * metrics_mae_rmse.png  (MAE & RMSE by horizon x cohort x model)
  * event_vs_ordinary_deviation.png (observed-normal deviation distributions)
Run: python3 scripts/coverage_and_plots.py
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
MOD = ROOT / 'outputs/cbma/modeling'
GEO = ROOT / 'outputs/cbma/geocoding'
EVP = ROOT / 'outputs/cbma/event_preparation'


def main():
    # ---- occurrence-road matches (150m) ----
    matched_occ = set(); matched_events = set(); matched_roads = set()
    etypes = defaultdict(int); road_occ = defaultdict(set)
    with gzip.open(MOD / 'event_road_occurrence_matches.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            matched_occ.add(row['occurrence_id']); matched_events.add(row['event_id'])
            matched_roads.add(row['link_id']); etypes[row['event_type']] += 1
            road_occ[row['link_id']].add(row['occurrence_id'])

    # ---- geometry/venue coverage + low confidence from geocoding ----
    conf = defaultdict(int); venues = set()
    with gzip.open(GEO / 'event_location_matches.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            conf[row['confidence']] += 1
            venues.add(row['geometry_id'])

    # unmatched / unresolved locations
    unresolved = 0
    up = GEO / 'unresolved_or_partial_events.csv'
    if up.exists():
        with up.open() as f:
            unresolved = sum(1 for _ in f) - 1

    # ---- per-road coverage classes (measured) ----
    road_ex = defaultdict(int); road_event = defaultdict(int)
    with gzip.open(MOD / 'forecast_examples_labeled.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            road_ex[row['link_id']] += 1
            if row['event_associated'] == 'True':
                road_event[row['link_id']] += 1
    mx = max(road_ex.values())
    intermittent = sorted(r for r, c in road_ex.items() if c < 0.5 * mx)
    usable = sorted(r for r, c in road_ex.items() if c >= 0.5 * mx)

    # ---- before / during / after coverage (test only, event roads) ----
    # For each attached occurrence window on a road, count observed example-bins
    # in [start-2h, start) (before), [start,end] (during), (end, end+2h] (after).
    # Uses labeled examples (target_time) as the observation grid.
    occ_windows = []  # (link_id, start, end)
    with gzip.open(MOD / 'event_road_occurrence_matches.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            occ_windows.append((row['link_id'],
                                datetime.fromisoformat(row['window_start_utc']),
                                datetime.fromisoformat(row['window_end_utc'])))
    # index observed target bins per road (test cohort) for a tractable scan
    road_bins = defaultdict(set)
    with gzip.open(MOD / 'forecast_examples_labeled.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['split'] != 'test':
                continue
            road_bins[row['link_id']].add(datetime.fromisoformat(row['target_time_utc']))
    two_h = timedelta(hours=2)
    phase = {'before': 0, 'during': 0, 'after': 0}
    windows_with_test_bins = 0
    for lid, s, e in occ_windows:
        bins = road_bins.get(lid)
        if not bins:
            continue
        b = d = a = 0
        for t in bins:
            if s - two_h <= t < s:
                b += 1
            elif s <= t <= e:
                d += 1
            elif e < t <= e + two_h:
                a += 1
        if b or d or a:
            windows_with_test_bins += 1
            phase['before'] += b; phase['during'] += d; phase['after'] += a

    report = {
        'measured_roads_total': len(road_ex),
        'roads_event_associated': sum(1 for r in road_event if road_event[r] > 0),
        'roads_with_attached_occurrence_150m': len(matched_roads),
        'usable_roads_ge_50pct_coverage': len(usable),
        'intermittent_roads_lt_50pct_coverage': len(intermittent),
        'intermittent_road_ids': intermittent,
        'distinct_matched_events': len(matched_events),
        'distinct_matched_occurrences': len(matched_occ),
        'distinct_matched_venues_geometries': len({r for r in road_occ}),
        'event_type_match_counts': dict(sorted(etypes.items(), key=lambda x: -x[1])),
        'geocoding_confidence_counts': dict(conf),
        'distinct_venue_geometries_coordinated': len(venues),
        'unresolved_or_partial_location_rows': unresolved,
        'before_during_after_test_bin_counts': phase,
        'occurrence_windows_with_test_bins': windows_with_test_bins,
        'coverage_caveats': [
            'Monitored network is sparse (110 measured roads) vs city-wide events; '
            'only events near a monitored road can be assessed.',
            'Intermittent roads kept (not zero-filled); missing readings are absent bins, '
            'not zero speed. Legitimate slowdowns retained (positive speeds kept).',
            'Proximity is association, not confirmed impact.',
        ],
    }
    (MOD / 'coverage_summary.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in (
        'measured_roads_total', 'roads_event_associated',
        'usable_roads_ge_50pct_coverage', 'intermittent_roads_lt_50pct_coverage',
        'distinct_matched_events', 'distinct_matched_occurrences',
        'before_during_after_test_bin_counts')}, indent=2))

    # ---- PLOTS ----
    metrics = json.loads((MOD / 'metrics.json').read_text())
    mm = metrics['micro_metrics']
    # MAE by horizon x cohort x model
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    cohorts = ['ordinary', 'event']
    horizons = ['30', '60', '120']
    width = 0.2
    for ax, metric in zip(axes, ('mae_mph', 'rmse_mph')):
        x = range(len(horizons))
        for i, (cohort, model) in enumerate([('ordinary', 'normal'), ('ordinary', 'cbma'),
                                             ('event', 'normal'), ('event', 'cbma')]):
            vals = [next(r[metric] for r in mm if r['cohort'] == cohort
                         and str(r['horizon']) == h and r['model'] == model) for h in horizons]
            ax.bar([xi + i * width for xi in x], vals, width,
                   label=f'{cohort}/{model}')
        ax.set_xticks([xi + 1.5 * width for xi in x]); ax.set_xticklabels(horizons)
        ax.set_xlabel('horizon (min)'); ax.set_ylabel(metric.replace('_', ' '))
        ax.set_title(f'Test {metric.split("_")[0].upper()} by horizon / cohort / model')
        ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(MOD / 'metrics_mae_rmse.png', dpi=140)
    print('wrote metrics_mae_rmse.png')

    # deviation distribution event vs ordinary (test)
    devs = {'event': [], 'ordinary': []}
    with gzip.open(MOD / 'forecast_examples_labeled.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['split'] != 'test':
                continue
            devs['event' if row['event_associated'] == 'True' else 'ordinary'].append(
                float(row['deviation']))
    fig2, ax2 = plt.subplots(figsize=(8, 5))
    ax2.hist(devs['ordinary'], bins=80, range=(-40, 40), density=True, alpha=0.5, label='ordinary')
    ax2.hist(devs['event'], bins=80, range=(-40, 40), density=True, alpha=0.5, label='event-associated')
    ax2.axvline(0, color='k', lw=0.6)
    ax2.set_xlabel('observed - training_normal (mph)'); ax2.set_ylabel('density')
    ax2.set_title('Test deviation: event-associated vs ordinary (association, not causal)')
    ax2.legend()
    fig2.tight_layout(); fig2.savefig(MOD / 'event_vs_ordinary_deviation.png', dpi=140)
    print('wrote event_vs_ordinary_deviation.png')


if __name__ == '__main__':
    main()
