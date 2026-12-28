#!/usr/bin/env python3
"""Feasibility check: do the DOT speed links geographically overlap the 2026 NYC
Marathon route / closures, and is there usable coverage for a nearby-effects study?

NO models are fit. READ ONLY on existing artifacts; writes to
outputs/cbma/marathon_feasibility/.

Route provenance (see marathon_sources.json):
  The TCS NYC Marathon five-borough course has been unchanged since 1976 (NYRR).
  Nov 1, 2026 is the first Sunday of November = race day. No official GIS route
  file was fetchable (tcsnycmarathon.org returned HTTP 403), so the route here is
  a MANUALLY APPROXIMATED corridor built from the standard published landmarks
  (Verrazzano -> 4th Ave Brooklyn -> Pulaski Bridge -> LIC Queens -> Queensboro
  Bridge -> 1st Ave Manhattan -> Willis Ave Bridge -> Bronx -> Madison Ave Bridge
  -> 5th Ave -> Central Park). It is clearly labelled approximate; it is NOT an
  official closure polygon, and distances are to this approximate centerline.

Coverage classes per link: on_route/closure candidate (<=50 m), crossing
(approx, flagged for grade separation), nearby <=150 / <=500 / <=1000 m, else far.

Run: python3 scripts/marathon_feasibility.py
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
MOD = ROOT / 'outputs/cbma/modeling'
HAL = ROOT / 'outputs/cbma/halloween'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
OUT.mkdir(parents=True, exist_ok=True)

to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200 / 3937

# Manually approximated marathon corridor (lon, lat), from documented landmarks.
# Named segments so the report can attribute each turn.
ROUTE = [
    (-74.04470, 40.60620),  # Fort Wadsworth / VNB Staten Island approach
    (-74.03350, 40.60660),  # Verrazzano-Narrows Bridge (upper level)
    (-74.02270, 40.61520),  # Bay Ridge, Brooklyn (92nd St / 4th Ave)
    (-74.02040, 40.64010),  # 4th Ave @ ~45th St
    (-73.98780, 40.68650),  # 4th Ave / Flatbush approach, Downtown Bklyn
    (-73.95640, 40.71870),  # Bedford Ave / Williamsburg
    (-73.95050, 40.73720),  # Manhattan Ave, Greenpoint
    (-73.95410, 40.74600),  # Pulaski Bridge -> Long Island City, Queens
    (-73.95410, 40.75170),  # LIC / Vernon Blvd
    (-73.95980, 40.75660),  # Queensboro (Ed Koch 59th St) Bridge
    (-73.96450, 40.75820),  # 1st Ave @ 60th St, Manhattan
    (-73.93360, 40.80310),  # 1st Ave up to ~125th St
    (-73.92780, 40.80870),  # Willis Ave Bridge -> Bronx
    (-73.93010, 40.81230),  # Bronx (brief): 138th St / Alexander Ave
    (-73.93430, 40.81130),  # Madison Ave Bridge -> back to Manhattan
    (-73.94350, 40.79560),  # 5th Ave / Harlem
    (-73.95880, 40.76910),  # 5th Ave along Central Park East
    (-73.97340, 40.76800),  # Central Park -> finish near Tavern on the Green
]

# Bridges the marathon actually runs on (closure-relevant infrastructure).
ROUTE_BRIDGES = ['Verrazzano-Narrows Bridge', 'Pulaski Bridge',
                 'Queensboro (Ed Koch 59th St) Bridge', 'Willis Ave Bridge',
                 'Madison Ave Bridge']


def load_links():
    fc = json.loads((GEO / 'road_links_recovered.geojson').read_text())
    links = {}
    for f in fc['features']:
        lid = str(f['properties']['link_id'])
        line = LineString(f['geometry']['coordinates'])
        links[lid] = {
            'name': f['properties']['link_name'], 'borough': f['properties']['borough'],
            'geom_ft': T(to_ft, line),
            'prefix_max_error_m': f['properties'].get('prefix_max_error_m'),
            'vertices': f['properties'].get('vertices'),
            'caveat': f['properties'].get('historical_geometry_caveat', ''),
        }
    return links


def load_recovery_status():
    """which links were recovered vs unresolved (no geometry)."""
    status = {}
    with (GEO / 'road_geometry_recovery.csv').open() as f:
        for row in csv.DictReader(f):
            status[row['link_id']] = row['status']
    return status


def load_dead_links():
    dead = {}
    with (ROOT / 'outputs/cbma/all_zero_links.csv').open() as f:
        for row in csv.DictReader(f):
            dead[row['link_id']] = row.get('action', 'all_zero')
    return dead


def load_historical_coverage():
    """valid-speed bins and coverage fraction per link from the labeled examples'
    upstream road_time (use normal_speed_profiles sample counts as a proxy of
    historical valid coverage, plus modeling coverage_summary classes)."""
    # per-link historical valid-speed bin count from the full-year road_time
    rt = MOD / '../raw_preparation/road_time_provisional.csv.gz'
    counts = defaultdict(lambda: [0, 0])   # link -> [bins, positive_bins]
    rt = (ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz')
    if rt.exists():
        with gzip.open(rt, 'rt') as f:
            for row in csv.DictReader(f):
                c = counts[row['link_id']]
                c[0] += 1
                if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                    c[1] += 1
    return counts


def load_raceday_coverage():
    """Nov 1 2026 coverage from the Halloween-case prepared bins (that file spans
    2026-10-31 .. 2026-11-01, so it DOES include race day Nov 1)."""
    rc = defaultdict(lambda: [0, 0])   # link -> [bins_on_nov1, positive_bins_on_nov1]
    p = HAL / 'prepared/road_time_provisional.csv.gz'
    if not p.exists():
        return rc, False
    with gzip.open(p, 'rt') as f:
        for row in csv.DictReader(f):
            # target_time_utc; Nov 1 2026 local falls on these UTC stamps
            t = datetime.fromisoformat(row['target_time_utc'])
            # bin belongs to race day if its NY-local date is 2026-11-01
            # (approx via UTC-4/5; we key on the ny_local_time field directly)
            local = row.get('ny_local_time', '')
            if local.startswith('2026-11-01'):
                c = rc[row['link_id']]
                c[0] += 1
                if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                    c[1] += 1
    return rc, True


# The monitored network is almost entirely limited-access highways/bridges. The
# marathon runs mostly on SURFACE streets (4th/1st/5th Ave) that these highways
# parallel or pass under. So geometric proximity to a highway link usually means
# "a grade-separated highway runs near the surface race route", NOT "the race uses
# this road". Only a few monitored links are race INFRASTRUCTURE (the Verrazzano
# bridge the race crosses). We flag that distinction explicitly.
RACE_INFRA_HINTS = ['VNB', 'VERRAZ']          # bridges the race actually runs on
HIGHWAY_HINTS = ['FDR', 'BQE', 'GOW', 'TBB', 'BBT', 'QMT', 'SIE', 'LIE', 'RFK', 'MDE']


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


def main():
    links = load_links()
    rec_status = load_recovery_status()
    dead = load_dead_links()
    hist = load_historical_coverage()
    raceday, raceday_available = load_raceday_coverage()

    route_ft = T(to_ft, LineString(ROUTE))

    rows = []
    for lid, L in links.items():
        d_m = L['geom_ft'].distance(route_ft) * FT2M
        hb, hp = hist.get(lid, [0, 0])
        rb, rp = raceday.get(lid, [0, 0])
        is_dead = lid in dead
        hist_frac = (hp / hb) if hb else 0.0
        rows.append({
            'link_id': lid, 'link_name': L['name'], 'borough': L['borough'],
            'distance_m': round(d_m, 1), 'relationship': classify(d_m, L['name']),
            'geometry_status': rec_status.get(lid, 'recovered'),
            'prefix_max_error_m': L['prefix_max_error_m'],
            'geometry_caveat': 'reference polyline matches historical prefix only',
            'hist_total_bins': hb, 'hist_positive_speed_bins': hp,
            'hist_valid_fraction': round(hist_frac, 4),
            'coverage_class': ('dead_all_zero' if is_dead else
                               'usable_ge50pct' if hist_frac >= 0.5 else
                               'intermittent_lt50pct'),
            'raceday_nov1_bins': rb, 'raceday_nov1_positive_bins': rp,
            'dead_or_quarantined': is_dead,
        })
    rows.sort(key=lambda r: r['distance_m'])

    # also report unresolved-geometry links (no polyline -> cannot be matched)
    unresolved = [lid for lid, s in rec_status.items() if s != 'recovered']

    with (OUT / 'candidate_links.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    buckets = defaultdict(int)
    for r in rows:
        buckets[r['relationship']] += 1
    # candidates = within 1 km
    cands = [r for r in rows if r['distance_m'] <= 1000]
    cands_valid_geom = [r for r in cands if r['geometry_status'] == 'recovered']
    cands_open_usable = [r for r in cands if not r['dead_or_quarantined']
                         and r['coverage_class'] != 'dead_all_zero']
    cands_raceday = [r for r in cands if r['raceday_nov1_positive_bins'] > 0]
    race_infra = [r for r in rows if r['relationship'] == 'race_infrastructure_bridge_candidate']
    race_infra_dead = [r for r in race_infra if r['dead_or_quarantined'] == True
                       or r['coverage_class'] == 'dead_all_zero']

    summary = {
        'status': 'marathon_feasibility_checked_no_models',
        'route_provenance': 'MANUAL approximate corridor from documented NYRR/TCS '
                            'landmarks (unchanged five-borough course since 1976); '
                            'official GIS route not fetchable (HTTP 403). NOT a '
                            'closure polygon.',
        'projected_crs': 'EPSG:2263 (US survey ft); distances in meters',
        'links_compared': len(links),
        'unresolved_geometry_links_excluded': len(unresolved),
        'relationship_buckets': dict(buckets),
        'candidates_within_1km': len(cands),
        'candidates_within_1km_valid_geometry': len(cands_valid_geom),
        'candidates_within_1km_open_usable_historically': len(cands_open_usable),
        'candidates_within_1km_with_nov1_raceday_data': len(cands_raceday),
        'race_infrastructure_bridge_links': len(race_infra),
        'race_infrastructure_bridge_links_dead': len(race_infra_dead),
        'raceday_nov1_data_available': raceday_available,
        'nearest_10_links': rows[:10],
        'caveats': [
            'Proximity or a geometric crossing does NOT prove closure or traffic impact.',
            'Route geometry is approximate; distances are to an approximate centerline.',
            'Bridge links may be grade-separated from the race deck; same xy != same road.',
            'A historically usable sensor is NOT assumed to have worked on race day.',
            'Missing readings on closed roads are NOT zero speed.',
            'Nov-1 DST fall-back: local 01:00-01:59 bins are excluded upstream '
            '(unresolved_dst); race hours are daytime so largely unaffected.',
        ],
    }
    (OUT / 'coverage_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in (
        'links_compared', 'relationship_buckets', 'candidates_within_1km',
        'candidates_within_1km_open_usable_historically',
        'candidates_within_1km_with_nov1_raceday_data', 'raceday_nov1_data_available')},
        indent=2))
    print('\nnearest 12 links to the approximate route:')
    for r in rows[:12]:
        print(f"  {r['distance_m']:8.1f} m  {r['relationship']:28} {r['link_id']} "
              f"[{r['borough']}] cov={r['coverage_class']:20} "
              f"nov1_pos={r['raceday_nov1_positive_bins']:3}  {r['link_name'][:42]}")


if __name__ == '__main__':
    main()
