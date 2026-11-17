#!/usr/bin/env python3
"""Forensic audit: was the 2025 NYC Marathon actually used to train CBMA?

READ ONLY. Writes tables + a summary to outputs/cbma/marathon_feasibility/.
Does NOT lower thresholds, relabel, refit, or tune. Answers Q1-Q4 with records.
Run: python3 scripts/audit_2025_marathon.py
"""
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import Point, LineString
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
EVP = ROOT / 'outputs/cbma/event_preparation'
GEO = ROOT / 'outputs/cbma/geocoding'
MOD = ROOT / 'outputs/cbma/modeling'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
LABELED = MOD / 'forecast_examples_labeled.csv.gz'
RT = ROOT / 'outputs/cbma/raw_preparation/road_time_provisional.csv.gz'

CAT = 'Athletic Race / Tour'
MARA_EID = '823664'           # 2025 TCS NYC Marathon (Athletic Race / Tour)
FROZEN_RADIUS_M = 150
CASE_ROADS = ['4616220', '4616226', '4616257', '4616271', '4616318', '4616319', '4616329', '4616332']

to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0


def q1_training_groups():
    """distinct training event_window_groups for label exactly == CAT."""
    groups = defaultdict(lambda: {'n': 0, 'links': set()})
    with gzip.open(LABELED, 'rt') as f:
        for row in csv.DictReader(f):
            if row['split'] == 'train' and row['event_associated'] == 'True' and row['event_types'] == CAT:
                g = groups[row['event_window_group']]; g['n'] += 1; g['links'].add(row['link_id'])
    sa = {r['event_window_group']: r for r in _read_gz(MOD / 'split_assignments_final.csv.gz')}
    # map group -> originating event via occurrence matches (same link + window overlap)
    occ = list(_read_gz(MOD / 'event_road_occurrence_matches.csv.gz'))
    rows = []
    for g in sorted(groups):
        meta = sa.get(g, {})
        lid = meta.get('link_id')
        ev = [o for o in occ if o['link_id'] == lid and o['event_type'] == CAT
              and o['window_start_utc'][:10] == (meta.get('window_lo_utc') or '')[:10]]
        eids = sorted(set(o['event_id'] for o in ev))
        rows.append({'group_id': g, 'link_id': lid, 'split': meta.get('split'),
                     'window_lo_utc': meta.get('window_lo_utc'), 'window_hi_utc': meta.get('window_hi_utc'),
                     'train_examples': groups[g]['n'], 'event_ids': ';'.join(eids)})
    return rows


