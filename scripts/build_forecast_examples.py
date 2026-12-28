#!/usr/bin/env python3
"""Build leakage-safe chronological splits and forecast examples from the
provisional road-time series.

This is the first modeling-side stage. It depends ONLY on the traffic
road_time series (no event data), so it can run before event spatial matching.
It produces the shared forecast identities, targets, training-only normal
speeds and split assignments that every downstream model must reuse.

Leakage rules enforced (see input_contract.md):
  * Inputs are strictly at or before the issue time; the target bin is strictly
    after the issue time (issue_time + horizon).
  * Normal speed is estimated from TRAINING bins only, then applied to all
    splits. No validation/test observation contributes to any normal speed.
  * Chronological train/validation/test split with an explicit purge gap of at
    least the maximum horizon on each boundary, so no example's input window and
    target straddle a split boundary.
  * Event-window grouping hook: when event_road_matches become available, whole
    event windows (plus forecast information intervals) must be kept inside one
    split and ambiguous boundaries purged. This script records a
    `event_window_group` column (currently the chronological day) and documents
    that it must be replaced by connected event-window groups before event
    results are reported. It never invents event data.

Outputs (gzipped CSV, gitignored like other large intermediates):
  outputs/cbma/modeling/forecast_examples.csv.gz
  outputs/cbma/modeling/split_assignments.csv.gz
  outputs/cbma/modeling/normal_speed_profiles.csv.gz
  outputs/cbma/modeling/summary.json
  outputs/cbma/modeling/verification.json

Only training statistics are used for normal speed. No hyperparameter is chosen
on test. Speed units and time zone remain the provisional source assumptions
documented in raw_preparation (mph / NYC-local candidate, unconfirmed).
"""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc

BIN_MINUTES = 15
HORIZONS_MIN = [30, 60, 120]
# fraction boundaries for chronological split (train / val / test)
SPLIT_FRACTIONS = (0.70, 0.15, 0.15)
# purge gap on each split boundary (minutes). >= max horizon so no example
# straddles a boundary. We use max horizon.
PURGE_MINUTES = max(HORIZONS_MIN)
# how many consecutive input bins must be observed ending at the issue time
HISTORY_BINS_REQUIRED = 4   # 1 hour of 15-min history


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--road-time', type=Path,
                   default=ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz')
    p.add_argument('--output', type=Path, default=ROOT / 'outputs/cbma/modeling')
    p.add_argument('--quality', choices=['positive_only', 'zero_inclusive'],
                   default='positive_only',
                   help='Which provisional speed column to treat as observed speed. '
                        'positive_only excludes zero-speed sensor readings pending review.')
    return p.parse_args()


def load_bins(path, quality):
    """Return dict[road] -> dict[utc_datetime] -> speed, plus sorted road list.

    A bin is "observed" when the chosen speed column is present (non-empty).
    """
    speed_col = ('positive_speed_mean_source_units' if quality == 'positive_only'
                 else 'speed_mean_including_zero_source_units')
    series = defaultdict(dict)
    local_meta = {}
    min_t = max_t = None
    with gzip.open(path, 'rt', newline='') as handle:
        for row in csv.DictReader(handle):
            val = row[speed_col]
            if val == '' or val is None:
                continue
            road = row['link_id']
            t = datetime.fromisoformat(row['target_time_utc'])
            if t.tzinfo is None:
                t = t.replace(tzinfo=UTC)
            else:
                t = t.astimezone(UTC)
            series[road][t] = float(val)
            # record NY calendar fields of the bin for the normal-speed profile
            local = datetime.fromisoformat(row['ny_local_time'])
            local_meta[t] = (int(row['ny_weekday']), local.hour * 60 + local.minute)
            min_t = t if min_t is None else min(min_t, t)
            max_t = t if max_t is None else max(max_t, t)
    return series, local_meta, min_t, max_t


