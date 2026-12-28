# Raw traffic preparation results

The raw traffic history is available and has now been independently processed. This supersedes the earlier finding that full traffic history was missing.

Coverage: 2025-10-01 to 2026-09-30, 365 daily files, 125 road links.

- **rows:** 12,031,569
- **speed_zero:** 3,199,872
- **speed_negative:** 0
- **speed_invalid:** 0
- **travel_time_negative:** 110
- **travel_time_invalid:** 0
- **zero_speed_zero_travel_time:** 3,199,239
- **naive_timestamp:** 12,031,569
- **wrong_local_date:** 0
- **road_time_bins:** 4,025,486
- **bins_with_positive_speed:** 2,999,713
- **bins_without_positive_speed:** 1,025,773
- **unresolved_dst_timestamp:** 2,468

Missing daily files within this date range: [].
Geometry variants: 125; variants failing coordinate checks: 46. Complete geometry remains unverified even for variants passing the checks.

## Prepared artifacts

- `road_time_provisional.csv.gz`: one road/UTC interval-start row per observed bin, including positive-only and zero-inclusive means, valid/invalid reading counts and local calendar fields.
- `daily_audit.csv`: independently computed file-level quality and coverage counts.
- `summary.json`: totals, observation cadence, bin support distribution, assumptions, file schemas and SHA-256 provenance.
- `road_geometry_candidates.csv`: distinct supplied geometries with quality flags; matching disabled until completeness is verified.
- `raw_quality.svg`: descriptive monthly observation and zero-speed counts.

## Interval choice and time handling

Provisional bins are 15 minutes. Most common within-file observation gaps in seconds (gap, count): [[300, 5500401], [301, 1588524], [299, 1580625], [302, 621652], [298, 618988], [240, 421706], [360, 412743], [297, 131449]].
The dominant observation gap is approximately 5 minutes and most 15-minute bins contain 3 readings, supporting 15 minutes as a provisional aggregation interval. It remains subject to source time-zone, units, quality and event-coverage review. Sparse bins remain visible through reading counts; missing bins are not filled and are never interpreted as stationary traffic.
Naive source times are provisionally interpreted as America/New_York. Confirm the source time-zone convention before modeling. Ambiguous fall-back and nonexistent spring-forward timestamps are excluded; no fold is guessed.
Bins represent intervals starting at the given timestamp. Features using observed bins must wait until the interval ends and allow for publication latency. Final forecast examples must state whether targets are interval averages or instantaneous speeds.

## Quality limitations

- Naive source timestamps provisionally interpreted as NYC local time; source confirmation required.
- Ambiguous and nonexistent DST wall times excluded, never guessed.
- Speed units retained as source units; mph certification pending.
- Positive-only means exclude all zero speeds pending sensor review; zero-inclusive means retained for sensitivity.
- Nonfinite/negative speed or travel time excluded; extreme positive speeds retained.
- Bin timestamps are interval starts, not instantaneous observations. Historical features may use a bin only after its end plus publication latency.
- Cadence measured within files, not across midnight boundaries.
- Conflicting road/timestamp readings quarantined within daily files; final uniqueness across files requires confirmation if wrong-date counts are nonzero.
- No train/validation/test splits assigned until complete overlapping event windows are known.

Geometry and quality policies must be resolved before final preparation. The CSV alone cannot establish sensor status, closure semantics, speed units or source publication latency.

## Remaining blocker

Historical permitted events are now available. See ../event_preparation/README.md for preparation results and unresolved spatial coordinates, schedule quality and prediction-time availability evidence.
No event-to-road matches, final splits, CBMA profiles, test predictions or evaluation metrics have been created. Splits require complete event windows to prevent overlapping events crossing boundaries. The provisional bins can be reused after the remaining input assumptions are resolved.

## Reproduce

```sh
python3 scripts/audit_cbma_inputs.py
python3 scripts/prepare_raw_traffic.py
python3 scripts/summarize_raw_preparation.py
python3 scripts/verify_raw_preparation.py
```

Python 3 with the standard library and America/New_York time-zone data is sufficient. Source files are read without modification.
