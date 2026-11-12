# Permitted-event preparation

Inspected 184,136 source records, 43,463 distinct event IDs, 184,136 event-ID/start/end occurrences and 9,110 borough/location text combinations.
Source snapshot collected: 2026-11-12T16:56:09.166573+00:00.

## Prepared artifacts

- `event_records_normalized.csv.gz`: exact duplicates removed; source row references, provisional UTC timestamps, quality flags, occurrence and location keys. Original fields retained.
- `event_occurrences.csv`: event ID and scheduled-window combinations with all associated location keys; recurring sessions are not silently collapsed.
- `event_id_windows.csv`: earliest/latest windows per original event ID for leakage review.
- `location_resolution_queue.csv`: source locations and empty verified-coordinate fields. No coordinates or locations have been invented.
- `summary.json`: source fingerprint, quality counts, source descriptions and overlap diagnostics.

## Time and coverage

- source_rows: 184,136
- valid_provisional: 172,807
- windows_over_7_days: 562
- rows_overlapping_traffic_calendar: 172,807
- zero_duration: 2,660
- nonpositive_duration: 11,328
- end_before_start: 8,668
- unusable:assumed_nyc_local/unresolved_dst: 1

Source descriptions define start/end as permit setup/breakdown times, not necessarily public event start/end. Timing features must retain that meaning.
Timestamps are provisionally treated as NYC local time; unresolved DST wall times and nonpositive windows are flagged, not repaired. Calendar overlap is not evidence of spatial proximity or traffic impact.

## Remaining blockers

- Event locations are text only; verified point/line/polygon geocodes are required for road-distance matching.
- 46 of 125 traffic geometry variants fail coordinate checks; complete authoritative road polylines are required.
- Snapshot was collected after historical outcomes. Original schedule/category publication times are not supplied, so strict prediction-time availability cannot be verified.
- Naive timestamps and traffic speed units require source confirmation.
- Repeated permits and long-running windows require a documented occurrence/grouping policy before chronological splits.

Global temporal overlap with two hours of padding creates 1 connected component(s). This diagnostic ignores geography; it cannot be used as a road match or as evidence that all these events affect the same roads.
Do not drop recurring sports, long permits, or no-impact events merely to obtain a convenient split. Define a defensible event scope/grouping policy and retain exclusion coverage in the final report.
No spatial matches, model splits, CBMA profiles or test results were generated from borough-only or guessed locations. A borough centroid or road-name text match would not satisfy the requested distance-to-road matching.

## Reproduce

Run `python3 scripts/prepare_permitted_events.py`. Standard library only. Source files are unchanged.
