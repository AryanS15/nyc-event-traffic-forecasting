# nyc-event-traffic-forecasting

Forecasting link-level traffic delays in NYC associated with scheduled events and
unexpected incidents using traffic, temporal, and location-based data.

Reproducible traffic and event preparation for a CBMA-style event-aware forecasting baseline. Planned forecasts predict road-link speed deviations from normal at 30, 60 and 120 minutes ahead.
## Current progress
- Independently audited 12,031,569 traffic observations across 125 road links.
- Created provisional 15-minute road-time aggregates with explicit zero-speed and daylight-saving handling.
- Audited 184,136 NYC historical permitted-event records and preserved recurring occurrences.
- Obtained map-based coordinates for 154,663 event records, distinguishing specific-area matches from park-wide approximations.
- Recovered reference polylines for 118 road links with historical-prefix checks.
CBMA training and evaluation have not yet been completed. Event timing quality, unmatched locations, forecast-time metadata availability and final spatial/split policies remain documented preparation issues.
## Included results
- [Project status](outputs/cbma/report.md)
- [Traffic preparation](outputs/cbma/raw_preparation/README.md)
- [Event preparation](outputs/cbma/event_preparation/README.md)
- [Map-based coordinates and limitations](outputs/cbma/geocoding/README.md)
- [Coordinate CSV](outputs/cbma/geocoding/location_coordinates.csv)
- [Interactive coordinate review](outputs/cbma/geocoding/coordinate_review.html) — download/open locally in a browser; Git hosts may display HTML as source.
Some artifact links in the generated reports refer to local files excluded from Git. Those artifacts are recreated by the scripts below.
## Inputs and environment
Python 3.9+ with standard-library time-zone support is sufficient. No third-party Python packages are currently required. See [input specifications](input_contract.md) and [configuration](cbma_config.json).
Place original datasets locally under:
```text
data_set/
  raw_data/traffic_YYYY-MM-DD.csv
  NYC_Permitted_Events_Historical_2026-11-12/
    nyc_permitted_events_historical_2025-10-01_to_2026-10-01.csv
    collection_manifest.json
    raw/historical/schema.json
```
The audit script also reads the supplied audit CSVs directly under `data_set/`. The event preparation script expects the preserved source download manifest and schema beside the CSV.
## Run
From the repository root:
```sh
python3 scripts/audit_cbma_inputs.py
python3 scripts/prepare_raw_traffic.py
python3 scripts/summarize_raw_preparation.py
python3 scripts/verify_raw_preparation.py
python3 scripts/prepare_permitted_events.py
python3 scripts/fetch_nyc_map_sources.py
python3 scripts/geocode_nyc_events.py
python3 scripts/verify_and_publish_geocoding.py
```
Fetching official NYC reference maps requires network access unless the cached sources and manifest already exist. Other scripts operate on local files. Keep the final geocoding publication step last so the overall status reflects the latest preparation stage.
Raw datasets, downloaded map responses and large intermediate tables/polygons are excluded from Git. Source fingerprints, scripts, configuration, concise reports and selected coordinate/quality artifacts are included. Original inputs are never modified by the preparation scripts.
