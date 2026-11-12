#!/usr/bin/env python3
"""Stage: two baseline forecasts + evaluation.

Baseline A — Normal-speed: prediction = training_normal_speed (historical
  road x weekday x time-of-day mean, already fit on TRAIN only upstream).
Baseline B — CBMA-style: prediction = normal + event-category deviation
  adjustment, where the adjustment is a TRAINING-only mean residual
  (observed - normal) during event windows, grouped with a fallback hierarchy:
     1. (link_id, event_type)             -- road+category, if enough support
     2. (event_type)                      -- category only
     3. 0.0                               -- no event adjustment
  Ordinary (non-event) test examples get adjustment 0 under both baselines,
  so differences arise only on event-associated examples.

Selection on VALIDATION only:
  * MIN_SUPPORT (min distinct event groups backing a profile cell) chosen from
    candidates by validation MAE on event-associated examples. Test untouched.

Overlapping events: an example's window may carry multiple event_types
(pipe-joined). We do NOT sum per-type adjustments. We use the adjustment for the
most specific supported key built from the FULL event_types label (road+label,
then label, then 0). This treats a concurrent-event window as its own category
combination rather than naively adding independent effects.

Outputs:
  outputs/cbma/modeling/cbma_profiles.csv.gz
  outputs/cbma/modeling/test_predictions.csv.gz
  outputs/cbma/modeling/metrics.json
  outputs/cbma/modeling/metrics_by_horizon_cohort.csv
Run: python3 scripts/run_baselines.py
"""
import csv
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'outputs/cbma/modeling'
LABELED = MOD / 'forecast_examples_labeled.csv.gz'

MIN_SUPPORT_CANDIDATES = [3, 5, 10, 20]


def iter_rows():
    with gzip.open(LABELED, 'rt') as f:
        yield from csv.DictReader(f)