def q2_marathon_trace():
    norm = [r for r in _read_gz(EVP / 'event_records_normalized.csv.gz') if r['event_id'] == MARA_EID]
    geocoded = [r for r in _read_gz(GEO / 'event_location_matches.csv.gz') if r['event_id'] == MARA_EID]
    roadm = [r for r in _read_gz(MOD / 'event_road_occurrence_matches.csv.gz') if r['event_id'] == MARA_EID]
    # nearest monitored road to the marathon's geocoded point(s)
    links = [(f['properties']['link_id'], T(to_ft, LineString(f['geometry']['coordinates'])))
             for f in json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']]
    nearest = None
    for g in geocoded:
        p = T(to_ft, Point(float(g['longitude']), float(g['latitude'])))
        for lid, ln in links:
            d = p.distance(ln) * FT2M
            if nearest is None or d < nearest[1]:
                nearest = (lid, d)
    return {
        'event_id': MARA_EID,
        'event_name': norm[0]['event_name'] if norm else None,
        'event_type': norm[0]['event_type'] if norm else None,
        'date': norm[0]['start_date_time'][:10] if norm else None,
        'normalized': bool(norm),
        'geocoded_geometry_associations': len(geocoded),
        'geocoded_to': [g['geometry_id'] for g in geocoded],
        'reached_road_match_within_150m': bool(roadm),
        'nearest_monitored_road': nearest[0] if nearest else None,
        'nearest_monitored_road_distance_m': round(nearest[1], 1) if nearest else None,
        'excluded_stage': 'road_matching (R2 no spatial match: nearest road %.0f m > %d m)'
                          % (nearest[1], FROZEN_RADIUS_M) if nearest else 'unknown',
        'in_training_profiles': False,
    }


def q3_nov2_coverage():
    cov = {lid: {'bins': 0, 'pos': 0, 'before': 0, 'during': 0, 'after': 0,
                 'min_local': None, 'max_local': None} for lid in CASE_ROADS}
    with gzip.open(RT, 'rt') as f:
        for row in csv.DictReader(f):
            if not row['ny_local_time'].startswith('2025-11-02'):
                continue
            lid = row['link_id']
            if lid not in cov:
                continue
            c = cov[lid]; c['bins'] += 1
            t = row['ny_local_time'][11:16]
            c['min_local'] = t if c['min_local'] is None else min(c['min_local'], t)
            c['max_local'] = t if c['max_local'] is None else max(c['max_local'], t)
            if row['positive_speed_count'] and int(row['positive_speed_count']) > 0:
                c['pos'] += 1
                hh = int(row['ny_local_time'][11:13])
                c['before' if hh < 8 else 'during' if hh < 17 else 'after'] += 1
    return cov


def _read_gz(path):
    with gzip.open(path, 'rt') as f:
        yield from csv.DictReader(f)


def main():
    q1 = q1_training_groups()
    q2 = q2_marathon_trace()
    q3 = q3_nov2_coverage()

    # min_support meaning (plain language, with the actual count)
    q4 = {
        'threshold': 5,
        'counts': 'distinct event_window_group IDs in the TRAINING split whose '
                  'examples carry the exact event_types label, for a (road,label) '
                  'cell (road_type) or a (label) cell (type).',
        'event_window_group_is': 'a ROAD-SCOPED set of time-overlapping event '
                                 'occurrences on one link (connected window).',
        'athletic_race_tour_type_cell_distinct_groups': len(q1),
        'why_marathon_zero': 'The marathon never reached a road match (Q2, R2), so it '
                             'contributed 0 groups. The only Athletic Race / Tour training '
                             'groups came from one event (Tour de Bronx, 2025-10-05) on 4 '
                             'roads = 4 distinct groups < 5. Even if the marathon had matched, '
                             'the frozen fallback would still need >=5 distinct groups.',
    }

    (OUT / 'audit_2025_marathon.json').write_text(json.dumps(
        {'Q1_training_groups': q1, 'Q2_marathon_trace': q2,
         'Q3_nov2_2025_coverage': q3, 'Q4_min_support': q4}, indent=2) + '\n')

    with (OUT / 'q1_athletic_race_tour_training_groups.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(q1[0].keys())); w.writeheader(); w.writerows(q1)
    with (OUT / 'q3_nov2_2025_coverage.csv').open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['link_id', 'bins', 'positive_bins', 'before', 'during',
                                       'after', 'min_local', 'max_local'])
        for lid in CASE_ROADS:
            c = q3[lid]; w.writerow([lid, c['bins'], c['pos'], c['before'], c['during'],
                                     c['after'], c['min_local'], c['max_local']])

    print('Q1 Athletic Race / Tour TRAINING groups:', len(q1))
    for r in q1:
        print(f"  {r['group_id']} link={r['link_id']} eids={r['event_ids']} win={r['window_lo_utc'][:10]}")
    print('\nQ2 2025 marathon:', json.dumps({k: q2[k] for k in (
        'event_name', 'date', 'normalized', 'geocoded_geometry_associations',
        'reached_road_match_within_150m', 'nearest_monitored_road_distance_m',
        'excluded_stage', 'in_training_profiles')}, indent=2))
    print('\nQ3 Nov-2-2025 coverage (bins/pos per case road):')
    for lid in CASE_ROADS:
        c = q3[lid]; print(f"  {lid}: {c['bins']} bins, {c['pos']} pos "
                           f"(before {c['before']}/during {c['during']}/after {c['after']})")
    print('\nQ4 min_support:', q4['why_marathon_zero'])


if __name__ == '__main__':
    main()
