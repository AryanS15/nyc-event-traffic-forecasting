#!/usr/bin/env python3
"""Step 5: evaluate the frozen model WITH the supplied 2026 marathon event input,
using the official route + corrected matching + frozen learned profiles.

Roads selected by VERIFIED GEOGRAPHY + TEMPORAL COVERAGE before any error is seen:
  within 150 m of the OFFICIAL route (frozen rule), historically usable (>=50%),
  recovered geometry, >= MIN_NOV1_BINS valid Nov-1 bins.

CBMA prediction = frozen normal + the learned adjustment from
cbma_compatibility_audit.json (frozen fallback). This is a GENUINE event-aware
forecast: the event is matched and looked up; the adjustment just happens to be
0 for every road because the 'Athletic Race / Tour' category fails min_support
(reason R3). We label each road's result as 'event_aware_nonzero' vs
'event_aware_zero_fallback(R3)' vs 'normal_fallback' explicitly.

Window restricted to targets <= 2026-11-01 14:45 local (data ends ~14:56). DST,
aggregation, horizons, quality rules reused from the frozen pipeline.
Run: python3 scripts/marathon_case_study_v3.py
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
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
NY = ZoneInfo('America/New_York'); UTC = timezone.utc
HORIZONS = [30, 60, 120]; HISTORY_BINS = 4; BIN_MIN = 15
MIN_NOV1_BINS = 20
LAST_TARGET_LOCAL = datetime(2026, 11, 1, 14, 45, tzinfo=NY)
RACE_START = datetime(2026, 11, 1, 8, 0, tzinfo=NY)
RACE_END = datetime(2026, 11, 1, 17, 0, tzinfo=NY)


def load_normal():
    prof = {}; rsum = defaultdict(float); rcnt = defaultdict(float)
    with gzip.open(MOD / 'normal_speed_profiles.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            v = float(row['training_normal_speed']); c = float(row['training_sample_count'])
            prof[(row['link_id'], int(row['ny_weekday']), int(row['minute_of_day']))] = v
            rsum[row['link_id']] += v * c; rcnt[row['link_id']] += c
    return prof, {r: rsum[r] / rcnt[r] for r in rcnt}


def main():
    prof, road_fb = load_normal()
    audit = json.loads((OUT / 'cbma_compatibility_audit.json').read_text())
    adj_by_road = {r['link_id']: (r['adjustment_mph'], r['fallback_level'], r['zero_reason'])
                   for r in audit['adjustment_trace']}

    # candidate selection: geography + coverage only
    cov = {r['link_id']: r for r in csv.DictReader((OUT / 'candidate_links_v3.csv').open())}
    cand = [lid for lid, r in cov.items()
            if float(r['distance_m']) <= 150 and r['coverage_class'] == 'usable_ge50pct'
            and r['geometry_status'] == 'recovered' and int(r['nov1_positive_bins']) >= MIN_NOV1_BINS]
    cand = sorted(cand)
    print(f"candidates (geography+coverage, within frozen 150 m): {len(cand)} {cand}")

    # Nov-1 observed positive-speed means
    obs = {}
    with gzip.open(HAL / 'prepared/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['link_id'] in set(cand) and row['ny_local_time'].startswith('2026-11-01'):
                v = row['positive_speed_mean_source_units']
                if v:
                    obs[(row['link_id'], datetime.fromisoformat(row['target_time_utc']))] = float(v)

    step = timedelta(minutes=BIN_MIN); last_utc = LAST_TARGET_LOCAL.astimezone(UTC)

    def normal_pred(road, t):
        loc = t.astimezone(NY); k = (road, loc.weekday(), loc.hour * 60 + loc.minute)
        if k in prof:
            return prof[k], 'road_weekday_timeofday'
        if road in road_fb:
            return road_fb[road], 'road_training_fallback'
        return None, 'none'

    rows = []; acc = defaultdict(lambda: [0.0, 0.0, 0])
    for road in cand:
        rbins = {t for (r, t) in obs if r == road}
        adj, level, zreason = adj_by_road.get(road, (0.0, 'unmatched', 'R2_no_spatial_road_match'))
        for issue in sorted(rbins):
            if not all((issue - k * step) in rbins for k in range(HISTORY_BINS)):
                continue
            for h in HORIZONS:
                target = issue + timedelta(minutes=h)
                if target > last_utc or target not in rbins:
                    continue
                npred, nsrc = normal_pred(road, target)
                if npred is None:
                    continue
                actual = obs[(road, target)]
                cbma = npred + adj
                event_use = ('event_aware_nonzero' if adj != 0 else
                             f'event_aware_zero_fallback({zreason.split("_")[0]})' if level == 'zero_fallback'
                             else 'normal_fallback')
                rows.append({'link_id': road, 'issue_time_utc': issue.isoformat(),
                             'horizon_minutes': h, 'target_time_utc': target.isoformat(),
                             'target_local': target.astimezone(NY).isoformat(),
                             'normal_pred_mph': f'{npred:.6g}', 'cbma_adjustment_mph': f'{adj:.6g}',
                             'cbma_pred_mph': f'{cbma:.6g}', 'actual_speed_mph': f'{actual:.6g}',
                             'fallback_level': level, 'event_use': event_use})
                for model, pred in (('normal', npred), ('cbma', cbma)):
                    e = actual - pred
                    for key in ((model, str(h), road), (model, str(h), 'all'),
                                (model, 'all', road), (model, 'all', 'all')):
                        a = acc[key]; a[0] += abs(e); a[1] += e * e; a[2] += 1

    with gzip.open(OUT / 'marathon_predictions_v3.csv.gz', 'wt', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    def mr(a):
        return (round(a[0] / a[2], 4), round(math.sqrt(a[1] / a[2]), 4), a[2]) if a[2] else (None, None, 0)
    table = []
    for (model, hz, scope), a in sorted(acc.items()):
        mae, rmse, n = mr(a); table.append({'model': model, 'horizon': hz, 'scope': scope,
                                            'mae_mph': mae, 'rmse_mph': rmse, 'n': n})
    with (OUT / 'marathon_metrics_v3.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['model', 'horizon', 'scope', 'mae_mph', 'rmse_mph', 'n'])
        w.writeheader(); w.writerows(table)

    nonzero = sum(1 for r in audit['adjustment_trace'] if r['adjustment_mph'] != 0)
    result = {
        'status': 'marathon_case_study_v3_event_supplied',
        'route': 'official NYRR KML (42.37 km)', 'frozen_radius_m': 150,
        'candidates_used': cand, 'candidate_count': len(cand),
        'event_supplied': True, 'event_type': audit['category_label'],
        'spatially_matched_links_within_150m': audit['spatial_matches_within_150m'],
        'roads_receiving_NONZERO_adjustment': nonzero,
        'all_adjustments_zero_reason': 'R3_no_supported_learned_adjustment: Athletic Race / Tour '
            f"category has only {audit['type_only_cell_detail']['n_distinct_event_groups']} distinct "
            'training event groups (< min_support 5); frozen fallback -> 0. Radius NOT widened; '
            'min_support NOT lowered.',
        'genuine_event_aware_vs_fallback': 'event WAS matched + looked up (event-aware), but the '
            'learned adjustment is 0 via the frozen fallback; this is distinct from an unmatched '
            'event or a pure normal-speed baseline.',
        'window_local': ['2026-11-01T00:00', '2026-11-01T14:45'],
        'window_caveat': 'Data ends ~14:56 local; afternoon/evening UNCOVERED. '
                         'Missing: 2026-11-01 15:00 -> 2026-11-02 00:00 local.',
        'overall': [t for t in table if t['scope'] == 'all' and t['horizon'] == 'all'],
        'by_horizon': [t for t in table if t['scope'] == 'all' and t['horizon'] != 'all'],
        'forecast_rows': len(rows),
        'caveats': ['CBMA == normal here because adjustment is 0 (R3), not because the event '
                    'was ignored. Do NOT attribute deviations to the marathon; one event, no '
                    'race-day baseline; adjacent OPEN highways, not the closed deck; closure '
                    'status unknown.'],
    }
    (OUT / 'marathon_case_study_v3.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in (
        'candidate_count', 'spatially_matched_links_within_150m',
        'roads_receiving_NONZERO_adjustment', 'all_adjustments_zero_reason',
        'overall', 'by_horizon', 'forecast_rows')}, indent=2))


if __name__ == '__main__':
    main()
