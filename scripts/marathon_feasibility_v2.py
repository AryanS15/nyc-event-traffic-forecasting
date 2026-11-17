#!/usr/bin/env python3
"""CORRECTED 2026 NYC Marathon feasibility (v2). Supersedes the v1 route that
wrongly claimed the course was unchanged since 1976.

Authoritative correction (NYRR, https://prod.nyrr.org/tcsnycmarathon/the-course):
the 2026 course has a BRONX CHANGE (first change in 15 years). After the Willis
Ave Bridge: left on E 135th St -> right on Alexander Ave (straight) -> left on
E 141st St -> left on Third Ave -> right on E 138th St -> Madison Ave Bridge.
Race day Sunday 2026-11-01; NYPD closes the course.

Route provenance: MANUAL approximation from the NYRR turn-by-turn text + the
official course-map PDF URL (not machine-parseable here). Denser vertices than v1
to avoid straight-line shortcuts; validated below. NOT an official GIS file or
closure polygon; distances are to this approximate centerline.

Preserves v1 outputs (outputs/cbma/marathon_feasibility/); writes v2 alongside.
READ ONLY on inputs. Run: python3 scripts/marathon_feasibility_v2.py
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
HAL = ROOT / 'outputs/cbma/halloween'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
OUT.mkdir(parents=True, exist_ok=True)

to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200 / 3937

# Corrected route, denser vertices (lon, lat). Bronx segment reflects the 2026 change.
ROUTE = [
    (-74.04470, 40.60620),  # Fort Wadsworth start, Staten Island
    (-74.04030, 40.60640),  # VNB approach
    (-74.03350, 40.60660),  # Verrazzano-Narrows Bridge mid
    (-74.02700, 40.61050),  # Bklyn landing, 92nd St
    (-74.02270, 40.61520),  # 4th Ave @ ~86th St
    (-74.02150, 40.62800),  # 4th Ave
    (-74.02040, 40.64010),  # 4th Ave @ ~45th St
    (-74.00500, 40.66400),  # 4th Ave @ ~Pacific/Atlantic
    (-73.98780, 40.68650),  # Lafayette Ave, Fort Greene
    (-73.95640, 40.69500),  # Bedford Ave south (Bed-Stuy)
    (-73.95300, 40.71870),  # Bedford Ave @ Broadway (Williamsburg)
    (-73.95050, 40.73720),  # Manhattan Ave, Greenpoint
    (-73.95410, 40.74430),  # Pulaski Bridge
    (-73.95410, 40.74600),  # Queens landing (LIC), Jackson Ave
    (-73.95410, 40.75170),  # Vernon Blvd / 44th Dr LIC
    (-73.95980, 40.75660),  # Queensboro (Ed Koch 59th St) Bridge
    (-73.96450, 40.75820),  # 1st Ave @ 60th St Manhattan
    (-73.95200, 40.77800),  # 1st Ave @ ~90th St
    (-73.93360, 40.80310),  # 1st Ave @ ~125th St (Harlem)
    (-73.92930, 40.80870),  # Willis Ave Bridge -> Bronx landing
    # ---- 2026 Bronx change ----
    (-73.92560, 40.80850),  # E 135th St & Alexander Ave (LEFT then RIGHT)
    (-73.92680, 40.81130),  # Alexander Ave straight to E 138th
    (-73.92740, 40.81320),  # Alexander Ave to E 141st St (LEFT)
    (-73.92490, 40.81420),  # Third Ave & E 141st (LEFT onto Third)
    (-73.92730, 40.81210),  # Third Ave to E 138th St (RIGHT)
    (-73.93170, 40.81090),  # E 138th St -> Madison Ave Bridge
    (-73.93470, 40.81000),  # Madison Ave Bridge -> Manhattan (138th/5th)
    # ---- back in Manhattan ----
    (-73.93730, 40.80600),  # 5th Ave, Harlem
    (-73.94350, 40.79560),  # 5th Ave @ ~120th
    (-73.95300, 40.78200),  # 5th Ave @ ~103rd (Central Park East)
    (-73.95880, 40.76910),  # 5th Ave @ ~90th (enter Central Park E Dr)
    (-73.97200, 40.76400),  # Central Park, 7th Ave / Central Park South
    (-73.97340, 40.76800),  # Finish near Tavern on the Green (CPW ~67th)
]

RACE_INFRA_HINTS = ['VNB', 'VERRAZ']
HIGHWAY_HINTS = ['FDR', 'BQE', 'GOW', 'TBB', 'BBT', 'QMT', 'SIE', 'LIE', 'RFK', 'MDE', 'HRD', 'HENRY HUDSON']


def validate_route(route_lonlat):
    """Flag straight-line shortcuts and sanity-check total length + vertex order."""
    line_ft = T(to_ft, LineString(route_lonlat))
    total_m = line_ft.length * FT2M
    segs = []
    pts = list(line_ft.coords)
    for a, b in zip(pts, pts[1:]):
        dx = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 * FT2M
        segs.append(dx)
    long_segs = [(i, round(d)) for i, d in enumerate(segs) if d > 4000]  # >4 km leap = suspicious
    return {
        'total_length_km': round(total_m / 1000, 2),
        'expected_km_approx': 42.2,
        'n_vertices': len(route_lonlat),
        'max_segment_m': round(max(segs)),
        'suspicious_long_segments_gt4km': long_segs,
        'length_plausible': 30 <= total_m / 1000 <= 55,
    }


def classify(dist_m, name):
    up = name.upper()
    race_infra = any(h in up for h in RACE_INFRA_HINTS)
    highway = any(h in up for h in HIGHWAY_HINTS)
    if dist_m <= 50:
        if race_infra:
            return 'race_infrastructure_bridge_candidate'
        if highway:
            return 'parallel_or_under_highway_grade_separated<=50m'
        return 'on_surface_route_or_closure_candidate'
    if dist_m <= 150:
        return 'nearby_<=150m'
    if dist_m <= 500:
        return 'nearby_<=500m'
    if dist_m <= 1000:
        return 'nearby_<=1000m'
    return 'far_>1000m'


def load_links():
    fc = json.loads((GEO / 'road_links_recovered.geojson').read_text())
    out = {}
    for f in fc['features']:
        out[str(f['properties']['link_id'])] = {
            'name': f['properties']['link_name'], 'borough': f['properties']['borough'],
            'geom_ft': T(to_ft, LineString(f['geometry']['coordinates'])),
            'prefix_max_error_m': f['properties'].get('prefix_max_error_m'),
        }
    return out


def main():
    val = validate_route(ROUTE)
    links = load_links()
    route_ft = T(to_ft, LineString(ROUTE))

    # dead links
    dead = set()
    with (ROOT / 'outputs/cbma/all_zero_links.csv').open() as f:
        for row in csv.DictReader(f):
            dead.add(row['link_id'])
    # geometry recovery status
    recov = {}
    with (GEO / 'road_geometry_recovery.csv').open() as f:
        for row in csv.DictReader(f):
            recov[row['link_id']] = row['status']
    # historical coverage
    hist = defaultdict(lambda: [0, 0])
    rt = ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz'
    with gzip.open(rt, 'rt') as f:
        for row in csv.DictReader(f):
            c = hist[row['link_id']]; c[0] += 1
            if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                c[1] += 1
    # Nov-1 race-day coverage (prepared halloween bins include 2026-11-01)
    nov1 = defaultdict(lambda: [0, 0])
    with gzip.open(HAL / 'prepared/road_time_provisional.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['ny_local_time'].startswith('2026-11-01'):
                c = nov1[row['link_id']]; c[0] += 1
                if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                    c[1] += 1

    rows = []
    for lid, L in links.items():
        d_m = L['geom_ft'].distance(route_ft) * FT2M
        hb, hp = hist.get(lid, [0, 0]); rb, rp = nov1.get(lid, [0, 0])
        frac = hp / hb if hb else 0.0
        is_dead = lid in dead
        rel = classify(d_m, L['name'])
        # closure-status inference (documented as inference, not official polygon)
        if rel == 'race_infrastructure_bridge_candidate':
            closure = 'race_uses_this_bridge_likely_closed'
        elif rel == 'parallel_or_under_highway_grade_separated<=50m':
            closure = 'adjacent_highway_status_uncertain_not_assumed_open'
        elif d_m <= 1000:
            closure = 'nearby_status_uncertain'
        else:
            closure = 'far_not_relevant'
        rows.append({
            'link_id': lid, 'link_name': L['name'], 'borough': L['borough'],
            'distance_m': round(d_m, 1), 'relationship': rel,
            'closure_status_inferred': closure,
            'geometry_status': recov.get(lid, 'recovered'),
            'hist_total_bins': hb, 'hist_positive_bins': hp,
            'hist_valid_fraction': round(frac, 4),
            'coverage_class': ('dead_all_zero' if is_dead else
                               'usable_ge50pct' if frac >= 0.5 else 'intermittent_lt50pct'),
            'nov1_bins': rb, 'nov1_positive_bins': rp,
            'dead_or_quarantined': is_dead,
        })
    rows.sort(key=lambda r: r['distance_m'])
    with (OUT / 'candidate_links_v2.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    # re-assess the v1 recommended 8/14
    v1 = json.loads((OUT / 'recommended_candidates.json').read_text())['recommended_links']
    v1_reassess = [r for r in rows if r['link_id'] in v1]

    buckets = defaultdict(int)
    for r in rows:
        buckets[r['relationship']] += 1

    summary = {
        'status': 'marathon_feasibility_v2_corrected_route',
        'supersedes': 'v1 coverage_summary.json (which wrongly said course unchanged since 1976)',
        'route_provenance': 'MANUAL approximation from NYRR turn-by-turn (2026 Bronx change) + '
                            'official course-map PDF; NOT official GIS/closure polygon.',
        'authoritative_source': 'https://prod.nyrr.org/tcsnycmarathon/the-course',
        'official_course_map_pdf': 'https://cms.prod.nyrr.org/api/document-files/file/TCSNYCM26_Map_Course_090226_RD3.pdf',
        'bronx_change_2026': 'Willis Ave Bridge -> L E135 St -> R Alexander Ave -> L E141 St -> '
                             'L Third Ave -> R E138 St -> Madison Ave Bridge (first change in 15 yrs).',
        'route_validation': val,
        'projected_crs': 'EPSG:2263 (US survey ft); meters',
        'relationship_buckets': dict(buckets),
        'candidates_within_1km': sum(1 for r in rows if r['distance_m'] <= 1000),
        'v1_recommended_reassessed': v1_reassess,
        'caveats': [
            'Proximity/crossing does NOT establish closure or traffic impact.',
            'Grade separation does NOT imply a highway is open; status marked uncertain.',
            'Distances are to an approximate centerline; near-threshold calls are indicative.',
            'Historically usable sensor NOT assumed working on race day; see nov1_positive_bins.',
        ],
    }
    (OUT / 'coverage_summary_v2.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in (
        'status', 'route_validation', 'relationship_buckets', 'candidates_within_1km')}, indent=2))
    print('\nv1 recommended links re-assessed under corrected route:')
    for r in v1_reassess:
        print(f"  {r['link_id']} [{r['borough']}] {r['distance_m']:7.0f}m {r['relationship'][:32]:32} "
              f"cov={r['coverage_class']:20} nov1_pos={r['nov1_positive_bins']:>3}")


if __name__ == '__main__':
    main()
