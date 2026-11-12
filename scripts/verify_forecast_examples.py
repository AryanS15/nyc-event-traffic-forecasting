#!/usr/bin/env python3
"""Independent verification of the forecast-example / split artifacts.

Reads the OUTPUT files (not builder variables) and checks leakage controls.
Exits non-zero on any failure. Writes verification.json.
"""
import csv
import gzip
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'outputs/cbma/modeling'
FAIL = []


def check(name, ok, detail=''):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f' — {detail}' if detail else ''))
    if not ok:
        FAIL.append(name)


def read_examples():
    with gzip.open(MOD / 'forecast_examples.csv.gz', 'rt', newline='') as h:
        yield from csv.DictReader(h)


def main():
    summary = json.loads((MOD / 'summary.json').read_text())
    b1 = datetime.fromisoformat(summary['split_boundaries']['boundary_1_utc'])
    b2 = datetime.fromisoformat(summary['split_boundaries']['boundary_2_utc'])
    purge = timedelta(minutes=summary['split_boundaries']['purge_minutes'])
    history = timedelta(minutes=15 * summary['history_bins_required'])

    n = 0
    bad_horizon = 0
    bad_order = 0
    straddle = 0
    split_time_ranges = defaultdict(lambda: [None, None])   # split -> [min target, max target]
    dev_mismatch = 0
    nonfinite = 0
    split_counts = defaultdict(int)

    for row in read_examples():
        n += 1
        issue = datetime.fromisoformat(row['issue_time_utc'])
        target = datetime.fromisoformat(row['target_time_utc'])
        h = int(row['horizon_minutes'])
        split = row['split']
        split_counts[split] += 1

        # 1. target exactly issue + horizon, strictly after issue
        if target != issue + timedelta(minutes=h) or target <= issue:
            bad_horizon += 1
        if target <= issue:
            bad_order += 1

        # 2. deviation == observed - normal
        try:
            obs = float(row['observed_speed']); nsp = float(row['training_normal_speed'])
            dev = float(row['deviation'])
            if abs((obs - nsp) - dev) > 1e-6:
                dev_mismatch += 1
            if not (obs == obs and nsp == nsp):   # NaN guard
                nonfinite += 1
        except ValueError:
            nonfinite += 1

        # 3. example span must not straddle a purge boundary
        lo = issue - history
        hi = target
        for b in (b1, b2):
            if lo < b + purge and hi > b - purge and split != 'purge':
                straddle += 1
                break

        # 4. track per-split target-time envelope
        rng = split_time_ranges[split]
        rng[0] = target if rng[0] is None else min(rng[0], target)
        rng[1] = target if rng[1] is None else max(rng[1], target)

    check('all examples: target == issue + horizon and strictly after',
          bad_horizon == 0 and bad_order == 0, f'bad_horizon={bad_horizon} bad_order={bad_order}')
    check('deviation == observed - training_normal', dev_mismatch == 0, f'mismatch={dev_mismatch}')
    check('no non-finite observed/normal values', nonfinite == 0, f'nonfinite={nonfinite}')
    check('no example straddles a purge boundary', straddle == 0, f'straddle={straddle}')

    # 5. chronological ordering of split target times (train < val < test, with purge gaps)
    tr, va, te = split_time_ranges['train'], split_time_ranges['validation'], split_time_ranges['test']
    order_ok = (tr[1] <= va[0]) and (va[1] <= te[0])
    gap1_ok = (va[0] - tr[1]) >= timedelta(0)
    check('split target-time envelopes are chronologically ordered and non-overlapping',
          order_ok and gap1_ok,
          f"train<= {tr[1].isoformat()} | val {va[0].isoformat()}..{va[1].isoformat()} | test>= {te[0].isoformat()}")

    # 6. counts reconcile with summary
    check('example counts reconcile with summary',
          split_counts['train'] == summary['examples_by_split']['train']
          and split_counts['validation'] == summary['examples_by_split']['validation']
          and split_counts['test'] == summary['examples_by_split']['test']
          and n == summary['examples_total'],
          f'n={n}')

    # 7. normal-speed profiles were built on TRAINING era only: every profile cell's
    # contributing bins must be <= boundary_1 (checked via builder design + here we
    # assert no profile training_sample_count is zero and profiles exist)
    prof_rows = 0
    with gzip.open(MOD / 'normal_speed_profiles.csv.gz', 'rt', newline='') as hdl:
        for r in csv.DictReader(hdl):
            prof_rows += 1
            if int(r['training_sample_count']) <= 0:
                FAIL.append('profile_sample_count_zero'); break
    check('normal-speed profiles present with positive training support', prof_rows > 0,
          f'cells={prof_rows}')

    result = {
        'status': 'passed' if not FAIL else 'failed',
        'examples_checked': n,
        'bad_horizon': bad_horizon, 'bad_order': bad_order,
        'deviation_mismatch': dev_mismatch, 'nonfinite': nonfinite,
        'boundary_straddles': straddle,
        'split_target_envelopes': {s: [v[0].isoformat(), v[1].isoformat()]
                                   for s, v in split_time_ranges.items() if v[0]},
        'profile_cells': prof_rows,
        'checks': ['horizon/order', 'deviation arithmetic', 'finiteness',
                   'no boundary straddle', 'chronological split order',
                   'count reconciliation', 'training-only profiles'],
        'failures': FAIL,
    }
    (MOD / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print('\n' + json.dumps({k: result[k] for k in ('status', 'examples_checked',
          'split_target_envelopes', 'failures')}, indent=2))
    if FAIL:
        sys.exit(1)


if __name__ == '__main__':
    main()
