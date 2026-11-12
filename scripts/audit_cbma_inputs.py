"""Audit supplied CSVs without treating selected outliers as training history.

Standard-library only. Run from any directory; paths default to the project root.
"""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo('America/New_York')


def dst_state(value):
    """Classify naive wall times without guessing a DST fold or filling a gap."""
    candidates = set()
    for fold in (0, 1):
        aware = value.replace(tzinfo=NY, fold=fold)
        utc = aware.astimezone(timezone.utc)
        if utc.astimezone(NY).replace(tzinfo=None) == value:
            candidates.add(utc)
    return {0: 'nonexistent', 1: 'unambiguous', 2: 'ambiguous'}[len(candidates)]


def read_rows(path):
    with path.open(newline='', encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows, fields):
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def audit_file(path):
    rows = read_rows(path)
    with path.open(newline='', encoding='utf-8-sig') as handle:
        fields = next(csv.reader(handle))
    seen, dates, links = set(), [], set()
    counts, missing, numeric = Counter(), Counter(), {}
    for row in rows:
        key = tuple(row.get(f, '') for f in fields)
        counts['exact_duplicate_rows'] += key in seen
        seen.add(key)
        for field in fields:
            missing[field] += not row.get(field, '').strip()
        if row.get('link_id'):
            links.add(row['link_id'])
        for field in ('speed', 'travel_time'):
            if field not in row:
                continue
            try:
                value = float(row[field])
                if not math.isfinite(value):
                    raise ValueError()
                bounds = numeric.setdefault(field, {'min': value, 'max': value})
                bounds['min'], bounds['max'] = min(bounds['min'], value), max(bounds['max'], value)
                counts[field + '_zero'] += value == 0
                counts[field + '_negative'] += value < 0
            except (ValueError, TypeError):
                counts[field + '_missing_or_invalid'] += 1
        if row.get('data_as_of'):
            try:
                stamp = datetime.fromisoformat(row['data_as_of'].replace('Z', '+00:00'))
                dates.append(stamp.isoformat())
                if stamp.tzinfo is None:
                    counts['naive_timestamps'] += 1
                    counts['ny_wall_time_' + dst_state(stamp)] += 1
                else:
                    counts['offset_timestamps'] += 1
            except ValueError:
                counts['invalid_timestamps'] += 1
    return {'path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'bytes': path.stat().st_size, 'rows': len(rows), 'columns': fields,
            'missing_by_column': dict(missing), 'counts': dict(counts),
            'numeric_ranges': numeric, 'unique_links': len(links),
            'timestamp_text_min': min(dates, default=None),
            'timestamp_text_max': max(dates, default=None),
            'role': 'audit_summary_or_selected_exception_extract'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data_set')
    parser.add_argument('--output', type=Path, default=ROOT / 'outputs/cbma')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Audit exports only: raw history has a separate streaming preparation script.
    files = sorted(args.input.glob('*.csv'))
    inventories = [audit_file(p) for p in files]
    daily_path = args.input / 'traffic_daily_audit.csv'
    daily = read_rows(daily_path) if daily_path.exists() else []
    sums = {field: sum(float(row.get(field) or 0) for row in daily)
            for field in ('row_count', 'duplicate_rows', 'invalid_data_as_of',
                          'wrong_date_rows', 'speed_zero_count', 'travel_time_negative_count')}
    missing_days = [row['date'] for row in daily if row['file_exists'].lower() != 'true']
    streak_path = args.input / 'zero_link_streaks.csv'
    streaks = read_rows(streak_path) if streak_path.exists() else []
    suspect = [{**row, 'action': 'quarantine_pending_sensor_status_and_source_review'}
               for row in streaks if float(row['zero_zero_percentage']) == 100]
    if streaks:
        write_csv(args.output / 'all_zero_links.csv', suspect, list(streaks[0]) + ['action'])
    # Geometry is a candidate reference only; selected extracts may contain truncated points.
    geometry = {}
    for path in files:
        if path.name not in ('high_speed_records.csv', 'high_travel_time_records.csv', 'negative_travel_times.csv'):
            continue
        for row in read_rows(path):
            points = row.get('link_points', '')
            key = (row['link_id'], points)
            if key in geometry:
                continue
            valid = True
            try:
                pairs = [tuple(map(float, p.split(','))) for p in points.split()]
                valid = len(pairs) >= 2 and all(len(p) == 2 and 40 <= p[0] <= 42 and -75 <= p[1] <= -72 for p in pairs)
            except (ValueError, IndexError):
                valid = False
            geometry[key] = {field: row.get(field, '') for field in ('link_id', 'link_name', 'borough', 'link_points')}
            geometry[key].update(source_file=path.name, coordinate_checks_pass=valid,
                                 usable_for_matching=False)
    write_csv(args.output / 'candidate_road_geometries.csv', geometry.values(),
              ['link_id', 'link_name', 'borough', 'link_points', 'source_file',
               'coordinate_checks_pass', 'usable_for_matching'])
    raw_files = list((args.input / 'raw_data').glob('traffic_*.csv'))
    event_files = list(args.input.glob('NYC_Permitted*/nyc_permitted_events_historical_*.csv'))
    blockers = [
        'Timestamp time zone and speed/travel-time units require source confirmation; naive timestamps contain no UTC offset.',
        'Sensor status and zero-value semantics are absent; zero speed with zero travel time must not be interpreted as a closure.',
        'Road geometry completeness requires verification before spatial matching.']
    if not event_files:
        blockers.insert(0, 'Historical event records are absent.')
    else:
        blockers.insert(0, 'Historical permitted events are present; verified geocodes and prediction-time availability evidence require review. See event_preparation/README.md.')
    if not raw_files:
        blockers.insert(0, 'Full unfiltered traffic observations are absent; exception extracts cannot estimate normal speeds or representative error.')
    result = {'status': 'blocked_missing_training_inputs', 'files': inventories,
              'source_audit_totals_not_independently_verified': sums,
              'source_audit_missing_dates': missing_days,
              'all_zero_links': len(suspect), 'candidate_geometry_variants': len(geometry),
              'invalid_candidate_geometry_variants': sum(not r['coordinate_checks_pass'] for r in geometry.values()),
              'raw_traffic_files_present': len(raw_files),
              'historical_event_files_present': len(event_files),
              'blockers': blockers, 'models_fitted': 0, 'test_metrics': None}
    (args.output / 'input_audit.json').write_text(json.dumps(result, indent=2) + '\n')
    lines = ['# CBMA feasibility report', '', 'Status: blocked by missing training inputs.', '',
             f'Inspected {len(files)} CSV files. These are audit summaries and selected exception records.',
             f'Found {len(raw_files)} raw daily traffic files. Run scripts/prepare_raw_traffic.py for independent raw-data preparation.',
             'Source-audit totals below come from supplied audit exports; they are not independent verification.', '',
             *[f'- {k}: {v:g}' for k, v in sums.items()],
             f'- Missing source dates recorded by audit: {missing_days}',
             f'- Links reported as entirely zero speed / zero travel time: {len(suspect)}',
             f'- Candidate geometry variants: {len(geometry)}; failed coordinate checks: {result["invalid_candidate_geometry_variants"]}',
             '', '## Blockers', '', *['- ' + b for b in blockers], '',
             '## Interpretation and completed preparation', '',
             'Exact duplicate counts, missing fields, numerical bounds, timestamp ranges and DST classifications are in input_audit.json.',
             'The script classifies naive timestamps under a provisional America/New_York interpretation, flags both ambiguous fall-back times and nonexistent spring-forward times, and never resolves them by guessing.',
             'Zero readings with positive travel time also occur in the supplied exceptions. Zero values therefore need source-specific review, rather than blanket interpretation as stationary traffic or missingness.',
             'Extreme speeds alone do not establish invalidity. Negative travel times are invalid durations. Speed units are described as mph in the project document but are not certified by the CSV headers.',
             'Geometry candidates are exported with matching disabled: valid coordinate bounds do not establish complete road geometry.',
             '', '## Pending modeling decisions', '',
             'This audit script does not create model inputs. Provisional raw road-time aggregates are produced separately by scripts/prepare_raw_traffic.py. Final event matches, splits, training baselines, test predictions and metrics remain pending.',
             'A 15-minute aggregation interval is a candidate only. Confirm cadence and coverage on full observations before choosing it. Bin UTC instants, derive NYC weekday/time features afterward, and reject unresolved ambiguous/nonexistent local timestamps.',
             'Use training-only road/weekday/time normal-speed means with documented broader training-only fallback groups. Validate category/venue/road relative-time profiles and minimum independent-event support on validation data.',
             'Choose chronological boundaries after inspecting coverage. Group overlapping complete event windows, expand for the 120-minute forecast span, and purge boundaries so no event or forecast information interval crosses splits.',
             'Keep one forecast per road/issue-time/horizon, store simultaneous event associations separately, and validate a documented aggregation of event adjustments without duplicating traffic targets.',
             'Compare CBMA and normal speed on identical test rows using MAE/RMSE by horizon and event/ordinary period plus per-event averages. Include no-impact events, unmatched coverage and unseen categories/venues.',
             'Define a slowdown threshold using training deviations only; report test forecasts issued before observed slowdown separately. Observed future speeds may label evaluation cohorts but cannot enter predictors.',
             '', '## Reproduce', '', 'Run `python3 scripts/audit_cbma_inputs.py` from the project root. No third-party packages are required.',
             'This run does not search for or download external event data. See cbma_config.json and input_contract.md for required inputs and reusable output definitions.', '']
    (args.output / 'report.md').write_text('\n'.join(lines))
    print(json.dumps({k: result[k] for k in ('status', 'all_zero_links', 'candidate_geometry_variants', 'invalid_candidate_geometry_variants', 'models_fitted')}))


if __name__ == '__main__':
    main()
