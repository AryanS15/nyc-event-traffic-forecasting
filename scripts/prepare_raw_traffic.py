"""Stream daily raw traffic into provisional road-time bins, with an independent audit.

No event data, training baselines or evaluation splits are inferred. Standard library only.
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo('America/New_York')
UTC = timezone.utc


def resolve_minute(stamp, cache):
    key = stamp.replace(second=0, microsecond=0)
    if key not in cache:
        possibilities = set()
        for fold in (0, 1):
            utc = key.replace(tzinfo=NY, fold=fold).astimezone(UTC)
            if utc.astimezone(NY).replace(tzinfo=None) == key:
                possibilities.add(utc)
        cache[key] = next(iter(possibilities)) if len(possibilities) == 1 else None
    return cache[key]


def finite(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data_set/raw_data')
    parser.add_argument('--output', type=Path, default=ROOT / 'outputs/cbma/raw_preparation')
    parser.add_argument('--bin-minutes', type=int, default=15)
    args = parser.parse_args()
    if args.bin_minutes <= 0 or 60 % args.bin_minutes:
        parser.error('bin-minutes must be a positive divisor of 60')
    args.output.mkdir(parents=True, exist_ok=True)
    paths = sorted(args.input.glob('traffic_*.csv'))
    if not paths:
        parser.error('No traffic_*.csv files found')
    totals, missing, cadence = Counter(), Counter(), Counter()
    daily, manifest, geometry = [], [], {}
    counts_per_bin, raw_dates, roads = Counter(), [], set()
    bin_fields = ['link_id', 'target_time_utc', 'ny_local_time', 'ny_weekday',
                  'positive_speed_mean_source_units', 'speed_mean_including_zero_source_units',
                  'positive_speed_count', 'zero_speed_count', 'invalid_reading_count',
                  'min_positive_speed', 'max_positive_speed', 'provisional_quality_policy']
    output_path = args.output / 'road_time_provisional.csv.gz'
    with gzip.open(output_path, 'wt', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=bin_fields)
        writer.writeheader()
        for index, path in enumerate(paths):
            count, cache, observations, conflict = Counter(), {}, {}, set()
            first, last, seen, bins = None, None, set(), {}
            sha = hashlib.sha256()
            with path.open('rb') as binary:
                for chunk in iter(lambda: binary.read(1024 * 1024), b''):
                    sha.update(chunk)
            with path.open(newline='', encoding='utf-8-sig') as handle:
                reader = csv.DictReader(handle)
                columns = reader.fieldnames
                required = {'speed', 'travel_time', 'data_as_of', 'link_id', 'link_points'}
                if not required <= set(columns or []):
                    raise ValueError(f'{path}: missing required columns {required - set(columns or [])}')
                for row in reader:
                    count['rows'] += 1
                    for key in columns:
                        missing[key] += not (row.get(key) or '').strip()
                    identity = tuple(row.get(key) for key in columns)
                    if identity in seen:
                        count['exact_duplicate_rows'] += 1
                        continue
                    seen.add(identity)
                    road = row.get('link_id')
                    if not road:
                        count['missing_road_id'] += 1
                        continue
                    roads.add(road)
                    points = row.get('link_points', '')
                    geometry_key = (road, points)
                    if geometry_key not in geometry:
                        okay = True
                        try:
                            pairs = [tuple(map(float, p.split(','))) for p in points.split()]
                            okay = len(pairs) >= 2 and all(len(p) == 2 and 40 <= p[0] <= 42 and -75 <= p[1] <= -72 for p in pairs)
                        except (ValueError, IndexError):
                            okay = False
                        geometry[geometry_key] = {'link_id': road, 'link_name': row.get('link_name', ''),
                            'borough': row.get('borough', ''), 'link_points': points,
                            'coordinate_checks_pass': okay, 'usable_for_matching': False}
                    speed, travel = finite(row.get('speed')), finite(row.get('travel_time'))
                    count['speed_zero'] += speed == 0
                    count['speed_negative'] += speed is not None and speed < 0
                    count['speed_invalid'] += speed is None
                    count['travel_time_negative'] += travel is not None and travel < 0
                    count['travel_time_invalid'] += travel is None
                    count['zero_speed_zero_travel_time'] += speed == 0 and travel == 0
                    try:
                        stamp = datetime.fromisoformat(row['data_as_of'].replace('Z', '+00:00'))
                    except (ValueError, TypeError):
                        count['invalid_timestamp'] += 1
                        continue
                    if stamp.tzinfo is None:
                        count['naive_timestamp'] += 1
                        minute = resolve_minute(stamp, cache)
                        if minute is None:
                            count['unresolved_dst_timestamp'] += 1
                            continue
                        utc = minute + timedelta(seconds=stamp.second, microseconds=stamp.microsecond)
                    else:
                        utc = stamp.astimezone(UTC)
                    first = utc if first is None else min(first, utc)
                    last = utc if last is None else max(last, utc)
                    count['wrong_local_date'] += utc.astimezone(NY).date().isoformat() != path.stem.removeprefix('traffic_')
                    key = (road, utc)
                    if key in conflict:
                        count['additional_conflicting_rows'] += 1
                        continue
                    if key in observations:
                        count['conflicting_road_timestamp_keys'] += 1
                        observations.pop(key)
                        conflict.add(key)
                    else:
                        observations[key] = (speed, travel)
            by_road = defaultdict(list)
            for (road, utc), (speed, travel) in observations.items():
                by_road[road].append(utc)
                minute = utc.replace(second=0, microsecond=0, minute=utc.minute // args.bin_minutes * args.bin_minutes)
                key = (road, minute)
                item = bins.setdefault(key, [0., 0, 0, 0, None, None])
                if speed is None or speed < 0 or travel is None or travel < 0:
                    item[3] += 1
                elif speed == 0:
                    item[2] += 1
                else:
                    item[0] += speed
                    item[1] += 1
                    item[4] = speed if item[4] is None else min(item[4], speed)
                    item[5] = speed if item[5] is None else max(item[5], speed)
            for times in by_road.values():
                times.sort()
                for a, b in zip(times, times[1:]):
                    cadence[round((b - a).total_seconds())] += 1
            for (road, utc), item in sorted(bins.items()):
                total, positive, zero, invalid, low, high = item
                counts_per_bin[str(positive + zero)] += 1
                local = utc.astimezone(NY)
                writer.writerow(dict(zip(bin_fields, [road, utc.isoformat(), local.isoformat(), local.weekday(),
                    total / positive if positive else '', total / (positive + zero) if positive + zero else '',
                    positive, zero, invalid, low, high, 'provisional_positive_only; zero sensitivity retained'])))
            count['road_time_bins'] = len(bins)
            count['bins_with_positive_speed'] = sum(item[1] > 0 for item in bins.values())
            count['bins_without_positive_speed'] = sum(item[1] == 0 for item in bins.values())
            totals.update(count)
            daily.append({'file': path.name, **count, 'first_resolved_utc': first.isoformat() if first else '',
                          'last_resolved_utc': last.isoformat() if last else ''})
            raw_dates.append(path.stem.removeprefix('traffic_'))
            manifest.append({'file': path.name, 'bytes': path.stat().st_size, 'sha256': sha.hexdigest(), 'columns': columns})
            if (index + 1) % 30 == 0 or index + 1 == len(paths):
                print(f'Prepared {index + 1}/{len(paths)} files; {totals["rows"]:,} raw rows', flush=True)
    fields = sorted(set().union(*(row.keys() for row in daily)))
    with (args.output / 'daily_audit.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        writer.writerows(daily)
    with (args.output / 'road_geometry_candidates.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=['link_id', 'link_name', 'borough', 'link_points', 'coordinate_checks_pass', 'usable_for_matching'])
        writer.writeheader()
        writer.writerows(geometry.values())
    start, end = datetime.fromisoformat(min(raw_dates)).date(), datetime.fromisoformat(max(raw_dates)).date()
    expected_dates = {(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)}
    report = {'status': 'traffic_prepared_provisionally; historical_events_absent',
        'totals': dict(totals), 'missing_by_column': dict(missing), 'unique_roads': len(roads),
        'first_file_date': min(raw_dates), 'last_file_date': max(raw_dates),
        'missing_file_dates_within_range': sorted(expected_dates - set(raw_dates)),
        'cadence_top_seconds_within_daily_files': cadence.most_common(20),
        'readings_per_bin_distribution': dict(counts_per_bin), 'bin_minutes': args.bin_minutes,
        'geometry_variants': len(geometry), 'invalid_geometry_variants': sum(not row['coordinate_checks_pass'] for row in geometry.values()),
        'assumptions': ['Naive source timestamps provisionally interpreted as NYC local time; source confirmation required.',
            'Ambiguous and nonexistent DST wall times excluded, never guessed.',
            'Speed units retained as source units; mph certification pending.',
            'Positive-only means exclude all zero speeds pending sensor review; zero-inclusive means retained for sensitivity.',
            'Nonfinite/negative speed or travel time excluded; extreme positive speeds retained.',
            'Bin timestamps are interval starts, not instantaneous observations. Historical features may use a bin only after its end plus publication latency.',
            'Cadence measured within files, not across midnight boundaries.',
            'Conflicting road/timestamp readings quarantined within daily files; final uniqueness across files requires confirmation if wrong-date counts are nonzero.',
            'No train/validation/test splits assigned until complete overlapping event windows are known.'],
        'source_files': manifest}
    (args.output / 'summary.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: report[key] for key in ('status', 'totals', 'unique_roads', 'geometry_variants', 'invalid_geometry_variants')}), flush=True)


if __name__ == '__main__':
    main()
