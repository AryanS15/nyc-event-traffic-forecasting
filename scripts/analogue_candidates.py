#!/usr/bin/env python3
"""Step 2: match the 2025 and 2026 routes to monitored roads (frozen 150 m rule),
and recheck valid traffic coverage in both years. Selection by geography + data
quality only. READ ONLY; writes to outputs/cbma/marathon_analogue/.
Run: python3 scripts/analogue_candidates.py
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
OUT = ROOT / 'outputs/cbma/marathon_analogue'
RT = ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz'   # full year incl 2025-11-02
HAL = ROOT / 'outputs/cbma/halloween/prepared/road_time_provisional.csv.gz'  # includes 2026-11-01

to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0
FROZEN_RADIUS_M = 150
HIGHWAY = ['FDR', 'BQE', 'GOW', 'TBB', 'BBT', 'QMT', 'SIE', 'LIE', 'RFK', 'MDE', 'VNB', 'VERRAZ', 'HRD']


def day_coverage(path, date_str, want):
    cov = defaultdict(lambda: {'bins': 0, 'pos': 0, 'before': 0, 'during': 0, 'after': 0})
    with gzip.open(path, 'rt') as f:
        for row in csv.DictReader(f):
            if not row['ny_local_time'].startswith(date_str):
                continue
            lid = row['link_id']
            if lid not in want:
                continue
            c = cov[lid]; c['bins'] += 1
            if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                c['pos'] += 1
                hh = int(row['ny_local_time'][11:13])
                c['before' if hh < 8 else 'during' if hh < 17 else 'after'] += 1
    return cov


def main():
    links = {str(f['properties']['link_id']): f for f in
             json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']}
    r25 = shape(json.loads((OUT / 'route_2025.geojson').read_text())['features'][0]['geometry'])
    r26 = shape(json.loads((OUT / 'route_2026_verified.geojson').read_text())['features'][0]['geometry'])
    r25ft, r26ft = T(to_ft, r25), T(to_ft, r26)
    dead = set(r['link_id'] for r in csv.DictReader((ROOT / 'outputs/cbma/all_zero_links.csv').open()))
    recov = {r['link_id']: r['status'] for r in csv.DictReader((GEO / 'road_geometry_recovery.csv').open())}

    rows = []
    for lid, f in links.items():
        gft = T(to_ft, LineString(f['geometry']['coordinates']))
        d25 = gft.distance(r25ft) * FT2M
        d26 = gft.distance(r26ft) * FT2M
        name = f['properties']['link_name']
        rows.append({
            'link_id': lid, 'link_name': name, 'borough': f['properties']['borough'],
            'dist_2025_m': round(d25, 1), 'dist_2026_m': round(d26, 1),
            'within_150m_2025': d25 <= FROZEN_RADIUS_M, 'within_150m_2026': d26 <= FROZEN_RADIUS_M,
            'exposure_changed': (d25 <= FROZEN_RADIUS_M) != (d26 <= FROZEN_RADIUS_M),
            'is_highway_grade_separated': any(h in name.upper() for h in HIGHWAY),
            'geometry_status': recov.get(lid, 'recovered'),
            'coverage_class': 'dead_all_zero' if lid in dead else 'monitored',
        })
    rows.sort(key=lambda r: min(r['dist_2025_m'], r['dist_2026_m']))

    # within-150m-both set (comparable across years), exclude dead sensors
    comp = [r for r in rows if r['within_150m_2025'] and r['within_150m_2026']
            and r['coverage_class'] != 'dead_all_zero' and r['geometry_status'] == 'recovered']
    comp_ids = set(r['link_id'] for r in comp)

    # coverage both years
    cov25 = day_coverage(RT, '2025-11-02', comp_ids)
    cov26 = day_coverage(HAL, '2026-11-01', comp_ids)

    for r in rows:
        lid = r['link_id']
        r['nov2_2025_bins'] = cov25.get(lid, {}).get('bins', 0)
        r['nov2_2025_pos'] = cov25.get(lid, {}).get('pos', 0)
        r['nov1_2026_bins'] = cov26.get(lid, {}).get('bins', 0)
        r['nov1_2026_pos'] = cov26.get(lid, {}).get('pos', 0)
    with (OUT / 'cross_year_candidates.csv').open('w', newline='') as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    # eligible = comparable both years, usable coverage both days (>=20 pos bins each)
    MIN_POS = 20
    eligible = [r['link_id'] for r in rows if r['link_id'] in comp_ids
                and r['nov2_2025_pos'] >= MIN_POS and r['nov1_2026_pos'] >= MIN_POS]
    summary = {
        'frozen_radius_m': FROZEN_RADIUS_M,
        'links_total': len(rows),
        'within_150m_2025': sum(r['within_150m_2025'] for r in rows),
        'within_150m_2026': sum(r['within_150m_2026'] for r in rows),
        'exposure_changed_between_years': sum(r['exposure_changed'] for r in rows),
        'comparable_both_years_nondead': len(comp_ids),
        'eligible_candidates': sorted(eligible), 'eligible_count': len(eligible),
        'min_pos_bins_each_day': MIN_POS,
        'dst_note_2025': '2025-11-02 was a DST fall-back day; 01:00-01:59 ambiguous bins '
                         'excluded upstream (unresolved_dst), not the whole day.',
        'status_note': 'No link labeled open/closed; all highway links are grade-separated '
                       'and adjacent to the surface course (status not asserted).',
        'coverage_caveat_2026': '2026-11-01 export ends ~14:56 local; 2026 evaluation is '
                                'restricted to complete observed target intervals <= 14:45.',
    }
    (OUT / 'cross_year_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))
    print('\nnearest comparable links (both-year distances, coverage):')
    for r in rows[:16]:
        if r['link_id'] in comp_ids:
            print(f"  {r['link_id']} [{r['borough']}] 25={r['dist_2025_m']:.0f}m 26={r['dist_2026_m']:.0f}m "
                  f"cov25={r['nov2_2025_pos']} cov26={r['nov1_2026_pos']}  {r['link_name'][:34]}")


if __name__ == '__main__':
    main()
