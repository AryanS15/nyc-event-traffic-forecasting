"""Audit and normalize permitted-event history without inventing geocodes or availability."""
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from prepare_raw_traffic import NY, resolve_minute

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data_set/NYC_Permitted_Events_Historical_2026-11-12'
OUT = ROOT / 'outputs/cbma/event_preparation'


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def normalize_time(value, cache):
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError):
        return None, 'invalid_or_missing'
    if stamp.tzinfo is not None:
        return stamp.astimezone(timezone.utc), 'explicit_offset'
    minute = resolve_minute(stamp, cache)
    if minute is None:
        return None, 'unresolved_dst'
    return minute + timedelta(seconds=stamp.second, microseconds=stamp.microsecond), 'assumed_nyc_local'


def write_csv(path, rows, fields):
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    path = next(SOURCE.glob('nyc_permitted_events_historical_*.csv'))
    manifest = json.loads((SOURCE / 'collection_manifest.json').read_text())
    schema = json.loads((SOURCE / 'raw/historical/schema.json').read_text())
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        rows = list(reader)
    counts, missing, categories, boroughs, closures = Counter(), Counter(), Counter(), Counter(), Counter()
    seen, cache, events, occurrences, locations = set(), {}, {}, {}, {}
    event_types = defaultdict(set)
    start_limit = datetime(2025, 10, 1, tzinfo=NY).astimezone(timezone.utc)
    end_limit = datetime(2026, 10, 1, tzinfo=NY).astimezone(timezone.utc)
    normalized_fields = columns + ['source_row_number', 'occurrence_id', 'location_key',
        'start_time_utc_provisional', 'end_time_utc_provisional', 'time_quality',
        'duration_hours', 'overlaps_traffic_calendar', 'metadata_availability', 'spatial_match_status']
    with gzip.open(OUT / 'event_records_normalized.csv.gz', 'wt', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=normalized_fields)
        writer.writeheader()
        for number, row in enumerate(rows, 2):
            counts['source_rows'] += 1
            for key, value in row.items():
                missing[key] += not value.strip()
            key = tuple(row.get(c, '') for c in columns)
            if key in seen:
                counts['exact_duplicates_removed'] += 1
                continue
            seen.add(key)
            event_id = row['event_id']
            categories[row['event_type']] += 1
            boroughs[row['event_borough']] += 1
            closures[row['street_closure_type']] += 1
            event_types[event_id].add(row['event_type'])
            start, sq = normalize_time(row['start_date_time'], cache)
            end, eq = normalize_time(row['end_date_time'], cache)
            valid = start is not None and end is not None and end > start
            quality = 'valid_provisional' if valid else f'unusable:{sq}/{eq}'
            if start is not None and end is not None and end <= start:
                quality = 'nonpositive_duration'
                counts['zero_duration' if start == end else 'end_before_start'] += 1
            counts[quality] += 1
            duration = (end - start).total_seconds() / 3600 if valid else None
            counts['windows_over_7_days'] += valid and duration > 168
            overlap = valid and start < end_limit and end > start_limit
            counts['rows_overlapping_traffic_calendar'] += overlap
            location_key = digest(row['event_borough'].strip() + '|' + row['event_location'].strip())
            occurrence_id = digest(event_id + '|' + row['start_date_time'] + '|' + row['end_date_time'])
            if location_key not in locations:
                locations[location_key] = {'location_key': location_key, 'borough': row['event_borough'],
                    'event_location': row['event_location'], 'source_row_count': 0,
                    'latitude': '', 'longitude': '', 'geometry_wkt': '', 'coordinate_source': '',
                    'verification_status': 'unresolved_text_location'}
            locations[location_key]['source_row_count'] += 1
            if occurrence_id not in occurrences:
                occurrences[occurrence_id] = {'occurrence_id': occurrence_id, 'event_id': event_id,
                    'start_time_utc_provisional': start.isoformat() if start else '',
                    'end_time_utc_provisional': end.isoformat() if end else '',
                    'source_row_count': 0, 'location_keys': set()}
            occurrences[occurrence_id]['source_row_count'] += 1
            occurrences[occurrence_id]['location_keys'].add(location_key)
            if valid:
                if event_id not in events:
                    events[event_id] = [start, end, 0]
                events[event_id][0] = min(events[event_id][0], start)
                events[event_id][1] = max(events[event_id][1], end)
                events[event_id][2] += 1
            writer.writerow({**row, 'source_row_number': number, 'occurrence_id': occurrence_id,
                'location_key': location_key, 'start_time_utc_provisional': start.isoformat() if start else '',
                'end_time_utc_provisional': end.isoformat() if end else '', 'time_quality': quality,
                'duration_hours': duration if duration is not None else '',
                'overlaps_traffic_calendar': overlap, 'metadata_availability': 'unknown_retrospective_snapshot',
                'spatial_match_status': 'unresolved_text_location'})
    occurrence_rows = [{**row, 'location_keys': json.dumps(sorted(row['location_keys']))} for row in occurrences.values()]
    write_csv(OUT / 'event_occurrences.csv', occurrence_rows,
              ['occurrence_id', 'event_id', 'start_time_utc_provisional', 'end_time_utc_provisional', 'source_row_count', 'location_keys'])
    write_csv(OUT / 'location_resolution_queue.csv', locations.values(),
              ['location_key', 'borough', 'event_location', 'source_row_count', 'latitude', 'longitude', 'geometry_wkt', 'coordinate_source', 'verification_status'])
    write_csv(OUT / 'event_id_windows.csv',
              ({'event_id': key, 'first_start_utc': v[0].isoformat(), 'last_end_utc': v[1].isoformat(),
                'span_days': (v[1]-v[0]).total_seconds()/86400, 'source_rows': v[2]} for key,v in events.items()),
              ['event_id', 'first_start_utc', 'last_end_utc', 'span_days', 'source_rows'])
    # Diagnostic only: global temporal overlap ignores location and cannot define road associations.
    intervals = sorted((max(start_limit, v[0]-timedelta(hours=2)), min(end_limit,v[1]+timedelta(hours=2)))
                       for v in events.values() if v[0]<end_limit and v[1]>start_limit)
    components = []
    for a,b in intervals:
        if components and a <= components[-1][1]:
            components[-1][1] = max(components[-1][1],b)
        else:
            components.append([a,b])
    result = {'status': 'events_normalized; spatial_matching_and_as_of_validation_blocked',
        'source_file': str(path.relative_to(ROOT)), 'source_sha256': sha,
        'collection_completed_at_utc': manifest.get('collection_completed_at_utc'),
        'columns': columns, 'counts': dict(counts), 'missing_by_column': dict(missing),
        'source_start_range': [min(r['start_date_time'] for r in rows), max(r['start_date_time'] for r in rows)],
        'source_end_range': [min(r['end_date_time'] for r in rows), max(r['end_date_time'] for r in rows)],
        'distinct_event_ids': len(event_types), 'distinct_occurrences': len(occurrences),
        'distinct_borough_location_strings': len(locations),
        'event_ids_with_multiple_categories': sum(len(v)>1 for v in event_types.values()),
        'event_ids_spanning_over_30_days': sum((v[1]-v[0]).total_seconds()>30*86400 for v in events.values()),
        'event_types': dict(categories), 'boroughs': dict(boroughs), 'closure_types': dict(closures),
        'coordinate_columns_present': False, 'event_publication_columns_present': False,
        'global_temporal_components_with_2h_padding_diagnostic_only': [[a.isoformat(),b.isoformat()] for a,b in components],
        'source_column_descriptions': {c['fieldName']: c.get('description','') for c in schema['columns'] if not c['fieldName'].startswith(':')},
        'blockers': ['Event locations are text only; verified point/line/polygon geocodes are required for road-distance matching.',
            '46 of 125 traffic geometry variants fail coordinate checks; complete authoritative road polylines are required.',
            'Snapshot was collected after historical outcomes. Original schedule/category publication times are not supplied, so strict prediction-time availability cannot be verified.',
            'Naive timestamps and traffic speed units require source confirmation.',
            'Repeated permits and long-running windows require a documented occurrence/grouping policy before chronological splits.'],
        'models_fitted': 0, 'test_metrics': None}
    (OUT / 'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    lines = ['# Permitted-event preparation', '',
        f'Inspected {len(rows):,} source records, {len(event_types):,} distinct event IDs, {len(occurrences):,} event-ID/start/end occurrences and {len(locations):,} borough/location text combinations.',
        f'Source snapshot collected: {result["collection_completed_at_utc"]}.', '',
        '## Prepared artifacts', '',
        '- `event_records_normalized.csv.gz`: exact duplicates removed; source row references, provisional UTC timestamps, quality flags, occurrence and location keys. Original fields retained.',
        '- `event_occurrences.csv`: event ID and scheduled-window combinations with all associated location keys; recurring sessions are not silently collapsed.',
        '- `event_id_windows.csv`: earliest/latest windows per original event ID for leakage review.',
        '- `location_resolution_queue.csv`: source locations and empty verified-coordinate fields. No coordinates or locations have been invented.',
        '- `summary.json`: source fingerprint, quality counts, source descriptions and overlap diagnostics.', '',
        '## Time and coverage', '',
        *[f'- {key}: {value:,}' for key,value in counts.items()], '',
        'Source descriptions define start/end as permit setup/breakdown times, not necessarily public event start/end. Timing features must retain that meaning.',
        'Timestamps are provisionally treated as NYC local time; unresolved DST wall times and nonpositive windows are flagged, not repaired. Calendar overlap is not evidence of spatial proximity or traffic impact.', '',
        '## Remaining blockers', '', *['- '+b for b in result['blockers']], '',
        f'Global temporal overlap with two hours of padding creates {len(components)} connected component(s). This diagnostic ignores geography; it cannot be used as a road match or as evidence that all these events affect the same roads.',
        'Do not drop recurring sports, long permits, or no-impact events merely to obtain a convenient split. Define a defensible event scope/grouping policy and retain exclusion coverage in the final report.',
        'No spatial matches, model splits, CBMA profiles or test results were generated from borough-only or guessed locations. A borough centroid or road-name text match would not satisfy the requested distance-to-road matching.', '',
        '## Reproduce', '', 'Run `python3 scripts/prepare_permitted_events.py`. Standard library only. Source files are unchanged.', '']
    (OUT / 'README.md').write_text('\n'.join(lines))
    config_path=ROOT/'cbma_config.json'
    config=json.loads(config_path.read_text())
    config.update(status=result['status'], historical_events_file=result['source_file'])
    config_path.write_text(json.dumps(config,indent=2)+'\n')
    (ROOT/'outputs/cbma/report.md').write_text('# CBMA preparation status\n\nBoth traffic history and historical permitted-event records are available and processed.\n\n- [Traffic preparation](raw_preparation/README.md)\n- [Event preparation and remaining blockers](event_preparation/README.md)\n\nVerified geocodes, complete road polylines and schedule availability evidence remain unresolved. No CBMA model or test results have been fabricated.\n')
    print(json.dumps({key:result[key] for key in ['status','counts','distinct_event_ids','distinct_occurrences','distinct_borough_location_strings','event_ids_spanning_over_30_days']}))


if __name__ == '__main__':
    main()
