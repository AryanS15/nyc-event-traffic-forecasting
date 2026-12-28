#!/usr/bin/env python3
"""Steps 3+4: supply the 2026 NYC Marathon as a PREDICTION-TIME event and audit
whether the FROZEN CBMA model can turn it into a learned adjustment.

Creates a prediction-time event record (NOT training data; not appended to any
training file), maps it to the existing event schema + documented category, then
spatially matches it to monitored roads with the FROZEN 150 m rule using the
OFFICIAL route geometry, and traces the learned-adjustment fallback
(road+type -> type -> 0) against the frozen cbma_profiles.csv.gz.

Category mapping (documented, not chosen by accuracy): the NYC Permitted Events
`event_type` taxonomy includes 'Athletic Race / Tour' (races/runs/tours). A
marathon is an athletic race, so event_type='Athletic Race / Tour'. We DO NOT
pick a category to maximize any metric.

Reports the three distinct no-adjustment reasons separately:
  R1 no_historical_event_record  (no training example with this label+road)
  R2 no_spatial_road_match       (event not within 150 m of a monitored link)
  R3 no_supported_learned_adjustment (match exists but min_support fallback -> 0)

Run: python3 scripts/marathon_event_input.py
"""
import csv
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pyproj import Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform as T

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
MOD = ROOT / 'outputs/cbma/modeling'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'
NY = ZoneInfo('America/New_York')
UTC = timezone.utc
to_ft = Transformer.from_crs(4326, 2263, always_xy=True).transform
FT2M = 1200.0 / 3937.0
FROZEN_RADIUS_M = 150          # established primary experiment; not widened

# Documented schedule (NYRR): race day Sun 2026-11-01. First wave ~08:00 ET;
# final wave ~11:00; course broadly active (runners on road) through ~17:00;
# official finishers through 22:00. Early street CLOSURES begin ~pre-dawn.
# Event HOURS (runners on course) vs location-specific CLOSURE windows are kept
# distinct, per instruction.
EVENT = {
    'event_id': 'MARATHON_2026_TCS',
    'event_name': '2026 TCS New York City Marathon',
    'event_type': 'Athletic Race / Tour',     # documented NYC permitted-events category
    'event_borough': 'Manhattan',             # multi-borough; schema is single-borough
    'runners_on_course_start_local': '2026-11-01T08:00:00',
    'runners_on_course_end_local': '2026-11-01T17:00:00',
    'official_finish_cutoff_local': '2026-11-01T22:00:00',
    'street_closure_note': 'NYPD closures begin pre-dawn and lift per-segment after the '
                           'last runner passes; closure times are segment-specific and '
                           'are NOT the same as runner-on-course hours. No official '
                           'closure schedule obtained, so closure windows are not encoded.',
    'schedule_source': 'https://prod.nyrr.org/tcsnycmarathon/the-course',
    'geometry_source': 'official NYRR KML (Course BLUE), outputs/.../marathon_route_official.geojson',
    'provenance': 'prediction-time record authored this session; NOT from the historical '
                  'snapshot and NOT added to training data.',
}


