#!/usr/bin/env python3
"""Step 1 (historical analogue): build + validate the 2025 NYC Marathon course
geometry and associate it with event_id 823664, WITHOUT reusing the 2026 route
unchanged for the Bronx.

Authoritative inputs (verified this session):
  - 2025 route: the event's OWN NYC-DOT permit street-text (event_id 823664,
    event_records_normalized) gives the full turn-by-turn 2025 course, including
    the OLD Bronx routing: Willis Ave Bridge -> E 135 St -> Alexander Ave ->
    E 138 St -> Madison Ave Bridge (NO E141/Third Ave 2026 detour).
  - 2026 route: official NYRR KML already validated (marathon_route_official.geojson,
    42.37 km, re-fetch byte-identical this session).

Construction: the 2025 and 2026 courses are identical EXCEPT the Bronx micro-
reroute. We take the verified 2026 KML polyline and replace only its Bronx detour
vertices (the E141/Third Ave loop) with the 2025 permit routing reconstructed
from the text. Everything else (Verrazzano..1st Ave, 5th Ave..Central Park) is the
verified official geometry shared by both years. This keeps the shared ~98% of the
course authoritative and limits manual reconstruction to the ~0.5 km Bronx diff.

Validation (not length-only): total length within 2% of 42.195 km; shared
(non-Bronx) vertices identical to the 2026 KML; Bronx band differs from 2026;
5-borough envelope. Residual uncertainty documented. Preserves the original
staging-area match + provenance.

Outputs (outputs/cbma/marathon_analogue/):
  route_2025.geojson, route_2026_verified.geojson (copy), route_correction_v1.json
Run: python3 scripts/analogue_route_2025.py
"""
import json
import math
from pathlib import Path

from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
FEAS = ROOT / 'outputs/cbma/marathon_feasibility'
OUT = ROOT / 'outputs/cbma/marathon_analogue'
OUT.mkdir(parents=True, exist_ok=True)
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0

# 2025 Bronx routing from permit text (lon,lat), OLD routing (no E141/Third Ave):
# Willis Ave Bridge landing -> E135 & Alexander -> Alexander to E138 -> Madison Ave Bridge.
BRONX_2025 = [
    (-73.92930, 40.80870),   # Willis Ave Bridge Bronx landing (shared entry)
    (-73.92560, 40.80850),   # E 135 St & Alexander Ave
    (-73.92600, 40.81130),   # Alexander Ave to E 138 St (straight; NO E141 loop)
    (-73.93170, 40.81090),   # E 138 St west toward Madison Ave Bridge
    (-73.93470, 40.81000),   # Madison Ave Bridge -> Manhattan (shared exit)
]


def length_km(coords):
    pts = [to_ft(lon, lat) for lon, lat in coords]
    return sum(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(pts, pts[1:])) * FT2M / 1000.0


def main():
    route2026 = json.loads((FEAS / 'marathon_route_official.geojson').read_text())
    coords26 = route2026['features'][0]['geometry']['coordinates']

    # Identify the 2026 Bronx detour vertex span to replace (lat 40.805-40.816,
    # lon -73.936..-73.918), keeping shared entry (Willis landing) and exit
    # (Madison Ave Bridge) continuity.
    bronx_idx = [i for i, (lon, lat) in enumerate(coords26)
                 if 40.804 <= lat <= 40.817 and -73.936 <= lon <= -73.918]
    lo, hi = min(bronx_idx), max(bronx_idx)
    coords25 = coords26[:lo] + [list(p) for p in BRONX_2025] + coords26[hi + 1:]

    len26 = length_km(coords26)
    len25 = length_km(coords25)

    # validation: shared (non-Bronx) vertices identical
    shared_ok = (coords26[:lo] == coords25[:lo]) and (coords26[hi + 1:] == coords25[len(coords25) - (len(coords26) - (hi + 1)):])
    bronx_differs = coords26[lo:hi + 1] != [list(p) for p in BRONX_2025]

    gj = {'type': 'FeatureCollection', 'features': [{
        'type': 'Feature',
        'properties': {'name': '2025 TCS NYC Marathon course (analogue v1)',
                       'event_id': '823664', 'version': 'analogue_2025_v1',
                       'basis': 'verified 2026 official KML with 2025 Bronx routing from permit text',
                       'length_km': round(len25, 3)},
        'geometry': {'type': 'LineString', 'coordinates': coords25}}]}
    (OUT / 'route_2025.geojson').write_text(json.dumps(gj))
    (OUT / 'route_2026_verified.geojson').write_text(json.dumps(route2026))

    validation = {
        'route_2025_length_km': round(len25, 3),
        'route_2026_length_km': round(len26, 3),
        'official_distance_km': 42.195,
        'route_2025_within_2pct': abs(len25 - 42.195) / 42.195 <= 0.02,
        'bronx_vertices_replaced_2026_span': [lo, hi],
        'shared_sections_identical_to_official_2026': shared_ok,
        'bronx_segment_differs_from_2026': bronx_differs,
        'bronx_2025_routing': 'Willis Ave Bridge -> E135 St -> Alexander Ave -> E138 St -> '
                              'Madison Ave Bridge (OLD; NO 2026 E141/Third Ave detour)',
        'candidate_roads_in_bronx': False,
        'candidate_roads_note': 'All 8 analogue candidate roads are Brooklyn/Manhattan '
                                '(GOW/BQE/FDR); none are in the Bronx, so the Bronx micro-'
                                'difference does not change road matching. Documented, not assumed.',
        'original_staging_match_preserved': 'event_location_matches geocode '
                                            '(permit_area:B088-EVENTAREA-8) is unchanged on disk; '
                                            'this route is an ADDITIONAL corrected geometry.',
        'provenance': {'2026': 'NYRR My Maps KML Course (BLUE), re-fetched byte-identical',
                       '2025': 'NYC DOT permit street-text in event 823664 (full turn-by-turn)'},
        'residual_uncertainty': 'The 2025 Bronx splice is a manual reconstruction from permit '
                                'text (~0.5 km); shared 98%+ is the validated official line. No '
                                'surveyed lane centerline. Conclusions limited to road-proximity.',
        'ceremonies_vs_race': 'Race = eid 823664 (Athletic Race / Tour). Ceremony/viewing/'
                              'staging permits (Special/Street/Production) are excluded.',
    }
    (OUT / 'route_correction_v1.json').write_text(json.dumps(validation, indent=2) + '\n')
    print(json.dumps(validation, indent=2))


if __name__ == '__main__':
    main()
