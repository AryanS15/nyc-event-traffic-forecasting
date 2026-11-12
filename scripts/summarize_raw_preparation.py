"""Summarize completed raw preparation and create a standalone SVG quality chart."""
import csv
import html
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/cbma/raw_preparation'


def main():
    result = json.loads((OUT / 'summary.json').read_text())
    events_ready = (ROOT / 'outputs/cbma/event_preparation/summary.json').exists()
    totals = result['totals']
    monthly = defaultdict(lambda: [0, 0])
    with (OUT / 'daily_audit.csv').open() as handle:
        for row in csv.DictReader(handle):
            month = row['file'][8:15]
            monthly[month][0] += int(row.get('rows') or 0)
            monthly[month][1] += int(row.get('speed_zero') or 0)
    maximum = max(n[0] for n in monthly.values())
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="620" viewBox="0 0 1000 620">',
           '<rect width="1000" height="620" fill="white"/>',
           '<g font-family="Arial,sans-serif" fill="#172233">',
           '<text x="30" y="36" font-size="23">Raw traffic observations by month</text>',
           '<text x="30" y="62" font-size="14">Gray: all observations; orange: zero-speed readings (quality meaning unresolved)</text>']
    for index, (month, (count, zeros)) in enumerate(sorted(monthly.items())):
        y = 92 + index * 38
        svg.extend([f'<text x="30" y="{y+16}" font-size="14">{html.escape(month)}</text>',
                    f'<rect x="120" y="{y}" width="{640*count/maximum:.1f}" height="23" fill="#d5dee7"/>',
                    f'<rect x="120" y="{y}" width="{640*zeros/maximum:.1f}" height="23" fill="#dc8b36"/>',
                    f'<text x="780" y="{y+16}" font-size="13">{count:,} / {zeros:,} zero</text>'])
    svg.extend(['<text x="30" y="585" font-size="13">Independent raw-data audit; descriptive counts only. No CBMA model has been fitted.</text>', '</g></svg>'])
    (OUT / 'raw_quality.svg').write_text('\n'.join(svg))
    rows = [f'- **{key}:** {value:,}' for key, value in totals.items()]
    lines = ['# Raw traffic preparation results', '',
        'The raw traffic history is available and has now been independently processed. This supersedes the earlier finding that full traffic history was missing.', '',
        f'Coverage: {result["first_file_date"]} to {result["last_file_date"]}, {len(result["source_files"])} daily files, {result["unique_roads"]} road links.', '',
        *rows, '',
        f'Missing daily files within this date range: {result["missing_file_dates_within_range"]}.',
        f'Geometry variants: {result["geometry_variants"]}; variants failing coordinate checks: {result["invalid_geometry_variants"]}. Complete geometry remains unverified even for variants passing the checks.', '',
        '## Prepared artifacts', '',
        '- `road_time_provisional.csv.gz`: one road/UTC interval-start row per observed bin, including positive-only and zero-inclusive means, valid/invalid reading counts and local calendar fields.',
        '- `daily_audit.csv`: independently computed file-level quality and coverage counts.',
        '- `summary.json`: totals, observation cadence, bin support distribution, assumptions, file schemas and SHA-256 provenance.',
        '- `road_geometry_candidates.csv`: distinct supplied geometries with quality flags; matching disabled until completeness is verified.',
        '- `raw_quality.svg`: descriptive monthly observation and zero-speed counts.', '',
        '## Interval choice and time handling', '',
        f'Provisional bins are {result["bin_minutes"]} minutes. Most common within-file observation gaps in seconds (gap, count): {result["cadence_top_seconds_within_daily_files"][:8]}.',
        'The dominant observation gap is approximately 5 minutes and most 15-minute bins contain 3 readings, supporting 15 minutes as a provisional aggregation interval. It remains subject to source time-zone, units, quality and event-coverage review. Sparse bins remain visible through reading counts; missing bins are not filled and are never interpreted as stationary traffic.',
        'Naive source times are provisionally interpreted as America/New_York. Confirm the source time-zone convention before modeling. Ambiguous fall-back and nonexistent spring-forward timestamps are excluded; no fold is guessed.',
        'Bins represent intervals starting at the given timestamp. Features using observed bins must wait until the interval ends and allow for publication latency. Final forecast examples must state whether targets are interval averages or instantaneous speeds.', '',
        '## Quality limitations', '',
        *['- ' + value for value in result['assumptions']], '',
        'Geometry and quality policies must be resolved before final preparation. The CSV alone cannot establish sensor status, closure semantics, speed units or source publication latency.', '',
        '## Remaining blocker', '',
        ('Historical permitted events are now available. See ../event_preparation/README.md for preparation results and unresolved spatial coordinates, schedule quality and prediction-time availability evidence.' if events_ready else 'Historical event records are still absent from the workspace. Supply stable event IDs, schedules and time zones, categories, venues and verified locations, together with evidence of which attributes were known at forecast issue time.'),
        'No event-to-road matches, final splits, CBMA profiles, test predictions or evaluation metrics have been created. Splits require complete event windows to prevent overlapping events crossing boundaries. The provisional bins can be reused after the remaining input assumptions are resolved.', '',
        '## Reproduce', '', '```sh', 'python3 scripts/audit_cbma_inputs.py',
        'python3 scripts/prepare_raw_traffic.py', 'python3 scripts/summarize_raw_preparation.py', 'python3 scripts/verify_raw_preparation.py', '```', '',
        'Python 3 with the standard library and America/New_York time-zone data is sufficient. Source files are read without modification.', '']
    (OUT / 'README.md').write_text('\n'.join(lines))
    config_path = ROOT / 'cbma_config.json'
    config = json.loads(config_path.read_text())
    config['status'] = ('events_normalized; spatial_matching_and_as_of_validation_blocked' if events_ready else 'raw_traffic_prepared_provisionally; historical_events_missing')
    config_path.write_text(json.dumps(config, indent=2) + '\n')
    overview = ROOT / 'outputs/cbma/report.md'
    overview.write_text('# CBMA preparation status\n\nRaw traffic history has been independently processed.\n\nSee [raw preparation results](raw_preparation/README.md) for findings and artifacts.\n\n' + ('Historical permitted events are processed: see [event preparation](event_preparation/README.md) for spatial, schedule-quality and prediction-time availability blockers.' if events_ready else 'Historical event records remain missing.') + '\n\nNo CBMA model or test metrics have been produced.\n')
    print('Saved raw-preparation report and descriptive quality chart.')


if __name__ == '__main__':
    main()
