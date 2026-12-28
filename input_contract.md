# CBMA inputs and reusable artifacts

## Required inputs

- Complete traffic history: road ID, timestamp, speed, quality/status if available, source time zone and documented units. Preserve original timestamps, geometry and travel time. Exception-only samples cannot be used instead.
- Historical events overlapping traffic history: stable event ID, category, venue, scheduled start and end with time zone, location/geometry and provenance. Include cancellations, schedule uncertainty, and metadata publication/update times where available. Document what was known at forecast issue time; do not substitute retrospective attendance or actual end times.
- Authoritative complete road geometry keyed by road ID, with latitude/longitude order and coordinate reference system documented. Textual event addresses require verified geocoding before matching.

## Planned shared outputs once inputs are available

These specify final model artifacts. Provisional traffic-only bins now exist at `outputs/cbma/raw_preparation/road_time_provisional.csv.gz`; they require the quality and timestamp assumptions in that directory's README to be resolved before final modeling. Event-dependent artifacts remain pending.

| Artifact | Row identity / contents |
| --- | --- |
| road_time | road ID + UTC bin; observed speed, count, coverage, NYC calendar fields, quality flags |
| event_road_matches | event ID + road ID; distance to complete road polyline, matching configuration, provenance |
| split_assignments | connected event-window group + chronological split; explicit boundary purge periods |
| forecast_examples | road ID + issue time UTC + horizon; target time UTC, observed speed, training normal speed, deviation, split |
| forecast_event_associations | forecast identity + event ID; permits multiple events without duplicating forecast targets |
| cbma_profiles | training-only relative-time group means, distinct-event support, fallback hierarchy |
| test_predictions | forecast identity; observed speed, normal-speed prediction, CBMA prediction, event adjustment, fallback level |
| metrics | MAE/RMSE, sample counts and distinct-event counts by model, horizon and evaluation cohort; event macro averages |

Other models must reuse the same forecast identities, targets and split assignments. Record source hashes, configuration and artifact hashes. Never silently regenerate a different test split.

## Pending choices

Validate observation cadence before selecting bins. Confirm sensor semantics before accepting zero speeds. Choose spatial windows and profile support on validation only. Whole event windows, including overlapping simultaneous events and forecast information intervals, must stay within a split; purge ambiguous boundaries. Define slowdown using training data and distinguish issue-time traffic observations from target-time outcomes.

Reports must disclose unmatched events, uncertain metadata availability, excluded sensors, unseen venues/categories, event support and sampling. Proximity and learned deviations describe associations rather than causal effects. Partial monitored-road coverage does not establish whole-route delays.
