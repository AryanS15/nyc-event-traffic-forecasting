#!/usr/bin/env python3
"""Halloween case study, step 1: inspect + clean the new DOT traffic export and
convert it into the pipeline's daily-file format so the ESTABLISHED
prepare_raw_traffic.py rules (15-min bins, positive_only, DST handling) apply
unchanged. No new thresholds are invented for this event.

Input : DOT_Traffic_Speeds_20261112.csv (full Socrata export, uppercase cols,
        "YYYY Mon DD HH:MM:SS AM/PM" local timestamps, includes STATUS).
Output: outputs/cbma/halloween/
          raw_daily/traffic_2026-10-31.csv  (pipeline schema, ISO timestamps)
          raw_daily/traffic_2026-11-01.csv
          status_flags.csv.gz               (preserved STATUS per row)
          inspection.json                   (dates, columns, units, dup, DST, coverage)

The STATUS column (absent from the original training download) is preserved as a
quality flag but NOT used to change the established cleaning rule; it is reported
and cross-checked against the (0,0) no-reading pattern.
"""
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT.parent / 'DOT_Traffic_Speeds_20261112.csv'   # workspace root copy
OUT = ROOT / 'outputs/cbma/halloween'
RAWD = OUT / 'raw_daily'
NY = ZoneInfo('America/New_York')

# pipeline daily-file schema (lowercase, ISO timestamps)
PIPE_COLS = ['speed', 'travel_time', 'data_as_of', 'link_id', 'link_points', 'borough', 'link_name']


def main():
    RAWD.mkdir(parents=True, exist_ok=True)
    if not SRC.exists():
        raise SystemExit(f'source not found: {SRC}')
    sha = hashlib.sha256(SRC.read_bytes()).hexdigest()

    rows_by_date = defaultdict(list)
    status_rows = []
    stat = Counter(); boro = Counter(); missing = Counter()
    links = set(); ts_list = []
    dup_seen = set(); dup = 0
    status_zero_cross = Counter()
    dst_hour_rows = 0

    with SRC.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        src_cols = reader.fieldnames
        for row in reader:
            # local timestamp parse (12-hour)
            t_local = datetime.strptime(row['DATA_AS_OF'], '%Y %b %d %I:%M:%S %p')
            ts_list.append(t_local)
            date_key = t_local.date().isoformat()
            # ISO (naive local) string the pipeline expects; pipeline will localize
            iso = t_local.isoformat(timespec='milliseconds')

            identity = (row['LINK_ID'], row['DATA_AS_OF'], row['SPEED'], row['TRAVEL_TIME'])
            if identity in dup_seen:
                dup += 1
            else:
                dup_seen.add(identity)

            stat[row['STATUS']] += 1
            boro[row['BOROUGH']] += 1
            links.add(row['LINK_ID'])
            for c in ('SPEED', 'TRAVEL_TIME', 'DATA_AS_OF', 'LINK_ID', 'LINK_POINTS', 'BOROUGH', 'LINK_NAME'):
                if not (row.get(c) or '').strip():
                    missing[c] += 1

            sp = row['SPEED']; tt = row['TRAVEL_TIME']
            spv = float(sp) if sp else None
            ttv = float(tt) if tt else None
            status_zero_cross[(row['STATUS'], spv == 0 and ttv == 0)] += 1
            if date_key == '2026-11-01' and t_local.hour == 1:
                dst_hour_rows += 1

            rows_by_date[date_key].append({
                'speed': row['SPEED'], 'travel_time': row['TRAVEL_TIME'],
                'data_as_of': iso, 'link_id': row['LINK_ID'],
                'link_points': row['LINK_POINTS'], 'borough': row['BOROUGH'],
                'link_name': row['LINK_NAME'],
            })
            status_rows.append({'link_id': row['LINK_ID'], 'data_as_of_local': iso,
                                'status': row['STATUS'], 'speed': row['SPEED'],
                                'travel_time': row['TRAVEL_TIME']})

    # write pipeline daily files
    for date_key, rows in rows_by_date.items():
        p = RAWD / f'traffic_{date_key}.csv'
        with p.open('w', newline='') as out:
            w = csv.DictWriter(out, fieldnames=PIPE_COLS)
            w.writeheader(); w.writerows(rows)

    with gzip.open(OUT / 'status_flags.csv.gz', 'wt', newline='') as out:
        w = csv.DictWriter(out, fieldnames=['link_id', 'data_as_of_local', 'status', 'speed', 'travel_time'])
        w.writeheader(); w.writerows(status_rows)

    ts_list.sort()
    inspection = {
        'source_file': SRC.name, 'source_sha256': sha,
        'source_columns': src_cols,
        'pipeline_schema_written': PIPE_COLS,
        'rows': len(ts_list),
        'timestamp_local_min': ts_list[0].isoformat(),
        'timestamp_local_max': ts_list[-1].isoformat(),
        'rows_per_local_date': dict(Counter(t.date().isoformat() for t in ts_list)),
        'covers_oct_31': any(t.date().isoformat() == '2026-10-31' for t in ts_list),
        'covers_after_midnight_nov1': any(t.date().isoformat() == '2026-11-01' for t in ts_list),
        'distinct_link_ids': len(links),
        'boroughs': dict(boro),
        'missing_by_column': dict(missing),
        'exact_duplicate_rows': dup,
        'status_value_counts': dict(stat),
        'status_vs_zerozero_crosstab': {f'{k[0]}|zerozero={k[1]}': v
                                        for k, v in sorted(status_zero_cross.items())},
        'status_semantics_note': "STATUS 0 = valid reading; STATUS -101 = sensor "
            "error/unreliable (mostly the (0,0) no-reading sentinel). Preserved as "
            "quality flag; established positive_only rule already excludes zeros.",
        'dst_fallback_note': "Nov 1 2026 fall-back: local 01:00-01:59 repeats. "
            f"{dst_hour_rows} rows fall in that ambiguous local hour and will be "
            "flagged unresolved_dst by prepare_raw_traffic.py (not guessed).",
        'nov1_ambiguous_local_hour_rows': dst_hour_rows,
        'units_note': "speed = mph (provisional, source-documented), travel_time = seconds; "
                      "unchanged from training assumptions.",
    }
    (OUT / 'inspection.json').write_text(json.dumps(inspection, indent=2) + '\n')
    print(json.dumps({k: inspection[k] for k in (
        'rows', 'timestamp_local_min', 'timestamp_local_max', 'rows_per_local_date',
        'covers_oct_31', 'covers_after_midnight_nov1', 'distinct_link_ids',
        'exact_duplicate_rows', 'status_value_counts', 'nov1_ambiguous_local_hour_rows')},
        indent=2))


if __name__ == '__main__':
    main()
