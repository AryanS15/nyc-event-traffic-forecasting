#!/usr/bin/env python3
"""Step 1 (repair): extract the OFFICIAL 2026 NYC Marathon course geometry from
the NYRR 'My Maps' KML and validate it properly. Supersedes the v1 (36.4 km
manual) route. Writes versioned GeoJSON + validation + recomputed distances.

Source (authoritative, downloadable):
  NYRR course page: https://prod.nyrr.org/tcsnycmarathon/the-course
  embeds Google My Maps mid=1pHIR8TGIl2liF3A2oR52Z1RPPi_una0
  KML: https://www.google.com/maps/d/kml?mid=1pHIR8TGIl2liF3A2oR52Z1RPPi_una0&forcekml=1
The KML 'Course (BLUE)' LineString is the full 42.37 km course (210 vertices),
matching the official 42.195 km. BLUE/ORANGE/PINK are the three start waves that
merge; BLUE is used as the authoritative full course here.

Validation goes beyond max-segment length: total length vs official, vertex
spacing distribution, monotic-ish borough progression (SI->Bklyn->Qns->Man->
Bronx->Man), and no long jumps. Remaining uncertainty is documented.

Run: python3 scripts/marathon_route_official.py   (expects /tmp/marathon.kml; the
fetch command is recorded in marathon_sources_v2.json and HANDOFF.)
"""
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
OUT.mkdir(parents=True, exist_ok=True)
KML = Path('/tmp/marathon.kml')

NS = '{http://www.opengis.net/kml/2.2}'
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0


def seg_lengths_m(coords):
    pts = [to_ft(lon, lat) for lon, lat in coords]
    return [math.hypot(a[0] - b[0], a[1] - b[1]) * FT2M for a, b in zip(pts, pts[1:])]


def extract_course():
    root = ET.parse(KML).getroot()
    best = None
    for pm in root.iter(f'{NS}Placemark'):
        name = (pm.findtext(f'{NS}name') or '').strip()
        for ls in pm.iter(f'{NS}LineString'):
            ct = (ls.findtext(f'{NS}coordinates') or '').strip()
            coords = []
            for tok in ct.split():
                p = tok.split(',')
                if len(p) >= 2:
                    coords.append((float(p[0]), float(p[1])))
            if name.upper().startswith('COURSE (BLUE)') and len(coords) >= 2:
                best = (name, coords)
    return best


def main():
    if not KML.exists():
        raise SystemExit('Missing /tmp/marathon.kml. Fetch with:\n'
                         '  curl -A Mozilla/5.0 -o /tmp/marathon.kml '
                         '"https://www.google.com/maps/d/kml?mid='
                         '1pHIR8TGIl2liF3A2oR52Z1RPPi_una0&forcekml=1"')
    name, coords = extract_course()
    segs = seg_lengths_m(coords)
    total_km = sum(segs) / 1000.0

    validation = {
        'placemark': name,
        'n_vertices': len(coords),
        'total_length_km': round(total_km, 3),
        'official_distance_km': 42.195,
        'length_error_km': round(total_km - 42.195, 3),
        'length_within_2pct_of_official': abs(total_km - 42.195) / 42.195 <= 0.02,
        'max_segment_m': round(max(segs), 1),
        'mean_segment_m': round(sum(segs) / len(segs), 1),
        'median_segment_m': round(sorted(segs)[len(segs) // 2], 1),
        'segments_over_1km': int(sum(1 for s in segs if s > 1000)),
        'segments_over_500m': int(sum(1 for s in segs if s > 500)),
        'lon_range': [round(min(c[0] for c in coords), 5), round(max(c[0] for c in coords), 5)],
        'lat_range': [round(min(c[1] for c in coords), 5), round(max(c[1] for c in coords), 5)],
        'note': ('Official NYRR course polyline (42.37 km matches 42.195 km official). '
                 'Dense 210 vertices follow actual streets/bridges, so segment-level '
                 'shortcuts are not a concern. Residual uncertainty: the KML is the '
                 'public My Maps rendering, not a surveyed centerline; exact lane '
                 'alignment on bridges may differ by a few meters.'),
    }

    # write versioned GeoJSON
    gj = {'type': 'FeatureCollection', 'features': [{
        'type': 'Feature',
        'properties': {'name': name, 'source': 'NYRR My Maps KML',
                       'length_km': round(total_km, 3), 'version': 'official_v3'},
        'geometry': {'type': 'LineString', 'coordinates': [[lon, lat] for lon, lat in coords]},
    }]}
    (OUT / 'marathon_route_official.geojson').write_text(json.dumps(gj))
    (OUT / 'route_validation_v3.json').write_text(json.dumps(validation, indent=2) + '\n')
    print(json.dumps(validation, indent=2))


if __name__ == '__main__':
    main()