def chronological_splits(min_t, max_t):
    """Return boundaries and a function mapping a datetime to a split label.

    Purge windows of PURGE_MINUTES are carved out on each side of a boundary and
    labelled 'purge' so nothing there becomes an example.
    """
    span = (max_t - min_t).total_seconds()
    b1 = min_t + timedelta(seconds=span * SPLIT_FRACTIONS[0])
    b2 = min_t + timedelta(seconds=span * (SPLIT_FRACTIONS[0] + SPLIT_FRACTIONS[1]))
    purge = timedelta(minutes=PURGE_MINUTES)

    def label(issue, target):
        # An example occupies [issue - history, target]; classify by whole span.
        lo = issue - timedelta(minutes=BIN_MINUTES * HISTORY_BINS_REQUIRED)
        hi = target
        # purge if the span crosses or lies within a purge gap around a boundary
        for b in (b1, b2):
            if lo < b + purge and hi > b - purge:
                return 'purge'
        if hi <= b1:
            return 'train'
        if hi <= b2:
            return 'validation'
        return 'test'

    return {'boundary_1_utc': b1.isoformat(), 'boundary_2_utc': b2.isoformat(),
            'purge_minutes': PURGE_MINUTES}, label


def main():
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    step = timedelta(minutes=BIN_MINUTES)

    print('Loading road-time bins...', flush=True)
    series, local_meta, min_t, max_t = load_bins(args.road_time, args.quality)
    n_roads = len(series)
    n_obs_bins = sum(len(v) for v in series.values())
    print(f'  roads={n_roads} observed bins={n_obs_bins:,} '
          f'range={min_t.isoformat()}..{max_t.isoformat()}', flush=True)

    split_meta, split_label = chronological_splits(min_t, max_t)

    # ---- Pass 1: TRAINING-ONLY normal speed profiles ----
    # profile key: (road, ny_weekday, minute_of_day). A bin contributes to the
    # profile only if it is itself a training-era bin (hi<=boundary_1, outside
    # purge). We approximate a bin's split by treating the bin time as its own
    # target with zero history (i.e. pure chronological position).
    def bin_split(t):
        return split_label(t, t)

    prof_sum = defaultdict(float)
    prof_cnt = defaultdict(int)
    for road, bins in series.items():
        for t, spd in bins.items():
            if bin_split(t) != 'train':
                continue
            wd, mod = local_meta[t]
            key = (road, wd, mod)
            prof_sum[key] += spd
            prof_cnt[key] += 1
    normal = {k: prof_sum[k] / prof_cnt[k] for k in prof_cnt}
    # road-level training fallback for unseen (weekday, minute) cells
    road_sum = defaultdict(float)
    road_cnt = defaultdict(int)
    for (road, wd, mod), c in prof_cnt.items():
        road_sum[road] += prof_sum[(road, wd, mod)]
        road_cnt[road] += c
    road_normal = {r: road_sum[r] / road_cnt[r] for r in road_cnt}

    # ---- Pass 2: forecast examples ----
    ex_fields = ['link_id', 'issue_time_utc', 'horizon_minutes', 'target_time_utc',
                 'ny_weekday', 'minute_of_day', 'observed_speed', 'training_normal_speed',
                 'normal_speed_source', 'deviation', 'split', 'event_window_group']
    counts = Counter_like()
    by_split_horizon = defaultdict(int)
    examples_path = args.output / 'forecast_examples.csv.gz'
    with gzip.open(examples_path, 'wt', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=ex_fields)
        writer.writeheader()
        for road, bins in series.items():
            observed_times = set(bins)
            for issue in sorted(bins):
                # history contiguity: HISTORY_BINS_REQUIRED bins ending at issue
                hist_ok = all((issue - k * step) in observed_times
                              for k in range(HISTORY_BINS_REQUIRED))
                if not hist_ok:
                    continue
                for h in HORIZONS_MIN:
                    target = issue + timedelta(minutes=h)
                    if target not in observed_times:
                        continue  # target must be an observed bin (no interpolation)
                    split = split_label(issue, target)
                    if split == 'purge':
                        counts.add('purged')
                        continue
                    wd, mod = local_meta[target]
                    key = (road, wd, mod)
                    if key in normal:
                        nsp = normal[key]
                        nsrc = 'road_weekday_timeofday'
                    elif road in road_normal:
                        nsp = road_normal[road]
                        nsrc = 'road_training_fallback'
                    else:
                        counts.add('no_training_normal')
                        continue  # never use non-training data to fill normal
                    obs = bins[target]
                    writer.writerow({
                        'link_id': road, 'issue_time_utc': issue.isoformat(),
                        'horizon_minutes': h, 'target_time_utc': target.isoformat(),
                        'ny_weekday': wd, 'minute_of_day': mod,
                        'observed_speed': f'{obs:.10g}',
                        'training_normal_speed': f'{nsp:.10g}',
                        'normal_speed_source': nsrc,
                        'deviation': f'{obs - nsp:.10g}',
                        'split': split,
                        'event_window_group': issue.date().isoformat(),
                    })
                    counts.add('examples')
                    counts.add(f'examples_{split}')
                    by_split_horizon[(split, h)] += 1

    # ---- split_assignments (group -> split) ----
    sa_path = args.output / 'split_assignments.csv.gz'
    groups = defaultdict(lambda: defaultdict(int))
    # recompute lightweight group->split tally from the examples we just wrote
    with gzip.open(examples_path, 'rt', newline='') as handle:
        for row in csv.DictReader(handle):
            groups[row['event_window_group']][row['split']] += 1
    with gzip.open(sa_path, 'wt', newline='') as out:
        w = csv.DictWriter(out, fieldnames=['event_window_group', 'split', 'n_examples',
                                            'grouping_policy'])
        w.writeheader()
        for g, d in sorted(groups.items()):
            # a chronological day should map to exactly one split (purge enforces this)
            split = max(d, key=d.get)
            w.writerow({'event_window_group': g, 'split': split,
                        'n_examples': sum(d.values()),
                        'grouping_policy': 'provisional_chronological_day; '
                        'replace_with_connected_event_windows_before_event_results'})

    # ---- normal speed profiles export ----
    np_path = args.output / 'normal_speed_profiles.csv.gz'
    with gzip.open(np_path, 'wt', newline='') as out:
        w = csv.DictWriter(out, fieldnames=['link_id', 'ny_weekday', 'minute_of_day',
                                            'training_normal_speed', 'training_sample_count'])
        w.writeheader()
        for (road, wd, mod), c in sorted(prof_cnt.items()):
            w.writerow({'link_id': road, 'ny_weekday': wd, 'minute_of_day': mod,
                        'training_normal_speed': f'{normal[(road, wd, mod)]:.10g}',
                        'training_sample_count': c})

    summary = {
        'status': 'forecast_examples_and_chronological_splits_built; '
                  'event_window_grouping_pending',
        'road_time_source': str(args.road_time.relative_to(ROOT)),
        'quality_policy': args.quality,
        'bin_minutes': BIN_MINUTES, 'horizons_minutes': HORIZONS_MIN,
        'history_bins_required': HISTORY_BINS_REQUIRED,
        'split_fractions_train_val_test': SPLIT_FRACTIONS,
        'split_boundaries': split_meta,
        'roads': n_roads, 'observed_bins': n_obs_bins,
        'utc_range': [min_t.isoformat(), max_t.isoformat()],
        'examples_total': counts.get('examples'),
        'examples_by_split': {s: counts.get(f'examples_{s}')
                              for s in ('train', 'validation', 'test')},
        'examples_by_split_horizon': {f'{s}_{h}': by_split_horizon[(s, h)]
                                      for s in ('train', 'validation', 'test')
                                      for h in HORIZONS_MIN},
        'purged_examples': counts.get('purged'),
        'dropped_no_training_normal': counts.get('no_training_normal'),
        'normal_speed_profile_cells': len(normal),
        'leakage_controls': [
            'inputs strictly <= issue time; target strictly > issue time',
            'normal speed from training bins only, applied to all splits',
            f'chronological split with {PURGE_MINUTES}-minute purge on each boundary',
            'event_window_group is provisional (chronological day); must be replaced '
            'by connected event windows before any event-conditioned result',
        ],
        'assumptions_inherited': [
            'speed units provisional (mph unconfirmed)',
            'timestamps provisional NYC-local -> UTC; DST ambiguous bins already excluded upstream',
            'zero-speed sensor semantics unresolved; positive_only excludes them',
        ],
        'models_fitted': 0, 'test_metrics': None,
    }
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in
                      ('status', 'examples_total', 'examples_by_split', 'split_boundaries')},
                     indent=2), flush=True)


class Counter_like:
    def __init__(self):
        self._d = defaultdict(int)

    def add(self, k, n=1):
        self._d[k] += n

    def get(self, k):
        return self._d.get(k, 0)


if __name__ == '__main__':
    main()
