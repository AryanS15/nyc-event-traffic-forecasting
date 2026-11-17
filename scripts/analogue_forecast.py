#!/usr/bin/env python3
"""Steps 3+4: 2025->2026 historical-analogue forecast + fair evaluation.

SEPARATE from frozen CBMA. Does not refit CBMA or touch its profiles. Method:
  for each eligible road and local 15-min time-of-day slot t:
    normal_2025(t) = mean positive speed over pre-event 2025 SUNDAYS (strictly
                     before 2025-11-02), same local time-of-day.
    dev_2025(t)    = observed(2025-11-02, t) - normal_2025(t)         [marathon-day deviation]
    normal_2026(t) = mean positive speed over pre-event 2026 SUNDAYS (strictly
                     before 2026-11-01, EXCLUDING 2025-11-02), same time-of-day.
    pred_B(t)      = normal_2026(t) + dev_2025(t)   (reference + transferred deviation)
    pred_A(t)      = normal_2026(t)                 (reference only)
  Alignment = local clock time (both race days are Sunday ~08:00 starts).

Fallback: if a slot lacks 2025 support (no pre-event Sunday obs or no 2025-11-02
obs), transferred deviation = 0 (pred_B = pred_A) and the reason is recorded.

Horizons 30/60/120: this method uses NO recent traffic updates, so for a given
TARGET bin the prediction is identical across horizons (reference+deviation at the
target's clock slot). We still emit all three but note they are not independent.

Evaluation window: 2026 targets with ny_local_time <= 14:45 (export ends ~14:56);
align 2025 deviation by the same local slot. DST ambiguous bins excluded upstream.
Selection used NO 2026 race-day accuracy.

Outputs: outputs/cbma/marathon_analogue/
  normal_ref_profiles.csv, deviations_2025.csv, predictions.csv.gz, metrics.json,
  metrics_by_road.csv
Run: python3 scripts/analogue_forecast.py
"""
import csv
import gzip
import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/cbma/marathon_analogue'
RT = ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz'
HAL = ROOT / 'outputs/cbma/halloween/prepared/road_time_provisional.csv.gz'
NY = ZoneInfo('America/New_York'); UTC = timezone.utc
HORIZONS = [30, 60, 120]
LAST_TARGET_LOCAL_HM = '14:45'
EVENT_2025 = '2025-11-02'
EVENT_2026 = '2026-11-01'


def load_year_bins(path, want_ids):
    """return dict[link][date_str][hhmm_local] = positive_speed_mean (or None)."""
    data = defaultdict(lambda: defaultdict(dict))
    with gzip.open(path, 'rt') as f:
        for row in csv.DictReader(f):
            lid = row['link_id']
            if lid not in want_ids:
                continue
            v = row['positive_speed_mean_source_units']
            if v == '':
                continue
            d = row['ny_local_time'][:10]; hm = row['ny_local_time'][11:16]
            data[lid][d][hm] = float(v)
    return data


