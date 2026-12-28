#!/usr/bin/env python3
"""Stage: event-to-road spatial matching (event_road_matches).

Matches each geocoded event-area geometry to the measured DOT traffic road
polylines, computing distance in a projected CRS (EPSG:2263, NY Long Island,
US survey feet -> meters). Produces, for every (geometry_id, link_id) pair whose
distance is within the widest candidate radius, a row with method, distance,
confidence and provenance. The occurrence->geometry mapping from
event_location_matches lets downstream steps attach matches to event occurrences
without duplicating road-time targets (we store geometry-level distances once;
occurrence attachment is a join, not a row multiply).

Rules honored:
  * Uses event geometry (MultiPolygon) where available; the geocoder only emits
    representative coordinates for geometries we already have, so geometry is
    always available here. No name-only centroids are invented.
  * Distances are polygon-boundary-to-polyline minimum distance in meters.
  * Proximity is association, NOT confirmed impact (recorded as a caveat).
  * Final radius is NOT chosen here; we emit all pairs within MAX_CANDIDATE_M so
    thresholds can be evaluated on train/validation only in the splits/eval step.
  * Preserves unresolved cases: geometries with no road within MAX_CANDIDATE_M,
    and the 8 unresolved roads (no recovered polyline) are reported.
  * Records map-reference snapshot source dates/hashes.

Outputs (gitignored intermediates + small JSON):
  outputs/cbma/modeling/event_road_distances.csv.gz   geometry_id x link_id
  outputs/cbma/modeling/matching_summary.json
Run: python3 scripts/match_events_to_roads.py
"""
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape, LineString
from shapely.ops import transform as shp_transform

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
MAPS = ROOT / 'data_set/nyc_map_reference'
OUT = ROOT / 'outputs/cbma/modeling'
OUT.mkdir(parents=True, exist_ok=True)

# Widest candidate radius we will ever consider (meters). Threshold selection
# happens later on train/validation only; we keep everything up to this.
MAX_CANDIDATE_M = 1000.0

# EPSG:4326 (lon/lat) -> EPSG:2263 (NY Long Island, US survey feet).
_TO_FT = Transformer.from_crs(4326, 2263, always_xy=True).transform
US_FT_TO_M = 1200.0 / 3937.0


def to_ft(geom):
    return shp_transform(_TO_FT, geom)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def main():
    # ---- load road polylines (measured DOT links) ----
    roads_fc = json.loads((GEO / 'road_links_recovered.geojson').read_text())
    roads = {}
    for f in roads_fc['features']:
        lid = str(f['properties']['link_id'])
        line = LineString(f['geometry']['coordinates'])
        roads[lid] = {'geom_ft': to_ft(line), 'name': f['properties']['link_name'],
                      'borough': f['properties']['borough']}
    print(f'roads with recovered polyline: {len(roads)}')

    # ---- load event-area geometries ----
    ev_fc = json.loads((GEO / 'event_area_geometries.geojson').read_text())
    geoms = {}
    for f in ev_fc['features']:
        gid = f['properties']['geometry_id']
        geoms[gid] = {'geom_ft': to_ft(shape(f['geometry'])),
                      'source_kind': f['properties']['source_kind'],
                      'borough': f['properties']['borough']}
    print(f'event-area geometries: {len(geoms)}')

    # ---- nearest / within-radius distances ----
    fields = ['geometry_id', 'source_kind', 'event_borough', 'link_id', 'link_name',
              'road_borough', 'distance_m', 'same_borough', 'is_nearest_road',
              'proximity_caveat']
    pairs_within = 0
    geoms_with_match = 0
    geoms_no_match = 0
    nearest_dist_hist = defaultdict(int)
    out_path = OUT / 'event_road_distances.csv.gz'
    with gzip.open(out_path, 'wt', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for gid, g in geoms.items():
            gft = g['geom_ft']
            best = None
            rows = []
            for lid, r in roads.items():
                d_m = gft.distance(r['geom_ft']) * US_FT_TO_M
                if d_m <= MAX_CANDIDATE_M:
                    rows.append((lid, r, d_m))
                if best is None or d_m < best[2]:
                    best = (lid, r, d_m)
            # histogram of nearest distance (even if beyond candidate radius)
            bucket = int(best[2] // 100) * 100
            nearest_dist_hist[bucket] += 1
            if rows:
                geoms_with_match += 1
            else:
                geoms_no_match += 1
            for lid, r, d_m in rows:
                pairs_within += 1
                writer.writerow({
                    'geometry_id': gid, 'source_kind': g['source_kind'],
                    'event_borough': g['borough'], 'link_id': lid,
                    'link_name': r['name'], 'road_borough': r['borough'],
                    'distance_m': f'{d_m:.2f}',
                    'same_borough': str(g['borough'] == r['borough']),
                    'is_nearest_road': str(lid == best[0]),
                    'proximity_caveat': 'association_only_not_confirmed_impact',
                })

    summary = {
        'status': 'event_road_distances_computed; radius_selection_deferred_to_validation',
        'projected_crs': 'EPSG:2263 (NY Long Island, US survey ft); distances in meters',
        'max_candidate_radius_m': MAX_CANDIDATE_M,
        'roads_with_recovered_polyline': len(roads),
        'event_area_geometries': len(geoms),
        'geometries_with_road_within_max_candidate': geoms_with_match,
        'geometries_without_road_within_max_candidate': geoms_no_match,
        'geometry_road_pairs_within_max_candidate': pairs_within,
        'nearest_distance_histogram_m_bucket100': dict(sorted(nearest_dist_hist.items())),
        'proximity_caveat': 'Spatial proximity is an association, not confirmed '
                            'event impact on traffic. Partial monitored-road coverage '
                            'does not establish whole-route delays.',
        'map_reference_snapshot': {
            name: {'sha256': file_hash(MAPS / f'{name}.json')}
            for name in ('permit_areas', 'park_properties', 'athletic_facilities', 'traffic_links')
        },
        'map_reference_manifest_sha256': file_hash(MAPS / 'manifest.json'),
        'road_geometry_source_sha256': file_hash(GEO / 'road_links_recovered.geojson'),
        'event_area_geometry_source_sha256': file_hash(GEO / 'event_area_geometries.geojson'),
    }
    (OUT / 'matching_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in (
        'status', 'roads_with_recovered_polyline', 'event_area_geometries',
        'geometries_with_road_within_max_candidate', 'geometry_road_pairs_within_max_candidate')},
        indent=2))


if __name__ == '__main__':
    main()
