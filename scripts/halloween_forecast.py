#!/usr/bin/env python3
"""Halloween case study, steps 3-5: freeze model, recreate historical forecasts,
evaluate.

Reuses the FROZEN model fit on training data only (targets <= 2026-06-13):
  * normal_speed_profiles.csv.gz   (road x ny_weekday x minute_of_day mean)
  * cbma_profiles.csv.gz           (training event-category residuals, min_support=5)
No refitting is done; the case-study dates (2026-10-31/11-01) are strictly after
the training boundary, so training predates this case and is never used for
selection here.

Forecast construction (leakage-safe): at each 15-min issue time we require the
HISTORY_BINS_REQUIRED (=4) preceding bins to be observed (valid positive speed),
then predict the target bin at +30/+60/+120 min. The prediction uses only the
frozen profiles; event-relative timing uses the KNOWN schedule, never future
traffic. The normal-speed forecast = profile mean for the target bin's
weekday/time-of-day. CBMA = normal + event-category adjustment IF the road is
matched to the event under the established rule.

Parade coverage (see halloween_match.json): the Village Halloween Parade route
has no monitored road within the established radius and its nearest roads are
dead sensors, so NO road receives a parade event adjustment. CBMA therefore
equals normal on every covered road for THIS event. This is reported, not hidden.

Window: 2026-10-31 15:00 -> 2026-11-01 02:00 America/New_York (where data permits).
Outputs under outputs/cbma/halloween/:
  forecast_predictions.csv.gz, metrics.json, metrics_by_horizon_road.csv
Run: python3 scripts/halloween_forecast.py
"""
import csv
import gzip
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'outputs/cbma/modeling'
HAL = ROOT / 'outputs/cbma/halloween'
NY = ZoneInfo('America/New_York')
UTC = timezone.utc

HORIZONS = [30, 60, 120]
HISTORY_BINS = 4
BIN_MIN = 15
WIN_START = datetime(2026, 10, 31, 15, 0, tzinfo=NY)
WIN_END = datetime(2026, 11, 1, 2, 0, tzinfo=NY)

# Event (Village Halloween Parade) known schedule, used ONLY for before/during/after
# labeling and (if any road matched) event-relative timing. Times are the publicly
# documented 2026 parade core hours (~7pm-11pm ET on 6th Ave). Schedule assumed
# known at prediction time (retrospective assumption, NOT verified as issued live).
EVENT_START = datetime(2026, 10, 31, 19, 0, tzinfo=NY)
EVENT_END = datetime(2026, 10, 31, 23, 0, tzinfo=NY)


