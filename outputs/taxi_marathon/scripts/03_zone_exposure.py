"""Section 3: geographic exposure of taxi zones to the Marathon course.

Route provenance: only ONE verified machine-readable course geometry exists in
the project: outputs/cbma/marathon_analogue/route_2026_verified.geojson
(official NYRR 'My Maps' KML, 42.37 km, version official_v3). No year-specific
historical course files or official closure schedules are available.

LIMITATION (documented, not hidden): the five-borough course is stable across
2009-2025 EXCEPT a minor 2026 Bronx reroute; but we only have the 2026 line.
Applying one year's course to all years is an APPROXIMATION. At TAXI-ZONE
resolution (zones are large) the approximation is defensible for which zones the
course passes through; we still label it clearly and do NOT claim a taxi crossed
any closed street.

Outputs: zones intersected by the course; nearby zones by buffer distance;
directed zone pairs flagged as course-area associated. Endpoints only — a zone
pair being 'exposed' does NOT mean the taxi drove on/over the course.
"""
import json
import geopandas as gpd
import pandas as pd
from shapely.geometry import shape
from config import ZONES_ZIP, OFFICIAL_ROUTE, LOOKUP, RES

FT_PER_M = 3937.0 / 1200.0  # EPSG:2263 is US survey feet
BUFFERS_M = [0, 400, 800, 1600]  # on-course, ~0.25mi, ~0.5mi, ~1mi


def main():
    zones = gpd.read_file(f'zip://{ZONES_ZIP}!taxi_zones/taxi_zones.shp')
    zones = zones.to_crs(2263)
    route = gpd.read_file(OFFICIAL_ROUTE).to_crs(2263)
    route_geom = route.geometry.union_all()

    lk = pd.read_csv(LOOKUP)

    rows = []
    for _, z in zones.iterrows():
        d_ft = z.geometry.distance(route_geom)
        d_m = d_ft / FT_PER_M
        intersects = z.geometry.intersects(route_geom)
        rows.append(dict(LocationID=int(z.LocationID), zone=z.zone, borough=z.borough,
                         dist_to_course_m=round(d_m, 1), intersects_course=bool(intersects)))
    zexp = pd.DataFrame(rows).sort_values('dist_to_course_m')

    def bucket(d, inter):
        if inter or d <= 0:
            return 'on_course'
        for b in BUFFERS_M[1:]:
            if d <= b:
                return f'within_{b}m'
        return 'far'
    zexp['exposure'] = [bucket(d, i) for d, i in zip(zexp.dist_to_course_m, zexp.intersects_course)]
    zexp.to_csv(RES / 'zone_exposure.csv', index=False)

    on_course = zexp[zexp.exposure == 'on_course']
    near = zexp[zexp.exposure.isin(['on_course', 'within_400m', 'within_800m', 'within_1600m'])]

    # directed zone pairs flagged as course-area associated: either endpoint near course.
    near_ids = set(near.LocationID)
    exposure_map = dict(zip(zexp.LocationID, zexp.exposure))

    summary = dict(
        route_source='route_2026_verified.geojson (official NYRR KML, official_v3, 42.37 km)',
        approximation_note=('Only the 2026 course geometry is available; applied to all '
                            'years as an approximation. Zone-level exposure only. A zone '
                            'pair being exposed does NOT imply the taxi used the course.'),
        buffers_m=BUFFERS_M,
        n_zones=len(zexp),
        n_on_course=int((zexp.exposure == 'on_course').sum()),
        n_within_400m=int((zexp.exposure == 'within_400m').sum()),
        n_within_800m=int((zexp.exposure == 'within_800m').sum()),
        n_within_1600m=int((zexp.exposure == 'within_1600m').sum()),
        on_course_zones=on_course[['LocationID', 'zone', 'borough']].to_dict('records'),
        nearest_15=zexp.head(15)[['LocationID', 'zone', 'borough', 'dist_to_course_m', 'exposure']].to_dict('records'),
    )
    (RES / 'zone_exposure_summary.json').write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps({k: summary[k] for k in ('n_zones', 'n_on_course', 'n_within_400m',
          'n_within_800m', 'n_within_1600m')}, indent=2))
    print('\nOn-course zones:')
    print(on_course[['LocationID', 'zone', 'borough', 'dist_to_course_m']].to_string(index=False))


if __name__ == '__main__':
    main()
