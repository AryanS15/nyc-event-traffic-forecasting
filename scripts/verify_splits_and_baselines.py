#!/usr/bin/env python3
"""Verify finalized splits + baseline predictions for leakage and consistency.
Reads OUTPUT files. Exits non-zero on failure. Writes verification JSON.
"""
import csv
import gzip
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'outputs/cbma/modeling'
FAIL = []


def chk(name, ok, detail=''):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f' — {detail}' if detail else ''))
    if not ok:
        FAIL.append(name)


def parse(t):
    return datetime.fromisoformat(t)


def main():
    s = json.loads((MOD / 'summary.json').read_text())
    b = s['split_boundaries']
    b1, b2 = parse(b['boundary_1_utc']), parse(b['boundary_2_utc'])
    purge = timedelta(minutes=b['purge_minutes'])

    # ---- labeled examples: same count & splits as upstream; no label leakage ----
    base_counts = s['examples_by_split']
    lab = {'train': 0, 'validation': 0, 'test': 0}
    event_in_boundary = 0
    straddle = 0
    bad_assoc_split = 0
    total = 0
    history = timedelta(minutes=15 * s['history_bins_required'])
    with gzip.open(MOD / 'forecast_examples_labeled.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            total += 1
            split = row['split']
            lab[split] += 1
            issue = parse(row['issue_time_utc']); target = parse(row['target_time_utc'])
            lo, hi = issue - history, target
            crosses = any(lo < bb + purge and hi > bb - purge for bb in (b1, b2))
            if crosses:
                straddle += 1
            # event-associated examples must sit strictly inside one split
            if row['event_associated'] == 'True':
                if hi <= b1:
                    es = 'train'
                elif hi <= b2:
                    es = 'validation'
                else:
                    es = 'test'
                if es != split:
                    bad_assoc_split += 1

    chk('labeled example counts match upstream splits',
        lab == base_counts and total == s['examples_total'], f'{lab}')
    chk('no labeled example straddles a purge boundary', straddle == 0, f'straddle={straddle}')
    chk('event-associated examples lie in their declared split', bad_assoc_split == 0,
        f'bad={bad_assoc_split}')

    # ---- group split assignments: no boundary group kept as event ----
    grp_split = {}
    with gzip.open(MOD / 'split_assignments_final.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            grp_split[row['event_window_group']] = row['split']
    # every event group referenced in labeled examples must be non-boundary and
    # match the example split
    ref_bad = 0
    with gzip.open(MOD / 'forecast_examples_labeled.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            g = row['event_window_group']
            if row['event_associated'] == 'True' and g in grp_split:
                if grp_split[g] == 'boundary' or grp_split[g] != row['split']:
                    ref_bad += 1
    chk('event groups referenced are non-boundary and split-consistent', ref_bad == 0,
        f'bad_refs={ref_bad}')

    # ---- baseline predictions (if present) ----
    pred_path = MOD / 'test_predictions.csv.gz'
    if pred_path.exists():
        n = 0
        bad_dev = 0
        test_only = True
        with gzip.open(pred_path, 'rt') as f:
            for row in csv.DictReader(f):
                n += 1
                if row['split'] != 'test':
                    test_only = False
                # normal pred must equal training_normal_speed
                if abs(float(row['pred_normal']) - float(row['training_normal_speed'])) > 1e-6:
                    bad_dev += 1
        chk('predictions are test-only', test_only)
        chk('normal baseline prediction == training_normal_speed', bad_dev == 0, f'bad={bad_dev}')
        chk('predictions non-empty', n > 0, f'n={n}')

    result = {'status': 'passed' if not FAIL else 'failed',
              'labeled_counts': lab, 'boundary_straddles': straddle,
              'event_split_violations': bad_assoc_split, 'group_ref_violations': ref_bad,
              'failures': FAIL}
    (MOD / 'verification_splits_baselines.json').write_text(json.dumps(result, indent=2) + '\n')
    print('\n' + json.dumps(result, indent=2))
    if FAIL:
        sys.exit(1)


if __name__ == '__main__':
    main()