def load_normal():
    prof = {}
    with gzip.open(MOD / 'normal_speed_profiles.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            prof[(row['link_id'], int(row['ny_weekday']), int(row['minute_of_day']))] = \
                float(row['training_normal_speed'])
    # road-level fallback (training) = mean of that road's profile cells weighted by count
    rsum = defaultdict(float); rcnt = defaultdict(float)
    with gzip.open(MOD / 'normal_speed_profiles.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            c = float(row['training_sample_count'])
            rsum[row['link_id']] += float(row['training_normal_speed']) * c
            rcnt[row['link_id']] += c
    road_fallback = {r: rsum[r] / rcnt[r] for r in rcnt}
    return prof, road_fallback


def load_case_bins():
    """observed positive-speed mean per (road, utc bin start)."""
    obs = {}
    with gzip.open(HAL / 'prepared/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            v = row['positive_speed_mean_source_units']
            if v == '':
                continue
            t = datetime.fromisoformat(row['target_time_utc'])
            obs[(row['link_id'], t)] = float(v)
    return obs


def main():
    prof, road_fallback = load_normal()
    obs = load_case_bins()
    matched_roads = {}       # link_id -> event adjustment (none matched for parade)
    mp = HAL / 'halloween_match.json'
    if mp.exists():
        matched_roads = json.loads(mp.read_text()).get('road_event_adjustment', {})

    step = timedelta(minutes=BIN_MIN)
    roads = sorted({k[0] for k in obs})

    def normal_pred(road, target_utc):
        local = target_utc.astimezone(NY)
        key = (road, local.weekday(), local.hour * 60 + local.minute)
        if key in prof:
            return prof[key], 'road_weekday_timeofday'
        if road in road_fallback:
            return road_fallback[road], 'road_training_fallback'
        return None, 'none'

    def phase(target_utc):
        t = target_utc.astimezone(NY)
        if t < EVENT_START:
            return 'before'
        if t <= EVENT_END:
            return 'during'
        return 'after'

    rows = []
    acc = defaultdict(lambda: [0.0, 0.0, 0])   # (model,horizon,phase,road_or_all)->[abs,sq,n]
    win_lo_utc = WIN_START.astimezone(UTC)
    win_hi_utc = WIN_END.astimezone(UTC)

    for road in roads:
        road_bins = {t for (r, t) in obs if r == road}
        for issue in sorted(road_bins):
            # issue time must have 4 observed preceding bins (incl itself)
            if not all((issue - k * step) in road_bins for k in range(HISTORY_BINS)):
                continue
            for h in HORIZONS:
                target = issue + timedelta(minutes=h)
                if not (win_lo_utc <= target <= win_hi_utc):
                    continue
                if (road, target) not in obs:
                    continue                      # need actual speed to evaluate
                npred, nsrc = normal_pred(road, target)
                if npred is None:
                    continue
                adj = float(matched_roads.get(road, 0.0))
                cpred = npred + adj
                actual = obs[(road, target)]
                ph = phase(target)
                rows.append({
                    'link_id': road, 'issue_time_utc': issue.isoformat(),
                    'horizon_minutes': h, 'target_time_utc': target.isoformat(),
                    'target_time_ny': target.astimezone(NY).isoformat(),
                    'normal_pred_mph': f'{npred:.6g}', 'normal_source': nsrc,
                    'cbma_adjustment_mph': f'{adj:.6g}', 'cbma_pred_mph': f'{cpred:.6g}',
                    'actual_speed_mph': f'{actual:.6g}', 'event_phase': ph,
                    'road_event_matched': str(road in matched_roads),
                })
                for model, pred in (('normal', npred), ('cbma', cpred)):
                    e = actual - pred
                    for keyset in ((model, str(h), 'all', 'all'), (model, 'all', ph, 'all'),
                                   (model, 'all', 'all', 'all'), (model, 'all', 'all', road)):
                        a = acc[keyset]; a[0] += abs(e); a[1] += e * e; a[2] += 1

    with gzip.open(HAL / 'forecast_predictions.csv.gz', 'wt', newline='') as out:
        w = csv.DictWriter(out, fieldnames=list(rows[0].keys()) if rows else
                           ['link_id', 'issue_time_utc', 'horizon_minutes'])
        w.writeheader(); w.writerows(rows)

    def mr(a):
        return (a[0] / a[2], math.sqrt(a[1] / a[2]), a[2]) if a[2] else (None, None, 0)

    # tables
    table = []
    for (model, hz, ph, scope), a in sorted(acc.items()):
        if scope != 'all':
            continue
        mae, rmse, n = mr(a)
        table.append({'model': model, 'horizon': hz, 'phase': ph,
                      'mae_mph': round(mae, 4), 'rmse_mph': round(rmse, 4), 'n': n})
    with (HAL / 'metrics_by_horizon_phase.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['model', 'horizon', 'phase', 'mae_mph', 'rmse_mph', 'n'])
        w.writeheader(); w.writerows(table)

    # per-road (all horizons/phases)
    road_tab = []
    for (model, hz, ph, scope), a in sorted(acc.items()):
        if hz == 'all' and ph == 'all' and scope != 'all':
            mae, rmse, n = mr(a)
            road_tab.append({'link_id': scope, 'model': model,
                             'mae_mph': round(mae, 4), 'rmse_mph': round(rmse, 4), 'n': n})
    with (HAL / 'metrics_by_road.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['link_id', 'model', 'mae_mph', 'rmse_mph', 'n'])
        w.writeheader(); w.writerows(sorted(road_tab, key=lambda r: r['link_id']))

    metrics = {
        'status': 'halloween_case_study_forecasts_evaluated',
        'window_ny': [WIN_START.isoformat(), WIN_END.isoformat()],
        'frozen_training_boundary_utc': json.loads((MOD / 'summary.json').read_text())['split_boundaries']['boundary_1_utc'],
        'training_predates_case_study': True,
        'roads_with_valid_forecasts': len({r['link_id'] for r in rows}),
        'forecast_rows': len(rows),
        'event_roads_matched': len(matched_roads),
        'cbma_equals_normal_for_this_event': len(matched_roads) == 0,
        'overall_metrics': [t for t in table if t['horizon'] == 'all' and t['phase'] == 'all'],
        'by_horizon': [t for t in table if t['phase'] == 'all' and t['horizon'] != 'all'],
        'by_phase': [t for t in table if t['horizon'] == 'all' and t['phase'] != 'all'],
        'assumptions': [
            'Model frozen on training (<=2026-06-13); case-study dates strictly later.',
            'Event schedule/geometry assumed known at prediction time (retrospective; '
            'NOT verified as issued live before the parade).',
            'Speeds mph provisional; DST ambiguous Nov-1 01:00-01:59 bins excluded upstream.',
            'No parade road match => CBMA adjustment 0 => CBMA == normal here. Reported, not hidden.',
            'Single case study; not proof of performance on unseen events. Other Halloween '
            'activity may also affect traffic.',
        ],
    }
    (HAL / 'metrics.json').write_text(json.dumps(metrics, indent=2) + '\n')
    print(json.dumps({k: metrics[k] for k in (
        'roads_with_valid_forecasts', 'forecast_rows', 'event_roads_matched',
        'cbma_equals_normal_for_this_event', 'overall_metrics', 'by_horizon', 'by_phase')},
        indent=2))


if __name__ == '__main__':
    main()