def main():
    # ---- Pass 1 (TRAIN only): accumulate event residuals by key + group support ----
    # residual = observed - training_normal (the "deviation" column)
    road_type_sum = defaultdict(float); road_type_cnt = defaultdict(int)
    road_type_groups = defaultdict(set)
    type_sum = defaultdict(float); type_cnt = defaultdict(int)
    type_groups = defaultdict(set)

    for row in iter_rows():
        if row['split'] != 'train' or row['event_associated'] != 'True':
            continue
        dev = float(row['deviation'])
        lid = row['link_id']; lab = row['event_types']; grp = row['event_window_group']
        road_type_sum[(lid, lab)] += dev; road_type_cnt[(lid, lab)] += 1
        road_type_groups[(lid, lab)].add(grp)
        type_sum[lab] += dev; type_cnt[lab] += 1
        type_groups[lab].add(grp)

    def adjustment(lid, lab, min_support):
        k = (lid, lab)
        if k in road_type_cnt and len(road_type_groups[k]) >= min_support:
            return road_type_sum[k] / road_type_cnt[k], 'road_type'
        if lab in type_cnt and len(type_groups[lab]) >= min_support:
            return type_sum[lab] / type_cnt[lab], 'type'
        return 0.0, 'none'

    # ---- Pass 2 (VALIDATION only): pick MIN_SUPPORT by event MAE ----
    val_rows = [row for row in iter_rows()
                if row['split'] == 'validation' and row['event_associated'] == 'True']
    best_ms, best_mae = None, None
    val_mae_by_ms = {}
    for ms in MIN_SUPPORT_CANDIDATES:
        se = 0.0; n = 0
        for row in val_rows:
            obs = float(row['observed_speed']); nsp = float(row['training_normal_speed'])
            adj, _ = adjustment(row['link_id'], row['event_types'], ms)
            se += abs(obs - (nsp + adj)); n += 1
        mae = se / n if n else float('inf')
        val_mae_by_ms[ms] = mae
        if best_mae is None or mae < best_mae:
            best_mae, best_ms = mae, ms
    print(f'validation event MAE by min_support: {val_mae_by_ms}; selected={best_ms}')

    # ---- export profiles (training-only) at selected support ----
    with gzip.open(MOD / 'cbma_profiles.csv.gz', 'wt', newline='') as h:
        w = csv.DictWriter(h, fieldnames=['key_type', 'link_id', 'event_types',
                                          'mean_residual_mph', 'n_examples',
                                          'n_distinct_event_groups', 'meets_min_support'])
        w.writeheader()
        for (lid, lab), c in sorted(road_type_cnt.items()):
            w.writerow({'key_type': 'road_type', 'link_id': lid, 'event_types': lab,
                        'mean_residual_mph': f'{road_type_sum[(lid, lab)] / c:.6g}',
                        'n_examples': c, 'n_distinct_event_groups': len(road_type_groups[(lid, lab)]),
                        'meets_min_support': str(len(road_type_groups[(lid, lab)]) >= best_ms)})
        for lab, c in sorted(type_cnt.items()):
            w.writerow({'key_type': 'type', 'link_id': '', 'event_types': lab,
                        'mean_residual_mph': f'{type_sum[lab] / c:.6g}',
                        'n_examples': c, 'n_distinct_event_groups': len(type_groups[lab]),
                        'meets_min_support': str(len(type_groups[lab]) >= best_ms)})

    # ---- Pass 3 (TEST only): predict both baselines + evaluate ----
    # metrics accumulators: (cohort, horizon, model) -> [abs_sum, sq_sum, n]
    acc = defaultdict(lambda: [0.0, 0.0, 0])
    # per-event-group errors for macro average over distinct groups
    group_err = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0]))  # model->group->[abs,sq,n]
    fallback_counts = defaultdict(int)
    n_pred = 0

    with gzip.open(MOD / 'test_predictions.csv.gz', 'wt', newline='') as h:
        w = csv.DictWriter(h, fieldnames=['link_id', 'issue_time_utc', 'horizon_minutes',
                                          'target_time_utc', 'split', 'event_associated',
                                          'event_types', 'event_window_group',
                                          'observed_speed', 'training_normal_speed',
                                          'pred_normal', 'event_adjustment', 'pred_cbma',
                                          'fallback_level'])
        w.writeheader()
        for row in iter_rows():
            if row['split'] != 'test':
                continue
            obs = float(row['observed_speed']); nsp = float(row['training_normal_speed'])
            hz = row['horizon_minutes']
            is_event = row['event_associated'] == 'True'
            if is_event:
                adj, level = adjustment(row['link_id'], row['event_types'], best_ms)
            else:
                adj, level = 0.0, 'none'
            fallback_counts[level] += 1
            pred_n = nsp
            pred_c = nsp + adj
            w.writerow({'link_id': row['link_id'], 'issue_time_utc': row['issue_time_utc'],
                        'horizon_minutes': hz, 'target_time_utc': row['target_time_utc'],
                        'split': 'test', 'event_associated': str(is_event),
                        'event_types': row['event_types'],
                        'event_window_group': row['event_window_group'],
                        'observed_speed': f'{obs:.6g}', 'training_normal_speed': f'{nsp:.6g}',
                        'pred_normal': f'{pred_n:.6g}', 'event_adjustment': f'{adj:.6g}',
                        'pred_cbma': f'{pred_c:.6g}', 'fallback_level': level})
            n_pred += 1
            cohort = 'event' if is_event else 'ordinary'
            for model, pred in (('normal', pred_n), ('cbma', pred_c)):
                e = obs - pred
                for ck in ((cohort, hz), (cohort, 'all'), ('all', hz), ('all', 'all')):
                    a = acc[(ck[0], ck[1], model)]
                    a[0] += abs(e); a[1] += e * e; a[2] += 1
                if is_event:
                    g = group_err[model][row['event_window_group']]
                    g[0] += abs(e); g[1] += e * e; g[2] += 1

    def mae_rmse(a):
        if a[2] == 0:
            return None, None, 0
        return a[0] / a[2], math.sqrt(a[1] / a[2]), a[2]

    # micro metrics table
    rows_out = []
    for (cohort, hz, model), a in sorted(acc.items()):
        mae, rmse, n = mae_rmse(a)
        rows_out.append({'cohort': cohort, 'horizon': hz, 'model': model,
                         'mae_mph': round(mae, 4), 'rmse_mph': round(rmse, 4), 'n': n})
    with (MOD / 'metrics_by_horizon_cohort.csv').open('w', newline='') as h:
        w = csv.DictWriter(h, fieldnames=['cohort', 'horizon', 'model', 'mae_mph', 'rmse_mph', 'n'])
        w.writeheader(); w.writerows(rows_out)

    # macro average over distinct event groups (equal weight per event group)
    macro = {}
    for model in ('normal', 'cbma'):
        maes = [g[0] / g[2] for g in group_err[model].values() if g[2] > 0]
        macro[model] = {'event_group_macro_mae_mph': round(sum(maes) / len(maes), 4) if maes else None,
                        'distinct_event_groups': len(maes)}

    metrics = {
        'status': 'baselines_evaluated',
        'selected_min_support_event_groups': best_ms,
        'validation_event_mae_by_min_support': {str(k): round(v, 4) for k, v in val_mae_by_ms.items()},
        'test_predictions': n_pred,
        'fallback_level_counts_test': dict(fallback_counts),
        'micro_metrics': rows_out,
        'event_group_macro': macro,
        'notes': [
            'Both baselines use identical test observations.',
            'Ordinary examples get 0 adjustment under both; differences are on event examples.',
            'Event adjustment is a TRAINING-only residual mean with road_type->type->0 fallback.',
            'Overlapping events handled as a combined event_types label, not summed.',
            'Associations only; not causal event effects. Events with no slowdown are included.',
            'Retrospective availability assumption (metadata known >=60 min before issue) is '
            'ASSUMED, not verified.',
        ],
    }
    (MOD / 'metrics.json').write_text(json.dumps(metrics, indent=2) + '\n')
    # concise console
    print('\n=== TEST METRICS (MAE / RMSE mph) ===')
    hdr = f"{'cohort':10} {'hz':>4} {'model':7} {'MAE':>8} {'RMSE':>8} {'n':>10}"
    print(hdr)
    for r in rows_out:
        if r['horizon'] in ('all', '30', '60', '120'):
            print(f"{r['cohort']:10} {str(r['horizon']):>4} {r['model']:7} "
                  f"{r['mae_mph']:>8.3f} {r['rmse_mph']:>8.3f} {r['n']:>10}")
    print('\nevent-group macro MAE:', macro)


if __name__ == '__main__':
    main()
