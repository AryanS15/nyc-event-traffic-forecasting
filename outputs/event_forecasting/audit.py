"""Reproducible prerequisite audit. Run: python3 PA_2026/event_forecasting/audit.py.

Traffic inspection is a bounded sample, not a full quality certification.
No models or synthetic venue coordinates are produced.
"""
import csv
import json
import importlib.util
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent

def main():
    files = sorted((ROOT / 'raw_data').glob('traffic_*.csv'))
    event_file = next(ROOT.glob('nyc_permitted_events*.csv'))
    event_counts, locations, ids = Counter(), Counter(), Counter()
    invalid = ambiguous = nonexistent = 0
    starts, ends = [], []
    tz = ZoneInfo('America/New_York')
    def dst_status(t):
        candidates = [t.replace(tzinfo=tz, fold=f) for f in (0, 1)]
        valid = [c for c in candidates if c.astimezone(ZoneInfo('UTC')).astimezone(tz).replace(tzinfo=None) == t]
        return 'nonexistent' if not valid else ('ambiguous' if len({c.utcoffset() for c in valid}) > 1 else 'normal')
    with event_file.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        event_schema = reader.fieldnames
        for r in reader:
            ids[r['event_id']] += 1
            event_counts[r['event_type']] += 1
            locations[r['event_location']] += 1
            try:
                a, b = (datetime.fromisoformat(r[k]) for k in ('start_date_time', 'end_date_time'))
                invalid += b < a
                starts.append(a); ends.append(b)
                for t in (a, b):
                    status = dst_status(t)
                    ambiguous += status == 'ambiguous'
                    nonexistent += status == 'nonexistent'
            except ValueError:
                invalid += 1
    counts = Counter()
    schemas = Counter()
    road_ids = set()
    for path in files:
        with path.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            schemas[tuple(reader.fieldnames)] += 1
            for i, r in enumerate(reader):
                if i >= 200: break
                counts['sample_rows'] += 1
                road_ids.add(r['link_id'])
                try:
                    speed = float(r['speed']); travel = float(r['travel_time'])
                    counts['zero_speed_zero_travel_time'] += speed == 0 and travel == 0
                    counts['negative_speed'] += speed < 0
                    counts['speed_over_100_in_source_units'] += speed > 100
                except ValueError:
                    counts['unparseable_speed_or_travel_time'] += 1
                try:
                    t = datetime.fromisoformat(r['data_as_of'])
                    counts['traffic_' + dst_status(t)] += 1
                    counts['timestamps_without_offset'] += t.tzinfo is None
                except ValueError:
                    counts['unparseable_timestamp'] += 1
                pts = r['link_points'].split()
                bad = False
                for pt in pts:
                    try:
                        lat, lon = map(float, pt.split(','))
                        bad |= not (40 <= lat <= 42 and -75 <= lon <= -72)
                    except ValueError:
                        bad = True
                counts['rows_with_invalid_or_truncated_geometry'] += bad
    result = dict(event_schema=event_schema, event_rows=sum(event_counts.values()),
        unique_event_ids=len(ids), repeated_event_ids=sum(n > 1 for n in ids.values()),
        event_categories=dict(event_counts), unique_text_locations=len(locations),
        missing_text_locations=locations[''], invalid_event_intervals=invalid,
        event_start_min=str(min(starts)), event_end_max=str(max(ends)),
        event_ambiguous_local_endpoints=ambiguous, event_nonexistent_local_endpoints=nonexistent,
        traffic_files=len(files), traffic_bytes=sum(p.stat().st_size for p in files),
        traffic_date_min=files[0].stem, traffic_date_max=files[-1].stem,
        traffic_schemas=[dict(columns=list(k), files=v) for k,v in schemas.items()],
        traffic_sample=dict(counts), sampled_unique_roads=len(road_ids),
        installed_packages={p:bool(importlib.util.find_spec(p)) for p in ('pandas','numpy','sklearn','xgboost','catboost','shap')},
        blockers=['No verified venue coordinates or event-to-road mapping',
                  'No source metadata establishing speed units and naive timestamp semantics',
                  'No historical schedule publication/version timestamps to establish issue-time availability',
                  'No CBMA forecasts, preparation outputs, or evaluation splits found'],
        sampling='First 200 records per daily traffic file; all event records. DST checks assume America/New_York provisionally.')
    (OUT / 'audit.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
