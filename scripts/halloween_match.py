#!/usr/bin/env python3
"""Halloween case study, step 2: identify the parade + apply the ESTABLISHED
event-to-road matching rule to its route; report coverage honestly.

Findings this encodes (all verified from the data, see HALLOWEEN_CASE_STUDY.md):
  * The dataset's Village Halloween Parade record (event_id 890485, "The 52nd
    Annual New Yorks Village Halloween Parade") is dated 2025-10-31, not 2026.
    There is NO 2026-10-31 parade occurrence in the event snapshot, and the
    parade has NO geocoded polygon (spatial_match_status=unresolved_text_location,
    0 matches in event_location_matches). So the pipeline geometry cannot supply
    the route; we reconstruct the route corridor from the permit text and label
    it clearly as a MANUAL corridor, not a pipeline geometry.
  * Established rule = minimum distance (event geometry -> road polyline) in
    EPSG:2263 metres; selected matching radius = 150 m (from finalize_splits).
  * The nearest monitored road to the 6th-Ave corridor is ~607 m and is a dead
    (all-zero) sensor; no monitored road is within 150 m (or even 500 m) with
    valid data. => NO parade road match under the established rule. We do NOT
    widen the radius.

Output: outputs/cbma/halloween/halloween_match.json  (also sets road_event_adjustment={}).
Run: python3 scripts/halloween_match.py
"""
import json
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
HAL = ROOT / 'outputs/cbma/halloween'
HAL.mkdir(parents=True, exist_ok=True)

SELECTED_RADIUS_M = 150     # from finalize_splits.py (chosen on train+val, not here)
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200 / 3937

# MANUAL corridor for the Village Halloween Parade route (6th Ave / Ave of the
# Americas, ~Spring St to ~W 18 St) reconstructed from the permit text. Flagged
# as manual; NOT a pipeline-geocoded geometry.
ROUTE_LONLAT = [(-74.00405, 40.72526), (-74.00241, 40.72776), (-74.00040, 40.73083),
                (-73.99860, 40.73470), (-73.99662, 40.73893), (-73.99456, 40.74290),
                (-73.99261, 40.74700), (-73.99160, 40.74010)]


def main():
    route_ft = T(to_ft, LineString(ROUTE_LONLAT))
    roads = json.loads((GEO / 'road_links_recovered.geojson').read_text())
    # dead/quarantined links
    import csv
    dead = set()
    with (ROOT / 'outputs/cbma/all_zero_links.csv').open() as f:
        for row in csv.DictReader(f):
            dead.add(row['link_id'])

    dists = []
    for ft in roads['features']:
        g = T(to_ft, LineString(ft['geometry']['coordinates']))
        d = route_ft.distance(g) * FT2M
        dists.append({'link_id': ft['properties']['link_id'],
                      'link_name': ft['properties']['link_name'],
                      'borough': ft['properties']['borough'],
                      'distance_m': round(d, 1),
                      'is_dead_sensor': ft['properties']['link_id'] in dead})
    dists.sort(key=lambda r: r['distance_m'])

    within = [d for d in dists if d['distance_m'] <= SELECTED_RADIUS_M]
    within_valid = [d for d in within if not d['is_dead_sensor']]

    out = {
        'event_id': '890485',
        'event_name': 'The 52nd Annual New Yorks Village Halloween Parade',
        'event_type': 'Parade', 'event_borough': 'Manhattan',
        'dataset_occurrence_date': '2025-10-31',
        'case_study_traffic_date': '2026-10-31',
        'occurrence_date_mismatch': True,
        'parade_geocoded_in_pipeline': False,
        'route_source': 'MANUAL corridor from permit text (6th Ave, Spring St -> ~W 18 St); '
                        'NOT a pipeline-geocoded polygon',
        'matching_rule': 'min distance event-geometry -> road polyline, EPSG:2263 metres',
        'selected_radius_m': SELECTED_RADIUS_M,
        'nearest_roads': dists[:10],
        'roads_within_radius': within,
        'roads_within_radius_with_valid_sensor': within_valid,
        'coverage_verdict': ('NO monitored road within the established 150 m radius; '
                             'nearest road is ~607 m and is a dead (all-zero) sensor. '
                             'Monitored network does not cover the parade area. Radius '
                             'NOT widened.'),
        'road_event_adjustment': {},   # no parade road match -> no CBMA adjustment
    }
    (HAL / 'halloween_match.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps({k: out[k] for k in (
        'event_name', 'dataset_occurrence_date', 'case_study_traffic_date',
        'parade_geocoded_in_pipeline', 'selected_radius_m', 'roads_within_radius',
        'coverage_verdict')}, indent=2))
    print('\nnearest 6 roads:')
    for d in dists[:6]:
        print(f"  {d['distance_m']:8.1f} m  {d['link_id']}  dead={d['is_dead_sensor']}  {d['link_name']}")


if __name__ == '__main__':
    main()