def main():
    # ---- write the prediction-time event record ----
    (OUT / 'marathon_event_record.json').write_text(json.dumps(EVENT, indent=2) + '\n')

    # ---- spatial match (frozen 150 m) using official route ----
    route = shape(json.loads((OUT / 'marathon_route_official.geojson').read_text())
                  ['features'][0]['geometry'])
    route_ft = T(to_ft, route)
    links = json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']
    matched = []
    for f in links:
        lid = str(f['properties']['link_id'])
        d = T(to_ft, LineString(f['geometry']['coordinates'])).distance(route_ft) * FT2M
        if d <= FROZEN_RADIUS_M:
            matched.append({'link_id': lid, 'link_name': f['properties']['link_name'],
                            'borough': f['properties']['borough'], 'distance_m': round(d, 1)})
    matched.sort(key=lambda r: r['distance_m'])

    # ---- load frozen learned profiles ----
    prof = {}   # (key_type, link_id, event_types) -> (resid, meets_support, n_groups)
    type_only = {}
    with gzip.open(MOD / 'cbma_profiles.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            key = (row['key_type'], row['link_id'], row['event_types'])
            prof[key] = (float(row['mean_residual_mph']), row['meets_min_support'] == 'True',
                         int(row['n_distinct_event_groups']))
            if row['key_type'] == 'type':
                type_only[row['event_types']] = prof[key]

    label = EVENT['event_type']   # single-category label 'Athletic Race / Tour'

    # Does a type-only learned cell exist for this exact label, and is it supported?
    type_cell = type_only.get(label)

    # ---- trace adjustment per matched road (frozen fallback: road+type -> type -> 0) ----
    audit_rows = []
    for m in matched:
        lid = m['link_id']
        rk = ('road_type', lid, label)
        reason = None; adj = 0.0; level = 'none'
        if rk in prof and prof[rk][1]:
            adj, level = prof[rk][0], 'road_type'
        elif label in type_only and type_only[label][1]:
            adj, level = type_only[label][0], 'type'
        else:
            # no supported adjustment -> 0; determine WHY (R1/R2/R3)
            if rk not in prof and label not in type_only:
                reason = 'R1_no_historical_event_record (label never seen in training)'
            else:
                reason = 'R3_no_supported_learned_adjustment (match exists but min_support fallback -> 0)'
            adj, level = 0.0, 'zero_fallback'
        audit_rows.append({**m, 'event_type': label, 'adjustment_mph': round(adj, 4),
                           'fallback_level': level, 'zero_reason': reason or ''})

    # roads NOT matched spatially -> R2
    all_ids = set(str(f['properties']['link_id']) for f in links)
    matched_ids = set(m['link_id'] for m in matched)

    compat = {
        'frozen_radius_m': FROZEN_RADIUS_M,
        'category_label': label,
        'category_in_training_profiles': label in {k[2] for k in prof},
        'type_only_cell_exists': type_cell is not None,
        'type_only_cell_supported': bool(type_cell and type_cell[1]),
        'type_only_cell_detail': ({'mean_residual_mph': type_cell[0],
                                   'meets_min_support': type_cell[1],
                                   'n_distinct_event_groups': type_cell[2]} if type_cell else None),
        'spatial_matches_within_150m': len(matched),
        'matched_links': matched,
        'adjustment_trace': audit_rows,
        'roads_unmatched_count_R2': len(all_ids - matched_ids),
        'no_adjustment_reason_definitions': {
            'R1_no_historical_event_record': 'the supplied category label does not appear in '
                'any training event example, so no profile cell exists.',
            'R2_no_spatial_road_match': 'the event geometry is not within the frozen 150 m of '
                'a monitored link, so it never becomes a road-time feature.',
            'R3_no_supported_learned_adjustment': 'a profile cell exists but fails min_support '
                '(>=5 distinct training event groups), so the frozen fallback yields 0.',
        },
        'window_support_note': ('The established feature uses event-window MEMBERSHIP only '
            '(a target bin lies inside a connected event window [start-60min, end+120min]); '
            'it does NOT encode scheduled duration or separate early setup/arrival windows. '
            'We therefore use runner-on-course hours (08:00-17:00) as the window and do NOT '
            'invent setup/closure sub-windows to change results.'),
        'training_untouched': True,
    }
    (OUT / 'cbma_compatibility_audit.json').write_text(json.dumps(compat, indent=2) + '\n')

    print(json.dumps({k: compat[k] for k in (
        'frozen_radius_m', 'category_label', 'category_in_training_profiles',
        'type_only_cell_supported', 'type_only_cell_detail',
        'spatial_matches_within_150m')}, indent=2))
    print('\nadjustment trace per matched road (frozen fallback):')
    for r in audit_rows:
        print(f"  {r['link_id']} [{r['borough']}] {r['distance_m']:6.1f}m -> adj={r['adjustment_mph']:+.3f} "
              f"level={r['fallback_level']} {r['zero_reason']}")


if __name__ == '__main__':
    main()
