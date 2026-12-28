"""Audit v2 — Section 6: exposure definition + stability.

- Recompute zone exposure under BOTH available course geometries:
  2026 official (route_2026_verified.geojson) and 2025 reconstructed
  (route_2025.geojson = 2026 KML with 2025 Bronx permit routing).
- Compare on-course / near classifications across the two routes AND across
  buffer distances; list zones whose class CHANGES (esp. Bronx reroute).
- Define 'course-exposed' precisely and record it.

Exposure is APPROXIMATE (only 2025/2026 geometry exists; applied to all years).
A zone being exposed does NOT mean a taxi crossed the course or a closure.
"""
import json
import geopandas as gpd
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parents[1].parent
ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parents[1] / 'results'
OUT.mkdir(parents=True, exist_ok=True)

import os
ZONES_ZIP = Path(os.path.expanduser('~/Downloads/taxi_zones.zip'))
ROUTE_2026 = ROOT / 'outputs/cbma/marathon_analogue/route_2026_verified.geojson'
ROUTE_2025 = ROOT / 'outputs/cbma/marathon_analogue/route_2025.geojson'
FT_PER_M = 3937.0 / 1200.0
BUFFERS_M = [0, 400, 800, 1600]


def classify(d_m, inter):
    if inter or d_m <= 0:
        return 'on_course'
    for b in BUFFERS_M[1:]:
        if d_m <= b:
            return f'within_{b}m'
    return 'far'


def exposure_for(route_path, zones):
    r = gpd.read_file(route_path).to_crs(2263)
    g = r.geometry.union_all()
    out = []
    for _, z in zones.iterrows():
        d_m = z.geometry.distance(g) / FT_PER_M
        out.append(dict(LocationID=int(z.LocationID), zone=z.zone, borough=z.borough,
                        dist_m=round(d_m, 1), exposure=classify(d_m, z.geometry.intersects(g))))
    return pd.DataFrame(out)


def main():
    zones = gpd.read_file(f'zip://{ZONES_ZIP}!taxi_zones/taxi_zones.shp').to_crs(2263)
    e26 = exposure_for(ROUTE_2026, zones).rename(columns={'exposure': 'exp_2026', 'dist_m': 'dist_2026'})
    e25 = exposure_for(ROUTE_2025, zones).rename(columns={'exposure': 'exp_2025', 'dist_m': 'dist_2025'})
    m = e26.merge(e25[['LocationID', 'exp_2025', 'dist_2025']], on='LocationID')
    EXP = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
    m['course_2026'] = m.exp_2026.isin(EXP)
    m['course_2025'] = m.exp_2025.isin(EXP)
    m['class_changed'] = m.exp_2026 != m.exp_2025
    m['course_flag_changed'] = m.course_2026 != m.course_2025
    m.to_csv(OUT / 'exposure_two_routes.csv', index=False)

    changed = m[m.class_changed].sort_values('dist_2026')
    flag_changed = m[m.course_flag_changed]

    # stable exposure group = pairs classified the SAME under both routes
    summary = dict(
        routes=dict(r2026='route_2026_verified.geojson (official NYRR KML, 42.37km)',
                    r2025='route_2025.geojson (2026 KML + 2025 Bronx permit routing, 42.36km)'),
        exposure_definition=('course-exposed = pickup OR dropoff zone within '
                             '{on_course, <=400m, <=800m, <=1600m} of the course '
                             'centerline (EPSG:2263). Endpoints only; NOT proof of '
                             'crossing a closure or using the course.'),
        n_zones=len(m),
        n_course_2026=int(m.course_2026.sum()),
        n_course_2025=int(m.course_2025.sum()),
        n_class_changed=int(m.class_changed.sum()),
        n_course_flag_changed=int(m.course_flag_changed.sum()),
        course_flag_changed_zones=flag_changed[['LocationID', 'zone', 'borough',
                                                 'exp_2026', 'exp_2025']].to_dict('records'),
        bronx_note=('Bronx reroute between 2025 and 2026 is the main geometry '
                    'difference; zones whose course flag flips are listed above.'),
    )
    (OUT / 'exposure_stability_summary.json').write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps({k: summary[k] for k in ('n_zones', 'n_course_2026', 'n_course_2025',
          'n_class_changed', 'n_course_flag_changed')}, indent=2))
    print('\nZones whose COURSE FLAG changes between routes:')
    print(flag_changed[['LocationID', 'zone', 'borough', 'exp_2026', 'exp_2025']].to_string(index=False)
          if len(flag_changed) else '  (none)')
    print('\nAll class changes:')
    print(changed[['LocationID', 'zone', 'borough', 'exp_2026', 'exp_2025', 'dist_2026', 'dist_2025']].to_string(index=False)
          if len(changed) else '  (none)')


if __name__ == '__main__':
    main()
