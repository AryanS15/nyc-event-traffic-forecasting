"""Input manifest + source references (sha256 of each input)."""
import hashlib, json, os
from config import DOWNLOADS, NOV_YEARS, EXTRA_FILES, LOOKUP, ZONES_ZIP, OFFICIAL_ROUTE, nov_file, RES


def sha(p, cap=None):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


files = []
for y in NOV_YEARS:
    f = nov_file(y)
    if f.exists():
        files.append(dict(role=f'november_{y}', path=str(f), bytes=os.path.getsize(f), sha256=sha(f)))
for tag, f in EXTRA_FILES.items():
    if f.exists():
        files.append(dict(role=f'extra_{tag}', path=str(f), bytes=os.path.getsize(f), sha256=sha(f)))
for role, f in [('taxi_zone_lookup', LOOKUP), ('taxi_zones_shapefile_zip', ZONES_ZIP),
                ('marathon_course_official_geojson', OFFICIAL_ROUTE)]:
    if os.path.exists(f):
        files.append(dict(role=role, path=str(f), bytes=os.path.getsize(f), sha256=sha(f)))

manifest = dict(
    description='Input manifest for the taxi-marathon analysis (separate study).',
    sources=dict(
        trips='NYC TLC yellow-taxi trip records (parquet), per-month files.',
        zones='NYC TLC taxi zone lookup + taxi_zones shapefile (EPSG:2263).',
        course='outputs/cbma/marathon_analogue/route_2026_verified.geojson (official NYRR My-Maps KML, official_v3, 42.37 km).',
        tlc_data_dictionary=('TLC Yellow Trip data dictionary defines trip_distance as '
                             '"elapsed trip distance in MILES reported by the taximeter"; '
                             'miles corroborated empirically (median implied speed 9-11 mph).'),
    ),
    files=files,
    excluded=dict(yellow_tripdata_2026_08='August 2026 — outside the marathon analysis per instructions.'),
)
(RES / 'input_manifest.json').write_text(json.dumps(manifest, indent=2))
print('manifest files:', len(files))
for x in files:
    print(' ', x['role'], x['bytes'], x['sha256'][:12])
