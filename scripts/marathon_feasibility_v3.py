#!/usr/bin/env python3
"""v3 feasibility using the OFFICIAL route geometry (marathon_route_official.geojson).
Recomputes candidate-road distances and applies corrected, honest road-status
labels. Supersedes v1 (36.4 km manual) and v2. Preserves prior outputs.

Road-status labels (Step 2 correction): NO link is called 'confirmed open'. Valid
speed readings alone do not prove a link stayed open all window. Without an
official closure schedule, status is:
  - race_infrastructure (on the course polyline, <=40 m, bridge/known race road)
  - adjacent_highway_status_UNKNOWN (grade-separated highway near the surface route)
  - nearby_status_UNKNOWN (<=1 km)
  - far
Closure confidence is 'unknown_no_official_schedule' for all except the race deck.

Run: python3 scripts/marathon_feasibility_v3.py
"""
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
HAL = ROOT / 'outputs/cbma/halloween'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'

to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0
RACE_INFRA_HINTS = ['VNB', 'VERRAZ']
HIGHWAY_HINTS = ['FDR', 'BQE', 'GOW', 'TBB', 'BBT', 'QMT', 'SIE', 'LIE', 'RFK', 'MDE', 'HRD']


def main():
    route = shape(json.loads((OUT / 'marathon_route_official.geojson').read_text())
                  ['features'][0]['geometry'])
    route_ft = T(to_ft, route)

    links = json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']
    dead = set(r['link_id'] for r in csv.DictReader((ROOT / 'outputs/cbma/all_zero_links.csv').open()))
    recov = {r['link_id']: r['status'] for r in csv.DictReader((GEO / 'road_geometry_recovery.csv').open())}

    hist = defaultdict(lambda: [0, 0])
    with gzip.open(ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            c = hist[row['link_id']]; c[0] += 1
            if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                c[1] += 1
    nov1 = defaultdict(lambda: [0, 0])
    with gzip.open(HAL / 'prepared/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['ny_local_time'].startswith('2026-11-01'):
                c = nov1[row['link_id']]; c[0] += 1
                if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                    c[1] += 1

    rows = []
    for f in links:
        lid = str(f['properties']['link_id']); name = f['properties']['link_name']
        d_m = T(to_ft, LineString(f['geometry']['coordinates'])).distance(route_ft) * FT2M
        up = name.upper()
        race_infra = any(h in up for h in RACE_INFRA_HINTS)
        highway = any(h in up for h in HIGHWAY_HINTS)
        if d_m <= 40 and race_infra:
            rel, closure = 'race_infrastructure', 'on_course_likely_closed'
        elif d_m <= 40:
            rel, closure = ('adjacent_highway_status_UNKNOWN' if highway
                            else 'on_surface_status_UNKNOWN'), 'unknown_no_official_schedule'
        elif d_m <= 150:
            rel, closure = 'nearby_<=150m', 'unknown_no_official_schedule'
        elif d_m <= 500:
            rel, closure = 'nearby_<=500m', 'unknown_no_official_schedule'
        elif d_m <= 1000:
            rel, closure = 'nearby_<=1000m', 'unknown_no_official_schedule'
        else:
            rel, closure = 'far_>1000m', 'far_not_relevant'
        hb, hp = hist.get(lid, [0, 0]); rb, rp = nov1.get(lid, [0, 0])
        frac = hp / hb if hb else 0.0
        rows.append({
            'link_id': lid, 'link_name': name, 'borough': f['properties']['borough'],
            'distance_m': round(d_m, 1), 'relationship': rel,
            'closure_confidence': closure,
            'geometry_status': recov.get(lid, 'recovered'),
            'hist_valid_fraction': round(frac, 4),
            'coverage_class': ('dead_all_zero' if lid in dead else
                               'usable_ge50pct' if frac >= 0.5 else 'intermittent_lt50pct'),
            'nov1_bins': rb, 'nov1_positive_bins': rp,
        })
    rows.sort(key=lambda r: r['distance_m'])
    with (OUT / 'candidate_links_v3.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    buckets = defaultdict(int)
    for r in rows:
        buckets[r['relationship']] += 1
    summary = {
        'status': 'marathon_feasibility_v3_official_route',
        'supersedes': 'v1 (36.4 km manual) and v2; uses official NYRR KML course polyline',
        'route_length_km': 42.372, 'route_vertices': 210,
        'route_validation': 'route_validation_v3.json',
        'relationship_buckets': dict(buckets),
        'nearest_12': rows[:12],
        'closure_note': 'No official NYC DOT closure schedule obtained; only race-deck '
                        'links are inferred closed. All others: closure UNKNOWN. Valid '
                        'speed readings do NOT prove a link stayed open all window.',
    }
    (OUT / 'coverage_summary_v3.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in (
        'status', 'route_length_km', 'relationship_buckets')}, indent=2))
    print('\nnearest 12 links to OFFICIAL route:')
    for r in rows[:12]:
        print(f"  {r['distance_m']:7.1f} m {r['relationship']:34} {r['link_id']} "
              f"[{r['borough']}] cov={r['coverage_class']:18} nov1_pos={r['nov1_positive_bins']:>3} "
              f"{r['link_name'][:32]}")


if __name__ == '__main__':
    main()
