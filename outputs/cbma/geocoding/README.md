# NYC map-based event coordinates

Coordinates were assigned to **154,663 of 184,136 event records (84.0%)**, covering 5,099 distinct borough/location strings. 29,473 records have no reliable match.

- 87,822 records have at least one specific permit-area or uniquely matched athletic-facility polygon.
- 67,192 records include a park-wide approximation. These counts can overlap for multi-location records.
- 28,491 records have every supplied CEMS ID resolved by an exact ID and borough match.
- 118 of 125 road links have a recovered encoded polyline passing the strict source-ID/name, vertex-prefix and encoded-level checks.

## Files

- [Coordinate review map](coordinate_review.html): self-contained, searchable and zoomable; no map tiles or external services required.
- [Location coordinates](location_coordinates.csv): latitude/longitude, polygon ID, source URL, match method, confidence and spatial precision. Multiple rows per location are preserved.
- `event_location_matches.csv.gz`: associations keyed by source CSV row, event ID and occurrence ID. Join on source row number/occurrence ID, not event ID alone.
- `event_area_geometries.geojson`: matched full polygons. Prefer these to representative points when measuring proximity to roads.
- `road_links_recovered.geojson` and `road_geometry_recovery.csv`: validated reference polylines and unresolved road flags.
- `unresolved_or_partial_events.csv`: no-match, partially matched and approximate records for review. Approximate is not the same as unresolved.
- `verification.json`: passed polygon-inside, borough, ID, uniqueness, source-checksum and coordinate consistency checks.

## Sources and matching

1. NYC Parks Permit Areas: https://data.cityofnewyork.us/d/c5vm-g2dk — direct CEMS ID plus borough joins.
2. NYC Parks Properties: https://data.cityofnewyork.us/d/enfh-gkve — unique normalized park-name and borough matches.
3. Athletic Facilities: https://data.cityofnewyork.us/d/qnem-b8re — unique matched park-property ID, sport and field-number combinations.
4. DOT Traffic Speeds: https://data.cityofnewyork.us/d/i4gi-tjb9 — encoded polylines, checked against project IDs/names and the first three historical vertices.
The cached public source responses and SHA-256 provenance are in data_set/nyc_map_reference. Source polygons are reference snapshots, not proof of historical boundary or entrance positions.

## Interpretation

- Coordinates are representative interior points of official polygons, not measured event entrance coordinates.
- Use full polygons for spatial distances; park-wide representatives are not precise sub-venue locations.
- CEMS IDs are matched with borough checks. Athletic matches require a unique park/sport/field-number combination.
- Multiple matched polygons remain separate associations; do not duplicate road-time training targets.
- All CEMS IDs resolved is stronger than any-coordinate coverage. Partial matches retain unresolved IDs.
- Current official park geometry is a reference snapshot; it does not certify historical boundaries or schedule publication.
- No name-only street centroids, fuzzy matches or inferred parade routes were inserted.
- Polygon-derived interior points are not independently surveyed geocodes. The boundary-distance field describes spatial extent, not statistical positional accuracy.
- Some road encodings include escaped transport characters. Deterministic decoding alternatives are accepted only when bounds, vertex count and historical-prefix checks pass; the selected variant is recorded.
- Unresolved roads include malformed encoded geometry and conflicts with historical coordinates. No endpoints were invented or silently repaired.
- This step does not resolve reversed event times, zero-speed semantics or whether historical event details were available before forecasts. Those remain separate preparation assumptions.

## Reproduce

```sh
python3 scripts/fetch_nyc_map_sources.py
python3 scripts/geocode_nyc_events.py
python3 scripts/verify_and_publish_geocoding.py
```

The first command requires network access unless all cached sources and their matching manifest are present. All scripts use Python’s standard library. Original project inputs remain unchanged.
