#!/usr/bin/env python3
"""Retrospective marathon case study (frozen CBMA), restricted to the covered
window on nearby monitored OPEN highways. Reuses frozen training-only profiles;
no tuning on Nov 1; no new model families.

Candidate selection is by GEOGRAPHY + COVERAGE QUALITY only (not forecast
results): links within 1 km of the corrected route, historically usable
(>=50% valid bins), with >= MIN_RACEDAY_POS_BINS valid Nov-1 bins, recovered
geometry. These are parallel/adjacent highways (Gowanus/BQE/FDR), explicitly NOT
the closed race deck (the only on-route monitored links, Verrazzano, are dead).

Event/CBMA: the frozen event data contains NO 2026-11-01 marathon with geometry
(only 2025 text-only records), so under the established 150 m rule there is NO
marathon road match -> event adjustment = 0 -> CBMA == normal. Reported, not
hidden. The radius is NOT changed and no new adjustment is introduced.

Window: data ends ~2026-11-01 14:56 local, so target intervals are restricted to
<= 14:45 local. Morning/early-afternoon race traffic only; afternoon/evening
UNCOVERED. DST ambiguous 01:00-01:59 bins already excluded upstream.

Run: python3 scripts/marathon_case_study.py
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
NY = ZoneInfo('America/New_York')
UTC = timezone.utc

HORIZONS = [30, 60, 120]
HISTORY_BINS = 4
BIN_MIN = 15
MIN_RACEDAY_POS_BINS = 20        # documented minimum coverage to be evaluable
LAST_TARGET_LOCAL = datetime(2026, 11, 1, 14, 45, tzinfo=NY)   # data ends 14:56

# Marathon known schedule (local). Used ONLY for phase labeling / event-relative
# timing, never future traffic. First wave ~08:00; mass waves through ~11:00.
RACE_START = datetime(2026, 11, 1, 8, 0, tzinfo=NY)
RACE_ACTIVE_END = datetime(2026, 11, 1, 16, 0, tzinfo=NY)   # course broadly active


def load_normal():
    prof = {}; rsum = defaultdict(float); rcnt = defaultdict(float)
    with gzip.open(MOD / 'normal_speed_profiles.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            v = float(row['training_normal_speed']); c = float(row['training_sample_count'])
            prof[(row['link_id'], int(row['ny_weekday']), int(row['minute_of_day']))] = v
            rsum[row['link_id']] += v * c; rcnt[row['link_id']] += c
    return prof, {r: rsum[r] / rcnt[r] for r in rcnt}


def select_candidates():
    """geography + coverage only."""
    rows = list(csv.DictReader((OUT / 'candidate_links_v2.csv').open()))
    sel = [r for r in rows
           if float(r['distance_m']) <= 1000
           and r['coverage_class'] == 'usable_ge50pct'
           and r['geometry_status'] == 'recovered'
           and int(r['nov1_positive_bins']) >= MIN_RACEDAY_POS_BINS]
    return sel


def load_nov1_obs(cand_ids):
    obs = {}
    with gzip.open(HAL / 'prepared/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['link_id'] not in cand_ids:
                continue
            v = row['positive_speed_mean_source_units']
            if v == '' or not row['ny_local_time'].startswith('2026-11-01'):
                continue
            t = datetime.fromisoformat(row['target_time_utc'])
            obs[(row['link_id'], t)] = float(v)
    return obs


def main():
    prof, road_fb = load_normal()
    cand = select_candidates()
    cand_ids = {r['link_id'] for r in cand}
    obs = load_nov1_obs(cand_ids)
    print(f"candidates (geography+coverage only): {len(cand)} -> {sorted(cand_ids)}")

    # frozen model has NO marathon match -> adjustment 0 for all (documented)
    matched = {}   # intentionally empty; established rule gives no marathon match

    step = timedelta(minutes=BIN_MIN)
    last_utc = LAST_TARGET_LOCAL.astimezone(UTC)

    def normal_pred(road, target_utc):
        loc = target_utc.astimezone(NY)
        k = (road, loc.weekday(), loc.hour * 60 + loc.minute)
        if k in prof:
            return prof[k], 'road_weekday_timeofday'
        if road in road_fb:
            return road_fb[road], 'road_training_fallback'
        return None, 'none'

    def phase(t_utc):
        t = t_utc.astimezone(NY)
        if t < RACE_START:
            return 'pre_race'
        if t <= RACE_ACTIVE_END:
            return 'race_active_covered'
        return 'post'

    rows = []
    acc = defaultdict(lambda: [0.0, 0.0, 0])
    for road in sorted(cand_ids):
        rbins = {t for (r, t) in obs if r == road}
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
                adj = float(matched.get(road, 0.0))
                actual = obs[(road, target)]
                ph = phase(target)
                rows.append({'link_id': road, 'issue_time_utc': issue.isoformat(),
                             'horizon_minutes': h, 'target_time_utc': target.isoformat(),
                             'target_local': target.astimezone(NY).isoformat(),
                             'normal_pred_mph': f'{npred:.6g}', 'normal_source': nsrc,
                             'cbma_adjustment_mph': f'{adj:.6g}', 'cbma_pred_mph': f'{npred+adj:.6g}',
                             'actual_speed_mph': f'{actual:.6g}', 'race_phase': ph,
                             'event_matched': str(road in matched)})
                for model, pred in (('normal', npred), ('cbma', npred + adj)):
                    e = actual - pred
                    for key in ((model, str(h), road), (model, str(h), 'all'),
                                (model, 'all', road), (model, 'all', 'all')):
                        a = acc[key]; a[0] += abs(e); a[1] += e * e; a[2] += 1

    with gzip.open(OUT / 'marathon_predictions.csv.gz', 'wt', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ['link_id'])
        w.writeheader(); w.writerows(rows)

    def mr(a):
        return (round(a[0] / a[2], 4), round(math.sqrt(a[1] / a[2]), 4), a[2]) if a[2] else (None, None, 0)

    table = []
    for (model, hz, scope), a in sorted(acc.items()):
        mae, rmse, n = mr(a)
        table.append({'model': model, 'horizon': hz, 'scope': scope,
                      'mae_mph': mae, 'rmse_mph': rmse, 'n': n})
    with (OUT / 'marathon_metrics_by_road_horizon.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['model', 'horizon', 'scope', 'mae_mph', 'rmse_mph', 'n'])
        w.writeheader(); w.writerows(table)

    overall = [t for t in table if t['scope'] == 'all' and t['horizon'] == 'all']
    byhz = [t for t in table if t['scope'] == 'all' and t['horizon'] != 'all']
    metrics = {
        'status': 'marathon_case_study_restricted_window',
        'decision': 'GO (restricted): nearby OPEN-highway speeds, morning-early-afternoon only',
        'candidates_used': sorted(cand_ids), 'candidate_count': len(cand_ids),
        'selection_basis': 'geography + coverage quality only (not forecast results)',
        'frozen_training_boundary_utc': '2026-06-13T15:49:30+00:00',
        'training_predates_nov1': True,
        'event_match': 'NONE (no 2026-11-01 marathon geometry in frozen event data; '
                       '150 m rule unchanged) -> CBMA adjustment 0 -> CBMA == normal',
        'window_local': ['2026-11-01T00:00', '2026-11-01T14:45'],
        'window_caveat': 'Data ends ~14:56 local; afternoon/evening race traffic UNCOVERED. '
                         'Missing period for full-day analysis: ~2026-11-01 15:00 -> 2026-11-02 00:00 local.',
        'min_raceday_positive_bins_required': MIN_RACEDAY_POS_BINS,
        'forecast_rows': len(rows),
        'overall': overall, 'by_horizon': byhz,
        'caveats': [
            'CBMA identical to normal here (no event match); do not credit/blame CBMA.',
            'Nearby OPEN highways, NOT the closed race deck; associations, not causation.',
            'Do not attribute deviations to the marathon; one partial day, no baseline of normal race-day pattern.',
            'Missing readings are absent data, not zero speed.',
        ],
    }
    (OUT / 'marathon_case_study.json').write_text(json.dumps(metrics, indent=2) + '\n')
    print(json.dumps({k: metrics[k] for k in (
        'decision', 'candidate_count', 'event_match', 'forecast_rows', 'overall', 'by_horizon')}, indent=2))


if __name__ == '__main__':
    main()
