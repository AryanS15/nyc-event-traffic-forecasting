"""Verify saved provisional bin uniqueness, arithmetic and source-row reconciliation."""
import csv
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/cbma/raw_preparation'


def main():
    summary = json.loads((OUT / 'summary.json').read_text())
    totals = summary['totals']
    # The preparation script sorts source dates and bins within each date.
    # Within-day keys suffice only after verifying no source observation has a wrong date.
    assert totals.get('wrong_local_date', 0) == 0
    count = positive_bins = readings = 0
    seen, current_date, dates_seen = set(), None, set()
    with gzip.open(OUT / 'road_time_provisional.csv.gz', 'rt') as handle:
        for row in csv.DictReader(handle):
            day = row['ny_local_time'][:10]
            if day != current_date:
                assert day not in dates_seen, 'Local dates must be contiguous in output'
                dates_seen.add(day)
                seen.clear()
                current_date = day
            key = row['link_id'], row['target_time_utc']
            assert key not in seen, 'Duplicate road-time bin'
            seen.add(key)
            count += 1
            n, z, invalid = (int(row[f]) for f in ('positive_speed_count', 'zero_speed_count', 'invalid_reading_count'))
            readings += n + z + invalid
            assert n + z + invalid > 0
            if n:
                positive_bins += 1
                mean = float(row['positive_speed_mean_source_units'])
                assert float(row['min_positive_speed']) - 1e-9 <= mean <= float(row['max_positive_speed']) + 1e-9
                inclusive = float(row['speed_mean_including_zero_source_units'])
                assert abs(inclusive - mean * n / (n + z)) < 1e-8
            else:
                assert row['positive_speed_mean_source_units'] == ''
                assert row['speed_mean_including_zero_source_units'] == ('0.0' if z else '')
    assert count == totals['road_time_bins']
    assert positive_bins == totals['bins_with_positive_speed']
    # Conflict reconciliation is intentionally strict; nonzero conflicts require a richer audit.
    assert totals.get('conflicting_road_timestamp_keys', 0) == 0
    expected = totals['rows'] - totals.get('exact_duplicate_rows', 0) - totals.get('unresolved_dst_timestamp', 0) - totals.get('invalid_timestamp', 0) - totals.get('missing_road_id', 0)
    assert readings == expected, (readings, expected)
    result = {'status': 'passed', 'unique_bins_verified': count,
              'positive_speed_bins_verified': positive_bins,
              'retained_raw_readings_reconciled': readings,
              'checks': ['unique road/UTC bins', 'mean bounds', 'zero-inclusive arithmetic', 'raw count reconciliation', 'no wrong source dates']}
    (OUT / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