def main():
    cand = json.loads((OUT / 'cross_year_summary.json').read_text())['eligible_candidates']
    want = set(cand)
    year = load_year_bins(RT, want)          # full training year (incl 2025-11-02, pre-2026 Sundays)
    nov1 = load_year_bins(HAL, want)         # 2026-11-01

    def pre_event_sundays(lid, cutoff, exclude=None):
        out = []
        for d in year.get(lid, {}):
            if d < cutoff and date.fromisoformat(d).weekday() == 6 and d != (exclude or ''):
                out.append(d)
        return sorted(out)

    # ---- build normal references + 2025 deviation ----
    ref_rows = []; dev_rows = []
    normal_2026 = defaultdict(dict)   # lid -> hm -> (mean, n_days)
    normal_2025 = defaultdict(dict)
    dev_2025 = defaultdict(dict)      # lid -> hm -> (dev, support_reason)
    for lid in cand:
        sun25 = pre_event_sundays(lid, EVENT_2025)
        sun26 = pre_event_sundays(lid, EVENT_2026, exclude=EVENT_2025)
        # per time-of-day means
        slots = set()
        for d in year.get(lid, {}):
            slots.update(year[lid][d].keys())
        for hm in sorted(slots):
            v25 = [year[lid][d][hm] for d in sun25 if hm in year[lid][d]]
            v26 = [year[lid][d][hm] for d in sun26 if hm in year[lid][d]]
            if v26:
                normal_2026[lid][hm] = (sum(v26) / len(v26), len(v26))
            if v25:
                normal_2025[lid][hm] = (sum(v25) / len(v25), len(v25))
            # 2025 marathon-day deviation
            obs25 = year[lid].get(EVENT_2025, {}).get(hm)
            if obs25 is not None and hm in normal_2025[lid]:
                dev_2025[lid][hm] = (obs25 - normal_2025[lid][hm][0], 'ok')
            elif obs25 is None:
                dev_2025[lid][hm] = (0.0, 'no_2025_marathon_obs')
            else:
                dev_2025[lid][hm] = (0.0, 'no_2025_pre_event_sunday_support')
            ref_rows.append({'link_id': lid, 'local_hm': hm,
                             'normal_2025_mph': round(normal_2025[lid].get(hm, (float('nan'),))[0], 4) if hm in normal_2025[lid] else '',
                             'n_sundays_2025': len(v25),
                             'normal_2026_mph': round(normal_2026[lid].get(hm, (float('nan'),))[0], 4) if hm in normal_2026[lid] else '',
                             'n_sundays_2026': len(v26)})
            if hm in dev_2025[lid]:
                dev_rows.append({'link_id': lid, 'local_hm': hm,
                                 'obs_2025_mph': round(obs25, 4) if obs25 is not None else '',
                                 'normal_2025_mph': round(normal_2025[lid][hm][0], 4) if hm in normal_2025[lid] else '',
                                 'deviation_mph': round(dev_2025[lid][hm][0], 4),
                                 'support_reason': dev_2025[lid][hm][1]})
    with (OUT / 'normal_ref_profiles.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(ref_rows[0].keys())); w.writeheader(); w.writerows(ref_rows)
    with (OUT / 'deviations_2025.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(dev_rows[0].keys())); w.writeheader(); w.writerows(dev_rows)

    # ---- 2026 predictions + evaluation ----
    step = timedelta(minutes=15); HIST = 4
    pred_rows = []; acc = defaultdict(lambda: [0.0, 0.0, 0])
    nonzero_adj_roads = set(); fallback_counts = defaultdict(int)
    for lid in cand:
        obs = nov1.get(lid, {}).get(EVENT_2026, {})
        times = sorted(obs.keys())
        tset = set(times)
        for issue_hm in times:
            # history: 4 preceding contiguous observed bins (to mirror pipeline eligibility)
            ih = datetime.strptime(issue_hm, '%H:%M')
            hist_ok = all(((ih - k * step).strftime('%H:%M')) in tset for k in range(HIST))
            if not hist_ok:
                continue
            for h in HORIZONS:
                tt = (ih + timedelta(minutes=h))
                target_hm = tt.strftime('%H:%M')
                if target_hm > LAST_TARGET_LOCAL_HM or target_hm not in obs:
                    continue
                if target_hm not in normal_2026[lid]:
                    continue  # no reference -> cannot forecast
                ref = normal_2026[lid][target_hm][0]
                dev, reason = dev_2025[lid].get(target_hm, (0.0, 'no_2025_slot'))
                fallback_counts[reason] += 1
                if dev != 0:
                    nonzero_adj_roads.add(lid)
                predA = ref; predB = ref + dev; actual = obs[target_hm]
                pred_rows.append({'link_id': lid, 'issue_local': issue_hm, 'target_local': target_hm,
                                  'horizon_min': h, 'reference_speed_mph': round(ref, 4),
                                  'transferred_adjustment_mph': round(dev, 4),
                                  'forecastA_reference_only': round(predA, 4),
                                  'forecastB_reference_plus_dev': round(predB, 4),
                                  'actual_speed_mph': round(actual, 4),
                                  'n_sundays_2026': normal_2026[lid][target_hm][1],
                                  'deviation_support': reason})
                for model, pred in (('A_reference', predA), ('B_analogue', predB)):
                    e = actual - pred
                    for key in ((model, str(h), lid), (model, str(h), 'all'),
                                (model, 'all', lid), (model, 'all', 'all')):
                        a = acc[key]; a[0] += abs(e); a[1] += e * e; a[2] += 1
    with gzip.open(OUT / 'predictions.csv.gz', 'wt', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(pred_rows[0].keys())); w.writeheader(); w.writerows(pred_rows)

    def mr(a):
        return (round(a[0] / a[2], 4), round(math.sqrt(a[1] / a[2]), 4), a[2]) if a[2] else (None, None, 0)
    table = []
    for (model, hz, scope), a in sorted(acc.items()):
        mae, rmse, n = mr(a); table.append({'model': model, 'horizon': hz, 'scope': scope,
                                            'mae_mph': mae, 'rmse_mph': rmse, 'n': n})
    with (OUT / 'metrics_by_road.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['model', 'horizon', 'scope', 'mae_mph', 'rmse_mph', 'n'])
        w.writeheader(); w.writerows(table)

    overall = {t['model']: t for t in table if t['scope'] == 'all' and t['horizon'] == 'all'}
    metrics = {
        'experiment': '2025->2026 historical analogue (EXPLORATORY, retrospective)',
        'separate_from': 'frozen CBMA and CatBoost/SVR model-comparison results',
        'eligible_roads': cand, 'n_roads': len(cand),
        'alignment': 'local clock time (both race days Sunday); no schedule-shift applied',
        '2025_normal_basis': 'pre-event 2025 Sundays (Oct 5/12/19/26) = up to 4 days -> LIMITED support',
        '2026_normal_basis': 'pre-event 2026 Sundays excluding 2025-11-02 (~50 days)',
        'roads_with_nonzero_transferred_adjustment': sorted(nonzero_adj_roads),
        'deviation_support_counts': dict(fallback_counts),
        'overall_A_reference': overall.get('A_reference'),
        'overall_B_analogue': overall.get('B_analogue'),
        'by_horizon': [t for t in table if t['scope'] == 'all' and t['horizon'] != 'all'],
        'horizons_identical_per_target': 'YES by construction (no recent-traffic input); '
                                         'repeated targets are NOT independent evidence.',
        'window': '2026-11-01 local targets <= 14:45 (export ends ~14:56)',
        'caveats': ['Exploratory/retrospective; 2026 already inspected. One marathon/year '
                    'cannot establish generalization or event-level significance. Deviations '
                    'are ASSOCIATED with marathon day, not proven causal. Adjacent OPEN '
                    'highways near the course; closure status not asserted. Limited 2025 '
                    'reference support (<=4 Sundays).'],
    }
    (OUT / 'metrics.json').write_text(json.dumps(metrics, indent=2) + '\n')
    print(json.dumps({k: metrics[k] for k in (
        'n_roads', 'roads_with_nonzero_transferred_adjustment', 'deviation_support_counts',
        'overall_A_reference', 'overall_B_analogue', 'by_horizon')}, indent=2))


if __name__ == '__main__':
    main()
